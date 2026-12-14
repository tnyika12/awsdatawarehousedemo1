"""Bedrock-backed NL2SQL generation with deterministic guardrails."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from ai.common.bedrock import BedrockClient, BedrockError, Completion
from ai.nl2sql.prompts import REPAIR_PROMPT, SYSTEM_PROMPT, build_user_prompt
from ai.semantic.catalog import GuardedSQL, SchemaCatalog, SQLValidationError

LOGGER = logging.getLogger(__name__)
_FENCE = re.compile(r"```(?:sql|json)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)


class GenerationError(RuntimeError):
    """Raised when the model cannot produce a safe, valid query."""


@dataclass
class Generation:
    guarded: GuardedSQL
    explanation: str
    assumptions: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    repaired: bool = False


def extract_payload(text: str) -> dict[str, Any]:
    """Parse a JSON object from a model response, tolerating code fences."""
    candidate = text.strip()
    fence = _FENCE.search(candidate)
    if fence:
        candidate = fence.group(1).strip()
    if not candidate.startswith("{"):
        start, end = candidate.find("{"), candidate.rfind("}")
        if start == -1 or end <= start:
            raise GenerationError("The model did not return a JSON object.")
        candidate = candidate[start : end + 1]
    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise GenerationError("The model returned malformed JSON.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("sql"), str):
        raise GenerationError("The model response is missing a sql field.")
    assumptions = payload.get("assumptions", [])
    if not isinstance(assumptions, list):
        assumptions = [str(assumptions)]
    return {
        "sql": payload["sql"],
        "explanation": str(payload.get("explanation", "")).strip(),
        "assumptions": [str(item) for item in assumptions if str(item).strip()],
    }


class NL2SQLGenerator:
    """Generates and validates SQL; it never executes anything itself."""

    def __init__(self, client: BedrockClient, catalog: SchemaCatalog, *, max_rows: int = 500, max_tokens: int = 2_048) -> None:
        self.client = client
        self.catalog = catalog
        self.max_rows = max_rows
        self.max_tokens = max_tokens
        self._schema_context = catalog.prompt_context()

    def generate(self, question: str) -> Generation:
        messages = [{"role": "user", "content": [{"text": build_user_prompt(question, self._schema_context)}]}]
        completion = self.client.complete(SYSTEM_PROMPT, messages, max_tokens=self.max_tokens)
        payload = extract_payload(completion.text)
        try:
            guarded = self.catalog.validate_sql(payload["sql"], max_rows=self.max_rows)
            return self._result(guarded, payload, completion, repaired=False)
        except SQLValidationError as first_error:
            LOGGER.warning("Generated SQL failed validation: %s", first_error)
            repair = REPAIR_PROMPT.format(error=first_error, previous=completion.text[:6_000])
            repair_messages = [
                {"role": "user", "content": [{"text": build_user_prompt(question, self._schema_context)}]},
                {"role": "assistant", "content": [{"text": completion.text}]},
                {"role": "user", "content": [{"text": repair}]},
            ]
            repaired = self.client.complete(SYSTEM_PROMPT, repair_messages, max_tokens=self.max_tokens)
            payload = extract_payload(repaired.text)
            try:
                guarded = self.catalog.validate_sql(payload["sql"], max_rows=self.max_rows)
            except SQLValidationError as second_error:
                raise GenerationError(f"Generated SQL remained invalid after repair: {second_error}") from second_error
            return self._result(guarded, payload, repaired, repaired=True)

    def _result(self, guarded: GuardedSQL, payload: dict[str, Any], completion: Completion, *, repaired: bool) -> Generation:
        explanation = payload["explanation"] or "The query aggregates approved warehouse data to answer the question."
        return Generation(
            guarded=guarded,
            explanation=explanation,
            assumptions=payload["assumptions"],
            input_tokens=completion.input_tokens,
            output_tokens=completion.output_tokens,
            repaired=repaired,
        )


def safe_generation_error(exc: Exception) -> str:
    """Return a user-safe error string without leaking prompts or stack traces."""
    if isinstance(exc, (GenerationError, BedrockError, SQLValidationError)):
        return str(exc)
    return "The assistant could not generate a safe query for this question."
