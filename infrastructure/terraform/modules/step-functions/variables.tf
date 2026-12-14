variable "project" {
  type        = string
  description = "Project name used as the first component of every state machine name (for example, \"nexus\")."
}

variable "environment" {
  type        = string
  description = "Deployment environment (for example, \"dev\", \"staging\", or \"prod\")."
}

variable "state_machines" {
  type = map(object({
    definition             = string
    role_arn               = string
    type                   = optional(string, "STANDARD")
    logging_level          = optional(string, "ERROR")
    include_execution_data = optional(bool, false)
    tracing_enabled        = optional(bool, false)
  }))
  description = "Map of Step Functions state machines keyed by a stable name. definition is an Amazon States Language JSON string."
  default     = {}

  validation {
    condition = alltrue([
      for state_machine in values(var.state_machines) :
      length(state_machine.definition) > 0 && can(jsondecode(state_machine.definition)) && length(state_machine.role_arn) > 0
    ])
    error_message = "Every state machine must set a non-empty JSON definition and a role_arn."
  }

  validation {
    condition     = alltrue([for state_machine in values(var.state_machines) : contains(["STANDARD", "EXPRESS"], state_machine.type)])
    error_message = "type must be STANDARD or EXPRESS."
  }

  validation {
    condition     = alltrue([for state_machine in values(var.state_machines) : contains(["ALL", "ERROR", "FATAL", "OFF"], state_machine.logging_level)])
    error_message = "logging_level must be ALL, ERROR, FATAL, or OFF."
  }
}

variable "log_group_arn" {
  type        = string
  description = "ARN of the CloudWatch log group used for Express workflow logging. The module appends :* when it is missing. When null or empty, logging_configuration is omitted."
  default     = null
}

variable "tags" {
  type        = map(string)
  description = "Additional tags merged over the module defaults. Supply Owner and CostCenter here to override the platform defaults."
  default     = {}
}
