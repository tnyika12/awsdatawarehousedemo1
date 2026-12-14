"""Approved schema catalog and deterministic SQL validation.

The catalog is the single source of truth for NL2SQL. A model may only see
non-PII columns declared in the curated semantic layer, and every generated
statement is parsed and checked against the same catalog before it reaches
Redshift.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import sqlglot
import yaml
from sqlglot import exp


class CatalogError(ValueError):
    """Raised when the semantic layer is missing or internally inconsistent."""


class SQLValidationError(ValueError):
    """Raised when generated SQL is unsafe or references unknown objects."""


DENIED_FUNCTIONS = {
    "dblink",
    "load",
    "lo_export",
    "lo_import",
    "pg_ls_dir",
    "pg_read_file",
    "pg_sleep",
    "set_config",
    "shell",
    "system",
    "unload",
}

DENIED_TABLE_PREFIXES = ("information_schema", "pg_catalog", "pg_", "stl_", "stv_", "svl_", "svv_")


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    description: str
    pii: bool = False


@dataclass(frozen=True)
class Table:
    name: str
    description: str
    grain: str
    columns: dict[str, Column]
    synonyms: tuple[str, ...] = ()


@dataclass(frozen=True)
class Metric:
    name: str
    description: str
    expression: str
    filters: tuple[str, ...] = ()
    format: str = "number"


@dataclass(frozen=True)
class Relationship:
    from_table: str
    from_column: str
    to_table: str
    to_column: str
    cardinality: str = "many_to_one"


@dataclass(frozen=True)
class GuardedSQL:
    sql: str
    tables: tuple[str, ...]
    columns: tuple[str, ...]
    applied_row_limit: int
    warnings: tuple[str, ...] = ()


class SchemaCatalog:
    """Curated warehouse metadata loaded from ``metrics.yml``."""

    def __init__(
        self,
        tables: dict[str, Table],
        metrics: dict[str, Metric],
        relationships: list[Relationship],
        *,
        database: str = "analytics",
        description: str = "",
        glossary: dict[str, str] | None = None,
    ) -> None:
        self.tables = tables
        self.metrics = metrics
        self.relationships = relationships
        self.database = database
        self.description = description
        self.glossary = glossary or {}
        self._validate_relationships()

    @classmethod
    def from_file(cls, path: str | Path) -> SchemaCatalog:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or "tables" not in raw:
            raise CatalogError("Semantic layer must be a mapping with a tables section.")
        tables: dict[str, Table] = {}
        for name, spec in raw["tables"].items():
            columns = {
                column_name: Column(
                    name=column_name,
                    type=str(spec.get("type", "string")),
                    description=str(definition.get("description", "")),
                    pii=bool(definition.get("pii", False)),
                )
                for column_name, definition in spec.get("columns", {}).items()
            }
            if not columns:
                raise CatalogError(f"Table {name} has no columns.")
            tables[name] = Table(
                name=name,
                description=str(spec.get("description", "")),
                grain=str(spec.get("grain", "")),
                columns=columns,
                synonyms=tuple(spec.get("synonyms", [])),
            )
        metrics = {
            name: Metric(
                name=name,
                description=str(spec.get("description", "")),
                expression=str(spec.get("expression", "")),
                filters=tuple(spec.get("filters", [])),
                format=str(spec.get("format", "number")),
            )
            for name, spec in raw.get("metrics", {}).items()
        }
        relationships = [Relationship(**item) for item in raw.get("relationships", [])]
        return cls(
            tables,
            metrics,
            relationships,
            database=str(raw.get("database", "analytics")),
            description=str(raw.get("description", "")),
            glossary={str(k): str(v) for k, v in raw.get("glossary", {}).items()},
        )

    def _validate_relationships(self) -> None:
        for relationship in self.relationships:
            for table, column in (
                (relationship.from_table, relationship.from_column),
                (relationship.to_table, relationship.to_column),
            ):
                if table not in self.tables or column not in self.tables[table].columns:
                    raise CatalogError(f"Relationship references unknown {table}.{column}.")

    def prompt_context(self, max_chars: int = 24_000) -> str:
        """Render a compact, PII-free schema description for the model."""
        lines = [self.description, f"Database: {self.database}", "", "Tables:"]
        for table in self.tables.values():
            lines.append(f"- {table.name} ({table.grain}): {table.description}")
            for column in table.columns.values():
                if column.pii:
                    continue
                lines.append(f"    - {column.name} {column.type}: {column.description}")
        lines.extend(["", "Approved metrics (use these definitions when relevant):"])
        for metric in self.metrics.values():
            filters = f" Filters: {'; '.join(metric.filters)}" if metric.filters else ""
            lines.append(f"- {metric.name}: {metric.description} = {metric.expression}.{filters}")
        if self.relationships:
            lines.append("")
            lines.append("Join paths:")
            for relationship in self.relationships:
                lines.append(
                    f"- {relationship.from_table}.{relationship.from_column} -> "
                    f"{relationship.to_table}.{relationship.to_column} ({relationship.cardinality})"
                )
        if self.glossary:
            lines.append("")
            lines.append("Business glossary:")
            lines.extend(f"- {term}: {definition}" for term, definition in self.glossary.items())
        context = "\n".join(lines)
        if len(context) > max_chars:
            raise CatalogError("Semantic layer context exceeds the configured prompt budget.")
        return context

    def table_names(self) -> set[str]:
        return set(self.tables)

    def column_names(self, table: str) -> set[str]:
        return set(self.tables[table].columns)

    def pii_columns(self) -> set[str]:
        return {
            f"{table_name}.{column.name}"
            for table_name, table in self.tables.items()
            for column in table.columns.values()
            if column.pii
        }

    def validate_sql(self, sql: str, *, max_rows: int = 500) -> GuardedSQL:
        """Parse, authorize, and row-limit a single Redshift SELECT statement."""
        statement = _single_statement(sql)
        _reject_unsafe_nodes(statement)
        _reject_denied_functions(statement)
        referenced_tables, alias_map = _collect_tables(statement, self)
        columns = _collect_columns(statement, referenced_tables, alias_map, self)
        guarded = _apply_row_limit(statement, max_rows)
        return GuardedSQL(
            sql=guarded,
            tables=tuple(sorted(referenced_tables)),
            columns=tuple(sorted(columns)),
            applied_row_limit=max_rows,
            warnings=(),
        )


def _single_statement(sql: str) -> exp.Expression:
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise SQLValidationError("The model returned an empty SQL statement.")
    if "--" in cleaned or "/*" in cleaned:
        raise SQLValidationError("SQL comments are not allowed in generated statements.")
    try:
        statements = sqlglot.parse(cleaned, read="redshift")
    except Exception as exc:
        raise SQLValidationError(f"Generated SQL could not be parsed: {exc}") from exc
    if len(statements) != 1:
        raise SQLValidationError("Exactly one SQL statement is allowed.")
    statement = statements[0]
    if statement is None:
        raise SQLValidationError("The model returned an empty SQL statement.")
    return statement


def _reject_unsafe_nodes(statement: exp.Expression) -> None:
    allowed_roots = (exp.Select, exp.Union, exp.Intersect, exp.Except)
    if not isinstance(statement, allowed_roots):
        raise SQLValidationError("Only SELECT queries are allowed.")
    forbidden_names = (
        "Insert",
        "Update",
        "Delete",
        "Create",
        "Drop",
        "Alter",
        "Command",
        "Copy",
        "Merge",
        "Transaction",
        "Commit",
        "Rollback",
        "Grant",
        "Revoke",
    )
    forbidden = tuple(getattr(exp, name) for name in forbidden_names if hasattr(exp, name))
    for node in statement.walk():
        if isinstance(node, forbidden):
            raise SQLValidationError(f"Statement type {type(node).__name__} is not allowed.")
        if isinstance(node, exp.Into):
            raise SQLValidationError("SELECT INTO is not allowed.")


def _reject_denied_functions(statement: exp.Expression) -> None:
    for node in statement.walk():
        name = ""
        if isinstance(node, exp.Anonymous):
            name = str(node.this).lower()
        elif isinstance(node, exp.Func):
            name = node.sql_name().lower()
        if name in DENIED_FUNCTIONS:
            raise SQLValidationError(f"Function {name} is not allowed.")


def _collect_tables(statement: exp.Expression, catalog: SchemaCatalog) -> tuple[set[str], dict[str, str]]:
    referenced: set[str] = set()
    alias_map: dict[str, str] = {}
    cte_names = {cte.alias.lower() for cte in statement.find_all(exp.CTE) if cte.alias}
    for table in statement.find_all(exp.Table):
        name = table.name.lower()
        if name in cte_names:
            alias_map[name] = name
            if table.alias:
                alias_map[table.alias.lower()] = name
            continue
        if any(name.startswith(prefix) for prefix in DENIED_TABLE_PREFIXES):
            raise SQLValidationError(f"System table {name} is not allowed.")
        if name not in catalog.tables:
            raise SQLValidationError(f"Table {name} is not in the approved semantic layer.")
        referenced.add(name)
        alias_map[name] = name
        if table.alias:
            alias_map[table.alias.lower()] = name
    if not referenced:
        raise SQLValidationError("The query does not reference an approved table.")
    return referenced, alias_map


def _collect_columns(
    statement: exp.Expression,
    referenced: set[str],
    alias_map: dict[str, str],
    catalog: SchemaCatalog,
) -> set[str]:
    select_aliases = {
        alias.alias.lower()
        for select in statement.find_all(exp.Select)
        for projection in select.expressions
        for alias in projection.find_all(exp.Alias)
        if alias.alias
    }
    columns: set[str] = set()
    for column in statement.find_all(exp.Column):
        name = column.name.lower()
        if not name or name == "*":
            continue
        qualifier = column.table.lower()
        if qualifier:
            table = alias_map.get(qualifier)
            if table is None:
                raise SQLValidationError(f"Unknown table alias or name: {qualifier}.")
            if table not in catalog.tables:
                # The qualifier is a CTE. Its inner query has already been
                # validated against approved base tables, so allow the output
                # column without pretending it is a catalog column.
                columns.add(f"{table}.{name}")
                continue
            if name not in catalog.tables[table].columns:
                raise SQLValidationError(f"Column {qualifier}.{name} is not approved.")
            if catalog.tables[table].columns[name].pii:
                raise SQLValidationError(f"Column {qualifier}.{name} is classified as PII and cannot be queried by the assistant.")
            columns.add(f"{table}.{name}")
            continue
        if name in select_aliases:
            continue
        matching = [table for table in referenced if name in catalog.tables[table].columns]
        if not matching:
            raise SQLValidationError(f"Column {name} is not approved in the referenced tables.")
        if any(catalog.tables[table].columns[name].pii for table in matching):
            raise SQLValidationError(f"Column {name} is classified as PII and cannot be queried by the assistant.")
        columns.update(f"{table}.{name}" for table in matching)
    return columns


def _apply_row_limit(statement: exp.Expression, max_rows: int) -> str:
    if max_rows < 1:
        raise SQLValidationError("max_rows must be positive.")
    inner = statement.sql(dialect="redshift")
    # Wrapping is deliberate: it caps UNION branches, existing ORDER BY clauses,
    # and any LIMIT larger than the policy in one place.
    return f"SELECT * FROM ({inner}) AS nexus_guarded_query LIMIT {int(max_rows)}"


def iter_table_columns(catalog: SchemaCatalog) -> Iterable[str]:
    for table in catalog.tables.values():
        for column in table.columns.values():
            yield f"{table.name}.{column.name}"
