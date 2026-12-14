"""Plain-English summaries and chart specifications for query results."""

from __future__ import annotations

import json
from typing import Any

from ai.common.bedrock import BedrockClient, BedrockError

SUMMARY_SYSTEM = """You are a business analyst. Explain the query result in at most three short paragraphs.
Use only the supplied columns and rows. Do not invent numbers, causes, or trends that are not visible.
Never mention PII, row-level identifiers, or internal table names. If the sample is too small to support a
conclusion, say so explicitly. Return plain text, not JSON or markdown headings."""


def summarize(
    client: BedrockClient | None,
    question: str,
    columns: list[str],
    rows: list[list[Any]],
    *,
    max_sample_rows: int = 20,
    pii_columns: set[str] | None = None,
) -> str:
    """Return an LLM narrative, falling back to a deterministic summary."""
    if not rows:
        return "The query returned no rows. Try widening the date range or checking the filters."
    sample_columns, sample_rows = _safe_sample(columns, rows, pii_columns or set(), max_sample_rows)
    fallback = _deterministic_summary(question, sample_columns, sample_rows)
    if client is None:
        return fallback
    prompt = (
        f"Question: {question}\n"
        f"Columns: {json.dumps(sample_columns)}\n"
        f"Rows (sample, nulls preserved): {json.dumps(sample_rows, default=str)}\n"
        f"Total returned rows: {len(rows)}"
    )
    try:
        completion = client.complete(
            SUMMARY_SYSTEM,
            [{"role": "user", "content": [{"text": prompt}]}],
            max_tokens=600,
        )
        return completion.text
    except BedrockError:
        return fallback


def infer_chart(columns: list[str], rows: list[list[Any]]) -> dict[str, Any]:
    """Choose a conservative chart from result shape, never from row contents."""
    if not columns or not rows:
        return {"type": "table", "title": "Query result"}
    numeric_indexes = [
        index
        for index, column in enumerate(columns)
        if all(_is_number(row[index]) or row[index] is None for row in rows[:20])
    ]
    if not numeric_indexes:
        return {"type": "table", "title": "Query result"}
    numeric_index = numeric_indexes[0]
    dimension_index = next((index for index in range(len(columns)) if index != numeric_index), None)
    if dimension_index is None:
        return {"type": "metric", "title": columns[numeric_index], "value_field": columns[numeric_index]}
    dimension_values = [str(row[dimension_index]) for row in rows[:10]]
    is_time = any(_looks_like_date(value) for value in dimension_values)
    return {
        "type": "line" if is_time else "bar",
        "title": f"{columns[numeric_index]} by {columns[dimension_index]}",
        "x_field": columns[dimension_index],
        "y_field": columns[numeric_index],
    }


def _safe_sample(
    columns: list[str], rows: list[list[Any]], pii_columns: set[str], max_rows: int
) -> tuple[list[str], list[list[Any]]]:
    keep = [index for index, column in enumerate(columns) if column.lower() not in pii_columns]
    return [columns[index] for index in keep], [[row[index] for index in keep] for row in rows[:max_rows]]


def _deterministic_summary(question: str, columns: list[str], rows: list[list[Any]]) -> str:
    if not rows:
        return "The query returned no rows. Try widening the date range or checking the filters."
    return (
        f"The query returned {len(rows)} row(s) for: {question.strip()}. "
        f"Columns: {', '.join(columns[:8])}. Review the table for the full result."
    )


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _looks_like_date(value: str) -> bool:
    return len(value) >= 7 and value[4:5] == "-" and value[:4].isdigit()
