output "alarm_topic_arn" {
  description = "ARN of the SNS topic that receives CloudWatch alarm and budget notifications."
  value       = aws_sns_topic.alerts.arn
}

output "dashboard_name" {
  description = "Name of the CloudWatch dashboard."
  value       = aws_cloudwatch_dashboard.this.dashboard_name
}

output "log_group_names" {
  description = "Sorted list of the CloudWatch log group names created by the module."
  value       = sort([for log_group in aws_cloudwatch_log_group.this : log_group.name])
}

output "budget_name" {
  description = "Name of the monthly AWS Budgets budget, or an empty string when monthly_budget_usd is 0."
  value       = try(aws_budgets_budget.monthly[0].name, "")
}
