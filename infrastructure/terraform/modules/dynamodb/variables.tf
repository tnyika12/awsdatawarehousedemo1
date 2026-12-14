variable "project" {
  description = "Short project identifier used in table names."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.project))
    error_message = "project must start with a lowercase letter and contain only lowercase letters, digits, and hyphens."
  }
}

variable "environment" {
  description = "Deployment environment used in table names."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9-]{1,16}$", var.environment))
    error_message = "environment must contain only lowercase letters, digits, and hyphens."
  }
}

variable "kms_key_arn" {
  description = "KMS key ARN used for DynamoDB server-side encryption on every table."
  type        = string

  validation {
    condition     = can(regex("^arn:aws[a-z-]*:kms:[a-z0-9-]+:[0-9]{12}:key/.+$", var.kms_key_arn))
    error_message = "kms_key_arn must be a valid KMS key ARN."
  }
}

variable "tables" {
  description = "Map of DynamoDB tables keyed by purpose, for example `ingestion-ledger`. Underscores in keys become hyphens in table names. Every key is a string attribute."
  type = map(object({
    hash_key               = string
    range_key              = optional(string)
    ttl_attribute          = optional(string)
    point_in_time_recovery = optional(bool, true)
  }))
  default = {}

  validation {
    condition = alltrue([
      for name, table in var.tables :
      can(regex("^[a-z][a-z0-9_-]{0,63}$", name)) && length(trimspace(table.hash_key)) > 0
    ])
    error_message = "Table keys must start with a lowercase letter, contain only lowercase letters, digits, underscores, and hyphens (maximum 64 characters), and define a non-empty hash_key."
  }

  validation {
    condition = alltrue([
      for name, table in var.tables :
      table.range_key == null || table.range_key == "" || table.range_key != table.hash_key
    ])
    error_message = "range_key must be null, empty, or different from hash_key."
  }
}

variable "tags" {
  description = "Additional tags applied to every table. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
