output "lake_bucket_name" {
  description = "Name of the medallion data lake bucket."
  value       = aws_s3_bucket.this["lake"].id
}

output "lake_bucket_arn" {
  description = "ARN of the medallion data lake bucket."
  value       = aws_s3_bucket.this["lake"].arn
}

output "artifacts_bucket_name" {
  description = "Name of the bucket that stores Glue scripts, Lambda packages, and other deployment artifacts."
  value       = aws_s3_bucket.this["artifacts"].id
}

output "artifacts_bucket_arn" {
  description = "ARN of the artifacts bucket."
  value       = aws_s3_bucket.this["artifacts"].arn
}

output "logs_bucket_name" {
  description = "Name of the bucket that receives S3 server access logs and CloudTrail logs."
  value       = aws_s3_bucket.this["logs"].id
}

output "logs_bucket_arn" {
  description = "ARN of the logs bucket."
  value       = aws_s3_bucket.this["logs"].arn
}
