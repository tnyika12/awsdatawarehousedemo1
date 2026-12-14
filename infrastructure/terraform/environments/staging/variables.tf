variable "project" {
  description = "Short project identifier used in resource names."
  type        = string
  default     = "nexus"
}

variable "environment" {
  description = "Deployment environment."
  type        = string
  default     = "staging"

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be one of dev, staging, or prod."
  }
}

variable "aws_region" {
  description = "AWS region for all resources."
  type        = string
  default     = "us-east-1"
}

variable "vpc_cidr" {
  description = "CIDR block for the platform VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "private_subnet_cidrs" {
  description = "Three private subnet CIDRs, one per availability zone."
  type        = list(string)
  default     = ["10.20.10.0/24", "10.20.20.0/24", "10.20.30.0/24"]

  validation {
    condition     = length(var.private_subnet_cidrs) == 3
    error_message = "Exactly three private subnet CIDRs are required for Redshift Serverless."
  }
}

variable "availability_zones" {
  description = "Optional explicit availability zones; defaults to the first three available."
  type        = list(string)
  default     = []
}

variable "interface_endpoints" {
  description = "Short AWS service names for interface VPC endpoints."
  type        = list(string)
  default = [
    "kms",
    "secretsmanager",
    "logs",
    "monitoring",
    "sts",
    "glue",
    "redshift",
    "redshift-data",
    "bedrock",
    "bedrock-runtime",
  ]
}

variable "enable_nat_gateway" {
  description = "Create a NAT Gateway for outbound internet access. Disabled by default to control cost."
  type        = bool
  default     = false
}

variable "redshift_base_capacity" {
  description = "Redshift Serverless base capacity in RPUs (8-512)."
  type        = number
  default     = 32

  validation {
    condition     = var.redshift_base_capacity >= 8 && var.redshift_base_capacity <= 512
    error_message = "redshift_base_capacity must be between 8 and 512."
  }
}

variable "redshift_max_capacity" {
  description = "Maximum Redshift Serverless capacity in RPUs."
  type        = number
  default     = 128
}

variable "monthly_rpu_limit" {
  description = "Monthly Redshift Serverless compute usage limit in RPU-hours."
  type        = number
  default     = 400
}

variable "alert_email" {
  description = "Optional email address subscribed to CloudWatch alerts."
  type        = string
  default     = ""
}

variable "monthly_budget_usd" {
  description = "Monthly AWS budget in USD for this environment."
  type        = number
  default     = 400
}

variable "github_repo" {
  description = "GitHub repository allowed to assume the deployment role (owner/name)."
  type        = string
  default     = "tnyika12/nexus-ai-data-warehouse"
}

variable "create_github_oidc_role" {
  description = "Create the GitHub Actions OIDC deployment role."
  type        = bool
  default     = true
}

variable "manage_model_invocation_logging" {
  description = "Configure account-level Bedrock model invocation logging. Enable in only one environment per account/region."
  type        = bool
  default     = false
}

variable "frontend_urls" {
  description = "Allowed frontend callback URLs for the Cognito app client."
  type        = list(string)
  default     = ["http://localhost:5173", "http://localhost:3000"]
}

variable "log_retention_days" {
  description = "CloudWatch log retention for platform log groups."
  type        = number
  default     = 60
}

variable "lambda_ingestion_artifact_key" {
  description = "S3 key of the packaged ingestion Lambda in the artifacts bucket. CI uploads dist/lambda/ingestion.zip here before Terraform applies."
  type        = string
  default     = "lambda/ingestion.zip"
}
