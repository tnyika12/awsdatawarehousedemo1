# Terraform Conventions and Module Contracts

This document is the interface contract between the reusable modules and the environment root modules. Every module must conform to it so that `dev`, `staging`, and `prod` differ only in inputs.

## Toolchain

- Terraform `>= 1.6.0`
- AWS provider `~> 5.60` (environment roots pin the version; modules declare `required_providers` without version constraints)
- `random` provider `~> 3.6`
- All resources tagged with `Project`, `Environment`, `ManagedBy = "terraform"`, `Owner`, `CostCenter`

## Naming

| Resource | Pattern | Example |
| --- | --- | --- |
| Name prefix | `${project}-${environment}` | `nexus-dev` |
| S3 lake | `${prefix}-lake-${account_id}` | `nexus-dev-lake-123456789012` |
| S3 artifacts | `${prefix}-artifacts-${account_id}` | `nexus-dev-artifacts-123456789012` |
| S3 logs | `${prefix}-logs-${account_id}` | `nexus-dev-logs-123456789012` |
| DynamoDB | `${prefix}-<purpose>` | `nexus-dev-ingestion-ledger` |
| SQS | `${prefix}-<purpose>` | `nexus-dev-ingestion` |
| IAM role | `${prefix}-<workload>` | `nexus-dev-glue` |
| Glue database | `nexus_${environment}_<zone>` | `nexus_dev_lake` |
| Glue job | `${prefix}-<job>` | `nexus-dev-bronze-to-silver` |
| Redshift namespace | `${prefix}-ns` | `nexus-dev-ns` |
| Redshift workgroup | `${prefix}-wg` | `nexus-dev-wg` |
| Cognito domain | `${prefix}-${account_id}` | `nexus-dev-123456789012` |
| SNS alerts | `${prefix}-alerts` | `nexus-dev-alerts` |

## Standard module shape

Every module contains `main.tf`, `variables.tf`, `outputs.tf`, and `README.md`. Modules do not declare providers or backends. Variables are typed and validated where useful. Outputs are explicit; no module exposes a raw resource object unless necessary.

## KMS keys

The `kms` module creates customer-managed keys from a map:

```hcl
keys = {
  lake      = { description = "S3 data lake", service_principals = ["s3.amazonaws.com"] }
  redshift  = { description = "Redshift Serverless", service_principals = ["redshift.amazonaws.com"] }
  glue      = { description = "Glue jobs", service_principals = ["glue.amazonaws.com"] }
  dynamodb  = { description = "DynamoDB tables", service_principals = ["dynamodb.amazonaws.com"] }
  sqs       = { description = "SQS queues", service_principals = ["sqs.amazonaws.com"] }
  logs      = { description = "CloudWatch Logs", service_principals = ["logs.amazonaws.com"] }
  secrets   = { description = "Secrets Manager", service_principals = ["secretsmanager.amazonaws.com"] }
  bedrock   = { description = "Bedrock", service_principals = ["bedrock.amazonaws.com"] }
}
```

Outputs: `key_arns` (map), `key_ids` (map), `aliases` (map).

## Networking module

Inputs: `project`, `environment`, `vpc_cidr`, `availability_zones`, `private_subnet_cidrs`, `interface_endpoints` (list of short service names), `enable_nat_gateway`, `tags`.

Creates three private subnets, an S3 gateway endpoint, a DynamoDB gateway endpoint, configurable interface endpoints, VPC flow logs, and three security groups: `endpoints`, `redshift`, `lambda`.

Outputs: `vpc_id`, `vpc_cidr`, `private_subnet_ids`, `private_subnet_cidrs`, `availability_zones`, `endpoint_security_group_id`, `redshift_security_group_id`, `lambda_security_group_id`, `route_table_id`.

## S3 module

Inputs: `project`, `environment`, `account_id`, `kms_key_arn`, `tags`.

Creates `lake`, `artifacts`, and `logs` buckets with versioning, SSE-KMS, Block Public Access, bucket-owner-enforced ownership, TLS-only policies, access logging, and lifecycle rules.

Outputs: `lake_bucket_name`, `lake_bucket_arn`, `artifacts_bucket_name`, `artifacts_bucket_arn`, `logs_bucket_name`, `logs_bucket_arn`.

## DynamoDB module

Inputs: `project`, `environment`, `kms_key_arn`, `tables` (map of objects with `hash_key`, optional `range_key`, optional `ttl_attribute`, `point_in_time_recovery`), `tags`.

Outputs: `table_names`, `table_arns`.

## SQS module

Inputs: `project`, `environment`, `kms_key_arn`, `queues` (map of objects with `visibility_timeout_seconds`, `message_retention_seconds`, `max_receive_count`, `create_dlq`), `tags`.

