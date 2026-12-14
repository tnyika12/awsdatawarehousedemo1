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
  description = "ARN of the customer-managed KMS key used for the guardrail, knowledge base data source, and optionally the invocation log group. The key policy must allow bedrock.amazonaws.com."
  type        = string

  validation {
    condition     = can(regex("^arn:aws[a-z-]*:kms:", var.kms_key_arn))
    error_message = "kms_key_arn must be a valid KMS key ARN."
  }
}

variable "guardrail_config" {
  description = "Guardrail policy configuration. Every field is optional; defaults produce content filters for the five harmful categories, PII blocking for email/phone/SSN/card numbers, and denied financial and medical advice topics."
  type = object({
    name                      = optional(string)
    description               = optional(string)
    blocked_input_messaging   = optional(string, "I can't help with that request. Please ask a question about your data.")
    blocked_outputs_messaging = optional(string, "I can't provide that response.")
    content_filter_strength   = optional(string, "HIGH")
    pii_action                = optional(string, "BLOCK")
    denied_topics = optional(list(object({
      name       = string
      definition = string
      examples   = optional(list(string), [])
    })), [])
  })
  default = {}

  validation {
    condition     = var.guardrail_config.name == null || can(regex("^[0-9a-zA-Z_-]{1,50}$", var.guardrail_config.name))
    error_message = "guardrail_config.name must be 1-50 characters and contain only letters, digits, hyphens, and underscores."
  }

  validation {
    condition     = var.guardrail_config.description == null || length(var.guardrail_config.description) <= 200
    error_message = "guardrail_config.description must be 200 characters or fewer."
  }

  validation {
    condition     = contains(["NONE", "LOW", "MEDIUM", "HIGH"], var.guardrail_config.content_filter_strength)
    error_message = "guardrail_config.content_filter_strength must be one of NONE, LOW, MEDIUM, or HIGH."
  }

  validation {
    condition     = contains(["BLOCK", "ANONYMIZE", "NONE"], var.guardrail_config.pii_action)
    error_message = "guardrail_config.pii_action must be one of BLOCK, ANONYMIZE, or NONE."
  }

  validation {
    condition = alltrue([
      for topic in var.guardrail_config.denied_topics :
      length(trimspace(topic.name)) > 0 && length(trimspace(topic.definition)) > 0
    ])
    error_message = "Each denied topic must have a non-empty name and definition."
  }
}

variable "create_guardrail" {
  description = "Whether to create the Bedrock guardrail and its immutable version."
  type        = bool
  default     = false
}

variable "create_knowledge_base" {
  description = "Whether to create the Bedrock knowledge base and its S3 data source."
  type        = bool
  default     = false
}

variable "knowledge_base_name" {
  description = "Knowledge base name. Defaults to <project>-<environment>-kb when empty."
  type        = string
  default     = ""

  validation {
    condition     = var.knowledge_base_name == "" || can(regex("^[a-zA-Z0-9][a-zA-Z0-9_-]{0,99}$", var.knowledge_base_name))
    error_message = "knowledge_base_name must be empty or 1-100 characters starting with a letter or digit, using only letters, digits, hyphens, and underscores."
  }
}

variable "knowledge_base_role_arn" {
  description = "ARN of the IAM role the knowledge base assumes to call Bedrock and OpenSearch Serverless."
  type        = string
  default     = ""

  validation {
    condition     = var.knowledge_base_role_arn == "" || can(regex("^arn:aws[a-z-]*:iam::[0-9]{12}:role/", var.knowledge_base_role_arn))
    error_message = "knowledge_base_role_arn must be empty or a valid IAM role ARN."
  }
}

variable "collection_arn" {
  description = "ARN of the OpenSearch Serverless vector collection used as the knowledge base storage."
  type        = string
  default     = ""

  validation {
    condition     = var.collection_arn == "" || can(regex("^arn:aws[a-z-]*:aoss:", var.collection_arn))
    error_message = "collection_arn must be empty or a valid OpenSearch Serverless collection ARN."
  }
}

variable "embedding_model_arn" {
  description = "ARN of the Bedrock embedding model, for example arn:aws:bedrock:<region>::foundation-model/amazon.titan-embed-text-v2:0."
  type        = string
  default     = ""

  validation {
    condition     = var.embedding_model_arn == "" || can(regex("^arn:aws[a-z-]*:bedrock:", var.embedding_model_arn))
    error_message = "embedding_model_arn must be empty or a valid Bedrock model ARN."
  }
}

variable "vector_index_name" {
  description = "Name of the vector index in the OpenSearch Serverless collection."
  type        = string
  default     = "bedrock-knowledge-base-default-index"
}

variable "data_source_bucket_arn" {
  description = "ARN of the S3 bucket that holds the knowledge base source documents."
  type        = string
  default     = ""

  validation {
    condition     = var.data_source_bucket_arn == "" || can(regex("^arn:aws[a-z-]*:s3:::", var.data_source_bucket_arn))
    error_message = "data_source_bucket_arn must be empty or a valid S3 bucket ARN."
  }
}

variable "data_source_prefixes" {
  description = "S3 prefixes to include in the data source. Bedrock currently accepts at most one inclusion prefix; an empty list indexes the whole bucket."
  type        = list(string)
  default     = []

  validation {
    condition     = length(var.data_source_prefixes) <= 1
    error_message = "data_source_prefixes may contain at most one S3 prefix; Bedrock's S3 data source supports a single inclusion prefix."
  }
}

variable "manage_model_invocation_logging" {
  description = "Whether to configure account-level Bedrock model invocation logging to CloudWatch Logs. Bedrock permits one configuration per account and region."
  type        = bool
  default     = false
}

variable "model_log_group_name" {
  description = "CloudWatch log group name for model invocation logs. Required when manage_model_invocation_logging is true."
  type        = string
  default     = ""
}

variable "model_log_retention_days" {
  description = "Retention period in days for the model invocation log group."
  type        = number
  default     = 30

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653], var.model_log_retention_days)
    error_message = "model_log_retention_days must be a retention period supported by CloudWatch Logs."
  }
}

variable "model_log_kms_key_arn" {
  description = "Optional KMS key ARN for the model invocation log group. Use a key whose policy allows logs.<region>.amazonaws.com; the Bedrock key usually does not. Null uses AWS-managed encryption."
  type        = string
  default     = null

  validation {
    condition     = var.model_log_kms_key_arn == null || can(regex("^arn:aws[a-z-]*:kms:", var.model_log_kms_key_arn))
    error_message = "model_log_kms_key_arn must be null or a valid KMS key ARN."
  }
}

variable "tags" {
  description = "Additional tags applied to every resource. Values here override the module defaults for Owner and CostCenter."
  type        = map(string)
  default     = {}
}
