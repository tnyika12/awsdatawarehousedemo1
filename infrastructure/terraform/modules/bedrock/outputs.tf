output "guardrail_arn" {
  description = "ARN of the Bedrock guardrail, or null when create_guardrail is false."
  value       = try(aws_bedrock_guardrail.this[0].guardrail_arn, null)
}

output "guardrail_version" {
  description = "Immutable guardrail version to pin on inference calls, or null when create_guardrail is false."
  value       = try(aws_bedrock_guardrail_version.this[0].version, null)
}

output "knowledge_base_id" {
  description = "ID of the Bedrock knowledge base, or null when create_knowledge_base is false."
  value       = try(aws_bedrockagent_knowledge_base.this[0].id, null)
}

output "knowledge_base_arn" {
  description = "ARN of the Bedrock knowledge base, or null when create_knowledge_base is false."
  value       = try(aws_bedrockagent_knowledge_base.this[0].arn, null)
}

output "data_source_id" {
  description = "ID of the S3 data source, or null when create_knowledge_base is false."
  value       = try(aws_bedrockagent_data_source.s3[0].data_source_id, null)
}
