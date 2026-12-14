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
  description = "ARN of the customer-managed KMS key used to encrypt the collection. The key policy must allow aoss.amazonaws.com."
  type        = string

  validation {
    condition     = can(regex("^arn:aws[a-z-]*:kms:", var.kms_key_arn))
    error_message = "kms_key_arn must be a valid KMS key ARN."
  }
}

variable "collection_name" {
  description = "Name of the OpenSearch Serverless collection (3-32 characters, lowercase letters, digits, and hyphens)."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,31}$", var.collection_name))
    error_message = "collection_name must start with a lowercase letter and contain only lowercase letters, digits, and hyphens (3-32 characters)."
  }
}

variable "allow_public" {
  description = "Whether the collection endpoint is reachable from public networks. When false, access is restricted to vpc_endpoint_id and the Bedrock service."
  type        = bool
  default     = false
}

variable "vpc_endpoint_id" {
  description = "OpenSearch Serverless-managed VPC endpoint ID used for private access. Required when allow_public is false."
  type        = string
  default     = ""

  validation {
    condition     = var.vpc_endpoint_id == "" || can(regex("^vpce-[a-zA-Z0-9]+$", var.vpc_endpoint_id))
    error_message = "vpc_endpoint_id must be empty or a valid VPC endpoint ID beginning with vpce-."
  }
}

variable "data_access_principals" {
  description = "IAM role or user ARNs granted collection and index permissions. Include the Bedrock knowledge base role."
  type        = list(string)

  validation {
    condition = length(var.data_access_principals) >= 1 && alltrue([
      for principal in var.data_access_principals : can(regex("^arn:aws[a-z-]*:iam::[0-9]{12}:(role|user)/", principal))
    ])
    error_message = "data_access_principals must contain at least one valid IAM role or user ARN."
  }
}

variable "tags" {
  description = "Additional tags applied to every resource. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
