"""Tests for the Bronze uploader's discovery and dry-run behaviour."""

from __future__ import annotations

from pathlib import Path

import pytest

from upload_to_bronze import discover_files, upload_file


def test_discover_files_returns_data_before_manifests(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze" / "crm" / "customers" / "ingest_date=2026-01-01"
    bronze.mkdir(parents=True)
    data = bronze / "customers.csv"
    data.write_text("customer_id\n1\n", encoding="utf-8")
    manifest = bronze / "_manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    (tmp_path / "bronze" / "README.txt").write_text("ignore me", encoding="utf-8")

    files = discover_files(tmp_path)

    assert files == [data, manifest]


def test_discover_files_requires_bronze_directory(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        discover_files(tmp_path)


def test_discover_files_requires_data_files(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze" / "crm"
    bronze.mkdir(parents=True)
    with pytest.raises(ValueError, match="No CSV or NDJSON"):
        discover_files(tmp_path)


def test_dry_run_does_not_require_a_client(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "bronze" / "crm" / "customers.csv"
    path.parent.mkdir(parents=True)
    path.write_text("customer_id\n1\n", encoding="utf-8")

    key = upload_file(None, "nexus-dev-lake", path, tmp_path, dry_run=True)

    assert key == "bronze/crm/customers.csv"
    assert "[dry-run] s3://nexus-dev-lake/bronze/crm/customers.csv" in capsys.readouterr().out
