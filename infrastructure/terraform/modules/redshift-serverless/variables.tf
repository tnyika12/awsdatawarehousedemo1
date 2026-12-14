variable "project" {
  description = "Short project identifier used as the first segment of resource names."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.project))
    error_message = "project must start with a lowercase letter and contain only lowercase letters, digits, and hyphens."
  }
}

variable "environment" {
  description = "Deployment environment used as the second segment of resource names."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9-]{1,16}$", var.environment))
    error_message = "environment must contain only lowercase letters, digits, and hyphens."
  }
}

variable "kms_key_arn" {
  description = "ARN of the customer-managed KMS key used to encrypt the namespace, the admin secret, and exported logs. The key policy must allow redshift-serverless.amazonaws.com."
  type        = string

  validation {
    condition     = can(regex("^arn:aws[a-z-]*:kms:", var.kms_key_arn))
    error_message = "kms_key_arn must be a valid KMS key ARN."
  }
}

variable "subnet_ids" {
  description = "Private subnet IDs for the workgroup. Redshift Serverless requires at least three subnets spanning three Availability Zones."
  type        = list(string)

  validation {
    condition     = length(var.subnet_ids) >= 3
    error_message = "subnet_ids must contain at least three subnets in three different Availability Zones."
  }
}

variable "security_group_ids" {
  description = "Security group IDs attached to the workgroup. Port 5439 must be reachable from the application and VPC endpoint security groups."
  type        = list(string)

  validation {
    condition     = length(var.security_group_ids) >= 1
    error_message = "security_group_ids must contain at least one security group."
  }
}

variable "iam_role_arns" {
  description = "IAM role ARNs associated with the namespace. The first role becomes the namespace default IAM role and must also be present in this list."
  type        = list(string)

  validation {
    condition = length(var.iam_role_arns) >= 1 && alltrue([
      for arn in var.iam_role_arns : can(regex("^arn:aws[a-z-]*:iam::[0-9]{12}:role/", arn))
    ])
    error_message = "iam_role_arns must contain at least one valid IAM role ARN, and the first role is used as the default IAM role."
  }
}

variable "base_capacity" {
  description = "Base workgroup capacity in Redshift Processing Units (RPUs)."
  type        = number
  default     = 8

  validation {
    condition     = var.base_capacity >= 8 && var.base_capacity <= 512 && var.base_capacity % 8 == 0
    error_message = "base_capacity must be between 8 and 512 RPUs in increments of 8."
  }
}

variable "max_capacity" {
  description = "Maximum workgroup capacity in RPUs. Must be greater than or equal to base_capacity. Supported by AWS provider 5.70 and later."
  type        = number
  default     = 128

  validation {
    condition     = var.max_capacity >= 8 && var.max_capacity <= 512 && var.max_capacity % 8 == 0
    error_message = "max_capacity must be between 8 and 512 RPUs in increments of 8."
  }
}

variable "publicly_accessible" {
  description = "Whether the workgroup endpoint is reachable from a public network. Keep false for production workloads."
  type        = bool
  default     = false
}

variable "database_name" {
  description = "Name of the first database created in the namespace."
  type        = string
  default     = "analytics"

  validation {
    condition     = can(regex("^[a-z][a-z0-9_]{0,126}$", var.database_name))
    error_message = "database_name must start with a lowercase letter and contain only lowercase letters, digits, and underscores (maximum 127 characters)."
  }
}

variable "admin_username" {
  description = "Namespace admin username. Used for the generated Secrets Manager credential."
  type        = string
  default     = "nexus_admin"

  validation {
    condition     = can(regex("^[a-z][a-z0-9_]{0,127}$", var.admin_username))
    error_message = "admin_username must start with a lowercase letter and contain only lowercase letters, digits, and underscores (maximum 128 characters)."
  }
}

variable "monthly_rpu_limit" {
  description = "Monthly Redshift Serverless compute limit in RPU-hours."
  type        = number
  default     = 100

  validation {
    condition     = var.monthly_rpu_limit > 0 && floor(var.monthly_rpu_limit) == var.monthly_rpu_limit
    error_message = "monthly_rpu_limit must be a positive whole number of RPU-hours."
  }
}

variable "tags" {
  description = "Additional tags applied to every resource. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
