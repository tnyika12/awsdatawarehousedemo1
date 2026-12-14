"""Build and register the Nexus SageMaker training pipeline.

The pipeline trains all three models in parallel, evaluates them with a
Processing job, and registers only models that pass promotion thresholds. It is
defined as a plain SageMaker Pipeline JSON document so it can be reviewed in
pull requests and validated in CI without the SageMaker SDK.

Usage::

    python -m ml.pipelines.build_pipeline --output pipeline.json
    python -m ml.pipelines.build_pipeline --upsert   # requires AWS credentials
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

MODELS = {
    "revenue_forecast": {
        "script": "train_revenue_forecast.py",
        "input": "revenue_weekly.csv",
        "instance": "ml.m5.large",
    },
    "anomaly_detector": {
        "script": "train_anomaly.py",
        "input": "daily_metrics.csv",
        "instance": "ml.m5.large",
    },
    "customer_segmentation": {
        "script": "train_segmentation.py",
        "input": "customer_rfm.csv",
        "instance": "ml.m5.large",
    },
}

SKLEARN_IMAGE = (
    "683313688378.dkr.ecr.us-east-1.amazonaws.com/sagemaker-scikit-learn:1.2-1-cpu-py3"
)


def _parameters() -> list[dict[str, Any]]:
    return [
        {"Name": "Environment", "Type": "String", "DefaultValue": "dev"},
        {"Name": "TrainingDataUri", "Type": "String"},
        {"Name": "ArtifactsBucket", "Type": "String"},
        {"Name": "ModelPackageGroup", "Type": "String", "DefaultValue": "nexus-models"},
        {"Name": "MapeThreshold", "Type": "Float", "DefaultValue": 25.0},
        {"Name": "SilhouetteThreshold", "Type": "Float", "DefaultValue": 0.15},
    ]


def _training_step(model: str, config: dict[str, str]) -> dict[str, Any]:
    return {
        "Name": f"Train{model.replace('_', ' ').title().replace(' ', '')}",
        "Type": "Training",
        "Arguments": {
            "AlgorithmSpecification": {
                "TrainingImage": SKLEARN_IMAGE,
                "TrainingInputMode": "File",
            },
            "RoleArn": "{{execution_role}}",
            "InputDataConfig": [
                {
                    "ChannelName": "train",
                    "DataSource": {
                        "S3DataSource": {
                            "S3DataType": "S3Prefix",
                            "S3Uri": f"{{{{parameters.TrainingDataUri}}}}/{config['input']}",
                            "S3DataDistributionType": "FullyReplicated",
                        }
                    },
                }
            ],
            "OutputDataConfig": {
                "S3OutputPath": "{{parameters.ArtifactsBucket}}/sagemaker/models"
            },
            "ResourceConfig": {
                "InstanceType": config["instance"],
                "InstanceCount": 1,
                "VolumeSizeInGB": 30,
            },
            "StoppingCondition": {"MaxRuntimeInSeconds": 3600},
            "HyperParameters": {"sagemaker_program": config["script"], "sagemaker_submit_directory": "{{code_uri}}"},
        },
        "DependsOn": [],
    }


def build_pipeline_definition(
    *,
    role_arn: str = "arn:aws:iam::000000000000:role/nexus-sagemaker",
    code_s3_uri: str = "s3://nexus-artifacts/ml/code/sourcedir.tar.gz",
) -> dict[str, Any]:
    """Return a PipelineDefinition JSON document (not yet registered)."""
    steps = []
    for model, config in MODELS.items():
        step = _training_step(model, config)
        step["Arguments"]["RoleArn"] = role_arn
        step["Arguments"]["HyperParameters"]["sagemaker_submit_directory"] = code_s3_uri
        steps.append(step)
    steps.append(
        {
            "Name": "EvaluateModels",
            "Type": "Processing",
            "Arguments": {
                "ProcessingResources": {
                    "ClusterConfig": {
                        "InstanceType": "ml.m5.large",
                        "InstanceCount": 1,
                        "VolumeSizeInGB": 30,
                    }
                },
                "AppSpecification": {
                    "ImageUri": SKLEARN_IMAGE,
                    "ContainerEntrypoint": ["python3", "/opt/ml/processing/code/evaluate_models.py"],
                },
                "RoleArn": role_arn,
                "ProcessingInputs": [
                    {
                        "InputName": "code",
                        "AppManaged": False,
                        "S3Input": {"S3Uri": code_s3_uri, "LocalPath": "/opt/ml/processing/code"},
                    },
                    {
                        "InputName": "models",
                        "AppManaged": False,
                        "S3Input": {
                            "S3Uri": "{{parameters.ArtifactsBucket}}/sagemaker/models",
                            "LocalPath": "/opt/ml/processing/models",
                        },
                    },
                ],
                "ProcessingOutputConfig": {
                    "Outputs": [
                        {
                            "OutputName": "evaluation",
                            "S3Output": {
                                "S3Uri": "{{parameters.ArtifactsBucket}}/sagemaker/evaluation",
                                "LocalPath": "/opt/ml/processing/evaluation",
                            },
                        }
                    ]
                },
            },
            "DependsOn": [step["Name"] for step in steps],
        }
    )
    steps.append(
        {
            "Name": "CheckPromotionThresholds",
            "Type": "Condition",
            "Arguments": {
                "Conditions": [
                    {
                        "ConditionType": "LessThanOrEqualTo",
                        "LeftValue": "{{steps.EvaluateModels.Outputs.evaluation_mape}}",
                        "RightValue": "{{parameters.MapeThreshold}}",
                    }
                ]
            },
            "IfSteps": ["RegisterRevenueModel"],
            "ElseSteps": [],
        }
    )
    steps.append(
        {
            "Name": "RegisterRevenueModel",
            "Type": "RegisterModel",
            "Arguments": {
                "ModelPackageGroupName": "{{parameters.ModelPackageGroup}}",
                "ModelMetrics": {
                    "ModelQuality": {
                        "Statistics": {
                            "Content": "{{steps.EvaluateModels.Outputs.evaluation_report}}",
                            "ContentType": "application/json",
                        }
                    }
                },
                "InferenceSpecification": {
                    "Containers": [
                        {
                            "Image": SKLEARN_IMAGE,
                            "ModelDataUrl": "{{steps.TrainRevenueForecast.Outputs.ModelArtifacts.S3ModelArtifacts}}",
                        }
                    ],
                    "SupportedContentTypes": ["application/json"],
                    "SupportedResponseMIMETypes": ["application/json"],
                },
            },
            "DependsOn": ["CheckPromotionThresholds"],
        }
    )
    return {"Version": "2020-12-01", "Parameters": _parameters(), "Steps": steps}


def upsert_pipeline(definition: dict[str, Any], *, pipeline_name: str, role_arn: str) -> dict[str, Any]:
    """Create or update the pipeline with boto3 (live AWS only)."""
    import boto3

    client = boto3.client("sagemaker")
    payload = {
        "PipelineName": pipeline_name,
        "PipelineDefinition": json.dumps(definition),
        "RoleArn": role_arn,
    }
    try:
        return client.create_pipeline(**payload)
    except client.exceptions.ClientError as error:
        if error.response.get("Error", {}).get("Code") != "ValidationException":
            raise
        return client.update_pipeline(**payload)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Nexus SageMaker pipeline definition")
    parser.add_argument("--output", default="ml/pipelines/nexus_training_pipeline.json")
    parser.add_argument("--role-arn", default="arn:aws:iam::000000000000:role/nexus-sagemaker")
    parser.add_argument("--code-uri", default="s3://nexus-artifacts/ml/code/sourcedir.tar.gz")
    parser.add_argument("--pipeline-name", default="nexus-model-training")
    parser.add_argument("--upsert", action="store_true")
    args = parser.parse_args()
    definition = build_pipeline_definition(role_arn=args.role_arn, code_s3_uri=args.code_uri)
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(definition, indent=2), encoding="utf-8")
    print(f"Wrote pipeline definition to {target}")
    if args.upsert:
        result = upsert_pipeline(definition, pipeline_name=args.pipeline_name, role_arn=args.role_arn)
        print(json.dumps({"pipeline_arn": result.get("PipelineArn")}, indent=2))


if __name__ == "__main__":
    main()
