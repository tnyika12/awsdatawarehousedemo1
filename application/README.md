# Application

The application is a FastAPI backend and a React/TypeScript dashboard. It authenticates users with Amazon Cognito, reads warehouse metadata from the Glue Data Catalog, starts and monitors Step Functions pipelines, and calls the AI services.

## Backend (`backend/`)

| Path | Contents |
| --- | --- |
| `app/main.py` | FastAPI application factory, middleware, routers |
| `app/core/` | Settings, logging, security, Cognito JWT verification |
| `app/api/` | Versioned routers: auth, catalog, uploads, pipelines, assistant, forecasts, activity |
| `app/services/` | AWS service clients and business logic |
| `app/models/` | Pydantic request/response schemas |
| `tests/` | Unit and API tests with mocked AWS clients |

## Frontend (`frontend/`)

| Path | Contents |
| --- | --- |
| `src/pages/` | Dashboard, catalog, pipelines, assistant, forecasts, upload, activity |
| `src/components/` | Layout, charts, tables, SQL viewer, status badges |
| `src/lib/` | API client, auth provider, formatters |
| `src/hooks/` | TanStack Query hooks |

## Local development

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
make backend-dev
make frontend-dev
```

Both services support a `DEMO_MODE`/`VITE_DEMO_MODE` flag that serves deterministic fixtures, so the UI and API can be reviewed without an AWS account. Demo mode is never enabled in a deployed environment.
