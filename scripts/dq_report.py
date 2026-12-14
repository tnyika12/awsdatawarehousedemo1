#!/usr/bin/env python3
"""Print the latest data-quality results for an environment.

The Glue data-quality job writes one item per entity and batch to the
``<prefix>-dq-results`` DynamoDB table. This script scans the table and renders a
compact terminal report; it is safe for read-only operator access.
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from typing import Any


def default_table(environment: str) -> str:
    return f"nexus-{environment}-dq-results"


def decimal_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def summarize(items: list[dict[str, Any]]) -> dict[str, Any]:
    items = sorted(items, key=lambda item: str(item.get("batch_id", "")), reverse=True)
    failed = [item for item in items if str(item.get("status", "")).upper() in {"FAILED", "FAIL"}]
    return {
        "results": len(items),
        "failed": len(failed),
        "latest": items[0] if items else None,
        "items": items,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print the latest Nexus data-quality report")
    parser.add_argument("--env", default="dev", choices=["dev", "staging", "prod"])
    parser.add_argument("--table", default="")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of a table")
    parser.add_argument("--dry-run", action="store_true", help="Validate configuration without calling AWS")
    args = parser.parse_args(argv)
    table = args.table or default_table(args.env)
    if args.dry_run:
        print(json.dumps({"table": table, "limit": args.limit}, indent=2))
        return 0

    import boto3

    client = boto3.client("dynamodb")
    response = client.scan(TableName=table, Limit=max(1, min(args.limit, 100)))
    report = summarize(response.get("Items", []))
    if args.json:
        print(json.dumps(report, indent=2, default=decimal_default))
        return 0
    print(f"Data-quality report for {table}: {report['results']} results, {report['failed']} failed")
    for item in report["items"]:
        print(
            f"  {item.get('batch_id', '?')}  {item.get('entity', '?')}  "
            f"{item.get('status', '?')}  pass_rate={item.get('pass_rate', 'n/a')}"
        )
    return 0 if report["failed"] == 0 else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # boto3 errors should be concise for operators
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1) from error
