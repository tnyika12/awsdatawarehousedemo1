data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

locals {
  prefix     = "${var.project}-${var.environment}"
  account_id = data.aws_caller_identity.current.account_id
  region     = data.aws_region.current.name
  # The environment roots already include the account ID in domain_prefix
  # (nexus-dev-<account>), which keeps the Cognito prefix globally unique.
  domain_name = var.domain_prefix

  issuer   = "https://cognito-idp.${local.region}.amazonaws.com/${aws_cognito_user_pool.this.id}"
  jwks_uri = "${local.issuer}/.well-known/jwks.json"

  hosted_domain = "${aws_cognito_user_pool_domain.this.domain}.auth.${local.region}.amazoncognito.com"

  groups = {
    admins = {
      precedence  = 1
      description = "Platform administrators with full application access."
    }
    engineers = {
      precedence  = 2
      description = "Data engineers who manage pipelines and warehouse objects."
    }
    analysts = {
      precedence  = 3
      description = "Business analysts with read-only analytics access."
    }
  }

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
# User pool
#
# Email is the sign-in identifier and the only recovery channel. The Plus
# feature tier is required for advanced security (threat protection) in AUDIT
# mode; AUDIT records risk events without automatically blocking users.
# -----------------------------------------------------------------------------
resource "aws_cognito_user_pool" "this" {
  name                     = "${local.prefix}-users"
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]
  mfa_configuration        = var.mfa_configuration
  user_pool_tier           = "PLUS"
  deletion_protection      = var.deletion_protection ? "ACTIVE" : "INACTIVE"

  username_configuration {
    case_sensitive = false
  }

  password_policy {
    minimum_length                   = 12
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = true
    temporary_password_validity_days = 7
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  admin_create_user_config {
    allow_admin_create_user_only = false
  }

  user_pool_add_ons {
    advanced_security_mode = "AUDIT"
  }

  dynamic "software_token_mfa_configuration" {
    for_each = var.mfa_configuration == "OFF" ? [] : [1]

    content {
      enabled = true
    }
  }

  email_configuration {
    email_sending_account = "COGNITO_DEFAULT"
  }

  verification_message_template {
    default_email_option = "CONFIRM_WITH_CODE"
  }

  tags = merge(local.tags, {
    Name = "${local.prefix}-users"
  })
}

# The Cognito prefix domain follows the repository convention
# <prefix>-<account_id>. Cognito requires the prefix to be unique in the region.
resource "aws_cognito_user_pool_domain" "this" {
  domain       = local.domain_name
  user_pool_id = aws_cognito_user_pool.this.id

  lifecycle {
    precondition {
      condition     = length(local.domain_name) <= 63
      error_message = "The Cognito domain prefix plus the account ID must be 63 characters or fewer."
    }
  }
}

# -----------------------------------------------------------------------------
# SPA app client
#
# Public client (no secret) using the OAuth 2.0 authorization code flow. The
# React application exchanges the code at the token endpoint; refresh tokens are
# valid for 30 days and are revoked on sign-out.
# -----------------------------------------------------------------------------
resource "aws_cognito_user_pool_client" "spa" {
  name         = "${local.prefix}-spa"
  user_pool_id = aws_cognito_user_pool.this.id

  generate_secret                      = false
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile"]
  callback_urls                        = var.callback_urls
  logout_urls                          = var.logout_urls
  supported_identity_providers         = ["COGNITO"]

  explicit_auth_flows           = ["ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
  prevent_user_existence_errors = "ENABLED"
  enable_token_revocation       = true
  auth_session_validity         = 3

  access_token_validity  = 60
  id_token_validity      = 60
  refresh_token_validity = 30

  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "days"
  }
}

# -----------------------------------------------------------------------------
# Authorization groups
#
# Lower precedence numbers win when a user belongs to more than one group.
# -----------------------------------------------------------------------------
resource "aws_cognito_user_group" "this" {
  for_each = local.groups

  name         = each.key
  user_pool_id = aws_cognito_user_pool.this.id
  description  = each.value.description
  precedence   = each.value.precedence
}
