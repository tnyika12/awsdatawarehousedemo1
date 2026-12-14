locals {
  prefix = "${var.project}-${var.environment}"

  tags = merge(
    {
      Owner      = "data-platform"
      CostCenter = "analytics"
    },
    var.tags,
    {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  )
}

# -----------------------------------------------------------------------------
# Admin credential
#
# The password is generated once and used both for the namespace and for the
# JSON secret below. Redshift rejects the characters ' " ` \ / @ and space, so
# the special-character set is restricted to characters that are safe in a
# Redshift password and in JSON.
# -----------------------------------------------------------------------------
resource "random_password" "admin" {
  length           = 32
  special          = true
  override_special = "!#$%^&*()-_=+[]{}|;:,.<>?~"
  min_lower        = 1
  min_upper        = 1
  min_numeric      = 1
  min_special      = 1
}

resource "aws_secretsmanager_secret" "admin" {
  name        = "${local.prefix}-redshift-admin"
  description = "Admin credentials for the ${local.prefix} Redshift Serverless namespace"
  kms_key_id  = var.kms_key_arn

  tags = merge(local.tags, {
    Name = "${local.prefix}-redshift-admin"
  })
}

resource "aws_secretsmanager_secret_version" "admin" {
  secret_id = aws_secretsmanager_secret.admin.id
  secret_string = jsonencode({
    username = var.admin_username
    password = random_password.admin.result
    engine   = "redshift"
    port     = 5439
    dbname   = var.database_name
  })
}

# -----------------------------------------------------------------------------
# Namespace
# -----------------------------------------------------------------------------
resource "aws_redshiftserverless_namespace" "this" {
  namespace_name      = "${local.prefix}-ns"
  db_name             = var.database_name
  admin_username      = var.admin_username
  admin_user_password = random_password.admin.result

  iam_roles            = var.iam_role_arns
  default_iam_role_arn = var.iam_role_arns[0]
  kms_key_id           = var.kms_key_arn

  log_exports = ["userlog", "connectionlog", "useractivitylog"]

  tags = merge(local.tags, {
    Name = "${local.prefix}-ns"
  })
}

# -----------------------------------------------------------------------------
# Workgroup
#
# max_capacity is supported by the AWS provider 5.x series (5.70 and later).
# Enhanced VPC routing forces COPY/UNLOAD traffic through the VPC, so the
# private subnets need a route to S3 (gateway endpoint or NAT gateway).
# -----------------------------------------------------------------------------
resource "aws_redshiftserverless_workgroup" "this" {
  workgroup_name       = "${local.prefix}-wg"
  namespace_name       = aws_redshiftserverless_namespace.this.namespace_name
  base_capacity        = var.base_capacity
  max_capacity         = var.max_capacity
  publicly_accessible  = var.publicly_accessible
  subnet_ids           = var.subnet_ids
  security_group_ids   = var.security_group_ids
  enhanced_vpc_routing = true

  config_parameter {
    parameter_key   = "require_ssl"
    parameter_value = "true"
  }

  config_parameter {
    parameter_key   = "enable_user_activity_logging"
    parameter_value = "true"
  }

  config_parameter {
    parameter_key   = "max_query_execution_time"
    parameter_value = "900"
  }

  config_parameter {
    parameter_key   = "auto_mv"
    parameter_value = "true"
  }

  config_parameter {
    parameter_key   = "search_path"
    parameter_value = "analytics"
  }

  tags = merge(local.tags, {
    Name = "${local.prefix}-wg"
  })

  lifecycle {
    precondition {
      condition     = var.max_capacity >= var.base_capacity
      error_message = "max_capacity must be greater than or equal to base_capacity."
    }
  }
}

# -----------------------------------------------------------------------------
# Monthly usage limit
#
# UsageLimitUsageType: ServerlessCompute, expressed as "serverless-compute" in
# the AWS API. The default breach action is "log"; the limit is a cost alarm,
# not a hard stop. Change breach_action to "deactivate" if queries must stop
# when the limit is reached.
# -----------------------------------------------------------------------------
resource "aws_redshiftserverless_usage_limit" "monthly" {
  resource_arn = aws_redshiftserverless_workgroup.this.arn
  usage_type   = "serverless-compute"
  amount       = var.monthly_rpu_limit
  period       = "monthly"
}
