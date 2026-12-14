# =============================================================================
# Nexus AI Data Warehouse — developer entry points
# =============================================================================
SHELL := /bin/bash
.DEFAULT_GOAL := help

ENV ?= dev
TF_DIR := infrastructure/terraform
TF_ENV_DIR := $(TF_DIR)/environments/$(ENV)
PYTHON ?= python3
VENV ?= .venv
BACKEND_DIR := application/backend
FRONTEND_DIR := application/frontend

.PHONY: help
help: ## Show available targets
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage: make \033[36m<target>\033[0m [ENV=dev|staging|prod]\n\n"} \
		/^[a-zA-Z0-9_-]+:.*?##/ { printf "  \033[36m%-24s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

# -----------------------------------------------------------------------------
# Environment
# -----------------------------------------------------------------------------
.PHONY: venv
venv: ## Create the Python virtual environment and install dev dependencies
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -r requirements-dev.txt

.PHONY: install
install: venv ## Install backend and frontend dependencies
	cd $(BACKEND_DIR) && ../../$(VENV)/bin/pip install -r requirements.txt
	cd $(FRONTEND_DIR) && npm ci

# -----------------------------------------------------------------------------
# Quality
# -----------------------------------------------------------------------------
.PHONY: fmt
fmt: ## Format Python and Terraform code
	$(VENV)/bin/ruff format data-engineering ai application/backend scripts tests
	terraform -chdir=$(TF_DIR) fmt -recursive

.PHONY: lint
lint: ## Run Python linters and type checks
	$(VENV)/bin/ruff check data-engineering ai application/backend scripts tests
	$(VENV)/bin/mypy data-engineering ai application/backend --ignore-missing-imports

.PHONY: lint-frontend
lint-frontend: ## Run ESLint and Prettier checks
	cd $(FRONTEND_DIR) && npm run lint && npm run format:check

# -----------------------------------------------------------------------------
# Tests
# -----------------------------------------------------------------------------
.PHONY: test
test: ## Run Python unit tests with coverage
	$(VENV)/bin/pytest tests data-engineering application/backend ai \
		-m "not integration" --cov --cov-report=term-missing

.PHONY: test-integration
test-integration: ## Run moto-backed AWS integration tests
	$(VENV)/bin/pytest tests -m integration

.PHONY: test-frontend
test-frontend: ## Run frontend unit tests
	cd $(FRONTEND_DIR) && npm run test -- --run

.PHONY: security
security: ## Run security scanners
	$(VENV)/bin/bandit -r data-engineering ai application/backend -q
	$(VENV)/bin/pip-audit -r requirements-dev.txt || true
	cd $(FRONTEND_DIR) && npm audit --audit-level=high || true
	gitleaks detect --no-git -v || true

# -----------------------------------------------------------------------------
# Terraform
# -----------------------------------------------------------------------------
.PHONY: bootstrap
bootstrap: ## Create the remote state bucket and DynamoDB lock table
	terraform -chdir=$(TF_DIR)/bootstrap init
	terraform -chdir=$(TF_DIR)/bootstrap apply -var="environment=$(ENV)"

.PHONY: init
init: ## Initialize the environment with the remote backend
	terraform -chdir=$(TF_ENV_DIR) init -backend-config=backend.hcl

.PHONY: validate
validate: ## Format-check and validate Terraform
	terraform -chdir=$(TF_DIR) fmt -check -recursive
	terraform -chdir=$(TF_ENV_DIR) init -backend=false -input=false > /dev/null
	terraform -chdir=$(TF_ENV_DIR) validate

.PHONY: plan
plan: ## Create a Terraform plan
	terraform -chdir=$(TF_ENV_DIR) plan -out=$(ENV).tfplan

.PHONY: apply
apply: ## Apply a saved plan (requires CONFIRM=yes)
	@if [ "$(CONFIRM)" != "yes" ]; then echo "Refusing to apply without CONFIRM=yes"; exit 1; fi
	terraform -chdir=$(TF_ENV_DIR) apply $(ENV).tfplan

.PHONY: destroy
destroy: ## Destroy an environment (requires CONFIRM=yes; blocked for prod)
	@if [ "$(ENV)" = "prod" ]; then echo "Production destroy is blocked."; exit 1; fi
	@if [ "$(CONFIRM)" != "yes" ]; then echo "Refusing to destroy without CONFIRM=yes"; exit 1; fi
	terraform -chdir=$(TF_ENV_DIR) destroy

# -----------------------------------------------------------------------------
# Data platform
# -----------------------------------------------------------------------------
.PHONY: seed
seed: ## Generate synthetic retail data and upload it to Bronze
	$(VENV)/bin/python scripts/generate_synthetic_data.py --output data/generated --days 730 --seed 42
	$(VENV)/bin/python scripts/upload_to_bronze.py --env $(ENV)

.PHONY: run-pipeline
run-pipeline: ## Start the medallion pipeline state machine
	$(VENV)/bin/python scripts/run_pipeline.py --env $(ENV)

.PHONY: dq-report
dq-report: ## Print the latest data-quality report
	$(VENV)/bin/python scripts/dq_report.py --env $(ENV)

# -----------------------------------------------------------------------------
# Application
# -----------------------------------------------------------------------------
.PHONY: backend-dev
backend-dev: ## Run FastAPI with autoreload
	cd $(BACKEND_DIR) && ../../$(VENV)/bin/uvicorn app.main:app --reload --port 8000

.PHONY: frontend-dev
frontend-dev: ## Run the Vite development server
	cd $(FRONTEND_DIR) && npm run dev

.PHONY: build
build: ## Build the frontend production bundle
	cd $(FRONTEND_DIR) && npm run build

# -----------------------------------------------------------------------------
# Housekeeping
# -----------------------------------------------------------------------------
.PHONY: clean
clean: ## Remove build and test artifacts
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage coverage.xml
	rm -rf $(FRONTEND_DIR)/dist $(FRONTEND_DIR)/node_modules
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
