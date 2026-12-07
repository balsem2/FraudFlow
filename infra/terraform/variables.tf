variable "aws_region" {
  description = "AWS home region for this account."
  type        = string
  default     = "eu-north-1"
}

variable "fraud_alert_email" {
  description = "Email address to receive a confirmation request and fraud alert notifications."
  type        = string
  default     = ""
  validation {
    condition     = var.fraud_alert_email == "" || can(regex("^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$", var.fraud_alert_email))
    error_message = "fraud_alert_email must be empty or a valid email address."
  }
}

variable "project_name" {
  description = "Lowercase project prefix used for AWS resource names."
  type        = string
  default     = "fraudflow"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,19}$", var.project_name))
    error_message = "project_name must be 3-20 lowercase letters, digits, or hyphens, and start with a letter."
  }
}

variable "bedrock_region" {
  description = "Region where the selected Bedrock model is available and enabled."
  type        = string
  default     = "eu-north-1"
}

variable "bedrock_model_id" {
  description = "Bedrock foundation-model ID used for alert investigations."
  type        = string
  default     = "amazon.nova-lite-v1:0"
}

variable "bedrock_model_arn" {
  description = "Optional full Bedrock model/profile ARN for least-privilege invocation permissions."
  type        = string
  default     = ""
}

variable "inference_image_tag" {
  description = "Immutable tag already pushed to the inference ECR repository before enabling SageMaker."
  type        = string
  default     = "v2"
}

variable "dashboard_image_tag" {
  description = "Immutable tag already pushed to the dashboard ECR repository before enabling ECS."
  type        = string
  default     = "v1"
}

variable "sagemaker_endpoint_name" {
  description = "SageMaker endpoint name consumed by Lambda and the dashboard."
  type        = string
  default     = "fraudflow-xgb"
}

variable "sagemaker_instance_type" {
  description = "Always-on SageMaker endpoint instance type; review cost before enabling."
  type        = string
  default     = "ml.m5.large"
}

variable "enable_sagemaker_endpoint" {
  description = "Create the billable SageMaker endpoint after the image and model are available."
  type        = bool
  default     = false
}

variable "enable_sqs_processing" {
  description = "Attach the detection Lambda to the transaction SQS queue after the SageMaker endpoint is ready."
  type        = bool
  default     = false
}

variable "enable_bedrock_investigation" {
  description = "Consume alert messages and invoke Bedrock only after model access and permissions are verified."
  type        = bool
  default     = false
}

variable "enable_investigation" {
  description = "Enable the alert consumer after the configured LLM and its secret are verified. Legacy enable_bedrock_investigation remains supported."
  type        = bool
  default     = false
}

variable "enable_synthetic_investigation_scenarios" {
  description = "Upload sanitized synthetic investigation evidence for explicit AWS scenario tests."
  type        = bool
  default     = false
}

variable "investigation_llm_mode" {
  description = "Remote investigation backend; groq uses a Secrets Manager key."
  type        = string
  default     = "bedrock"
  validation {
    condition     = contains(["groq", "bedrock", "bedrock_agent"], var.investigation_llm_mode)
    error_message = "Choose groq, bedrock or bedrock_agent."
  }
}

variable "groq_model" {
  description = "Groq tool-calling model verified with the selected account."
  type        = string
  default     = "qwen/qwen3.8-27b"
  validation {
    condition     = length(trimspace(var.groq_model)) > 0
    error_message = "groq_model cannot be empty."
  }
}

variable "enable_dashboard_service" {
  description = "Run the public-subnet ECS dashboard after its image is pushed."
  type        = bool
  default     = false
}

variable "enable_dashboard_auth" {
  description = "Enable invite-only Cognito login after its secrets are configured."
  type        = bool
  default     = false
}

variable "publish_dashboard" {
  description = "Enable public CloudFront access only after authentication is enabled and verified."
  type        = bool
  default     = false
}

variable "dashboard_allowed_cidr" {
  description = "Only this IPv4 CIDR can access dashboard port 8501. Set it to your public IP/32."
  type        = string
  default     = "127.0.0.1/32"

  validation {
    condition     = can(cidrnetmask(var.dashboard_allowed_cidr)) && can(regex("/32$", var.dashboard_allowed_cidr))
    error_message = "dashboard_allowed_cidr must be one valid IPv4 address in /32 form."
  }
}

variable "github_repository" {
  description = "GitHub owner/repository allowed to deploy the ECS dashboard through OIDC."
  type        = string
  default     = "balsem2/FraudFlow"

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "github_repository must be an owner/repository pair."
  }
}

variable "github_oidc_subject_prefix" {
  description = "Exact sub_claim_prefix returned by the GitHub repository OIDC customization API, including immutable owner and repository IDs."
  type        = string
  default     = "repo:balsem2@225248755/FraudFlow@1448107261"
}

variable "github_actions_branch" {
  description = "Only this branch can assume the GitHub Actions dashboard deployment role."
  type        = string
  default     = "test-aws"

  validation {
    condition     = can(regex("^[A-Za-z0-9._/-]+$", var.github_actions_branch)) && !startswith(var.github_actions_branch, "/") && !endswith(var.github_actions_branch, "/")
    error_message = "github_actions_branch must be a non-empty Git branch name without leading or trailing slashes."
  }
}

variable "vpc_cidr" {
  description = "Private address range for the small public-subnet demo VPC."
  type        = string
  default     = "10.40.0.0/16"
}
