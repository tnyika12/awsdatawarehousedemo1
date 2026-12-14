variable "project" {
  description = "Short project identifier used in resource names."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.project))
    error_message = "project must start with a lowercase letter and contain only lowercase letters, digits, and hyphens."
  }
}

variable "environment" {
  description = "Deployment environment used in resource names."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9-]{1,16}$", var.environment))
    error_message = "environment must contain only lowercase letters, digits, and hyphens."
  }
}

variable "vpc_cidr" {
  description = "CIDR block for the platform VPC. A /16 block is recommended so that the default public subnet derivation works."
  type        = string

  validation {
    condition     = can(cidrhost(var.vpc_cidr, 0))
    error_message = "vpc_cidr must be a valid IPv4 CIDR block, for example 10.20.0.0/16."
  }
}

variable "availability_zones" {
  description = "Three Availability Zones for the private and public subnets. When empty, the first three available zones in the region are used."
  type        = list(string)
  default     = []

  validation {
    condition = (
      length(var.availability_zones) == 0 ||
      (length(var.availability_zones) == 3 && length(distinct(var.availability_zones)) == 3)
    )
    error_message = "availability_zones must be empty or contain exactly three distinct zone names."
  }
}

variable "private_subnet_cidrs" {
  description = "Three private subnet CIDRs, one per Availability Zone."
  type        = list(string)

  validation {
    condition = (
      length(var.private_subnet_cidrs) == 3 &&
      length(distinct(var.private_subnet_cidrs)) == 3 &&
      alltrue([for cidr in var.private_subnet_cidrs : can(cidrhost(cidr, 0))])
    )
    error_message = "private_subnet_cidrs must contain exactly three distinct valid IPv4 CIDR blocks."
  }
}

variable "public_subnet_cidrs" {
  description = "Optional three public subnet CIDRs used when enable_nat_gateway is true. When empty, the last three /24 blocks of a /16 VPC are used."
  type        = list(string)
  default     = []

  validation {
    condition = (
      length(var.public_subnet_cidrs) == 0 ||
      (length(var.public_subnet_cidrs) == 3 &&
        length(distinct(var.public_subnet_cidrs)) == 3 &&
        alltrue([for cidr in var.public_subnet_cidrs : can(cidrhost(cidr, 0))])
      )
    )
    error_message = "public_subnet_cidrs must be empty or contain exactly three distinct valid IPv4 CIDR blocks."
  }

  validation {
    condition     = !var.enable_nat_gateway || length(var.public_subnet_cidrs) > 0 || can(cidrsubnet(var.vpc_cidr, 8, 242))
    error_message = "When enable_nat_gateway is true and public_subnet_cidrs is empty, vpc_cidr must be large enough to allocate three /24 subnets."
  }
}

variable "interface_endpoints" {
  description = "Short AWS service names for interface VPC endpoints, for example `kms`, `glue`, or `bedrock-runtime`. The module prefixes `com.amazonaws.<region>.`."
  type        = list(string)
  default     = []

  validation {
    condition = alltrue([
      for service in var.interface_endpoints :
      can(regex("^[a-z0-9][a-z0-9.-]*$", service)) && !contains(["s3", "dynamodb"], service)
    ])
    error_message = "interface_endpoints must contain short service names only. s3 and dynamodb are created as gateway endpoints."
  }
}

variable "enable_nat_gateway" {
  description = "Create public subnets, an internet gateway, an Elastic IP, and a NAT gateway for outbound internet access from private subnets."
  type        = bool
  default     = false
}

variable "kms_key_arn" {
  description = "Optional KMS key ARN used to encrypt the VPC flow log group. A dedicated key is created when null."
  type        = string
  default     = null

  validation {
    condition     = var.kms_key_arn == null || can(regex("^arn:aws[a-z-]*:kms:[a-z0-9-]+:[0-9]{12}:key/.+$", var.kms_key_arn))
    error_message = "kms_key_arn must be null or a valid KMS key ARN."
  }
}

variable "flow_log_retention_days" {
  description = "Retention period in days for the VPC flow log CloudWatch log group."
  type        = number
  default     = 30

  validation {
    condition = contains(
      [1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653],
      var.flow_log_retention_days
    )
    error_message = "flow_log_retention_days must be a retention period supported by CloudWatch Logs."
  }
}

variable "tags" {
  description = "Additional tags applied to every resource. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
