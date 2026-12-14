output "queue_urls" {
  description = "Map of queue purpose to queue URL, keyed by the input map keys."
  value       = { for name, queue in aws_sqs_queue.this : name => queue.url }
}

output "queue_arns" {
  description = "Map of queue purpose to queue ARN, keyed by the input map keys."
  value       = { for name, queue in aws_sqs_queue.this : name => queue.arn }
}

output "dlq_urls" {
  description = "Map of queue purpose to dead-letter queue URL. Contains only queues created with create_dlq = true."
  value       = { for name, queue in aws_sqs_queue.dlq : name => queue.url }
}

output "dlq_arns" {
  description = "Map of queue purpose to dead-letter queue ARN. Contains only queues created with create_dlq = true."
  value       = { for name, queue in aws_sqs_queue.dlq : name => queue.arn }
}
