variable "project" {
  description = "Short project identifier used in resource names and tags."
  type        = string
  default     = "nexus"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.project))
    error_message = "project must start with a lowercase letter and contain only lowercase letters, digits, and hyphens."
  }
}

variable "environment" {
  description = "Environment label applied to bootstrap resource tags. The state bucket and lock table are shared by all environments."
  type        = string
  default     = "dev"

  validation {
    condition     = can(regex("^[a-z0-9-]{1,16}$", var.environment))
    error_message = "environment must contain only lowercase letters, digits, and hyphens."
  }
}

variable "aws_region" {
  description = "AWS region in which to create the remote state bucket, lock table, and KMS key."
  type        = string
  default     = "us-east-1"

  validation {
    condition     = can(regex("^[a-z]{2}(-gov)?-[a-z]+-[0-9]$", var.aws_region))
    error_message = "aws_region must be a valid AWS region identifier, for example us-east-1."
  }
}

variable "state_bucket_name" {
  description = "Globally unique name of the S3 bucket that stores Terraform remote state. S3 bucket names are account-wide and must be unique across all AWS customers."
  type        = string

  validation {
    condition = (
      length(var.state_bucket_name) >= 3 &&
      length(var.state_bucket_name) <= 63 &&
      can(regex("^[a-z0-9][a-z0-9.-]*[a-z0-9]$", var.state_bucket_name)) &&
      !can(regex("\\.\\.", var.state_bucket_name)) &&
      !can(regex("^[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}$", var.state_bucket_name))
    )
    error_message = "state_bucket_name must be 3-63 characters, lowercase, and a valid S3 bucket name (no uppercase letters, underscores, adjacent periods, or IP-address format)."
  }
}

variable "lock_table_name" {
  description = "Name of the DynamoDB table used for Terraform state locking."
  type        = string
  default     = "nexus-terraform-locks"

  validation {
    condition     = can(regex("^[a-zA-Z0-9_.-]{3,255}$", var.lock_table_name))
    error_message = "lock_table_name must be 3-255 characters and contain only letters, digits, underscores, periods, and hyphens."
  }
}

variable "tags" {
  description = "Additional tags applied to every bootstrap resource. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
