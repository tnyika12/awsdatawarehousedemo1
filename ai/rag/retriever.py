"""Bedrock Knowledge Base retrieval with source-aware results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class RetrievalError(RuntimeError):
    """Raised when the knowledge base cannot be queried."""


@dataclass(frozen=True)
class Passage:
    text: str
    source_uri: str
    score: float = 0.0
    metadata: dict[str, Any] | None = None


class KnowledgeBaseRetriever:
    """Calls the Bedrock Agent Runtime Retrieve API."""

    def __init__(self, knowledge_base_id: str, *, client: Any | None = None, region: str = "us-east-1") -> None:
        if not knowledge_base_id:
            raise ValueError("A Bedrock knowledge base ID is required.")
        self.knowledge_base_id = knowledge_base_id
        if client is None:
            import boto3

            client = boto3.client("bedrock-agent-runtime", region_name=region)
        self.client = client

    def retrieve(self, query: str, *, number_of_results: int = 8, min_score: float = 0.0) -> list[Passage]:
        try:
            response = self.client.retrieve(
                knowledgeBaseId=self.knowledge_base_id,
                retrievalQuery={"text": query},
                retrievalConfiguration={
                    "vectorSearchConfiguration": {"numberOfResults": number_of_results}
                },
            )
        except Exception as exc:
            raise RetrievalError("The knowledge base is temporarily unavailable.") from exc
        passages: list[Passage] = []
        for item in response.get("retrievalResults", []):
            score = float(item.get("score", 0.0))
            if score < min_score:
                continue
            location = item.get("location", {})
            uri = (
                location.get("s3Location", {}).get("uri")
                or location.get("webLocation", {}).get("url")
                or location.get("type", "unknown")
            )
            passages.append(
                Passage(
                    text=str(item.get("content", {}).get("text", "")).strip(),
                    source_uri=str(uri),
                    score=score,
                    metadata=item.get("metadata"),
                )
            )
        return passages
