variable "project" {
  type        = string
  description = "Project name used as the first component of every resource name (for example, \"nexus\")."

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.project))
    error_message = "project must be 2-21 characters, start with a lowercase letter, and contain only lowercase letters, numbers, and hyphens."
  }
}

variable "environment" {
  type        = string
  description = "Deployment environment (for example, \"dev\", \"staging\", or \"prod\")."

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,15}$", var.environment))
    error_message = "environment must be 2-16 characters, start with a lowercase letter, and contain only lowercase letters, numbers, and hyphens."
  }
}

variable "account_id" {
  type        = string
  description = "AWS account ID that owns the workload resources. Used to build resource ARNs without hard-coding account IDs."

  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "account_id must be a 12-digit AWS account ID."
  }
}

variable "region" {
  type        = string
  description = "AWS region used to build regional resource ARNs (for example, \"us-east-1\")."
}

variable "lake_bucket_arn" {
  type        = string
  description = "ARN of the S3 data lake bucket that stores Bronze, Silver, and Gold data."

  validation {
    condition     = can(regex("^arn:[a-z0-9-]+:s3:::", var.lake_bucket_arn))
    error_message = "lake_bucket_arn must be a valid S3 bucket ARN (arn:<partition>:s3:::<bucket>)."
  }
}

variable "artifacts_bucket_arn" {
  type        = string
  description = "ARN of the S3 artifacts bucket that stores Glue scripts, Lambda packages, and temporary job data."

  validation {
    condition     = can(regex("^arn:[a-z0-9-]+:s3:::", var.artifacts_bucket_arn))
    error_message = "artifacts_bucket_arn must be a valid S3 bucket ARN (arn:<partition>:s3:::<bucket>)."
  }
}

variable "kms_key_arns" {
  type        = map(string)
  description = "Map of KMS key ARNs keyed by key purpose. Expected keys are lake, redshift, glue, dynamodb, sqs, logs, secrets, and bedrock; missing keys are treated as empty and omit the corresponding grant."

  validation {
    condition     = length(var.kms_key_arns) > 0
    error_message = "kms_key_arns must contain at least one KMS key ARN."
  }

  validation {
    condition     = alltrue([for arn in values(var.kms_key_arns) : arn != null && length(trimspace(arn)) > 0])
    error_message = "Every kms_key_arns value must be a non-empty KMS key ARN."
  }
}

variable "dynamodb_table_arns" {
  type        = map(string)
  description = "Map of DynamoDB table ARNs keyed by table purpose. The keys \"ingestion_ledger\" and \"audit\" are used for the ingestion Lambda and API task roles respectively; when absent, all supplied tables are granted."

  validation {
    condition     = alltrue([for arn in values(var.dynamodb_table_arns) : arn != null && length(trimspace(arn)) > 0])
    error_message = "Every dynamodb_table_arns value must be a non-empty table ARN."
  }
}

variable "sqs_queue_arns" {
  type        = map(string)
  description = "Map of SQS queue ARNs keyed by queue purpose. Ingestion and orchestration roles receive SendMessage on these queues."

  validation {
    condition     = alltrue([for arn in values(var.sqs_queue_arns) : arn != null && length(trimspace(arn)) > 0])
    error_message = "Every sqs_queue_arns value must be a non-empty queue ARN."
  }
}

variable "github_repo" {
  type        = string
  description = "GitHub repository in owner/name form (for example, \"tnyika12/nexus-ai-data-warehouse\") allowed to assume the deployment role through OIDC. Required when create_github_oidc_role is true."
  default     = ""

  validation {
    condition     = var.github_repo == "" || can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repo))
    error_message = "github_repo must be empty or in owner/name form using only letters, numbers, hyphens, underscores, and periods."
  }
}

variable "create_github_oidc_role" {
  type        = bool
  description = "Whether to create the GitHub Actions OIDC provider and broad deployment role. The provider is account-global, so enable this in exactly one environment or import an existing provider."
  default     = false
}

variable "tags" {
  type        = map(string)
  description = "Additional tags merged over the module defaults. Supply Owner and CostCenter here to override the platform defaults for this environment."
  default     = {}
}
