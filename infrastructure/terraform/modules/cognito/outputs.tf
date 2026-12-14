output "user_pool_id" {
  description = "ID of the Cognito user pool."
  value       = aws_cognito_user_pool.this.id
}

output "user_pool_arn" {
  description = "ARN of the Cognito user pool."
  value       = aws_cognito_user_pool.this.arn
}

output "client_id" {
  description = "ID of the public SPA app client."
  value       = aws_cognito_user_pool_client.spa.id
}

output "issuer" {
  description = "OIDC issuer URL for the user pool."
  value       = local.issuer
}

output "jwks_uri" {
  description = "JWKS URL used by the API to validate Cognito access tokens."
  value       = local.jwks_uri
}

output "domain" {
  description = "Full Cognito hosted-UI domain, for example nexus-dev-123456789012.auth.us-east-1.amazoncognito.com."
  value       = local.hosted_domain
}

output "group_names" {
  description = "Sorted list of Cognito group names (admins, engineers, analysts)."
  value       = sort(keys(aws_cognito_user_group.this))
}
