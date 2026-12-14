# AI Platform

The AI plane turns governed warehouse data into answers, narratives, charts, and forecasts. It is deliberately split into deterministic services that can be unit-tested and model calls that can be swapped or evaluated.

## Layout

| Path | Responsibility |
| --- | --- |
| `natural-language-to-sql/` | Intent classification, schema retrieval, prompt construction, SQL generation, AST validation, execution, explanation |
| `rag/` | Knowledge Base document preparation, chunking, sync, retrieval, citation formatting |
| `embeddings/` | Titan embedding client, batching, caching, dimension handling |
| `predictive-analytics/` | SageMaker training scripts, evaluation, batch inference, model registry metadata |

## Guardrails

The model never receives credentials and never executes SQL. Generated statements pass through `sqlglot` parsing, relation and column allow-lists, statement-type restrictions, row limits, `EXPLAIN`, and a read-only Redshift role. RAG passages are treated as untrusted content and cannot override system instructions. Full threat model: [ADR-0003](../architecture/adr/0003-nl2sql-safety.md).

## Evaluation

`tests/ai/` contains golden questions with expected relations, expected columns, and rejection cases. CI runs offline evaluation with a deterministic fake model and, when Bedrock credentials are available, a sampled live evaluation that records accuracy, latency, and token usage. No evaluation sends real customer rows to a model.
