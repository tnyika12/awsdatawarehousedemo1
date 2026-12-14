"""Shared Glue job argument parsing."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class JobConfig:
    job_name: str
    environment: str
    bronze_bucket: str
    silver_bucket: str
    gold_bucket: str
    glue_database: str
    analytics_database: str
    batch_id: str
    entities: tuple[str, ...]
    ingest_date: str
    mode: str

    @classmethod
    def from_args(cls, argv: list[str] | None = None) -> JobConfig:
        parser = argparse.ArgumentParser()
        parser.add_argument("--JOB_NAME", default="local-job")
        parser.add_argument("--ENV", default="dev")
        parser.add_argument("--BRONZE_BUCKET", required=True)
        parser.add_argument("--SILVER_BUCKET", required=True)
        parser.add_argument("--GOLD_BUCKET", required=True)
        parser.add_argument("--GLUE_DATABASE", required=True)
        parser.add_argument("--ANALYTICS_DATABASE", required=True)
        parser.add_argument("--BATCH_ID", required=True)
        parser.add_argument("--ENTITIES", default="orders,order_items,customers,products,payments,returns,web_events")
        parser.add_argument("--INGEST_DATE", default="")
        parser.add_argument("--MODE", default="incremental", choices=["incremental", "backfill"])
        args, _ = parser.parse_known_args(argv if argv is not None else sys.argv[1:])
        return cls(
            job_name=args.JOB_NAME,
            environment=args.ENV,
            bronze_bucket=args.BRONZE_BUCKET,
            silver_bucket=args.SILVER_BUCKET,
            gold_bucket=args.GOLD_BUCKET,
            glue_database=args.GLUE_DATABASE,
            analytics_database=args.ANALYTICS_DATABASE,
            batch_id=args.BATCH_ID,
            entities=tuple(entity.strip() for entity in args.ENTITIES.split(",") if entity.strip()),
            ingest_date=args.INGEST_DATE,
            mode=args.MODE,
        )

    def bronze_path(self, source: str, entity: str) -> str:
        return f"s3://{self.bronze_bucket}/bronze/{source}/{entity}/"

    def silver_path(self, entity: str) -> str:
        return f"s3://{self.silver_bucket}/silver/{entity}/"

    def gold_path(self, table: str) -> str:
        return f"s3://{self.gold_bucket}/gold/{table}/"

    def quarantine_path(self, entity: str) -> str:
        return f"s3://{self.silver_bucket}/silver/_quarantine/{entity}/"

    def report_path(self, entity: str) -> str:
        return f"s3://{self.silver_bucket}/silver/_reports/{entity}/batch_id={self.batch_id}/"
