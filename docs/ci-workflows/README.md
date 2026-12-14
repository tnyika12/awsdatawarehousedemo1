# GitHub Actions workflows

These are the production workflow definitions for Nexus. GitHub only executes
workflow files stored under `.github/workflows/`, and the GitHub App used to
build this repository is not granted the app-level `workflows` permission, so
the files are kept here as reviewable, versioned templates.

## Activate the workflows

From a clone with a credential that can create workflow files (a classic PAT
with `repo` and `workflow` scopes, or a GitHub App with Workflows read/write):

```bash
mkdir -p .github/workflows
cp docs/ci-workflows/ci.yml docs/ci-workflows/cd.yml .github/workflows/
git add .github/workflows
git commit -m "ci: activate GitHub Actions workflows"
git push origin main
```

The first push starts `CI`. `CD` stays dormant until the repository variable
`AWS_DEPLOY_ENABLED` is set to `true` and the protected GitHub Environment has
the OIDC role and remote-state secrets described in `docs/deployment.md`.

## What CI validates

- Ruff, mypy, unit tests with coverage, moto-backed integration tests, and the
  offline AI golden cases.
- Terraform formatting and validation for dev, staging, and prod.
- Frontend ESLint and production build.
- Bandit, pip-audit, npm audit, and gitleaks.

## What CD does

- Uses GitHub OIDC to assume a short-lived AWS role; no long-lived AWS keys.
- Plans every environment; applies only when the `apply` input is true and the
  protected environment approval has been granted.
- Builds Lambda and Glue artifacts and uploads them to the artifacts bucket.

The CD workflow does not create AWS resources until `AWS_DEPLOY_ENABLED` is
explicitly enabled and the required secrets exist.
