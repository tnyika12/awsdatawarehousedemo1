variable "project" {
  description = "Short project identifier used in bucket names."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.project))
    error_message = "project must start with a lowercase letter and contain only lowercase letters, digits, and hyphens."
  }
}

variable "environment" {
  description = "Deployment environment used in bucket names."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9-]{1,16}$", var.environment))
    error_message = "environment must contain only lowercase letters, digits, and hyphens."
  }
}

variable "account_id" {
  description = "AWS account ID appended to bucket names to make them globally unique."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "account_id must be a 12-digit AWS account ID."
  }
}

variable "kms_key_arn" {
  description = "KMS key ARN used for default bucket encryption on all three buckets."
  type        = string

  validation {
    condition     = can(regex("^arn:aws[a-z-]*:kms:[a-z0-9-]+:[0-9]{12}:key/.+$", var.kms_key_arn))
    error_message = "kms_key_arn must be a valid KMS key ARN."
  }
}

variable "cloudtrail_trail_arn" {
  description = "Optional ARN of the CloudTrail trail allowed to write to the logs bucket. When null, trails in the current account and region are allowed through a wildcard trail ARN."
  type        = string
  default     = null

  validation {
    condition     = var.cloudtrail_trail_arn == null || can(regex("^arn:aws[a-z-]*:cloudtrail:[a-z0-9-]+:[0-9]{12}:trail/.+$", var.cloudtrail_trail_arn))
    error_message = "cloudtrail_trail_arn must be null or a valid CloudTrail trail ARN."
  }
}

variable "tags" {
  description = "Additional tags applied to every resource. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
