#!/usr/bin/env python3
"""Build deterministic Lambda and Glue deployment artifacts.

Artifacts are written to ``dist/`` and are intentionally git-ignored. Pass
``--upload`` together with ``--bucket`` to publish them to the Terraform
artifacts bucket using the caller's AWS credentials.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess  # nosec B404
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"

LAMBDA_FUNCTIONS: dict[str, dict[str, Any]] = {
    "ingestion": {
        "source": ROOT / "data-engineering" / "ingestion",
        "files": ["handler.py", "manifest.py", "validator.py", "ledger.py"],
        "contracts": True,
        "requirements": ["jsonschema>=4.23,<5"],
        "handler": "handler.lambda_handler",
    },
}

GLUE_SCRIPTS = [
    "bronze_to_silver.py",
    "data_quality.py",
    "silver_to_gold.py",
    "iceberg_maintenance.py",
    "warehouse_load.py",
]


def _zip_tree(source: Path, target: Path, *, base: Path | None = None) -> None:
    """Zip a directory tree with stable ordering and timestamps."""
    base = base or source
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(base))


def _install_requirements(requirements: list[str], target: Path) -> None:
    if not requirements:
        return
    subprocess.run(  # nosec B603
        [sys.executable, "-m", "pip", "install", "--quiet", "--no-compile", "--target", str(target), *requirements],
        check=True,
    )


def build_lambda(name: str, spec: dict[str, Any]) -> Path:
    """Build a single Lambda zip and return its path."""
    source = Path(str(spec["source"]))
    target = DIST / "lambda" / f"{name}.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp) / "package"
        staging.mkdir()
        for filename in list(spec["files"]):
            shutil.copy2(source / filename, staging / filename)
        if spec.get("contracts"):
            shutil.copytree(source / "contracts", staging / "contracts")
        dependencies = Path(tmp) / "dependencies"
        _install_requirements(list(spec["requirements"]), dependencies)
        if dependencies.exists():
            shutil.copytree(dependencies, staging, dirs_exist_ok=True)
        _zip_tree(staging, target)
    print(f"built {target.relative_to(ROOT)}")
    return target


def build_glue_common() -> Path:
    """Bundle shared Glue modules and DQ rules for --extra-py-files."""
    target = DIST / "glue" / "nexus_glue_common.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp) / "common_bundle"
        staging.mkdir()
        shutil.copytree(
            ROOT / "data-engineering" / "transformations" / "common",
            staging / "common",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        shutil.copytree(
            ROOT / "data-engineering" / "validation" / "rules",
            staging / "rules",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        warehouse = staging / "warehouse"
        warehouse.mkdir()
        (warehouse / "__init__.py").write_text('"""Shared warehouse loading helpers."""\n', encoding="utf-8")
        shutil.copy2(ROOT / "data-engineering" / "warehouse" / "redshift_loader.py", warehouse / "redshift_loader.py")
        _zip_tree(staging, target)
    print(f"built {target.relative_to(ROOT)}")
    return target


def copy_glue_scripts() -> list[Path]:
    """Copy Glue entry points into dist/glue.

    The Glue module reads scripts from
    ``s3://<artifacts>/glue/<script>`` so the flat layout here is intentional.
    """
    output = DIST / "glue"
    output.mkdir(parents=True, exist_ok=True)
    paths = []
    for script in GLUE_SCRIPTS:
        target = output / script
        shutil.copy2(ROOT / "data-engineering" / "transformations" / script, target)
        paths.append(target)
    print(f"copied {len(paths)} Glue scripts to {output.relative_to(ROOT)}")
    return paths


def upload(bucket: str) -> None:
    """Upload built artifacts to the Terraform artifacts bucket."""
    import boto3

    client = boto3.client("s3")
    uploads = [
        *list((DIST / "lambda").glob("*.zip")),
        *[p for p in (DIST / "glue").rglob("*") if p.is_file()],
    ]
    for path in uploads:
        relative = path.relative_to(DIST).as_posix()
        key = f"lambda/{path.name}" if path.parent.name == "lambda" else relative
        client.upload_file(str(path), bucket, key)
        print(f"uploaded s3://{bucket}/{key}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload", action="store_true", help="Upload artifacts to S3")
    parser.add_argument("--bucket", help="Artifacts bucket name")
    args = parser.parse_args()

    if DIST.exists():
        shutil.rmtree(DIST)
    for name, spec in LAMBDA_FUNCTIONS.items():
        build_lambda(name, spec)
    build_glue_common()
    copy_glue_scripts()

    if args.upload:
        if not args.bucket:
            parser.error("--upload requires --bucket")
        upload(args.bucket)


if __name__ == "__main__":
    main()
