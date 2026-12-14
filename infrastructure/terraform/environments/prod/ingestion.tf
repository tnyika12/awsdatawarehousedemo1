# =============================================================================
# Ingestion and medallion orchestration
#
# S3 ObjectCreated notifications for Bronze CSV/NDJSON objects fan in to the
# encrypted ingestion queue. The queue decouples uploads from Lambda, gives
# transient failures five retries, and routes exhausted messages to the DLQ.
# The ingestion Lambda validates the object, writes a manifest and ledger item,
# and starts one Step Functions execution per batch.
# =============================================================================

locals {
  state_machine_definition = replace(
    replace(
      replace(
        replace(
          replace(
            file("${path.module}/../../../../data-engineering/orchestration/state_machines/medallion_pipeline.asl.json"),
            "__BRONZE_TO_SILVER_JOB__",
            module.glue.job_names["bronze_to_silver"],
          ),
          "__DATA_QUALITY_JOB__",
          module.glue.job_names["data_quality"],
        ),
        "__SILVER_TO_GOLD_JOB__",
        module.glue.job_names["silver_to_gold"],
      ),
      "__ICEBERG_MAINTENANCE_JOB__",
      module.glue.job_names["iceberg_maintenance"],
    ),
    "__WAREHOUSE_LOAD_JOB__",
    module.glue.job_names["warehouse_load"],
  )

  state_machine_definition_with_alerts = replace(
    local.state_machine_definition,
    "__ALERT_TOPIC_ARN__",
    module.cloudwatch.alarm_topic_arn,
  )

  lambda_functions = {
    ingestion = {
      description     = "Validate Bronze objects, write manifests and idempotency records, and start the medallion workflow."
      runtime         = "python3.12"
      handler         = "handler.lambda_handler"
      s3_bucket       = module.s3.artifacts_bucket_name
      s3_key          = var.lambda_ingestion_artifact_key
      memory_size     = 1024
      timeout         = 300
      role_arn        = module.iam.role_arns["ingest_lambda"]
      dead_letter_arn = module.sqs.dlq_arns["ingestion"]
      environment = {
        STATE_MACHINE_ARN       = module.step_functions.state_machine_arns["medallion"]
        LEDGER_TABLE_NAME       = module.dynamodb.table_names["ingestion_ledger"]
        DLQ_URL                 = module.sqs.dlq_urls["ingestion"]
        LAKE_BUCKET             = module.s3.lake_bucket_name
        LOG_LEVEL               = "INFO"
        POWERTOOLS_SERVICE_NAME = "nexus-ingestion"
      }
    }
  }

  state_machines = {
    medallion = {
      definition             = local.state_machine_definition_with_alerts
      role_arn               = module.iam.role_arns["sfn"]
      type                   = "STANDARD"
      logging_level          = "ERROR"
      include_execution_data = false
      tracing_enabled        = true
    }
  }

  # No scheduled rules yet: S3 uploads start the workflow. Keeping the map here
  # makes adding the nightly reconciliation or AI index refresh rule a one-line
  # change without touching the module interface.
  eventbridge_rules = {}
}

resource "aws_s3_bucket_notification" "bronze_objects" {
  bucket = module.s3.lake_bucket_name

  queue {
    id            = "bronze-csv"
    queue_arn     = module.sqs.queue_arns["ingestion"]
    events        = ["s3:ObjectCreated:*"]
    filter_prefix = "bronze/"
    filter_suffix = ".csv"
  }

  queue {
    id            = "bronze-ndjson"
    queue_arn     = module.sqs.queue_arns["ingestion"]
    events        = ["s3:ObjectCreated:*"]
    filter_prefix = "bronze/"
    filter_suffix = ".ndjson"
  }

  depends_on = [module.sqs]
}

resource "aws_lambda_event_source_mapping" "ingestion" {
  event_source_arn                   = module.sqs.queue_arns["ingestion"]
  function_name                      = module.lambda.function_arns["ingestion"]
  batch_size                         = 10
  maximum_batching_window_in_seconds = 5
  function_response_types            = ["ReportBatchItemFailures"]
  enabled                            = true
}
