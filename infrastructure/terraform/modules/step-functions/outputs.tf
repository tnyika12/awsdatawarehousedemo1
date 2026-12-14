output "state_machine_arns" {
  description = "Map of Step Functions state machine ARNs keyed by the input state machine key."
  value       = { for state_machine_key, state_machine in aws_sfn_state_machine.this : state_machine_key => state_machine.arn }
}

output "state_machine_names" {
  description = "Map of Step Functions state machine names keyed by the input state machine key."
  value       = { for state_machine_key, state_machine in aws_sfn_state_machine.this : state_machine_key => state_machine.name }
}