Each queue gets an optional `<name>-dlq` with a redrive policy. All queues enforce TLS.

Outputs: `queue_urls`, `queue_arns`, `dlq_urls`, `dlq_arns`.

## IAM module

Inputs: `project`, `environment`, `account_id`, `region`, `lake_bucket_arn`, `artifacts_bucket_arn`, `kms_key_arns`, `dynamodb_table_arns`, `sqs_queue_arns`, `github_repo`, `create_github_oidc_role`, `tags`.

Creates workload roles: `glue`, `ingest_lambda`, `sfn`, `redshift`, `bedrock_kb`, `api_task`, `sagemaker`, and optionally `github_deploy`. Each role has a trust policy scoped to its service principal and least-privilege inline policies.

Outputs: `role_arns` (map keyed by workload), `role_names` (map), `github_oidc_role_arn`.

## Lake Formation module

Inputs: `project`, `environment`, `create_data_lake_settings`, `admins`, `create_resource_registration`, `resource_arn`, `role_arn`, `permissions` (map of grant objects), `tags`.

Outputs: `data_lake_settings_id`, `resource_registration_id`, `permission_ids`.

## Glue module

Inputs: `project`, `environment`, `glue_role_arn`, `kms_key_arn`, `artifacts_bucket_name`, `lake_bucket_name`, `databases` (list of names), `jobs` (map of objects with `script`, `worker_type`, `number_of_workers`, `timeout`, `max_retries`, `default_arguments`), `tags`.

Outputs: `database_names`, `database_arns`, `job_names`, `job_arns`, `security_configuration_name`.

## Lambda module

Inputs: `project`, `environment`, `functions` (map of objects with `description`, `runtime`, `handler`, `s3_bucket`, `s3_key`, `s3_object_version`, `memory_size`, `timeout`, `environment` map, `reserved_concurrency`, `role_arn`, `dead_letter_arn`, `vpc_subnet_ids`, `vpc_security_group_ids`, `layers`), `log_retention_days`, `tags`.

Outputs: `function_names`, `function_arns`, `invoke_arns`, `log_group_names`.

## Step Functions module

Inputs: `project`, `environment`, `state_machines` (map with `definition`, `role_arn`, `type`, `logging_level`, `include_execution_data`, `tracing_enabled`), `tags`.

Outputs: `state_machine_arns`, `state_machine_names`.

## EventBridge module

Inputs: `project`, `environment`, `rules` (map with `schedule_expression`, `event_pattern`, `state`, `targets` list of objects with `arn`, `role_arn`, `input`, `input_path`), `tags`.

Outputs: `rule_arns`, `rule_names`.

## Redshift Serverless module

Inputs: `project`, `environment`, `kms_key_arn`, `subnet_ids`, `security_group_ids`, `iam_role_arns`, `base_capacity`, `max_capacity`, `publicly_accessible`, `database_name`, `admin_username`, `monthly_rpu_limit`, `tags`.

Creates a namespace, workgroup, admin secret, and monthly usage limit.

Outputs: `namespace_arn`, `namespace_name`, `workgroup_arn`, `workgroup_name`, `workgroup_endpoint`, `database_name`, `admin_secret_arn`.

## OpenSearch Serverless module

Inputs: `project`, `environment`, `kms_key_arn`, `collection_name`, `allow_public`, `vpc_endpoint_id`, `data_access_principals`, `tags`.

Outputs: `collection_arn`, `collection_endpoint`, `collection_id`.

## Bedrock module

Inputs: `project`, `environment`, `kms_key_arn`, `guardrail_config`, `create_guardrail`, `create_knowledge_base`, `knowledge_base_name`, `knowledge_base_role_arn`, `collection_arn`, `embedding_model_arn`, `vector_index_name`, `data_source_bucket_arn`, `data_source_prefixes`, `manage_model_invocation_logging`, `model_log_group_name`, `tags`.

Outputs: `guardrail_arn`, `guardrail_version`, `knowledge_base_id`, `knowledge_base_arn`, `data_source_id`.

## Cognito module

Inputs: `project`, `environment`, `callback_urls`, `logout_urls`, `domain_prefix`, `deletion_protection`, `mfa_configuration`, `tags`.

Outputs: `user_pool_id`, `user_pool_arn`, `client_id`, `issuer`, `jwks_uri`, `domain`, `group_names`.

## CloudWatch module

Inputs: `project`, `environment`, `kms_key_arn`, `log_groups` (map of retention days), `alarm_email`, `alarms` (map of alarm definitions), `dashboard_name`, `monthly_budget_usd`, `tags`.

Outputs: `alarm_topic_arn`, `dashboard_name`, `log_group_names`, `budget_name`.
