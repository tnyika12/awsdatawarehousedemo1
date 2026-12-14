# OpenSearch Serverless module

Creates a `VECTORSEARCH` Amazon OpenSearch Serverless collection with the three policies a collection needs: an encryption policy tied to a customer-managed KMS key, a network policy that allows either public or private VPC/Bedrock access, and a data access policy that grants collection and index permissions to the supplied IAM principals.

This collection is the vector store for the Bedrock knowledge base in the AI plane.

## Resources created

| Resource | Name | Notes |
| --- | --- | --- |
| `aws_opensearchserverless_security_policy.encryption` | `<policy-prefix>-enc` | `AWSOwnedKey = false` with the supplied KMS key. |
| `aws_opensearchserverless_security_policy.network_public` | `<policy-prefix>-net` | Created only when `allow_public = true`. |
| `aws_opensearchserverless_security_policy.network_private` | `<policy-prefix>-net` | Created only when `allow_public = false`; allows the VPC endpoint and `bedrock.amazonaws.com`. |
| `aws_opensearchserverless_access_policy.data` | `<policy-prefix>-pol` | Full index and collection-item permissions for each principal. |
| `aws_opensearchserverless_collection.this` | `<collection_name>` | `VECTORSEARCH`, `standby_replicas = "DISABLED"`. |

OpenSearch Serverless policy names are limited to 32 characters. The module truncates `<project>-<environment>-<collection>` to 23 characters and appends a four-character hash plus a three-character suffix (`-enc`, `-net`, `-pol`), so every policy name is at most 32 characters even when the collection name itself is at the maximum length.

## Usage

```hcl
module "opensearch" {
  source = "../../modules/opensearch-serverless"

  project     = "nexus"
  environment = "dev"

  kms_key_arn   = module.kms.key_arns["lake"]
  collection_name = "nexus-dev-vectors"

  allow_public     = false
  vpc_endpoint_id  = aws_opensearchserverless_vpc_endpoint.this.id

  data_access_principals = [
    module.iam.role_arns["bedrock_kb"],
    module.iam.role_arns["api_task"],
  ]

  tags = local.tags
}
```

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | First segment of resource names. |
| `environment` | `string` | required | Second segment of resource names. |
| `kms_key_arn` | `string` | required | Customer-managed KMS key for collection encryption. |
| `collection_name` | `string` | required | Collection name (3–32 characters). |
| `allow_public` | `bool` | `false` | Whether the collection endpoint is publicly reachable. |
| `vpc_endpoint_id` | `string` | `""` | OpenSearch Serverless VPC endpoint used when `allow_public = false`. |
| `data_access_principals` | `list(string)` | required | IAM role/user ARNs granted index and collection permissions. |
| `tags` | `map(string)` | `{}` | Additional tags; overrides the default `Owner` and `CostCenter`. |

## Outputs

| Name | Description |
| --- | --- |
| `collection_arn` | ARN of the collection. |
| `collection_endpoint` | Collection endpoint for index and document operations. |
| `collection_id` | Unique collection identifier. |

## Public versus VPC access

The network policy controls **reachability**, not authorization. The data access policy is always the authorization control: a caller that cannot be matched to a principal in the data access policy cannot read or write documents even when the endpoint is public.

| | `allow_public = true` | `allow_public = false` |
| --- | --- | --- |
| Network exposure | Collection endpoint is reachable from the internet (and from every VPC endpoint and AWS service). | Only the named OpenSearch Serverless VPC endpoint and the Bedrock service can reach the endpoint. |
| AWS service access | Public access overrides `SourceVPCEs`/`SourceServices`; the network policy cannot restrict public access to Bedrock only. | `SourceServices = ["bedrock.amazonaws.com"]` gives the knowledge base private access without exposing the endpoint. |
| Blast radius | An attacker still needs a principal allowed by the data access policy and valid IAM credentials, but the endpoint is internet-facing and easier to probe. | The endpoint is not routable from the internet; compromise requires VPC network position plus IAM credentials. |
| Operational cost | No VPC endpoint required. | Requires an OpenSearch Serverless-managed VPC endpoint in the platform VPC, its security group, and private DNS. |
| Recommended use | Development accounts with no VPC endpoint, or short-lived proofs of concept. | Staging and production, and any environment that contains real business documents. |

**Trade-off summary.** Public access is simpler and works with a Bedrock knowledge base without extra networking, but it exposes the collection endpoint to the internet and relies entirely on IAM and the data access policy for protection. VPC access removes internet reachability and still lets Bedrock reach the collection through `SourceServices`, at the cost of a VPC endpoint and its ongoing hourly charge. The module defaults to private access; set `allow_public = true` only when the environment has no VPC endpoint and the data is non-sensitive.

If `allow_public = false`, the `vpc_endpoint_id` must belong to an OpenSearch Serverless-managed VPC endpoint in the same VPC and region. The data access policy must include the Bedrock knowledge base role so Bedrock can create the vector index and write embeddings.

## Prerequisites

1. **KMS key policy.** The key must allow `aoss.amazonaws.com` to call `kms:Decrypt`, `kms:GenerateDataKey*`, and `kms:DescribeKey` with `kms:ViaService = aoss.<region>.amazonaws.com`. The KMS module's documented key map does not include an OpenSearch key by default; add `aoss.amazonaws.com` to the key used here in the environment root.
2. **Bedrock knowledge base role.** The role ARN passed to the Bedrock module must be in `data_access_principals`, and it needs `aoss:APIAccessAll` in its IAM policy (the IAM module's `bedrock_kb` role already has this).
3. **Vector index.** The Bedrock knowledge base is configured with `vector_index_name`. If the index does not already exist, the knowledge base role needs `aoss:CreateIndex` (granted by this module) and the Bedrock service must be able to reach the collection through the network policy.
4. **VPC endpoint.** For private access, create an `aws_opensearchserverless_vpc_endpoint` in the platform VPC, associate it with the private subnets and a security group that allows HTTPS from the application and Bedrock-connected networks, and pass its ID.
5. **Collection name uniqueness.** Collection names are unique per account and region.

## Cost notes

OpenSearch Serverless is billed per **OCU-hour**, not per request. Vector search collections run at least two OCUs while active (one for indexing, one for search), at approximately **$0.24 per OCU-hour** in `us-east-1`, or roughly **$350 per month** for a continuously active minimum-size collection; verify current [OpenSearch Serverless pricing](https://aws.amazon.com/opensearch-service/pricing/). Storage is billed separately per GB-month.

- `standby_replicas = "DISABLED"` avoids paying for a second copy of every OCU and is appropriate for development. Production collections that need resilience during an Availability Zone failure should enable standby replicas, which roughly doubles the OCU cost.
- A VPC endpoint adds an hourly charge per Availability Zone. Public access avoids that charge but has the security trade-off described above.
- Deleting the collection does not delete the policies; Terraform removes them with the module. Data in the collection is deleted with the collection.
