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

variable "callback_urls" {
  description = "Allowed OAuth callback URLs for the SPA client. These must exactly match the URLs registered in the frontend."
  type        = list(string)

  validation {
    condition     = length(var.callback_urls) >= 1
    error_message = "callback_urls must contain at least one URL."
  }
}

variable "logout_urls" {
  description = "Allowed post-logout redirect URLs for the SPA client."
  type        = list(string)

  validation {
    condition     = length(var.logout_urls) >= 1
    error_message = "logout_urls must contain at least one URL."
  }
}

variable "domain_prefix" {
  description = "Cognito hosted-UI domain prefix. The final domain is <domain_prefix>-<account_id>, following the repository naming convention."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{0,40}$", var.domain_prefix))
    error_message = "domain_prefix must start with a lowercase letter or digit, contain only lowercase letters, digits, and hyphens, and be at most 41 characters."
  }
}

variable "deletion_protection" {
  description = "Whether to enable Cognito deletion protection for the user pool."
  type        = bool
  default     = true
}

variable "mfa_configuration" {
  description = "MFA enforcement: OFF, OPTIONAL, or ON. OPTIONAL and ON require TOTP software-token MFA."
  type        = string
  default     = "OPTIONAL"

  validation {
    condition     = contains(["OFF", "OPTIONAL", "ON"], var.mfa_configuration)
    error_message = "mfa_configuration must be one of OFF, OPTIONAL, or ON."
  }
}

variable "tags" {
  description = "Additional tags applied to every resource. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
