# Nexus FastAPI backend

The backend is the authenticated control plane for the Nexus dashboard. It
validates Cognito access tokens against the pool JWKS, enforces group-based
authorization, and exposes read-only warehouse access plus narrowly scoped
operational actions. It never accepts raw SQL from the browser.

## Routes

| Method | Route | Groups | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | public | Liveness probe with no AWS calls |
| GET | `/api/v1/me` | authenticated | Current principal and groups |
| GET | `/api/v1/datasets/tables` | analysts, engineers, admins | Catalog table list |
| GET | `/api/v1/datasets/tables/{schema}/{table}/preview` | analysts, engineers, admins | Validated, row-limited preview |
| POST | `/api/v1/datasets/uploads/presign` | engineers, admins | Presigned Bronze upload |
| GET | `/api/v1/pipelines/executions` | analysts, engineers, admins | Step Functions execution history |
| POST | `/api/v1/pipelines/executions` | engineers, admins | Start a medallion run |
| GET | `/api/v1/pipelines/jobs/{job_name}` | analysts, engineers, admins | Glue job run history |
| POST | `/api/v1/assistant/query` | analysts, engineers, admins | Guarded NL2SQL question |
| POST | `/api/v1/assistant/documents` | analysts, engineers, admins | RAG document answer |
| GET | `/api/v1/activity` | engineers, admins | Recent platform activity |

## Local development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
NEXUS_AUTH_DISABLED=true uvicorn app.main:app --reload --port 8000
```

`NEXUS_AUTH_DISABLED=true` injects a local admin principal and must never be
set in a deployed environment. When disabled, the API still returns the same
response models and security headers.

## Design notes

Services are constructed lazily so health checks and tests do not require AWS
credentials. `get_services` is the single dependency-injection seam used by
tests to replace warehouse, pipeline, upload, activity, and AI services.

The warehouse preview endpoint validates schema and table identifiers against
the catalog rather than interpolating browser input into SQL. Upload presigns
are constrained to a generated Bronze key, a content-type allow-list, and the
configured size limit. All routes emit `X-Content-Type-Options`,
`X-Frame-Options`, `Referrer-Policy`, `Cache-Control`, and a restrictive
`Content-Security-Policy`.
