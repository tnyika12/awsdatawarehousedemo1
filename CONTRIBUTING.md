# Contributing

Thanks for your interest in Nexus AI Data Warehouse. This repository is a portfolio and reference implementation; contributions that improve correctness, security, documentation, or cost efficiency are welcome.

## Development workflow

1. Fork the repository or create a feature branch from `main`.
2. Create a virtual environment and install dependencies: `make install`.
3. Make focused changes with tests and documentation.
4. Run the quality gate locally: `make lint && make test && make validate ENV=dev`.
5. Open a pull request using the template and link the relevant issue.

## Branch naming

`feat/<scope>`, `fix/<scope>`, `docs/<scope>`, `chore/<scope>`, `phase/<n>-<scope>`.

## Commit messages

Use Conventional Commits: `type(scope): imperative summary`. Examples:

```text
feat(ingestion): add checksum-based idempotency ledger
fix(nl2sql): reject SELECT INTO in AST validator
docs(adr): record Redshift Serverless decision
```

Keep commits small and logically coherent. Do not commit generated data, Terraform state, `.env` files, or credentials.

## Code standards

Python code is formatted with Ruff, linted with Ruff and mypy, and tested with pytest. Terraform is formatted with `terraform fmt` and validated in every environment. TypeScript is formatted with Prettier and linted with ESLint. SQL is formatted with `sqlfluff` where configured.

## Pull request checklist

- [ ] Tests added or updated, and the full suite passes locally.
- [ ] Terraform validates in `dev`, `staging`, and `prod`.
- [ ] No secrets, account IDs, or customer data in the diff.
- [ ] Documentation and ADRs updated when behavior or architecture changes.
- [ ] `docs/PHASES.md` updated when completing a phase deliverable.
- [ ] Security impact considered (IAM, encryption, network exposure, AI prompts).

## Reporting security issues

Do not open a public issue for vulnerabilities. Follow [SECURITY.md](SECURITY.md).

## Code of conduct

Be respectful, assume good intent, and focus critique on the work. Harassment or discrimination is not tolerated.
