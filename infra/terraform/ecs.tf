data "aws_availability_zones" "available" {
  state = "available"
}

resource "aws_vpc" "dashboard" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = merge(local.common_tags, { Name = "${var.project_name}-vpc" })
}

resource "aws_internet_gateway" "dashboard" {
  vpc_id = aws_vpc.dashboard.id
  tags   = local.common_tags
}

resource "aws_subnet" "dashboard_public" {
  count = 2

  vpc_id                  = aws_vpc.dashboard.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 8, count.index + 1)
  availability_zone       = data.aws_availability_zones.available.names[count.index]
  map_public_ip_on_launch = true

  tags = merge(local.common_tags, { Name = "${var.project_name}-public-${count.index + 1}" })
}

resource "aws_route_table" "dashboard_public" {
  vpc_id = aws_vpc.dashboard.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.dashboard.id
  }

  tags = local.common_tags
}

resource "aws_route_table_association" "dashboard_public" {
  count = 2

  subnet_id      = aws_subnet.dashboard_public[count.index].id
  route_table_id = aws_route_table.dashboard_public.id
}

resource "aws_security_group" "dashboard" {
  name        = "${var.project_name}-dashboard"
  description = "Restrict the demo dashboard to the configured client CIDR."
  vpc_id      = aws_vpc.dashboard.id

  dynamic "ingress" {
    for_each = var.enable_dashboard_service && !local.dashboard_auth_enabled ? [1] : []
    content {
      description = "Temporary direct dashboard access for the configured client CIDR."
      from_port   = 8501
      to_port     = 8501
      protocol    = "tcp"
      cidr_blocks = [var.dashboard_allowed_cidr]
    }
  }

  dynamic "ingress" {
    for_each = var.enable_dashboard_service ? [1] : []
    content {
      description     = "Streamlit dashboard traffic from its application load balancer."
      from_port       = 8501
      to_port         = 8501
      protocol        = "tcp"
      security_groups = [aws_security_group.dashboard_alb[0].id]
    }
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = local.common_tags
}

resource "aws_ecs_cluster" "dashboard" {
  name = "${var.project_name}-cluster"
  tags = local.common_tags
}

resource "aws_iam_role" "ecs_execution" {
  name = "${var.project_name}-ecs-execution-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "ecs-tasks.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })

  tags = local.common_tags
}

resource "aws_iam_role_policy_attachment" "ecs_execution" {
  role       = aws_iam_role.ecs_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "ecs_groq_secret" {
  count = var.investigation_llm_mode == "groq" ? 1 : 0
  name  = "${var.project_name}-ecs-groq-secret"
  role  = aws_iam_role.ecs_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = [aws_secretsmanager_secret.groq[0].arn]
    }]
  })
}

resource "aws_iam_role_policy" "ecs_dashboard_auth_secrets" {
  count = local.dashboard_auth_enabled ? 1 : 0
  name  = "${var.project_name}-ecs-dashboard-auth-secrets"
  role  = aws_iam_role.ecs_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["secretsmanager:GetSecretValue"]
      Resource = [
        aws_secretsmanager_secret.dashboard_auth_client_secret[0].arn,
        aws_secretsmanager_secret.dashboard_auth_cookie_secret[0].arn,
      ]
    }]
  })
}

resource "aws_iam_role" "ecs_dashboard" {
  name = "${var.project_name}-dashboard-task-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "ecs-tasks.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })

  tags = local.common_tags
}

resource "aws_iam_role_policy" "ecs_dashboard" {
  name = "${var.project_name}-dashboard-access"
  role = aws_iam_role.ecs_dashboard.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query"]
        Resource = [
          aws_dynamodb_table.transactions.arn,
          "${aws_dynamodb_table.transactions.arn}/index/*",
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["sagemaker:InvokeEndpoint"]
        Resource = ["arn:aws:sagemaker:${var.aws_region}:${data.aws_caller_identity.current.account_id}:endpoint/${var.sagemaker_endpoint_name}"]
      },
      {
        Effect   = "Allow"
        Action   = ["sqs:SendMessage"]
        Resource = [aws_sqs_queue.investigation.arn]
      },
      {
        Effect = "Allow"
        Action = ["ssm:SendCommand"]
        Resource = [
          "arn:aws:ssm:${var.aws_region}::document/AWS-RunShellScript",
          var.enable_ec2_producer ? aws_instance.producer[0].arn : "arn:aws:ec2:${var.aws_region}:${data.aws_caller_identity.current.account_id}:instance/disabled",
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["ssm:GetCommandInvocation", "ssm:ListCommandInvocations"]
        Resource = "*"
      },
    ]
  })
}

