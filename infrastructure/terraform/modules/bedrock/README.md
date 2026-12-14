# Bedrock module

Creates the Amazon Bedrock safety and retrieval resources for the Nexus analytics assistant:

- an optional **guardrail** with content filters, PII filters, denied financial/medical topics, and an immutable **version**;
- optional **account-level model invocation logging** to a KMS-encryptable CloudWatch log group through a dedicated IAM role;
- an optional **knowledge base** backed by an OpenSearch Serverless vector collection and an **S3 data source**.

All three features are independently optional because guardrails, knowledge bases, and invocation logging have different prerequisites and rollout timelines. The module is safe to apply with every feature disabled.

## Resources created

| Resource | Name | Condition |
| --- | --- | --- |
| `aws_bedrock_guardrail.this` | `<project>-<environment>-guardrail` (or `guardrail_config.name`) | `create_guardrail = true` |
| `aws_bedrock_guardrail_version.this` | n/a | `create_guardrail = true` |
| `aws_cloudwatch_log_group.bedrock` | `model_log_group_name` | `manage_model_invocation_logging = true` |
| `aws_iam_role.bedrock_logging` | `<prefix>-bedrock-logging` | `manage_model_invocation_logging = true` |
| `aws_iam_role_policy.bedrock_logging` | `<prefix>-bedrock-logging` | `manage_model_invocation_logging = true` |
| `aws_bedrock_model_invocation_logging_configuration.this` | n/a | `manage_model_invocation_logging = true` |
| `aws_bedrockagent_knowledge_base.this` | `knowledge_base_name` (or `<prefix>-kb`) | `create_knowledge_base = true` |
| `aws_bedrockagent_data_source.s3` | `<knowledge_base_name>-s3` | `create_knowledge_base = true` |

## Guardrail policy

The default guardrail applies the following policies:

| Policy | Configuration |
| --- | --- |
| Content filters | `HATE`, `INSULTS`, `SEXUAL`, `VIOLENCE`, `MISCONDUCT`, each with `HIGH` input and output strength. |
| PII filters | `EMAIL`, `PHONE`, `US_SOCIAL_SECURITY_NUMBER` (the Bedrock enum for SSN), and `CREDIT_DEBIT_CARD_NUMBER`, blocked in both directions. |
| Denied topics | `FinancialAdvice` and `MedicalAdvice`, with definitions and example prompts. |

`guardrail_config` overrides the name (1-50 characters), description (200 characters or fewer), blocked messages, content-filter strength, PII action (`BLOCK`, `ANONYMIZE`, or `NONE`), and the denied-topic list. The guardrail is encrypted with `kms_key_arn`.

The version resource snapshots the guardrail after creation. The mutable `DRAFT` guardrail must not be used by applications; pass `guardrail_version` to inference calls together with `guardrail_arn`.

### Guardrail version and alias

**There is no guardrail alias resource in the AWS provider 5.x series.** Amazon Bedrock Guardrails exposes guardrails and immutable versions; unlike Bedrock agents, it has no alias API, and the Terraform AWS provider has no `aws_bedrock_guardrail_alias` resource (it is absent through provider 6.75). The module therefore creates the version that an alias would otherwise point to and exposes it as `guardrail_version`. Consumers should treat `guardrail_arn` + `guardrail_version` as the stable deployment reference. If an alias-like indirection is required, store that pair in SSM Parameter Store or application configuration outside this module and update it when a new version is created.

## Model invocation logging

When enabled, the module creates:

- a CloudWatch log group with configurable retention;
- an IAM role trusted by `bedrock.amazonaws.com` (scoped with `aws:SourceAccount` and `aws:SourceArn` conditions);
- an inline policy granting `logs:CreateLogStream`, `logs:DescribeLogStreams`, and `logs:PutLogEvents` on that log group;
- the `aws_bedrock_model_invocation_logging_configuration` singleton.

Text payloads are logged; image, video, and embedding payloads are disabled to limit cost and sensitive-data exposure. The configuration is **account-level and regional**: Bedrock permits exactly one per account/region, so enable it in only one environment root. Enabling it in `dev` and `prod` in the same account and region will cause the second apply to overwrite the first.

The log group uses AWS-managed encryption by default. To use a customer-managed key, pass `model_log_kms_key_arn` with a key whose policy allows `logs.<region>.amazonaws.com`; the Bedrock key normally does not allow CloudWatch Logs and will fail if reused here.

## Usage

