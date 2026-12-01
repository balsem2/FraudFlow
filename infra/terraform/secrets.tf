# Manage only the secret container. The API key is populated separately using
# scripts/set_groq_secret.py and must never enter Terraform inputs or state.
resource "aws_secretsmanager_secret" "groq" {
  count                   = var.investigation_llm_mode == "groq" ? 1 : 0
  name                    = "${var.project_name}/groq-api-key"
  description             = "Groq API key for the alert investigation Lambda"
  recovery_window_in_days = 7
  tags                    = local.common_tags
}

resource "aws_iam_role_policy" "investigation_groq_secret" {
  count = var.investigation_llm_mode == "groq" ? 1 : 0
  name  = "${var.project_name}-investigation-groq-secret"
  role  = aws_iam_role.lambda_investigation.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = [aws_secretsmanager_secret.groq[0].arn]
    }]
  })
}

output "groq_secret_arn" {
  description = "Secret container ARN, never the API key. Populate before enabling the consumer."
  value       = try(aws_secretsmanager_secret.groq[0].arn, null)
}
