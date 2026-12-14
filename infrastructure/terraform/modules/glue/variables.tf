variable "project" {
  type        = string
  description = "Project name used as the first component of every resource name (for example, \"nexus\")."
}

variable "environment" {
  type        = string
  description = "Deployment environment (for example, \"dev\", \"staging\", or \"prod\")."
}

variable "glue_role_arn" {
  type        = string
  description = "ARN of the IAM role that Glue jobs and crawlers assume."

  validation {
    condition     = can(regex("^arn:[a-z0-9-]+:iam::[0-9]{12}:role/.+$", var.glue_role_arn))
    error_message = "glue_role_arn must be a valid IAM role ARN."
  }
}

variable "kms_key_arn" {
  type        = string
  description = "ARN of the KMS key used for S3, CloudWatch, and job bookmark encryption in the Glue security configuration."

  validation {
    condition     = can(regex("^arn:[a-z0-9-]+:kms:[a-z0-9-]+:[0-9]{12}:key/.+$", var.kms_key_arn))
    error_message = "kms_key_arn must be a valid KMS key ARN."
  }
}

variable "artifacts_bucket_name" {
  type        = string
  description = "Name of the S3 artifacts bucket. Glue scripts are read from s3://<bucket>/glue/ and temporary data is written to s3://<bucket>/tmp/."
}

variable "lake_bucket_name" {
  type        = string
  description = "Name of the S3 data lake bucket. Crawlers default to the Gold prefix in this bucket."
}

variable "databases" {
  type        = list(string)
  description = "Glue Data Catalog database names to create. Names must use lowercase letters, numbers, and underscores (for example, nexus_dev_lake)."
  default     = []

  validation {
    condition     = alltrue([for name in var.databases : can(regex("^[a-z0-9_]{1,255}$", name))])
    error_message = "Each database name must contain only lowercase letters, numbers, and underscores, up to 255 characters."
  }
}

variable "jobs" {
  type = map(object({
    script            = string
    description       = optional(string)
    worker_type       = optional(string, "G.1X")
    number_of_workers = optional(number, 2)
    timeout           = optional(number, 60)
    max_retries       = optional(number, 1)
    default_arguments = optional(map(string), {})
  }))
  description = "Map of Glue 4.0 Python 3 ETL jobs keyed by a stable job key. script is relative to s3://<artifacts_bucket_name>/glue/."
  default     = {}

  validation {
    condition = alltrue([
      for job in values(var.jobs) :
      length(job.script) > 0 && contains(["G.1X", "G.2X", "G.4X", "G.8X", "G.025X"], job.worker_type)
    ])
    error_message = "Every job must set a non-empty script and a worker_type of G.1X, G.2X, G.4X, G.8X, or G.025X."
  }

  validation {
    condition = alltrue([
      for job in values(var.jobs) :
      job.number_of_workers >= 2 && job.number_of_workers <= 100 && job.timeout >= 1 && job.timeout <= 2880 && job.max_retries >= 0 && job.max_retries <= 10
    ])
    error_message = "number_of_workers must be 2-100, timeout must be 1-2880 minutes, and max_retries must be 0-10."
  }
}

variable "crawlers" {
  type = map(object({
    database_name           = string
    role_arn                = optional(string, "")
    s3_path                 = optional(string, "")
    schedule                = optional(string)
    table_prefix            = optional(string, "")
    maximum_traversal_depth = optional(number, 3)
  }))
  description = "Map of Glue crawlers keyed by a stable crawler key. Crawlers use an Iceberg target and default to s3://<lake_bucket_name>/gold/ when s3_path is empty."
  default     = {}

  validation {
    condition = alltrue([
      for crawler in values(var.crawlers) :
      length(crawler.database_name) > 0 && crawler.maximum_traversal_depth >= 1 && crawler.maximum_traversal_depth <= 20
    ])
    error_message = "Every crawler must set database_name and a maximum_traversal_depth between 1 and 20."
  }
}

variable "tags" {
  type        = map(string)
  description = "Additional tags merged over the module defaults. Supply Owner and CostCenter here to override the platform defaults."
  default     = {}
}
