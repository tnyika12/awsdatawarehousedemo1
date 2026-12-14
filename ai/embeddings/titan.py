"""Deterministic chunking and Titan embeddings for uploaded documents."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Chunk:
    text: str
    index: int
    start: int
    end: int


def chunk_text(text: str, *, max_chars: int = 1_200, overlap: int = 150) -> list[Chunk]:
    """Split text on paragraph boundaries with a bounded overlap."""
    if max_chars < 100 or overlap < 0 or overlap >= max_chars:
        raise ValueError("max_chars must be >= 100 and overlap must be smaller than max_chars.")
    normalized = "\n".join(line.rstrip() for line in text.strip().splitlines())
    if not normalized:
        return []
    chunks: list[Chunk] = []
    start = 0
    index = 0
    while start < len(normalized):
        end = min(start + max_chars, len(normalized))
        if end < len(normalized):
            split = normalized.rfind("\n\n", start, end)
            if split > start + max_chars // 2:
                end = split
        piece = normalized[start:end].strip()
        if piece:
            chunks.append(Chunk(text=piece, index=index, start=start, end=end))
            index += 1
        if end >= len(normalized):
            break
        start = max(end - overlap, start + 1)
    return chunks


class TitanEmbedder:
    """Calls amazon.titan-embed-text-v2:0 through Bedrock."""

    def __init__(self, model_id: str = "amazon.titan-embed-text-v2:0", *, client: Any | None = None, region: str = "us-east-1", dimensions: int = 512) -> None:
        self.model_id = model_id
        self.dimensions = dimensions
        if client is None:
            import boto3

            client = boto3.client("bedrock-runtime", region_name=region)
        self.client = client

    def embed(self, text: str) -> list[float]:
        body = json.dumps({"inputText": text, "dimensions": self.dimensions, "normalize": True})
        response = self.client.invoke_model(modelId=self.model_id, body=body)
        payload = json.loads(response["body"].read())
        return [float(value) for value in payload["embedding"]]

    def embed_all(self, texts: Iterable[str]) -> list[list[float]]:
        return [self.embed(text) for text in texts]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        raise ValueError("Vectors must have the same non-zero length.")
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)
