# -----------------------------------------------------------------------------
# Account-level data lake settings.
#
# Applying this resource replaces the account/region administrator list. The
# precondition prevents an accidental apply with an empty admins list, which
# would clear every Lake Formation administrator.
# -----------------------------------------------------------------------------

resource "aws_lakeformation_data_lake_settings" "this" {
  count = var.create_data_lake_settings ? 1 : 0

  admins = var.admins

  lifecycle {
    precondition {
      condition     = length(var.admins) > 0
      error_message = "admins must contain at least one principal when create_data_lake_settings is true; an empty list clears all Lake Formation administrators."
    }
  }
}

# -----------------------------------------------------------------------------
# Optional S3 location registration.
# -----------------------------------------------------------------------------

resource "aws_lakeformation_resource" "this" {
  count = var.create_resource_registration ? 1 : 0

  arn      = var.resource_arn
  role_arn = var.role_arn != "" ? var.role_arn : null

  lifecycle {
    precondition {
      condition     = var.resource_arn != ""
      error_message = "resource_arn must be set when create_resource_registration is true."
    }
  }
}

# -----------------------------------------------------------------------------
# Grants.
#
# Lake Formation requires exactly one resource block per grant:
#   - database            => database-level grant
#   - table               => table-level grant without column selection
#   - table_with_columns  => table-level grant limited to selected columns
# -----------------------------------------------------------------------------

resource "aws_lakeformation_permissions" "this" {
  for_each = var.permissions

  principal   = each.value.principal_arn
  permissions = each.value.permissions

  dynamic "database" {
    for_each = each.value.table_name == null || each.value.table_name == "" ? [1] : []

    content {
      name = each.value.database_name
    }
  }

  dynamic "table" {
    for_each = each.value.table_name != null && each.value.table_name != "" && length(each.value.columns) == 0 ? [1] : []

    content {
      database_name = each.value.database_name
      name          = each.value.table_name
    }
  }

  dynamic "table_with_columns" {
    for_each = each.value.table_name != null && each.value.table_name != "" && length(each.value.columns) > 0 ? [1] : []

    content {
      database_name = each.value.database_name
      name          = each.value.table_name
      column_names  = each.value.columns
    }
  }
}