```hcl
module "bedrock" {
  source = "../../modules/bedrock"

  project     = "nexus"
  environment = "dev"
  kms_key_arn = module.kms.key_arns["bedrock"]

  create_guardrail = true
  guardrail_config = {
    content_filter_strength = "HIGH"
    pii_action              = "BLOCK"
  }

  manage_model_invocation_logging = true
  model_log_group_name            = "/aws/bedrock/nexus-dev/invocations"
  model_log_kms_key_arn           = module.kms.key_arns["logs"]

  create_knowledge_base   = true
  knowledge_base_name     = "nexus-dev-docs"
  knowledge_base_role_arn = module.iam.role_arns["bedrock_kb"]
  collection_arn          = module.opensearch.collection_arn
  embedding_model_arn     = "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0"
  vector_index_name       = "bedrock-knowledge-base-default-index"
  data_source_bucket_arn  = module.s3.lake_bucket_arn
  data_source_prefixes    = ["gold/semantic/"]

  tags = local.tags
}
```

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | First segment of resource names. |
| `environment` | `string` | required | Second segment of resource names. |
| `kms_key_arn` | `string` | required | KMS key for the guardrail, data source, and optionally the log group. |
| `guardrail_config` | `object` | `{}` | Guardrail name, messages, strengths, PII action, and denied topics. |
| `create_guardrail` | `bool` | `false` | Create the guardrail and its version. |
| `create_knowledge_base` | `bool` | `false` | Create the knowledge base and S3 data source. |
| `knowledge_base_name` | `string` | `""` | Knowledge base name; defaults to `<prefix>-kb`. |
| `knowledge_base_role_arn` | `string` | `""` | Role assumed by the knowledge base. |
| `collection_arn` | `string` | `""` | OpenSearch Serverless collection ARN. |
| `embedding_model_arn` | `string` | `""` | Bedrock embedding model ARN. |
| `vector_index_name` | `string` | `"bedrock-knowledge-base-default-index"` | Vector index name. |
| `data_source_bucket_arn` | `string` | `""` | S3 bucket holding source documents. |
| `data_source_prefixes` | `list(string)` | `[]` | S3 prefixes to index (Bedrock accepts at most one); empty indexes the whole bucket. |
| `manage_model_invocation_logging` | `bool` | `false` | Configure account-level invocation logging. |
| `model_log_group_name` | `string` | `""` | Log group name for invocation logs. |
| `model_log_retention_days` | `number` | `30` | Log retention in days. |
| `model_log_kms_key_arn` | `string` | `null` | Optional KMS key for the log group. |
| `tags` | `map(string)` | `{}` | Additional tags; overrides the default `Owner` and `CostCenter`. |

## Outputs

| Name | Description |
| --- | --- |
| `guardrail_arn` | Guardrail ARN, or `null` when disabled. |
| `guardrail_version` | Immutable guardrail version, or `null` when disabled. |
| `knowledge_base_id` | Knowledge base ID, or `null` when disabled. |
| `knowledge_base_arn` | Knowledge base ARN, or `null` when disabled. |
| `data_source_id` | S3 data source ID, or `null` when disabled. |

## Prerequisites

1. **Model access.** Enable access to the embedding model (for example, Amazon Titan Text Embeddings V2) in the target region in the Bedrock console before creating the knowledge base. Knowledge base creation and ingestion fail without model access.
2. **Knowledge base IAM role.** The role must trust `bedrock.amazonaws.com` and allow `bedrock:InvokeModel` on the embedding model, `aoss:APIAccessAll` on the collection, `s3:GetObject`/`s3:ListBucket` on the data source bucket, and `kms:Decrypt` on the relevant keys. The IAM module's `bedrock_kb` role covers these permissions for the lake bucket.
3. **OpenSearch Serverless access.** The knowledge base role must appear in the collection's data access policy. The collection's network policy must allow either public access or `bedrock.amazonaws.com` private access (see the `opensearch-serverless` module).
4. **Vector index.** The collection must contain `vector_index_name`, or the knowledge base role must be able to create it. The field names are fixed to the Bedrock defaults: `AMAZON_BEDROCK_TEXT_CHUNK`, `AMAZON_BEDROCK_METADATA`, and `bedrock-knowledge-base-default-vector`.
5. **S3 data source.** The bucket must be in the same region, and its KMS key policy must allow the knowledge base role to decrypt objects.
6. **Guardrail KMS.** The key policy must allow `bedrock.amazonaws.com` to use the key for guardrail encryption.
7. **Invocation logging.** Only one configuration may exist per account and region, and the log group KMS key (if supplied) must allow `logs.<region>.amazonaws.com`.
8. **Guardrail alias.** Not available in AWS or the Terraform AWS provider; see the section above.

## Cost notes

- **Guardrails** are billed per text unit processed (input and output), separately for content filters, PII filters, and topic policies. Higher filter strengths do not change the unit price, but every additional policy category adds evaluated text units. See [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/).
- **Model invocation logging** adds CloudWatch Logs ingestion and storage charges. Text payloads can be large; the 30-day default retention and the exclusion of image/video/embedding payloads limit the cost.
- **Knowledge bases** incur embedding-model token charges for ingestion and queries, OpenSearch Serverless OCU-hour charges for the vector store, and S3 storage for the source documents. Re-syncing a data source re-embeds changed documents.
- **Guardrail versions** have no separate charge; they are configuration snapshots of the guardrail.
