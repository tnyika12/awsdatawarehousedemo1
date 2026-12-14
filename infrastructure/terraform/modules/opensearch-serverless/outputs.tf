output "collection_arn" {
  description = "ARN of the OpenSearch Serverless collection."
  value       = aws_opensearchserverless_collection.this.arn
}

output "collection_endpoint" {
  description = "Collection-specific endpoint used to submit index, search, and document requests."
  value       = aws_opensearchserverless_collection.this.collection_endpoint
}

output "collection_id" {
  description = "Unique identifier of the OpenSearch Serverless collection."
  value       = aws_opensearchserverless_collection.this.id
}
