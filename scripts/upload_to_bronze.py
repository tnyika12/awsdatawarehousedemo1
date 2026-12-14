#!/usr/bin/env python3
"""Upload generated Bronze data and its sidecar manifests to the lake.

The Terraform S3 notification only fires for ``.csv`` and ``.ndjson`` objects.
Data files are uploaded before their ``_manifest.json`` so the Lambda always
finds a manifest when the event arrives.

Examples::

    python scripts/upload_to_bronze.py --env dev
    python scripts/upload_to_bronze.py --env dev --source-dir data/generated --dry-run
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import shutil
import subprocess  # nosec B404
import sys
from pathlib import Path


def terraform_output(environment: str, name: str) -> str:
    """Read a Terraform output from the environment root."""
    root = Path(__file__).resolve().parents[1] / "infrastructure" / "terraform" / "environments" / environment
    binary = shutil.which("terraform")
    if binary is None:
        raise RuntimeError("terraform was not found on PATH")
    result = subprocess.run(  # nosec B603
        [binary, f"-chdir={root}", "output", "-raw", name],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Could not read Terraform output {name}: {result.stderr.strip()}")
    return result.stdout.strip()


def discover_files(source_dir: Path, prefix: str = "bronze") -> list[Path]:
    root = source_dir / prefix
    if not root.is_dir():
        raise FileNotFoundError(f"Bronze directory not found: {root}")
    files = sorted(path for path in root.rglob("*") if path.is_file())
    data_files = [path for path in files if path.suffix in {".csv", ".ndjson"}]
    manifests = [path for path in files if path.name == "_manifest.json"]
    if not data_files:
        raise ValueError(f"No CSV or NDJSON files found under {root}")
    return data_files + manifests


def upload_file(client, bucket: str, path: Path, source_dir: Path, *, dry_run: bool = False) -> str:
    key = path.relative_to(source_dir).as_posix()
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if dry_run:
        print(f"[dry-run] s3://{bucket}/{key} ({content_type})")
        return key
    client.upload_file(
        str(path),
        bucket,
        key,
        ExtraArgs={"ContentType": content_type, "ServerSideEncryption": "aws:kms"},
    )
    print(f"uploaded s3://{bucket}/{key}")
    return key


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Upload synthetic Bronze data to S3")
    parser.add_argument("--env", default="dev", choices=["dev", "staging", "prod"])
    parser.add_argument("--bucket", default="", help="Lake bucket name; defaults to Terraform output")
    parser.add_argument("--source-dir", default="data/generated")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0, help="Upload at most N data files (0 = all)")
    args = parser.parse_args(argv)

    source_dir = Path(args.source_dir).resolve()
    files = discover_files(source_dir)
    data_files = [path for path in files if path.name != "_manifest.json"]
    manifests = [path for path in files if path.name == "_manifest.json"]
    if args.limit > 0:
        selected = set(data_files[: args.limit])
        manifest_dirs = {path.parent for path in selected}
        data_files = [path for path in data_files if path in selected]
        manifests = [path for path in manifests if path.parent in manifest_dirs]

    bucket = args.bucket or (terraform_output(args.env, "lake_bucket_name") if not args.dry_run else "nexus-dev-lake")
    print(json.dumps({"bucket": bucket, "data_files": len(data_files), "manifests": len(manifests)}, indent=2))
    if args.dry_run:
        for path in data_files + manifests:
            upload_file(None, bucket, path, source_dir, dry_run=True)
        return 0

    import boto3

    client = boto3.client("s3")
    for path in data_files:
        upload_file(client, bucket, path, source_dir)
    for path in manifests:
        upload_file(client, bucket, path, source_dir)
    print(f"Uploaded {len(data_files)} data objects and {len(manifests)} manifests to {bucket}.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1) from error
