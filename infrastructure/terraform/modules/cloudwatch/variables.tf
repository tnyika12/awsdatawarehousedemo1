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
  description = "ARN of the customer-managed KMS key used to encrypt every log group. The key policy must allow logs.<region>.amazonaws.com."
  type        = string

  validation {
    condition     = can(regex("^arn:aws[a-z-]*:kms:", var.kms_key_arn))
    error_message = "kms_key_arn must be a valid KMS key ARN."
  }
}

variable "log_groups" {
  description = "Map of full CloudWatch log group name to retention in days. Use 0 for never expire."
  type        = map(number)
  default     = {}

  validation {
    condition = alltrue([
      for name, retention in var.log_groups :
      length(trimspace(name)) > 0 && contains([0, 1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653], retention)
    ])
    error_message = "Each log group must have a non-empty name and a retention value supported by CloudWatch Logs (0, 1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, or 3653 days)."
  }
}

variable "alarm_email" {
  description = "Optional email address subscribed to the alert topic and to the monthly budget notifications. AWS sends a confirmation link that must be accepted before alerts are delivered."
  type        = string
  default     = ""

  validation {
    condition     = var.alarm_email == "" || can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alarm_email))
    error_message = "alarm_email must be empty or a valid email address."
  }
}

variable "alarms" {
  description = "Map of generic metric alarms keyed by a short alarm name. Every alarm publishes to the module alert topic in addition to its own alarm_actions."
  type = map(object({
    description         = optional(string)
    namespace           = string
    metric_name         = string
    dimensions          = optional(map(string), {})
    statistic           = optional(string, "Average")
    period              = optional(number, 300)
    evaluation_periods  = optional(number, 1)
    datapoints_to_alarm = optional(number)
    threshold           = number
    comparison_operator = optional(string, "GreaterThanOrEqualToThreshold")
    treat_missing_data  = optional(string, "missing")
    unit                = optional(string)
    alarm_actions       = optional(list(string), [])
    ok_actions          = optional(list(string), [])
  }))
  default = {}

  validation {
    condition = alltrue([
      for name, alarm in var.alarms :
      can(regex("^[a-zA-Z0-9][a-zA-Z0-9_-]{0,99}$", name)) &&
      length(trimspace(alarm.namespace)) > 0 &&
      length(trimspace(alarm.metric_name)) > 0
    ])
    error_message = "Alarm keys must be 1-100 characters using letters, digits, hyphens, and underscores; namespace and metric_name must be non-empty."
  }

  validation {
    condition     = alltrue([for alarm in values(var.alarms) : contains(["SampleCount", "Average", "Sum", "Minimum", "Maximum"], alarm.statistic)])
    error_message = "Each alarm statistic must be one of SampleCount, Average, Sum, Minimum, or Maximum."
  }

  validation {
    condition     = alltrue([for alarm in values(var.alarms) : contains(["GreaterThanOrEqualToThreshold", "GreaterThanThreshold", "LessThanThreshold", "LessThanOrEqualToThreshold"], alarm.comparison_operator)])
    error_message = "Each alarm comparison_operator must be one of GreaterThanOrEqualToThreshold, GreaterThanThreshold, LessThanThreshold, or LessThanOrEqualToThreshold."
  }

  validation {
    condition     = alltrue([for alarm in values(var.alarms) : contains(["breaching", "notBreaching", "ignore", "missing"], alarm.treat_missing_data)])
    error_message = "Each alarm treat_missing_data value must be one of breaching, notBreaching, ignore, or missing."
  }

  validation {
    condition     = alltrue([for alarm in values(var.alarms) : alarm.period >= 10 && alarm.period % 10 == 0])
    error_message = "Each alarm period must be a positive multiple of 10 seconds."
  }

  validation {
    condition     = alltrue([for alarm in values(var.alarms) : alarm.evaluation_periods >= 1 && floor(alarm.evaluation_periods) == alarm.evaluation_periods])
    error_message = "Each alarm evaluation_periods must be a positive whole number."
  }

  validation {
    condition = alltrue([
      for alarm in values(var.alarms) :
      alarm.datapoints_to_alarm == null || (alarm.datapoints_to_alarm >= 1 && alarm.datapoints_to_alarm <= alarm.evaluation_periods)
    ])
    error_message = "Each alarm datapoints_to_alarm must be null or a whole number between 1 and evaluation_periods."
  }
}

variable "dashboard_name" {
  description = "CloudWatch dashboard name. Defaults to <project>-<environment>-observability when empty."
  type        = string
  default     = ""

  validation {
    condition     = var.dashboard_name == "" || can(regex("^[a-zA-Z0-9_-]{1,255}$", var.dashboard_name))
    error_message = "dashboard_name must be empty or 1-255 characters using letters, digits, hyphens, and underscores."
  }
}

variable "monthly_budget_usd" {
  description = "Monthly AWS cost budget in USD. Set to 0 to disable the budget and its notifications."
  type        = number
  default     = 0

  validation {
    condition     = var.monthly_budget_usd >= 0
    error_message = "monthly_budget_usd must be zero or a positive number."
  }
}

variable "tags" {
  description = "Additional tags applied to every resource. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
