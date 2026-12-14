variable "project" {
  description = "Short project identifier used in queue names."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.project))
    error_message = "project must start with a lowercase letter and contain only lowercase letters, digits, and hyphens."
  }
}

variable "environment" {
  description = "Deployment environment used in queue names."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9-]{1,16}$", var.environment))
    error_message = "environment must contain only lowercase letters, digits, and hyphens."
  }
}

variable "kms_key_arn" {
  description = "KMS key ARN used for server-side encryption on every queue and dead-letter queue."
  type        = string

  validation {
    condition     = can(regex("^arn:aws[a-z-]*:kms:[a-z0-9-]+:[0-9]{12}:key/.+$", var.kms_key_arn))
    error_message = "kms_key_arn must be a valid KMS key ARN."
  }
}

variable "queues" {
  description = "Map of SQS queues keyed by purpose, for example `ingestion`. Underscores in keys become hyphens in queue names. Each queue can create a `<name>-dlq` dead-letter queue."
  type = map(object({
    visibility_timeout_seconds = optional(number, 30)
    message_retention_seconds  = optional(number, 1209600)
    max_receive_count          = optional(number, 5)
    create_dlq                 = optional(bool, true)
  }))
  default = {}

  validation {
    condition = alltrue([
      for name, queue in var.queues :
      can(regex("^[a-z][a-z0-9_-]{0,39}$", name)) &&
      queue.visibility_timeout_seconds >= 0 &&
      queue.visibility_timeout_seconds <= 43200 &&
      queue.message_retention_seconds >= 60 &&
      queue.message_retention_seconds <= 1209600 &&
      queue.max_receive_count >= 1 &&
      queue.max_receive_count <= 1000
    ])
    error_message = "Queue keys must start with a lowercase letter and contain only lowercase letters, digits, underscores, and hyphens (maximum 40 characters). Visibility timeout must be 0-43200 seconds, retention 60-1209600 seconds, and max_receive_count 1-1000."
  }

  validation {
    condition = alltrue([
      for name, queue in var.queues :
      length("${var.project}-${var.environment}-${replace(name, "_", "-")}") <= 80 &&
      length("${var.project}-${var.environment}-${replace(name, "_", "-")}-dlq") <= 80
    ])
    error_message = "Generated queue names must not exceed the SQS limit of 80 characters."
  }
}

variable "s3_source_bucket_arns" {
  description = "S3 bucket ARNs allowed to publish notifications to the queue keyed ingestion. Leave empty to keep every queue produce-only for IAM principals."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for arn in var.s3_source_bucket_arns : can(regex("^arn:aws[a-z-]*:s3:::[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", arn))])
    error_message = "s3_source_bucket_arns must contain valid S3 bucket ARNs."
  }
}

variable "tags" {
  description = "Additional tags applied to every queue and policy. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
