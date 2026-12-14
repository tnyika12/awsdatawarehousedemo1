# Tests

The suite follows a practical pyramid: a fast unit layer, a smaller AWS
integration layer backed by `moto`, and a deployed-environment smoke-test target
that is not run in CI. No real AWS credentials are required for the first two
layers.

## Layout

| Path | Type | Requirements |
| --- | --- | --- |
| `unit/` | Pure Python and contract tests with injected fakes | None |
| `integration/` | Real S3, DynamoDB, and SQS clients under `moto` | `moto[aws]` |
| `e2e/` | Reserved for deployed-environment smoke tests | AWS credentials, a deployed stack |

The repository does not currently include an `e2e/` directory; deployed
behaviour is exercised manually through the runbooks in `monitoring/runbooks.md`.

## Running

```bash
pytest -m "not integration"              # fast local and CI suite
pytest tests/integration -m integration  # moto-backed AWS integration
pytest --cov --cov-report=html           # coverage report
```

The `e2e` marker is registered in `pyproject.toml` for future deployed smoke
tests but no tests carry it yet.

## Conventions

- Every test is deterministic: fixed seeds, frozen clocks, no live network.
- AWS clients are injected, never constructed inside business logic.
- Security tests include adversarial SQL and prompt-injection fixtures; a
  passing suite must show zero unsafe executions.
- Integration tests use `moto` and a stub Step Functions client; they do not
  contact AWS.
