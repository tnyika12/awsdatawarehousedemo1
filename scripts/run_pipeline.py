#!/usr/bin/env python3
"""Start the Nexus medallion Step Functions workflow for a batch.

The ingestion Lambda normally starts the workflow when an S3 object lands. This
helper supports backfills, demos, and incident replay with an explicit batch ID.

Examples::

    python scripts/run_pipeline.py --env dev
    python scripts/run_pipeline.py --env dev --entities orders,customers --mode replay
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess  # nosec B404
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

ENTITIES = [
    "customers",
    "products",
    "orders",
    "order_items",
    "payments",
    "returns",
    "web_events",
]


def terraform_binary() -> str:
    """Return the absolute Terraform path, or fail with an actionable error."""
    binary = shutil.which("terraform")
    if binary is None:
        raise RuntimeError("terraform was not found on PATH")
    return binary


def terraform_output(environment: str, name: str) -> str:
    root = Path(__file__).resolve().parents[1] / "infrastructure" / "terraform" / "environments" / environment
    result = subprocess.run(  # nosec B603
        [terraform_binary(), f"-chdir={root}", "output", "-raw", name],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Could not read Terraform output {name}: {result.stderr.strip()}")
    return result.stdout.strip()


def terraform_state_machine(environment: str) -> str:
    """Return the first state machine name from the Terraform map output."""
    root = Path(__file__).resolve().parents[1] / "infrastructure" / "terraform" / "environments" / environment
    result = subprocess.run(  # nosec B603
        [terraform_binary(), f"-chdir={root}", "output", "-json", "state_machine_names"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Could not read Terraform state machine names: {result.stderr.strip()}")
    names = json.loads(result.stdout or "{}")
    if not isinstance(names, dict) or not names:
        raise RuntimeError("Terraform output state_machine_names is empty")
    return str(next(iter(names.values())))


def build_input(*, entities: list[str], mode: str, batch_id: str) -> dict[str, object]:
    if not entities:
        raise ValueError("At least one entity is required")
    unknown = sorted(set(entities) - set(ENTITIES))
    if unknown:
        raise ValueError(f"Unknown entities: {unknown}")
    if mode not in {"incremental", "full", "replay"}:
        raise ValueError("mode must be incremental, full, or replay")
    return {
        "batch_id": batch_id,
        "entities": ",".join(entities),
        "mode": mode,
        "source": "manual",
        "requested_at": datetime.now(UTC).isoformat(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start the Nexus medallion workflow")
    parser.add_argument("--env", default="dev", choices=["dev", "staging", "prod"])
    parser.add_argument("--entities", default=",".join(ENTITIES))
    parser.add_argument("--mode", default="incremental", choices=["incremental", "full", "replay"])
    parser.add_argument("--batch-id", default="")
    parser.add_argument("--state-machine-arn", default="", help="Override the Terraform state machine name")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    entities = [item.strip() for item in args.entities.split(",") if item.strip()]
    batch_id = args.batch_id or f"manual-{datetime.now(UTC):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"
    payload = build_input(entities=entities, mode=args.mode, batch_id=batch_id)
    state_machine = args.state_machine_arn or (terraform_state_machine(args.env) if not args.dry_run else f"nexus-{args.env}-medallion")
    if not args.dry_run and not state_machine:
        raise RuntimeError("state_machine_names output was empty")
    if args.dry_run:
        print(json.dumps({"state_machine": "nexus-dev-medallion", "input": payload}, indent=2))
        return 0

    import boto3

    client = boto3.client("stepfunctions")
    response = client.start_execution(
        stateMachineArn=state_machine,
        name=batch_id[:80],
        input=json.dumps(payload),
    )
    print(json.dumps({"execution_arn": response["executionArn"], "batch_id": batch_id}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1) from error
