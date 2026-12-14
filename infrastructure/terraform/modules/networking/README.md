# Networking module

Creates the platform VPC: three private subnets across three Availability Zones, optional public egress through a NAT gateway, S3 and DynamoDB gateway endpoints, configurable interface endpoints, three workload security groups, and VPC flow logs.

The module is designed for a private-by-default data platform. Private subnets have no route to the internet unless `enable_nat_gateway` is true. AWS API traffic reaches interface endpoints through a private route table, and S3 and DynamoDB traffic uses gateway endpoints that never leave the AWS network.

## What it creates

| Resource | Details |
| --- | --- |
| VPC | DNS support and DNS hostnames enabled, which interface endpoint private DNS requires |
| Private subnets | Three subnets, one per Availability Zone, keyed by zone name with `for_each` |
| Public subnets | Created only when `enable_nat_gateway` is true, with an internet gateway and public route table |
| NAT gateway | One Elastic IP and one NAT gateway in the first public subnet |
| Gateway endpoints | `s3` and `dynamodb`, attached to the private route table |
| Interface endpoints | One per entry in `interface_endpoints`, in all three private subnets, private DNS enabled |
| Endpoint security group | Ingress and egress on 443 within the VPC CIDR |
| Redshift security group | Ingress on 5439 from the VPC CIDR, HTTPS egress to interface endpoints |
| Lambda security group | HTTPS egress to the VPC CIDR and 5439 egress to the Redshift security group |
| Flow logs | All traffic, 60-second aggregation, KMS-encrypted CloudWatch log group, dedicated IAM role |

## Usage

```hcl
module "networking" {
  source = "../../modules/networking"

  project              = "nexus"
  environment          = "dev"
  vpc_cidr             = "10.20.0.0/16"
  private_subnet_cidrs = ["10.20.10.0/24", "10.20.20.0/24", "10.20.30.0/24"]

  interface_endpoints = [
    "kms",
    "secretsmanager",
    "logs",
    "sts",
    "glue",
    "redshift",
    "redshift-data",
    "bedrock",
    "bedrock-runtime",
  ]

  enable_nat_gateway = false
  tags               = local.tags
}
```

The module creates three private subnets. Pass `availability_zones` explicitly to pin zones, or leave it empty to use the first three available zones in the region.

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | Project identifier used in resource names. |
| `environment` | `string` | required | Environment used in resource names. |
| `vpc_cidr` | `string` | required | VPC CIDR block. A /16 is recommended. |
| `availability_zones` | `list(string)` | `[]` | Three explicit zones, or empty to use the first three available. |
| `private_subnet_cidrs` | `list(string)` | required | Exactly three private subnet CIDRs. |
| `public_subnet_cidrs` | `list(string)` | `[]` | Optional public subnet CIDRs used with NAT. Defaults to the last three /24 blocks of the VPC. |
| `interface_endpoints` | `list(string)` | `[]` | Short service names, for example `glue` or `bedrock-runtime`. |
| `enable_nat_gateway` | `bool` | `false` | Create public subnets, an internet gateway, an Elastic IP, and a NAT gateway. |
| `kms_key_arn` | `string` | `null` | Key for the flow log group. A dedicated key is created when null. |
| `flow_log_retention_days` | `number` | `30` | CloudWatch Logs retention for flow logs. |
| `tags` | `map(string)` | `{}` | Additional tags. Overrides the default `Owner` and `CostCenter` values. |

## Outputs

| Name | Description |
| --- | --- |
| `vpc_id` | VPC ID. |
| `vpc_cidr` | VPC CIDR block. |
| `private_subnet_ids` | Three private subnet IDs, ordered by Availability Zone. |
| `private_subnet_cidrs` | Three private subnet CIDRs, ordered by Availability Zone. |
| `availability_zones` | Availability Zones used by the subnets. |
| `endpoint_security_group_id` | Security group for interface endpoints. |
| `redshift_security_group_id` | Security group for Redshift Serverless. |
| `lambda_security_group_id` | Security group for VPC-attached Lambda functions. |
| `route_table_id` | Private route table ID. |

## Design notes

- **Single NAT gateway.** `enable_nat_gateway` creates one NAT gateway in the first public subnet. This keeps development cost low. For production workloads that must survive an Availability Zone failure, run one NAT gateway per zone and one private route table per zone.
- **Public CIDR derivation.** When `public_subnet_cidrs` is empty, the module uses `cidrsubnet(vpc_cidr, 8, 240..242)`. For a /16 VPC this yields three /24 blocks at the end of the range. Pass explicit CIDRs when the VPC is not a /16 or when those blocks overlap existing subnets.
- **Endpoint service names.** The module builds `com.amazonaws.<region>.<service>` from the short names. `s3` and `dynamodb` are rejected in `interface_endpoints` because they are created as gateway endpoints.
- **Private DNS.** Interface endpoints enable private DNS, which requires `enable_dns_support` and `enable_dns_hostnames` on the VPC. Both are set.
- **Flow log key.** The module creates a dedicated KMS key for the flow log group when `kms_key_arn` is null. Pass the environment's `logs` key to reuse a centrally managed key. The key policy allows the regional CloudWatch Logs service principal and restricts it with the log group ARN encryption context.
- **Security group rules.** Rules use the standalone `aws_vpc_security_group_ingress_rule` and `aws_vpc_security_group_egress_rule` resources, which avoid inline rule conflicts. The Lambda security group includes 5439 egress to the Redshift security group so the application Lambda can reach Redshift Serverless without additional rules.
- **Flow logs.** The dedicated IAM role can create log streams and write events to the flow log group, and it can describe log groups. The flow log captures all accepted and rejected traffic.
