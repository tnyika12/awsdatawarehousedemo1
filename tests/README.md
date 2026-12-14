# Tests

The test strategy follows a practical pyramid: many fast unit tests, a smaller set of AWS integration tests backed by `moto`, and a few end-to-end scenarios that require a deployed development environment.

## Layout

| Path | Type | Requirements |
| --- | --- | --- |
| `unit/` | Pure Python unit tests | None |
| `integration/` | AWS service integration with moto | `moto`, localstack optional |
| `ai/` | NL2SQL and RAG evaluation fixtures | Fake model by default; Bedrock optional |
| `e2e/` | Deployed-environment smoke tests | AWS credentials, `E2E=1` |
| `data/` | Deterministic fixtures and expected outputs | None |

## Running

```bash
pytest tests -m "not integration and not e2e"   # fast local suite
pytest tests -m integration                     # moto-backed
E2E=1 pytest tests/e2e                          # deployed environment
pytest tests --cov --cov-report=html            # coverage report
```

Integration and end-to-end tests are skipped automatically when their prerequisites are absent, so a fresh clone always has a green default suite.

## Conventions

- Every test is deterministic: fixed seeds, frozen clocks, no live network.
- AWS clients are injected, never constructed inside business logic.
- Security tests include adversarial SQL and prompt-injection fixtures; a passing suite must show zero unsafe executions.
