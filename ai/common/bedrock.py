"""Minimal, testable wrapper around the Bedrock Converse API."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from botocore.config import Config

LOGGER = logging.getLogger(__name__)


class BedrockError(RuntimeError):
    """Raised when Bedrock cannot produce a usable response."""


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    stop_reason: str


class BedrockClient:
    """Calls Converse with retries, guardrails, and token accounting."""

    def __init__(
        self,
        model_id: str,
        *,
        region: str,
        guardrail_config: dict[str, str] | None = None,
        client: Any | None = None,
    ) -> None:
        self.model_id = model_id
        self.guardrail_config = guardrail_config
        self._client = client or self._build_client(region)

    @staticmethod
    def _build_client(region: str) -> Any:
        import boto3

        return boto3.client(
            "bedrock-runtime",
            region_name=region,
            config=Config(retries={"max_attempts": 5, "mode": "adaptive"}, connect_timeout=10, read_timeout=60),
        )

    def complete(
        self,
        system: str,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 2_048,
        temperature: float = 0.0,
    ) -> Completion:
        request: dict[str, Any] = {
            "modelId": self.model_id,
            "system": [{"text": system}],
            "messages": messages,
            "inferenceConfig": {"maxTokens": max_tokens, "temperature": temperature, "topP": 0.9},
        }
        if self.guardrail_config:
            request["guardrailConfig"] = self.guardrail_config

        try:
            response = self._client.converse(**request)
        except Exception as exc:
            LOGGER.exception("Bedrock Converse call failed")
            raise BedrockError("The AI model is temporarily unavailable.") from exc

        output = response.get("output", {}).get("message", {}).get("content", [])
        text = "".join(block.get("text", "") for block in output if "text" in block).strip()
        if not text:
            raise BedrockError("The AI model returned an empty response.")
        usage = response.get("usage", {})
        return Completion(
            text=text,
            input_tokens=int(usage.get("inputTokens", 0)),
            output_tokens=int(usage.get("outputTokens", 0)),
            stop_reason=str(response.get("stopReason", "end_turn")),
        )
