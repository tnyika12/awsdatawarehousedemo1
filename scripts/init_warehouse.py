#!/usr/bin/env python3
"""Apply the Redshift warehouse DDL through the Redshift Data API.

The DDL files are the same files used by `make warehouse-init` and reviewed in
pull requests. Statements are executed in dependency order and each file is
split on semicolons outside of dollar-quoted blocks.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DDL_DIR = ROOT / "data-engineering" / "warehouse" / "ddl"


def split_statements(sql: str) -> list[str]:
    """Split SQL on semicolons while preserving dollar-quoted bodies."""
    statements: list[str] = []
    buffer: list[str] = []
    dollar_tag = ""
    index = 0
    while index < len(sql):
        if dollar_tag:
            end = sql.find(dollar_tag, index)
            if end == -1:
                buffer.append(sql[index:])
                break
            buffer.append(sql[index : end + len(dollar_tag)])
            index = end + len(dollar_tag)
            dollar_tag = ""
            continue
        match = re.match(r"\$[a-zA-Z0-9_]*\$", sql[index:])
        if match:
            dollar_tag = match.group(0)
            buffer.append(dollar_tag)
            index += len(dollar_tag)
            continue
        character = sql[index]
        if character == ";":
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
        else:
            buffer.append(character)
        index += 1
    final = "".join(buffer).strip()
    if final:
        statements.append(final)
    return statements


def ddl_files(directory: Path = DDL_DIR) -> list[Path]:
    return sorted(directory.glob("*.sql"))


def statements_from_files(directory: Path = DDL_DIR) -> list[tuple[str, str]]:
    statements: list[tuple[str, str]] = []
    for path in ddl_files(directory):
        for statement in split_statements(path.read_text(encoding="utf-8")):
            statements.append((path.name, statement))
    return statements


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply Nexus warehouse DDL")
    parser.add_argument("--workgroup", default="nexus-dev-wg")
    parser.add_argument("--database", default="analytics")
    parser.add_argument("--secret-arn", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    statements = statements_from_files()
    if args.dry_run:
        print(json.dumps({"files": [path.name for path in ddl_files()], "statements": len(statements)}, indent=2))
        return 0
    if not args.secret_arn:
        raise SystemExit("--secret-arn is required unless --dry-run is used")
    import boto3

    client = boto3.client("redshift-data")
    for filename, statement in statements:
        response = client.execute_statement(
            WorkgroupName=args.workgroup,
            Database=args.database,
            SecretArn=args.secret_arn,
            Sql=statement,
        )
        print(f"{filename}: {response['Id']}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1) from error