resource "aws_ecs_task_definition" "dashboard" {
  family                   = "${var.project_name}-dashboard"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.ecs_execution.arn
  task_role_arn            = aws_iam_role.ecs_dashboard.arn

  container_definitions = jsonencode([{
    name      = "dashboard"
    image     = "${aws_ecr_repository.dashboard.repository_url}:${var.dashboard_image_tag}"
    essential = true
    portMappings = [{
      containerPort = 8501
      hostPort      = 8501
      protocol      = "tcp"
    }]
    environment = [
      { name = "FRAUDFLOW_BACKEND", value = "aws" },
      { name = "FRAUDFLOW_TABLE_NAME", value = aws_dynamodb_table.transactions.name },
      { name = "FRAUDFLOW_RECENT_INDEX", value = "recent-index" },
      { name = "FRAUDFLOW_CUSTOMER_INDEX", value = "customer-history-index" },
      { name = "FRAUDFLOW_SAGEMAKER_ENDPOINT", value = var.sagemaker_endpoint_name },
      { name = "FRAUDFLOW_ALERT_QUEUE_URL", value = aws_sqs_queue.investigation.url },
      { name = "FRAUDFLOW_GROQ_CHAT_ENABLED", value = var.investigation_llm_mode == "groq" ? "true" : "false" },
      { name = "FRAUDFLOW_GROQ_MODEL", value = var.groq_model },
      { name = "FRAUDFLOW_AUTH_ENABLED", value = local.dashboard_auth_enabled ? "true" : "false" },
      { name = "FRAUDFLOW_AUTH_REDIRECT_URI", value = (var.enable_dashboard_service && var.publish_dashboard) ? "https://${aws_cloudfront_distribution.dashboard[0].domain_name}/oauth2callback" : "https://dashboard-disabled.invalid/oauth2callback" },
      { name = "FRAUDFLOW_COGNITO_CLIENT_ID", value = var.enable_dashboard_service ? aws_cognito_user_pool_client.dashboard[0].id : "disabled" },
      { name = "FRAUDFLOW_COGNITO_METADATA_URL", value = var.enable_dashboard_service ? "https://cognito-idp.${var.aws_region}.amazonaws.com/${aws_cognito_user_pool.dashboard[0].id}/.well-known/openid-configuration" : "https://cognito-idp.${var.aws_region}.amazonaws.com/disabled/.well-known/openid-configuration" },
      { name = "AWS_REGION", value = var.aws_region },
    ]
    secrets = concat(
      var.investigation_llm_mode == "groq" ? [
        { name = "GROQ_API_KEY", valueFrom = aws_secretsmanager_secret.groq[0].arn },
      ] : [],
      local.dashboard_auth_enabled ? [
        { name = "FRAUDFLOW_COGNITO_CLIENT_SECRET", valueFrom = aws_secretsmanager_secret.dashboard_auth_client_secret[0].arn },
        { name = "FRAUDFLOW_AUTH_COOKIE_SECRET", valueFrom = aws_secretsmanager_secret.dashboard_auth_cookie_secret[0].arn },
      ] : [],
    )
    healthCheck = {
      command     = ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4)\""]
      interval    = 30
      timeout     = 5
      retries     = 3
      startPeriod = 60
    }
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.dashboard.name
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "dashboard"
      }
    }
  }])

  tags = local.common_tags

  lifecycle {
    precondition {
      condition     = !var.enable_dashboard_auth || var.enable_dashboard_service
      error_message = "Enable the dashboard service before enabling Cognito authentication."
    }
  }
}

resource "aws_ecs_service" "dashboard" {
  count = var.enable_dashboard_service ? 1 : 0

  name            = "${var.project_name}-dashboard"
  cluster         = aws_ecs_cluster.dashboard.id
  task_definition = aws_ecs_task_definition.dashboard.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  load_balancer {
    target_group_arn = aws_lb_target_group.dashboard[0].arn
    container_name   = "dashboard"
    container_port   = 8501
  }

  network_configuration {
    subnets          = aws_subnet.dashboard_public[*].id
    security_groups  = [aws_security_group.dashboard.id]
    assign_public_ip = true
  }

  health_check_grace_period_seconds = 90
  depends_on = [
    aws_iam_role_policy_attachment.ecs_execution,
    aws_iam_role_policy.ecs_groq_secret,
    aws_iam_role_policy.ecs_dashboard_auth_secrets,
    aws_iam_role_policy.ecs_dashboard,
    aws_sagemaker_endpoint.fraud,
    aws_lb_listener.dashboard,
  ]
  tags = local.common_tags

  lifecycle {
    # GitHub Actions registers and deploys immutable task-definition revisions.
    ignore_changes = [task_definition]
    precondition {
      condition     = var.enable_sagemaker_endpoint
      error_message = "Enable the SageMaker endpoint before enabling the AWS dashboard."
    }
  }
}
