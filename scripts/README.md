# Scripts

Operational and developer scripts. Every script supports `--help`, validates its arguments, and refuses to run against production unless the operator passes an explicit confirmation flag.

| Script | Purpose |
| --- | --- |
| `generate_synthetic_data.py` | Generate reproducible retail data (customers, products, stores, orders, payments, returns, web events) |
| `upload_to_bronze.py` | Upload generated files to the Bronze prefix with manifests |
| `run_pipeline.py` | Start the medallion Step Functions execution and optionally wait |
| `dq_report.py` | Print the latest data-quality results from DynamoDB |
| `bootstrap_state.sh` | Create the Terraform state bucket and lock table |
| `rotate_secret.py` | Trigger Secrets Manager rotation and verify connectivity |
| `backfill.py` | Replay a date range through the pipeline |

Scripts read configuration from environment variables or `--env` flags resolved through Terraform outputs. They never embed credentials.
