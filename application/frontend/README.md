# Nexus React dashboard

A responsive React 18 + TypeScript + Tailwind dashboard for the Nexus warehouse.
It is intentionally usable in two modes:

- **Demo mode** — when `VITE_API_URL` is empty or `demo`, the UI renders
  deterministic sample data so reviewers can explore every screen without AWS.
- **Connected mode** — when `VITE_API_URL` and the Cognito settings are set, the
  app uses the FastAPI backend, Cognito PKCE login, and live API responses.

## Screens

| Screen | What it shows |
| --- | --- |
| Dashboard | Revenue trend, KPI cards, warehouse health, recent activity |
| Datasets | Searchable catalog, table previews, Bronze upload dialog |
| Pipelines | Step Functions executions, Glue jobs, run status |
| AI assistant | Question box, generated SQL, results table, chart, narrative, citations |
| Predictive | Revenue forecast, anomaly scores, customer segments |
| Activity | Audit-friendly platform event stream |
| Login | Cognito hosted UI redirect or demo-mode notice |

## Commands

```bash
npm ci
cp .env.example .env
npm run dev       # Vite on http://localhost:5173
npm run build     # TypeScript project build + production bundle
npm run lint      # ESLint
```

The production bundle is written to `dist/` and is git-ignored. The dashboard
uses no charting service or external CDN; charts are rendered locally with
Recharts.
