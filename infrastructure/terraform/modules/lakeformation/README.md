# Lake Formation Module

Manages Lake Formation data lake settings, optional S3 location registration, and fine-grained catalog grants for the Nexus data lake.

> **Warning — account-level administrators:** `aws_lakeformation_data_lake_settings` manages the account/region administrator list, not a project-scoped resource. Applying it **replaces** the existing Lake Formation administrators with the `admins` value. If the principal running Terraform is not in that list, the next apply can lose the ability to manage Lake Formation. Always include the Terraform execution role (and a break-glass administrator) in `admins`. The module enforces a non-empty list as a precondition, but it cannot verify that the caller is included.

> **Warning — `IAMAllowedPrincipals` conflict:** Lake Formation does not support combining the `IAMAllowedPrincipals` pseudo-principal with individual grants. Choose one access model. When you adopt the `permissions` map, remove `IAMAllowedPrincipals` grants from existing databases and tables and set the account default permissions to the Lake Formation model. Mixing them produces unexpected access and can make Terraform revoke permissions it does not own.

## What it creates

| Resource | Condition | Purpose |
| --- | --- | --- |
| `aws_lakeformation_data_lake_settings.this` | `create_data_lake_settings = true` | Sets account/region Lake Formation administrators. |
| `aws_lakeformation_resource.this` | `create_resource_registration = true` | Registers an S3 bucket or prefix as a Lake Formation data location, optionally with a role. |
| `aws_lakeformation_permissions.this` | One per `permissions` entry | Grants database-level, table-level, or column-level permissions to a principal. |

Grant selection is automatic:

- No `table_name` → `database` block (database-level grant).
- `table_name` set, `columns` empty → `table` block (all columns).
- `table_name` and `columns` set → `table_with_columns` block (column-level grant).

The column-level path uses `table_with_columns` rather than the deprecated `table.columns` argument from older provider versions.

## Usage

```hcl
module "lakeformation" {
  source = "../../modules/lakeformation"

  project     = var.project
  environment = var.environment

  create_data_lake_settings = true
  # Use a dedicated Terraform deployment role and a break-glass administrator.
  # Do not add workload roles as Lake Formation administrators.
  admins = [
    "arn:aws:iam::${var.account_id}:role/terraform-deployer",
  ]

  create_resource_registration = true
  resource_arn                 = module.s3.lake_bucket_arn
  role_arn                     = module.iam.role_arns["glue"]

  permissions = {
    glue_catalog_readwrite = {
      principal_arn = module.iam.role_arns["glue"]
      database_name = "nexus_dev_lake"
      permissions   = ["ALL"]
    }

    analysts_gold_select = {
      principal_arn = module.iam.role_arns["api_task"]
      database_name = "nexus_dev_lake"
      table_name    = "fact_sales"
      permissions   = ["SELECT", "DESCRIBE"]
    }

    pii_masked_columns = {
      principal_arn = module.iam.role_arns["redshift"]
      database_name = "nexus_dev_lake"
      table_name    = "dim_customer"
      permissions   = ["SELECT"]
      columns       = ["customer_id", "segment", "region"]
    }
  }

  tags = local.tags
}
```

## Inputs

| Name | Type | Required | Description |
| --- | --- | --- | --- |
| `project` | `string` | yes | Project name. |
| `environment` | `string` | yes | Deployment environment. |
| `create_data_lake_settings` | `bool` | no | Manage account-level data lake settings. Defaults to `false`. |
| `admins` | `list(string)` | no | Lake Formation administrator ARNs. Required non-empty when settings are managed. Defaults to `[]`. |
| `create_resource_registration` | `bool` | no | Register an S3 location. Defaults to `false`. |
| `resource_arn` | `string` | no | S3 bucket or prefix ARN to register. Defaults to `""`. |
| `role_arn` | `string` | no | Role Lake Formation uses to read the registered location. Empty uses the service-linked role. Defaults to `""`. |
| `permissions` | `map(object)` | no | Grants keyed by stable name. Each object has `principal_arn`, `database_name`, optional `table_name`, `permissions`, and optional `columns`. Defaults to `{}`. |
| `tags` | `map(string)` | no | Accepted for interface consistency. Lake Formation resources do not support tags. Defaults to `{}`. |

Each `permissions` object:

```hcl
{
  principal_arn = string
  database_name = string
  table_name    = optional(string)
  permissions   = list(string)
  columns       = optional(list(string), [])
}
```

Valid permission values for these database and table grants include `ALL`, `ALTER`, `CREATE_DATABASE`, `CREATE_TABLE`, `DELETE`, `DESCRIBE`, `DROP`, `INSERT`, and `SELECT`. `DATA_LOCATION_ACCESS` requires a `data_location` block and is not modeled by this module.

## Outputs

| Name | Type | Description |
| --- | --- | --- |
| `data_lake_settings_id` | `string` | Data lake settings ID, or `null` when not managed. |
| `resource_registration_id` | `string` | Registered resource ID, or `null` when not registered. |
| `permission_ids` | `map(string)` | Permission resource IDs keyed by grant name. |

## Notes and assumptions

- The module does not create `IAM_ALLOWED_PRINCIPALS` default permissions. The root module should decide whether new databases and tables use Lake Formation or IAM-only access.
- Data location grants (`data_location` block) and LF-tag policies are not modeled here. Add them if your access model uses location-level grants or tag-based access control.
- Do not grant permissions to a principal that is also a Lake Formation administrator. Administrators already have implicit permissions, and Terraform can fail when it tries to reconcile them.
- Registration changes from a service-linked role to an IAM role are not supported by AWS. Choose the registration role before the first apply.
