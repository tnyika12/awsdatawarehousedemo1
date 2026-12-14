variable "project" {
  type        = string
  description = "Project name used as the first component of every rule name (for example, \"nexus\")."
}

variable "environment" {
  type        = string
  description = "Deployment environment (for example, \"dev\", \"staging\", or \"prod\")."
}

variable "rules" {
  type = map(object({
    description         = optional(string, "")
    schedule_expression = optional(string)
    event_pattern       = optional(string)
    state               = optional(string, "ENABLED")
    targets = optional(list(object({
      arn        = string
      role_arn   = optional(string)
      input      = optional(string)
      input_path = optional(string)
    })), [])
  }))
  description = "Map of EventBridge rules keyed by a stable rule name. Each rule must set schedule_expression, event_pattern, or both."
  default     = {}

  validation {
    condition = alltrue([
      for rule in values(var.rules) :
      (rule.schedule_expression != null && rule.schedule_expression != "") ||
      (rule.event_pattern != null && rule.event_pattern != "")
    ])
    error_message = "Every rule must set schedule_expression, event_pattern, or both."
  }

  validation {
    condition = alltrue([
      for rule in values(var.rules) :
      rule.event_pattern == null || rule.event_pattern == "" || can(jsondecode(rule.event_pattern))
    ])
    error_message = "event_pattern must be valid JSON when it is set."
  }

  validation {
    condition     = alltrue([for rule in values(var.rules) : contains(["ENABLED", "DISABLED", "ENABLED_WITH_ALL_CLOUDTRAIL_MANAGEMENT_EVENTS"], rule.state)])
    error_message = "state must be ENABLED, DISABLED, or ENABLED_WITH_ALL_CLOUDTRAIL_MANAGEMENT_EVENTS."
  }

  validation {
    condition = alltrue(flatten([
      for rule in values(var.rules) : [
        for target in rule.targets :
        (target.input == null || target.input == "" || can(jsondecode(target.input))) &&
        (target.input == null || target.input == "" || target.input_path == null || target.input_path == "")
      ]
    ]))
    error_message = "Target input must be valid JSON, and input and input_path are mutually exclusive."
  }
}

variable "tags" {
  type        = map(string)
  description = "Additional tags merged over the module defaults. Supply Owner and CostCenter here to override the platform defaults."
  default     = {}
}
