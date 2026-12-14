"""Step Functions pipeline control and Glue job status."""

from __future__ import annotations

import json
from typing import Any


class PipelineService:
    def __init__(self, state_machine_arn: str, *, sfn: Any | None = None, glue: Any | None = None) -> None:
        self.state_machine_arn = state_machine_arn
        if sfn is None or glue is None:
            import boto3

            sfn = sfn or boto3.client("stepfunctions")
            glue = glue or boto3.client("glue")
        self.sfn = sfn
        self.glue = glue

    def list_executions(self, *, limit: int = 20) -> list[dict[str, Any]]:
        if not self.state_machine_arn:
            return []
        response = self.sfn.list_executions(stateMachineArn=self.state_machine_arn, maxResults=min(limit, 100))
        return [
            {
                "execution_arn": item["executionArn"],
                "name": item["name"],
                "status": item["status"],
                "started_at": item["startDate"].isoformat() if item.get("startDate") else None,
                "stopped_at": item["stopDate"].isoformat() if item.get("stopDate") else None,
            }
            for item in response.get("executions", [])
        ]

    def start(self, batch_id: str, entities: list[str], mode: str = "incremental") -> str:
        if not self.state_machine_arn:
            raise RuntimeError("Pipeline state machine is not configured.")
        payload = {"batch_id": batch_id, "entities": ",".join(entities), "mode": mode, "source": "api"}
        response = self.sfn.start_execution(
            stateMachineArn=self.state_machine_arn,
            name=f"api-{batch_id}"[:80],
            input=json.dumps(payload),
        )
        return str(response["executionArn"])

    def glue_job_status(self, job_name: str) -> dict[str, Any]:
        runs = self.glue.get_job_runs(JobName=job_name, MaxResults=5).get("JobRuns", [])
        return {
            "job_name": job_name,
            "runs": [
                {
                    "run_id": run.get("Id"),
                    "state": run.get("JobRunState"),
                    "started_at": run.get("StartedOn").isoformat() if run.get("StartedOn") else None,
                    "execution_time_seconds": run.get("ExecutionTime", 0),
                }
                for run in runs
            ],
        }
