# Lambda Module

Creates a set of Lambda functions from a map, with a dedicated CloudWatch log group per function. The module is intentionally generic: it knows nothing about ingestion, the API, or Bedrock, and receives the code location, execution role, networking, and dead-letter target from the caller.

## What it creates

For every entry in `functions`:

| Setting | Behavior |
| --- | --- |
| Function name | `<project>-<environment>-<key>`, with underscores in the key replaced by hyphens. |
| Code | S3 bucket, key, and optional object version. The object must exist before apply. |
| Runtime and handler | Supplied by the caller. |
| Architecture | Always `["arm64"]`. |
| Memory and timeout | Caller-supplied, defaulting to 512 MB and 30 seconds. |
| Environment variables | `environment` block is emitted only when the map is non-empty. |
| Reserved concurrency | `-1` means unreserved; `0` disables invocations. |
| Execution role | Caller-supplied role ARN. |
| Dead-letter queue | `dead_letter_config` is emitted only when `dead_letter_arn` is set. |
| VPC | `vpc_config` is emitted only when subnet IDs are supplied; security group IDs are required in that case. |
| Layers | Up to five layer version ARNs. |
| Publishing | `publish = true`, so each apply creates a function version. |
| Logging | `/aws/lambda/<function-name>` log group with the module-wide retention. |
| Tags | Standard project tags plus a `Name` tag. |

## Usage

```hcl
module "lambda" {
  source = "../../modules/lambda"

  project     = var.project
  environment = var.environment

  log_retention_days = 30

  functions = {
    ingest_upload = {
      description          = "Validate uploaded files and write Bronze manifests."
      runtime              = "python3.11"
      handler              = "handler.lambda_handler"
      s3_bucket            = module.s3.artifacts_bucket_name
      s3_key               = "lambda/ingest_upload.zip"
      s3_object_version    = null
      memory_size          = 1024
      timeout              = 60
      environment = {
        LAKE_BUCKET          = module.s3.lake_bucket_name
        INGESTION_LEDGER     = module.dynamodb.table_names["ingestion_ledger"]
        PIPELINE_STATE_MACHINE = module.step_functions.state_machine_arns["pipeline"]
      }
      reserved_concurrency   = 20
      role_arn               = module.iam.role_arns["ingest_lambda"]
      dead_letter_arn        = module.sqs.dlq_arns["ingestion"]
      vpc_subnet_ids         = module.network.private_subnet_ids
      vpc_security_group_ids = [module.network.lambda_security_group_id]
      layers                 = []
    }

    api_health = {
      description = "Lightweight health endpoint for the API service."
      runtime     = "python3.11"
      handler     = "health.handler"
      s3_bucket   = module.s3.artifacts_bucket_name
      s3_key      = "lambda/api_health.zip"
      memory_size = 256
      timeout     = 10
      role_arn    = module.iam.role_arns["api_task"]
    }
  }

  tags = local.tags
}
```

## Inputs

| Name | Type | Required | Description |
| --- | --- | --- | --- |
| `project` | `string` | yes | Project name. |
| `environment` | `string` | yes | Deployment environment. |
| `functions` | `map(object)` | no | Function definitions keyed by stable name. Defaults to `{}`. |
| `log_retention_days` | `number` | no | Log retention for every function log group. Defaults to `30`. |
| `tags` | `map(string)` | no | Additional tags merged over the module defaults. Defaults to `{}`. |

Each `functions` object:

```hcl
{
  description            = optional(string, "")
  runtime                = string
  handler                = string
  s3_bucket              = string
  s3_key                 = string
  s3_object_version      = optional(string)
  memory_size            = optional(number, 512)
  timeout                = optional(number, 30)
  environment            = optional(map(string), {})
  reserved_concurrency   = optional(number, -1)
  role_arn               = string
  dead_letter_arn        = optional(string)
  vpc_subnet_ids         = optional(list(string), [])
  vpc_security_group_ids = optional(list(string), [])
  layers                 = optional(list(string), [])
}
```

## Outputs

| Name | Type | Description |
| --- | --- | --- |
| `function_names` | `map(string)` | Function names keyed by input key. |
| `function_arns` | `map(string)` | Published function ARNs keyed by input key. |
| `invoke_arns` | `map(string)` | Invoke ARNs keyed by input key, for API Gateway integrations. |
| `log_group_names` | `map(string)` | Log group names keyed by input key. |

## Notes and assumptions

- The module does not build or upload deployment packages. CI uploads the zipped code to the artifacts bucket before `terraform apply`.
- `publish = true` creates a new numbered version whenever the function configuration or code changes. Create aliases in the root module when callers need a stable qualified ARN.
- Functions use arm64. Python wheels and native layers must be built for `aarch64`; x86_64 layers will fail at invocation.
- The execution role must be able to create log streams and write log events to the function's log group. The IAM module's ingestion role grants this for `/aws/lambda/<prefix>-*` log groups.
- The module does not set `kms_key_arn` for environment variables. If the environment stores secrets, add a KMS key in the root module or retrieve secrets from Secrets Manager at runtime.
- The module does not create event source mappings, permissions, aliases, or function URLs. Those are composition concerns for the root module.
- `depends_on` ensures log groups exist before functions, which avoids Lambda creating an unmanaged log group with default retention.
