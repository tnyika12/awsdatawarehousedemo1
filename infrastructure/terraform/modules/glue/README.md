# Glue Module

Creates the Glue Data Catalog databases, a shared Glue security configuration, Glue 4.0 Python 3 ETL jobs, and optional crawlers that register Gold Apache Iceberg tables.

## What it creates

| Resource | Purpose |
| --- | --- |
| `aws_glue_catalog_database.this` | One database per entry in `databases`, named exactly as supplied (for example, `nexus_dev_lake`). |
| `aws_glue_security_configuration.this` | S3 (`SSE-KMS`), CloudWatch (`SSE-KMS`), and job bookmark (`CSE-KMS`) encryption using `kms_key_arn`. |
| `aws_glue_job.this` | Glue 4.0 Python 3 `glueetl` jobs built from the `jobs` map. |
| `aws_glue_crawler.this` | Optional Iceberg crawlers built from the `crawlers` map, targeting Gold by default. |

Every job receives:

- `glue_version = "4.0"` and `python_version = "3"`.
- The caller's `worker_type` and `number_of_workers`.
- The caller's `timeout` and `max_retries`.
- `max_concurrent_runs = 1`.
- Job bookmarks enabled (`--job-bookmark-option = job-bookmark-enable`).
- Continuous CloudWatch logging (`--enable-continuous-cloudwatch-log = true`) with log filtering.
- Glue metrics enabled (`--enable-metrics = true`).
- `--TempDir = s3://<artifacts_bucket_name>/tmp/`.
- Script location `s3://<artifacts_bucket_name>/glue/<script>`.
- The shared security configuration.

Callers can override any default argument through the job's `default_arguments` map. The module merges the caller's map over the defaults.

## Crawlers and Gold Iceberg

Crawlers use the Glue `iceberg_target` block, not a generic `s3_target`. An Iceberg crawler needs the S3 path that contains Iceberg metadata folders and a traversal depth:

- `s3_path` defaults to `s3://<lake_bucket_name>/gold/`.
- `maximum_traversal_depth` defaults to `3`, which covers `gold/<domain>/<table>/metadata`. Set it to `1` when each crawler points directly at a table root such as `s3://<lake>/gold/sales/fact_sales/`.
- `schedule` is optional. Leave it null for an on-demand crawler; set a Glue cron expression such as `cron(0 2 * * ? *)` for a nightly refresh.
- `table_prefix` defaults to an empty string.
- `role_arn` defaults to `glue_role_arn`.
- `security_configuration` uses the shared configuration.
- Schema changes update tables in place; deleted tables are logged, not dropped.

## Usage

```hcl
module "glue" {
  source = "../../modules/glue"

  project     = var.project
  environment = var.environment

  glue_role_arn         = module.iam.role_arns["glue"]
  kms_key_arn           = module.kms.key_arns["glue"]
  artifacts_bucket_name = module.s3.artifacts_bucket_name
  lake_bucket_name      = module.s3.lake_bucket_name

  databases = [
    "nexus_dev_lake",
    "nexus_dev_bronze",
    "nexus_dev_silver",
    "nexus_dev_gold",
  ]

  jobs = {
    bronze_to_silver = {
      script            = "bronze_to_silver.py"
      description       = "Cleanse and conform Bronze records into Silver Parquet."
      worker_type       = "G.1X"
      number_of_workers = 2
      timeout           = 60
      max_retries       = 1
      default_arguments = {
        "--SILVER_BUCKET" = module.s3.lake_bucket_name
        "--QUARANTINE_PREFIX" = "s3://${module.s3.lake_bucket_name}/silver/quarantine/"
      }
    }

    silver_to_gold = {
      script            = "silver_to_gold.py"
      description       = "Build the Gold Iceberg star schema."
      worker_type       = "G.2X"
      number_of_workers = 4
      timeout           = 120
      max_retries       = 2
    }
  }

  crawlers = {
    gold_iceberg = {
      database_name = "nexus_dev_lake"
      s3_path       = "s3://${module.s3.lake_bucket_name}/gold/"
      schedule      = "cron(0 2 * * ? *)"
      table_prefix  = ""
    }
  }

  tags = local.tags
}
```

Job keys are converted to hyphens in resource names: `bronze_to_silver` becomes `nexus-dev-bronze-to-silver`. Output maps retain the original key.

## Inputs

| Name | Type | Required | Description |
| --- | --- | --- | --- |
| `project` | `string` | yes | Project name. |
| `environment` | `string` | yes | Deployment environment. |
| `glue_role_arn` | `string` | yes | IAM role ARN assumed by jobs and crawlers. |
| `kms_key_arn` | `string` | yes | KMS key ARN for S3, CloudWatch, and bookmark encryption. |
| `artifacts_bucket_name` | `string` | yes | S3 bucket for Glue scripts and temporary data. |
| `lake_bucket_name` | `string` | yes | S3 data lake bucket used as the default crawler target. |
| `databases` | `list(string)` | no | Catalog database names. Defaults to `[]`. |
| `jobs` | `map(object)` | no | Jobs keyed by stable name. Each object has `script`, optional `description`, `worker_type`, `number_of_workers`, `timeout`, `max_retries`, and `default_arguments`. Defaults to `{}`. |
| `crawlers` | `map(object)` | no | Crawlers keyed by stable name. Each object has `database_name`, optional `role_arn`, `s3_path`, `schedule`, `table_prefix`, and `maximum_traversal_depth`. Defaults to `{}`. |
| `tags` | `map(string)` | no | Additional tags merged over the module defaults. Defaults to `{}`. |

Job defaults: `worker_type = "G.1X"`, `number_of_workers = 2`, `timeout = 60`, `max_retries = 1`, `default_arguments = {}`. Valid worker types are `G.1X`, `G.2X`, `G.4X`, `G.8X`, and `G.025X`.

Crawler defaults: `role_arn = ""` (use the Glue role), `s3_path = ""` (use the Gold prefix), `schedule = null`, `table_prefix = ""`, `maximum_traversal_depth = 3`.

## Outputs

| Name | Type | Description |
| --- | --- | --- |
| `database_names` | `list(string)` | Sorted database names. |
| `database_arns` | `list(string)` | Sorted database ARNs, matching `database_names` order. |
| `job_names` | `map(string)` | Job names keyed by input job key. |
| `job_arns` | `map(string)` | Job ARNs keyed by input job key. |
| `security_configuration_name` | `string` | Shared security configuration name. |
| `crawler_names` | `map(string)` | Crawler names keyed by input crawler key. |
| `crawler_arns` | `map(string)` | Crawler ARNs keyed by input crawler key. |

## Notes and assumptions

- The module creates catalog databases and job/crawler definitions. It does not upload job scripts or create Iceberg tables. Upload scripts to `s3://<artifacts>/glue/` before the first job run.
- The Glue role must be able to read the script, read and write the lake and artifacts buckets, use the KMS keys, and access the catalog. The IAM module creates that role.
- When Lake Formation is enabled, the Glue role also needs `lakeformation:GetDataAccess` (the IAM module grants it) and the crawler may need Lake Formation credentials for cross-account or filtered catalogs. The module does not set `lake_formation_configuration`.
- Job bookmarks require a stable `--TempDir` and a job script that uses bookmark-aware reads. The default TempDir is shared across jobs, which is safe because Glue namespaces bookmark state by job run.
- Glue continuous logging writes to the default `/aws-glue/jobs/logs-v2` log group. The security configuration encrypts it with the supplied KMS key; the key policy must allow `logs.amazonaws.com`.
- Crawler names and job names are limited to letters, numbers, hyphens, and underscores. Keys with other characters will fail at apply time.
