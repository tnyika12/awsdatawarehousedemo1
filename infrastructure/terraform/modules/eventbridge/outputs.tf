output "rule_arns" {
  description = "Map of EventBridge rule ARNs keyed by the input rule key."
  value       = { for rule_key, rule in aws_cloudwatch_event_rule.this : rule_key => rule.arn }
}

output "rule_names" {
  description = "Map of EventBridge rule names keyed by the input rule key."
  value       = { for rule_key, rule in aws_cloudwatch_event_rule.this : rule_key => rule.name }
}
