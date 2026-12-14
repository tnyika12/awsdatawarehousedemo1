variable "project" {
  type        = string
  description = "Project name used as the first component of every function name (for example, \"nexus\")."
}

variable "environment" {
  type        = string
  description = "Deployment environment (for example, \"dev\", \"staging\", or \"prod\")."
}

variable "functions" {
  type = map(object({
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
  }))
  description = "Map of Lambda functions keyed by a stable function key. Function names are <project>-<environment>-<key>, with underscores in the key replaced by hyphens."
  default     = {}

  validation {
    condition = alltrue([
      for function in values(var.functions) :
      length(function.runtime) > 0 && length(function.handler) > 0 && length(function.s3_bucket) > 0 && length(function.s3_key) > 0 && length(function.role_arn) > 0
    ])
    error_message = "Every function must set runtime, handler, s3_bucket, s3_key, and role_arn."
  }

  validation {
    condition = alltrue([
      for function in values(var.functions) :
      function.memory_size >= 128 && function.memory_size <= 10240 && function.timeout >= 1 && function.timeout <= 900 && function.reserved_concurrency >= -1
    ])
    error_message = "memory_size must be 128-10240 MB, timeout must be 1-900 seconds, and reserved_concurrency must be -1 or greater."
  }

  validation {
    condition = alltrue([
      for function in values(var.functions) :
      (length(function.vpc_subnet_ids) == 0 && length(function.vpc_security_group_ids) == 0) ||
      (length(function.vpc_subnet_ids) > 0 && length(function.vpc_security_group_ids) > 0)
    ])
    error_message = "vpc_subnet_ids and vpc_security_group_ids must either both be set or both be empty."
  }

  validation {
    condition     = alltrue([for function in values(var.functions) : length(function.layers) <= 5])
    error_message = "A Lambda function can attach at most five layers."
  }

  validation {
    condition = alltrue([
      for function in values(var.functions) :
      function.dead_letter_arn == null || length(trimspace(function.dead_letter_arn)) > 0
    ])
    error_message = "dead_letter_arn must be null or a non-empty SQS queue or SNS topic ARN."
  }
}

variable "log_retention_days" {
  type        = number
  description = "CloudWatch Logs retention in days for every function log group. Use 0 for never expire."
  default     = 30

  validation {
    condition = contains(
      [0, 1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653],
      var.log_retention_days,
    )
    error_message = "log_retention_days must be one of 0, 1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, or 3653."
  }
}

variable "tags" {
  type        = map(string)
  description = "Additional tags merged over the module defaults. Supply Owner and CostCenter here to override the platform defaults."
  default     = {}
}
