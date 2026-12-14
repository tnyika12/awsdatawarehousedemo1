locals {
  name_prefix = "${var.project}-${var.environment}"

  common_tags = merge(
    {
      Owner      = "data-platform"
      CostCenter = "analytics"
    },
    var.tags,
    {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
    },
  )

  # Arguments applied to every job. Callers can override any of them through
  # the job's default_arguments map.
  default_job_arguments = {
    "--job-language"                     = "python"
    "--enable-glue-datacatalog"          = "true"
    "--enable-metrics"                   = "true"
    "--enable-continuous-cloudwatch-log" = "true"
    "--enable-continuous-log-filter"     = "true"
    "--job-bookmark-option"              = "job-bookmark-enable"
    "--TempDir"                          = "s3://${var.artifacts_bucket_name}/tmp/"
  }
}

# -----------------------------------------------------------------------------
# Glue Data Catalog databases.
# -----------------------------------------------------------------------------

resource "aws_glue_catalog_database" "this" {
  for_each = toset(var.databases)

  name        = each.value
  description = "Nexus ${var.environment} Glue database managed by Terraform."

  tags = merge(local.common_tags, {
    Name = each.value
  })
}

# -----------------------------------------------------------------------------
# Security configuration shared by jobs and crawlers.
# -----------------------------------------------------------------------------

resource "aws_glue_security_configuration" "this" {
  name = "${local.name_prefix}-glue-security-config"

  encryption_configuration {
    cloudwatch_encryption {
      cloudwatch_encryption_mode = "SSE-KMS"
      kms_key_arn                = var.kms_key_arn
    }

    job_bookmarks_encryption {
      job_bookmarks_encryption_mode = "CSE-KMS"
      kms_key_arn                   = var.kms_key_arn
    }

    s3_encryption {
      kms_key_arn        = var.kms_key_arn
      s3_encryption_mode = "SSE-KMS"
    }
  }
}

# -----------------------------------------------------------------------------
# Glue 4.0 Python 3 jobs.
# -----------------------------------------------------------------------------

resource "aws_glue_job" "this" {
  for_each = var.jobs

  name                   = "${local.name_prefix}-${replace(each.key, "_", "-")}"
  description            = each.value.description
  role_arn               = var.glue_role_arn
  glue_version           = "4.0"
  worker_type            = each.value.worker_type
  number_of_workers      = each.value.number_of_workers
  timeout                = each.value.timeout
  max_retries            = each.value.max_retries
  security_configuration = aws_glue_security_configuration.this.name

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${var.artifacts_bucket_name}/glue/${each.value.script}"
  }

  default_arguments = merge(local.default_job_arguments, each.value.default_arguments)

  execution_property {
    max_concurrent_runs = 1
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-${replace(each.key, "_", "-")}"
  })
}

# -----------------------------------------------------------------------------
# Gold Iceberg crawlers.
#
# Iceberg tables keep their metadata under <table>/metadata/. The default
# traversal depth of 3 finds gold/<domain>/<table>/metadata when s3_path points
# at the Gold prefix; lower it when each crawler targets a single table root.
# -----------------------------------------------------------------------------

resource "aws_glue_crawler" "this" {
  for_each = var.crawlers

  name                   = "${local.name_prefix}-${replace(each.key, "_", "-")}"
  description            = "Gold Iceberg crawler for ${each.key} managed by Terraform."
  role                   = each.value.role_arn != "" ? each.value.role_arn : var.glue_role_arn
  database_name          = each.value.database_name
  table_prefix           = each.value.table_prefix != "" ? each.value.table_prefix : null
  schedule               = each.value.schedule
  security_configuration = aws_glue_security_configuration.this.name

  iceberg_target {
    paths                   = [each.value.s3_path != "" ? each.value.s3_path : "s3://${var.lake_bucket_name}/gold/"]
    maximum_traversal_depth = each.value.maximum_traversal_depth
  }

  schema_change_policy {
    update_behavior = "UPDATE_IN_DATABASE"
    delete_behavior = "LOG"
  }

  recrawl_policy {
    recrawl_behavior = "CRAWL_EVERYTHING"
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-${replace(each.key, "_", "-")}"
  })

  depends_on = [aws_glue_catalog_database.this]
}
