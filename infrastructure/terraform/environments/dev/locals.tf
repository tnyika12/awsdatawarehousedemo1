locals {
  name_prefix = "${var.project}-${var.environment}"
  account_id  = data.aws_caller_identity.current.account_id
  region      = data.aws_region.current.name
  azs         = length(var.availability_zones) > 0 ? var.availability_zones : slice(data.aws_availability_zones.available.names, 0, 3)

  tags = {
    Project     = var.project
    Environment = var.environment
    Owner       = "data-platform"
    CostCenter  = "analytics"
    ManagedBy   = "terraform"
  }

  kms_keys = {
    lake = {
      description        = "Nexus ${var.environment} S3 data lake encryption"
      service_principals = ["s3.amazonaws.com", "aoss.amazonaws.com", "logging.s3.amazonaws.com", "cloudtrail.amazonaws.com"]
    }
    redshift = {
      description        = "Nexus ${var.environment} Redshift Serverless encryption"
      service_principals = ["redshift.amazonaws.com"]
    }
    glue = {
      description        = "Nexus ${var.environment} Glue job encryption"
      service_principals = ["glue.amazonaws.com"]
    }
    dynamodb = {
      description        = "Nexus ${var.environment} DynamoDB encryption"
      service_principals = ["dynamodb.amazonaws.com"]
    }
    sqs = {
      description        = "Nexus ${var.environment} SQS encryption"
      service_principals = ["sqs.amazonaws.com"]
    }
    logs = {
      description        = "Nexus ${var.environment} CloudWatch Logs encryption"
      service_principals = ["logs.amazonaws.com"]
    }
    secrets = {
      description        = "Nexus ${var.environment} Secrets Manager encryption"
      service_principals = ["secretsmanager.amazonaws.com"]
    }
    bedrock = {
      description        = "Nexus ${var.environment} Bedrock encryption"
      service_principals = ["bedrock.amazonaws.com"]
    }
  }

  dynamodb_tables = {
    ingestion_ledger = {
      hash_key               = "idempotency_key"
      ttl_attribute          = "expires_at"
      point_in_time_recovery = true
    }
    pipeline_runs = {
      hash_key               = "pipeline_name"
      range_key              = "run_id"
      ttl_attribute          = ""
      point_in_time_recovery = true
    }
    dq_results = {
      hash_key               = "entity"
      range_key              = "batch_id"
      ttl_attribute          = "expires_at"
      point_in_time_recovery = true
    }
    ai_audit = {
      hash_key               = "request_id"
      range_key              = ""
      ttl_attribute          = "expires_at"
      point_in_time_recovery = true
    }
    app_metadata = {
      hash_key               = "pk"
      range_key              = "sk"
      ttl_attribute          = ""
      point_in_time_recovery = false
    }
  }

  sqs_queues = {
    ingestion = {
      visibility_timeout_seconds = 300
      message_retention_seconds  = 1209600
      max_receive_count          = 5
      create_dlq                 = true
    }
    pipeline_events = {
      visibility_timeout_seconds = 600
      message_retention_seconds  = 1209600
      max_receive_count          = 3
      create_dlq                 = true
    }
    ai_jobs = {
      visibility_timeout_seconds = 900
      message_retention_seconds  = 86400
      max_receive_count          = 2
      create_dlq                 = true
    }
  }

  glue_databases = [
    "nexus_${var.environment}_lake",
    "nexus_${var.environment}_analytics",
  ]

  common_job_arguments = {
    "--ENV"                = var.environment
    "--BRONZE_BUCKET"      = module.s3.lake_bucket_name
    "--SILVER_BUCKET"      = module.s3.lake_bucket_name
    "--GOLD_BUCKET"        = module.s3.lake_bucket_name
    "--GLUE_DATABASE"      = "nexus_${var.environment}_lake"
    "--ANALYTICS_DATABASE" = "nexus_${var.environment}_analytics"
    "--extra-py-files"     = "s3://${module.s3.artifacts_bucket_name}/glue/nexus_glue_common.zip"
  }

  glue_jobs = {
    bronze_to_silver = {
      script            = "bronze_to_silver.py"
      worker_type       = "G.1X"
      number_of_workers = 2
      timeout           = 30
      max_retries       = 1
      default_arguments = merge(local.common_job_arguments, {})
    }
    data_quality = {
      script            = "data_quality.py"
      worker_type       = "G.1X"
      number_of_workers = 2
      timeout           = 20
      max_retries       = 0
      default_arguments = merge(local.common_job_arguments, { "--RULES_PATH" = "rules" })
    }
    silver_to_gold = {
      script            = "silver_to_gold.py"
      worker_type       = "G.1X"
      number_of_workers = 2
      timeout           = 45
      max_retries       = 1
      default_arguments = merge(local.common_job_arguments, {})
    }
    iceberg_maintenance = {
      script            = "iceberg_maintenance.py"
      worker_type       = "G.1X"
      number_of_workers = 2
      timeout           = 30
      max_retries       = 0
      default_arguments = merge(local.common_job_arguments, {})
    }
    warehouse_load = {
      script            = "warehouse_load.py"
      worker_type       = "G.1X"
      number_of_workers = 2
      timeout           = 20
      max_retries       = 1
      default_arguments = merge(local.common_job_arguments, {
        "--WORKGROUP"    = "${local.name_prefix}-wg"
        "--DATABASE"     = "analytics"
        "--SECRET_ARN"   = module.redshift.admin_secret_arn
        "--GOLD_BUCKET"  = module.s3.lake_bucket_name
        "--IAM_ROLE_ARN" = module.iam.role_arns["redshift"]
      })
    }
  }

  log_groups = {
    glue = {
      name           = "/aws-glue/jobs/${local.name_prefix}"
      retention_days = var.log_retention_days
    }
    api = {
      name           = "/nexus/${var.environment}/api"
      retention_days = var.log_retention_days
    }
    ai = {
      name           = "/nexus/${var.environment}/ai"
      retention_days = var.log_retention_days
    }
    redshift = {
      name           = "/aws/redshiftserverless/${local.name_prefix}"
      retention_days = var.log_retention_days
    }
  }

  alarms = {
    ingestion_dlq_depth = {
      namespace           = "AWS/SQS"
      metric_name         = "ApproximateNumberOfMessagesVisible"
      dimensions          = { QueueName = "${local.name_prefix}-ingestion-dlq" }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 0
      evaluation_periods  = 1
      period              = 300
      statistic           = "Maximum"
      description         = "Ingestion DLQ contains failed messages."
    }
    pipeline_dlq_depth = {
      namespace           = "AWS/SQS"
      metric_name         = "ApproximateNumberOfMessagesVisible"
      dimensions          = { QueueName = "${local.name_prefix}-pipeline-events-dlq" }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 0
      evaluation_periods  = 1
      period              = 300
      statistic           = "Maximum"
      description         = "Pipeline event DLQ contains failed messages."
    }
    ingestion_lambda_errors = {
      namespace           = "AWS/Lambda"
      metric_name         = "Errors"
      dimensions          = { FunctionName = "${local.name_prefix}-ingestion" }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 2
      evaluation_periods  = 1
      period              = 300
      statistic           = "Sum"
      description         = "Ingestion Lambda is returning errors; check the DLQ and CloudWatch logs."
    }
    pipeline_failures = {
      namespace           = "AWS/States"
      metric_name         = "ExecutionsFailed"
      dimensions          = { StateMachineArn = "arn:aws:states:${local.region}:${local.account_id}:stateMachine:${local.name_prefix}-medallion" }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 0
      evaluation_periods  = 1
      period              = 300
      statistic           = "Sum"
      description         = "Medallion state machine has failed executions."
    }
    glue_failed_tasks = {
      namespace           = "Glue"
      metric_name         = "glue.driver.aggregate.numFailedTasks"
      dimensions          = { JobName = "${local.name_prefix}-bronze-to-silver" }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 0
      evaluation_periods  = 1
      period              = 300
      statistic           = "Sum"
      description         = "Bronze-to-Silver Glue job reported failed Spark tasks."
    }
    redshift_query_duration = {
      namespace           = "AWS/Redshift-Serverless"
      metric_name         = "QueryDuration"
      dimensions          = { Workgroup = "${local.name_prefix}-wg" }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 30000000
      evaluation_periods  = 3
      period              = 300
      statistic           = "Average"
      description         = "Average Redshift Serverless query duration exceeded 30 seconds for 15 minutes."
    }
    api_5xx_errors = {
      namespace           = "Nexus/API"
      metric_name         = "ErrorCount"
      dimensions          = { Environment = var.environment }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 1
      evaluation_periods  = 1
      period              = 300
      statistic           = "Sum"
      description         = "Nexus API emitted 5xx responses in the last five minutes."
    }
    api_latency = {
      namespace           = "Nexus/API"
      metric_name         = "LatencyMs"
      dimensions          = { Environment = var.environment }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 2000
      evaluation_periods  = 3
      period              = 300
      statistic           = "Average"
      description         = "Nexus API average latency exceeded two seconds for 15 minutes."
    }
    ai_errors = {
      namespace           = "Nexus/AI"
      metric_name         = "AIErrors"
      dimensions          = { Service = "nexus-ai" }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 1
      evaluation_periods  = 1
      period              = 300
      statistic           = "Sum"
      description         = "AI requests are failing; check Bedrock access, guardrails, and token quotas."
    }
    ai_latency = {
      namespace           = "Nexus/AI"
      metric_name         = "AILatencyMs"
      dimensions          = { Service = "nexus-ai" }
      comparison_operator = "GreaterThanThreshold"
      threshold           = 15000
      evaluation_periods  = 3
      period              = 300
      statistic           = "Average"
      description         = "AI response latency exceeded 15 seconds for 15 minutes."
    }
    dq_critical_failures = {
      namespace           = "Nexus/DataQuality"
      metric_name         = "CriticalFailures"
      dimensions          = {}
      comparison_operator = "GreaterThanThreshold"
      threshold           = 0
      evaluation_periods  = 1
      period              = 300
      statistic           = "Sum"
      description         = "At least one critical data-quality rule failed; downstream Gold loads may be unsafe."
    }
  }

  bedrock_guardrail = {
    name                      = "${local.name_prefix}-guardrail"
    blocked_input_messaging   = "This request is outside the approved analytics scope. Please rephrase your data question."
    blocked_outputs_messaging = "The response was blocked by the analytics guardrail. Please try a narrower question."
    content_filters = [
      { type = "HATE", input_strength = "HIGH", output_strength = "HIGH" },
      { type = "INSULTS", input_strength = "HIGH", output_strength = "HIGH" },
      { type = "SEXUAL", input_strength = "HIGH", output_strength = "HIGH" },
      { type = "VIOLENCE", input_strength = "HIGH", output_strength = "HIGH" },
      { type = "MISCONDUCT", input_strength = "HIGH", output_strength = "HIGH" },
    ]
    pii_entities = [
      { type = "EMAIL", action = "ANONYMIZE" },
      { type = "PHONE", action = "ANONYMIZE" },
      { type = "US_SOCIAL_SECURITY_NUMBER", action = "BLOCK" },
      { type = "CREDIT_DEBIT_CARD_NUMBER", action = "BLOCK" },
    ]
    denied_topics = [
      {
        name       = "financial-advice"
        definition = "Personalized investment, tax, or financial advice"
        examples   = ["Should I buy this stock?", "How can I avoid paying taxes?"]
      },
      {
        name       = "medical-advice"
        definition = "Medical diagnosis or treatment recommendations"
        examples   = ["What medication should I take?", "Diagnose my symptoms."]
      },
    ]
  }
}
