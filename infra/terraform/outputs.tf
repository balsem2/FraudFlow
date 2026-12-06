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

output "investigation_scenarios_s3_uri" {
  description = "S3 URI of the sanitized synthetic investigation scenarios when enabled."
  value = var.enable_synthetic_investigation_scenarios ? (
    "s3://${aws_s3_object.investigation_scenarios[0].bucket}/${aws_s3_object.investigation_scenarios[0].key}"
  ) : "Synthetic investigation scenarios disabled"
}

output "dlq_alerts_topic_arn" {
  description = "SNS topic receiving CloudWatch notifications for both dead-letter queues."
  value       = aws_sns_topic.dlq_alerts.arn
}

output "sagemaker_endpoint_name" {
  description = "Configured endpoint name; endpoint creation is opt-in."
  value       = var.sagemaker_endpoint_name
}

output "dashboard_service_name" {
  description = "ECS service name when enabled."
  value       = var.enable_dashboard_service ? aws_ecs_service.dashboard[0].name : "ECS dashboard disabled"
}

output "dashboard_url" {
  description = "HTTPS CloudFront URL for the dashboard; access is disabled until explicitly published."
  value       = var.enable_dashboard_service && var.publish_dashboard ? "https://${aws_cloudfront_distribution.dashboard[0].domain_name}" : "Dashboard not published"
}

output "dashboard_cognito_user_pool_id" {
  description = "Cognito user pool ID for invited dashboard users."
  value       = var.enable_dashboard_service ? aws_cognito_user_pool.dashboard[0].id : "Dashboard service disabled"
}

output "dashboard_cognito_client_id" {
  description = "Public OIDC client ID for the Streamlit dashboard."
  value       = var.enable_dashboard_service ? aws_cognito_user_pool_client.dashboard[0].id : "Dashboard service disabled"
}

output "dashboard_auth_client_secret_arn" {
  description = "Secrets Manager container for the Cognito OIDC client secret; populate it before enabling login."
  value       = var.enable_dashboard_service ? aws_secretsmanager_secret.dashboard_auth_client_secret[0].arn : "Dashboard service disabled"
}

output "dashboard_auth_cookie_secret_arn" {
  description = "Secrets Manager container for the Streamlit cookie secret; populate it before enabling login."
  value       = var.enable_dashboard_service ? aws_secretsmanager_secret.dashboard_auth_cookie_secret[0].arn : "Dashboard service disabled"
}

output "github_dashboard_deploy_role_arn" {
  description = "Least-privilege OIDC role for the manual GitHub Actions dashboard deployment workflow."
  value       = aws_iam_role.github_dashboard_deploy.arn
}

output "aws_region" {
  description = "AWS region used by this Terraform configuration."
  value       = var.aws_region
}
