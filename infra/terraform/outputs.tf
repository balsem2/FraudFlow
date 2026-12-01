output "inference_ecr_repository_url" {
  description = "ECR URL for the SageMaker inference image."
  value       = aws_ecr_repository.inference.repository_url
}

output "dashboard_ecr_repository_url" {
  description = "ECR URL for the Streamlit dashboard image."
  value       = aws_ecr_repository.dashboard.repository_url
}

output "model_artifacts_bucket" {
  description = "Private S3 bucket for SageMaker model artifacts."
  value       = aws_s3_bucket.model_artifacts.bucket
}

output "model_artifact_s3_uri" {
  description = "S3 URI to which Terraform uploads the packaged model artifact."
  value       = "s3://${aws_s3_bucket.model_artifacts.bucket}/${aws_s3_object.model_artifact.key}"
}

output "transaction_queue_url" {
  description = "SQS URL used by the BankSim transaction producer."
  value       = aws_sqs_queue.transactions.url
}

output "transaction_queue_name" {
  description = "SQS queue used by the detection Lambda."
  value       = aws_sqs_queue.transactions.name
}

output "sagemaker_endpoint_name" {
  description = "Configured endpoint name; endpoint creation is opt-in."
  value       = var.sagemaker_endpoint_name
}

output "dashboard_service_name" {
  description = "ECS service name when enabled; the task public IP is dynamic and should be checked in ECS."
  value       = var.enable_dashboard_service ? aws_ecs_service.dashboard[0].name : "ECS dashboard disabled"
}

output "github_dashboard_deploy_role_arn" {
  description = "Least-privilege OIDC role for the manual GitHub Actions dashboard deployment workflow."
  value       = aws_iam_role.github_dashboard_deploy.arn
}

output "aws_region" {
  description = "AWS region used by this Terraform configuration."
  value       = var.aws_region
}
