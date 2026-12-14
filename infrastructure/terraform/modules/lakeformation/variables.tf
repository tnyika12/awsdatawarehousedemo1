variable "project" {
  type        = string
  description = "Project name used in descriptions and resource naming context (for example, \"nexus\")."
}

variable "environment" {
  type        = string
  description = "Deployment environment (for example, \"dev\", \"staging\", or \"prod\")."
}

variable "create_data_lake_settings" {
  type        = bool
  description = "Whether to manage account-level Lake Formation data lake settings. This replaces the existing administrator list for the account and region."
  default     = false
}

variable "admins" {
  type        = list(string)
  description = "IAM user or role ARNs to designate as Lake Formation data lake administrators when create_data_lake_settings is true. Must include the principal that runs Terraform to avoid locking the account out of Lake Formation."
  default     = []
}

variable "create_resource_registration" {
  type        = bool
  description = "Whether to register an S3 location with Lake Formation."
  default     = false
}

variable "resource_arn" {
  type        = string
  description = "ARN of the S3 bucket or prefix to register when create_resource_registration is true."
  default     = ""
}

variable "role_arn" {
  type        = string
  description = "IAM role ARN that Lake Formation uses to access the registered S3 location. Leave empty to use the Lake Formation service-linked role."
  default     = ""
}

variable "permissions" {
  type = map(object({
    principal_arn = string
    database_name = string
    table_name    = optional(string)
    permissions   = list(string)
    columns       = optional(list(string), [])
  }))
  description = "Map of Lake Formation grants keyed by a stable grant name. A grant without table_name applies at database level; a grant with table_name applies at table level; a grant with table_name and columns applies to the listed columns through table_with_columns."
  default     = {}

  validation {
    condition = alltrue([
      for grant in values(var.permissions) :
      length(grant.principal_arn) > 0 && length(grant.database_name) > 0 && length(grant.permissions) > 0
    ])
    error_message = "Every permission grant must set principal_arn, database_name, and at least one permission."
  }

  validation {
    condition = alltrue([
      for grant in values(var.permissions) :
      length(grant.columns) == 0 || (grant.table_name != null && grant.table_name != "")
    ])
    error_message = "columns may only be set when table_name is also set."
  }
}

variable "tags" {
  type        = map(string)
  description = "Standard tags accepted for interface consistency. Lake Formation resources do not support resource tags, so this value is not applied."
  default     = {}
}
