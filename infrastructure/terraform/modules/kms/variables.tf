variable "project" {
  description = "Short project identifier used as the first segment of key aliases and resource names."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.project))
    error_message = "project must start with a lowercase letter and contain only lowercase letters, digits, and hyphens."
  }
}

variable "environment" {
  description = "Deployment environment used as the second segment of key aliases and resource names."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9-]{1,16}$", var.environment))
    error_message = "environment must contain only lowercase letters, digits, and hyphens."
  }
}

variable "aws_region" {
  description = "Region used to build kms:ViaService values. Defaults to the provider region when null."
  type        = string
  default     = null

  validation {
    condition     = var.aws_region == null || can(regex("^[a-z]{2}(-gov)?-[a-z]+-[0-9]$", var.aws_region))
    error_message = "aws_region must be null or a valid AWS region identifier, for example us-east-1."
  }
}

variable "keys" {
  description = "Map of customer-managed KMS keys to create, keyed by short name such as `lake` or `logs`. Each key gets an alias named `alias/<project>-<environment>-<key>`."
  type = map(object({
    description        = string
    service_principals = list(string)
  }))
  default = {}

  validation {
    condition = alltrue([
      for name, key in var.keys :
      can(regex("^[a-z][a-z0-9-]{0,31}$", name)) && length(trimspace(key.description)) > 0
    ])
    error_message = "Key names must start with a lowercase letter, contain only lowercase letters, digits, and hyphens (maximum 32 characters), and have a non-empty description."
  }

  validation {
    condition = alltrue(flatten([
      for name, key in var.keys : [
        for principal in key.service_principals :
        can(regex("^[a-z0-9.-]+\\.amazonaws\\.com(\\.cn)?$", principal))
      ]
    ]))
    error_message = "Each service principal must be a regional AWS service principal such as logs.amazonaws.com or s3.amazonaws.com (the .amazonaws.com.cn suffix is also accepted)."
  }
}

variable "tags" {
  description = "Additional tags applied to every key. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
