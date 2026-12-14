output "vpc_id" {
  description = "ID of the platform VPC."
  value       = aws_vpc.this.id
}

output "vpc_cidr" {
  description = "CIDR block of the platform VPC."
  value       = aws_vpc.this.cidr_block
}

output "private_subnet_ids" {
  description = "IDs of the three private subnets, ordered by Availability Zone."
  value       = [for zone in local.availability_zones : aws_subnet.private[zone].id]
}

output "private_subnet_cidrs" {
  description = "CIDR blocks of the three private subnets, ordered by Availability Zone."
  value       = [for zone in local.availability_zones : aws_subnet.private[zone].cidr_block]
}

output "availability_zones" {
  description = "Availability Zones used by the private subnets."
  value       = local.availability_zones
}

output "endpoint_security_group_id" {
  description = "Security group attached to the interface VPC endpoints. Allows HTTPS from the VPC CIDR."
  value       = aws_security_group.endpoints.id
}

output "redshift_security_group_id" {
  description = "Security group for Redshift Serverless. Allows port 5439 from the VPC CIDR."
  value       = aws_security_group.redshift.id
}

output "lambda_security_group_id" {
  description = "Security group for VPC-attached Lambda functions. Allows HTTPS and Redshift egress inside the VPC."
  value       = aws_security_group.lambda.id
}

output "route_table_id" {
  description = "ID of the private route table associated with the private subnets."
  value       = aws_route_table.private.id
}
