# ADR-0003: Guarded natural-language-to-SQL with AST validation and read-only execution

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** AI Platform, Security, Data Platform Architecture
- **Consulted:** Legal/Privacy, Analytics

## Context

Business users want to ask questions in natural language and receive answers, SQL, and charts. Allowing a large language model to generate and execute arbitrary SQL against a production warehouse creates unacceptable risks: data exfiltration, destructive statements, prompt injection through retrieved documents, cost amplification, and unauthorized access to PII.

The assistant must be useful for open-ended analytical questions while remaining deterministic at the security boundary.

## Decision

Implement a **propose-validate-execute** pipeline. The LLM only proposes SQL; deterministic application code validates it and executes it under a restricted identity.

### Controls

| Layer | Control |
| --- | --- |
| Identity | Cognito JWT required; role/group claims resolved server-side. Users cannot supply a role. |
| Authorization | Semantic layer exposes only relations and columns granted to the user's group. PII columns are excluded or masked. |
| Prompting | System prompt with delimiters, explicit instruction hierarchy, schema-only context, and refusal rules for out-of-scope requests. |
| SQL parsing | `sqlglot` parses every candidate; only a single `SELECT`/`WITH` statement is accepted. |
| Relation allow-list | Every table and column reference is resolved against the approved semantic catalog; unknown objects are rejected. |
| Statement denylist | DDL, DML, `COPY`, `UNLOAD`, `CALL`, `GRANT`, `SET`, transactions, and system tables are rejected at the AST level. |
| Injection defense | String literals and identifiers are normalized; multiple statements, comments used to hide statements, and `INTO` clauses are rejected. |
| Row limits | A `LIMIT` of at most 1,000 is enforced; missing limits are added, excessive limits are clamped. |
| Dry run | `EXPLAIN` is executed before the real query to surface syntax/semantic errors and estimate cost. |
| Runtime | Dedicated read-only database role, statement timeout, query monitoring rule, and per-user rate limit. |
| Output | Only aggregated result sets are sent back to the model for summarization; row-level samples are opt-in and capped. |
| Audit | Every request stores user, prompt, retrieved context IDs, SQL, validation outcome, latency, tokens, rows returned, and errors in DynamoDB with TTL/retention policy. |
| Prompt injection | Retrieved RAG passages are treated as untrusted data, wrapped in delimiters, and never granted instruction authority. Bedrock Guardrails adds a second layer. |

### Failure behavior

- Invalid SQL is returned to the model for at most **two** repair attempts, with the validator's error message.
- If validation still fails, the API returns a safe explanation and the rejected SQL for authorized analysts; no query executes.
- If execution exceeds the timeout or row cap, the query is cancelled and a partial-result notice is returned.

## Alternatives considered

| Alternative | Why not chosen |
| --- | --- |
| Let the model call a database tool directly | No deterministic validation boundary; unacceptable blast radius |
| Text-based keyword blocklist only | Trivially bypassed with comments, casing, or alternate syntax |
| Separate read replica per user | Operationally heavy and does not solve semantic authorization |
| Human approval for every query | Safe but defeats self-service; retained as an optional production mode for sensitive groups |

## Consequences

**Positive**

- Security properties are testable with deterministic unit tests and adversarial fixtures.
- Generated SQL is explainable and auditable.
- The same pipeline supports multiple models and can be evaluated offline.

**Negative / mitigations**

- Complex analytical questions may require multiple repair attempts or decomposition; the orchestrator supports query planning in a later phase.
- AST allow-listing can reject legitimate advanced SQL; the semantic layer is extended deliberately, not ad hoc.
- Bedrock token cost grows with schema context; schema retrieval and caching limit prompt size.

## References

- [sqlglot documentation](https://sqlglot.com/sqlglot.html)
- [Amazon Bedrock Guardrails](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails.html)
- [OWASP Top 10 for LLM Applications](https://owasp.org/www-project-top-10-for-large-language-model-applications/)
