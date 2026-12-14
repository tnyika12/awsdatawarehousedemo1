"""Environment-driven backend configuration."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NEXUS_", env_file=".env", extra="ignore")

    environment: str = "dev"
    aws_region: str = "us-east-1"
    lake_bucket: str = ""
    artifacts_bucket: str = ""
    workgroup_name: str = "nexus-dev-wg"
    database_name: str = "analytics"
    db_user: str = "nexus_readonly"
    state_machine_arn: str = ""
    glue_job_names: str = ""
    ai_audit_table: str = "nexus-dev-ai-audit"
    pipeline_runs_table: str = "nexus-dev-pipeline-runs"
    knowledge_base_id: str = ""
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    guardrail_id: str = ""
    guardrail_version: str = ""
    cognito_region: str = "us-east-1"
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""
    cors_origins: str = "http://localhost:5173,http://localhost:3000"
    auth_disabled: bool = Field(default=False, description="Local development only; never enable in deployed environments.")
    max_upload_mb: int = 50

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def issuer(self) -> str:
        return f"https://cognito-idp.{self.cognito_region}.amazonaws.com/{self.cognito_user_pool_id}"

    @property
    def jwks_uri(self) -> str:
        return f"{self.issuer}/.well-known/jwks.json"

    @property
    def glue_jobs(self) -> dict[str, str]:
        result = {}
        for item in self.glue_job_names.split(","):
            if "=" in item:
                key, value = item.split("=", 1)
                result[key.strip()] = value.strip()
        return result


@lru_cache
def get_settings() -> Settings:
    return Settings()
