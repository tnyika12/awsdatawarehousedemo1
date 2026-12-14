"""Runtime configuration for the Nexus AI services.

All values come from environment variables injected by Terraform or the
container runtime. Nothing in this module reads credentials: the AWS SDK uses
the task role, Lambda execution role, or local developer profile.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AISettings:
    """Configuration shared by NL2SQL, RAG, and explanation services."""

    region: str
    model_id: str
    guardrail_id: str
    guardrail_version: str
    knowledge_base_id: str
    workgroup_name: str
    database_name: str
    db_user: str
    audit_table: str
    max_result_rows: int = 500
    max_prompt_chars: int = 24_000
    max_tokens: int = 2_048
    temperature: float = 0.0

    @classmethod
    def from_env(cls) -> AISettings:
        return cls(
            region=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "us-east-1")),
            model_id=os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-5-sonnet-20241022-v2:0"),
            guardrail_id=os.getenv("BEDROCK_GUARDRAIL_ID", ""),
            guardrail_version=os.getenv("BEDROCK_GUARDRAIL_VERSION", ""),
            knowledge_base_id=os.getenv("BEDROCK_KNOWLEDGE_BASE_ID", ""),
            workgroup_name=os.getenv("REDSHIFT_WORKGROUP", "nexus-dev-wg"),
            database_name=os.getenv("REDSHIFT_DATABASE", "analytics"),
            db_user=os.getenv("REDSHIFT_DB_USER", "nexus_readonly"),
            audit_table=os.getenv("AI_AUDIT_TABLE", "nexus-dev-ai-audit"),
            max_result_rows=int(os.getenv("MAX_RESULT_ROWS", "500")),
            max_prompt_chars=int(os.getenv("MAX_PROMPT_CHARS", "24000")),
            max_tokens=int(os.getenv("BEDROCK_MAX_TOKENS", "2048")),
            temperature=float(os.getenv("BEDROCK_TEMPERATURE", "0")),
        )

    @property
    def guardrail_config(self) -> dict[str, str] | None:
        if not self.guardrail_id or not self.guardrail_version:
            return None
        return {"guardrailIdentifier": self.guardrail_id, "guardrailVersion": self.guardrail_version}
