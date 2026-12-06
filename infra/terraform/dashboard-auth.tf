data "aws_ec2_managed_prefix_list" "cloudfront_origin_facing" {
  count = local.dashboard_auth_enabled ? 1 : 0
  name  = "com.amazonaws.global.cloudfront.origin-facing"
}

locals {
  dashboard_stack_count  = var.enable_dashboard_service ? 1 : 0
  dashboard_auth_enabled = var.enable_dashboard_service && var.enable_dashboard_auth
  cognito_domain_prefix  = "${var.project_name}-${data.aws_caller_identity.current.account_id}"
}

resource "aws_security_group" "dashboard_alb" {
  count       = local.dashboard_stack_count
  name        = "${var.project_name}-dashboard-alb"
  description = "Allow dashboard traffic from the trusted client or CloudFront."
  vpc_id      = aws_vpc.dashboard.id

  dynamic "ingress" {
    for_each = local.dashboard_auth_enabled && var.publish_dashboard ? [1] : []
    content {
      description     = "HTTPS viewers forwarded by CloudFront."
      from_port       = 80
      to_port         = 80
      protocol        = "tcp"
      prefix_list_ids = [data.aws_ec2_managed_prefix_list.cloudfront_origin_facing[0].id]
    }
  }

  dynamic "ingress" {
    for_each = var.enable_dashboard_service && !var.publish_dashboard ? [1] : []
    content {
      description = "Direct HTTP access for the configured client CIDR (no CloudFront)."
      from_port   = 80
      to_port     = 80
      protocol    = "tcp"
      cidr_blocks = [var.dashboard_allowed_cidr]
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

resource "aws_lb" "dashboard" {
  count              = local.dashboard_stack_count
  name               = "${var.project_name}-dashboard"
  internal           = false
  load_balancer_type = "application"
  security_groups    = [aws_security_group.dashboard_alb[0].id]
  subnets            = aws_subnet.dashboard_public[*].id

  tags = local.common_tags
}

resource "aws_lb_target_group" "dashboard" {
  count       = local.dashboard_stack_count
  name        = "${var.project_name}-dashboard"
  port        = 8501
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = aws_vpc.dashboard.id

  health_check {
    enabled             = true
    path                = "/_stcore/health"
    protocol            = "HTTP"
    matcher             = "200"
    interval            = 30
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }

  tags = local.common_tags
}

resource "aws_lb_listener" "dashboard" {
  count             = local.dashboard_stack_count
  load_balancer_arn = aws_lb.dashboard[0].arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.dashboard[0].arn
  }
}

resource "aws_cloudfront_cache_policy" "dashboard" {
  count       = local.dashboard_stack_count
  name        = "${var.project_name}-dashboard-no-cache"
  min_ttl     = 0
  default_ttl = 0
  max_ttl     = 0

  parameters_in_cache_key_and_forwarded_to_origin {
    enable_accept_encoding_brotli = false
    enable_accept_encoding_gzip   = false

    cookies_config {
      cookie_behavior = "none"
    }

    headers_config {
      header_behavior = "none"
    }

    query_strings_config {
      query_string_behavior = "none"
    }
  }
}

resource "aws_cloudfront_origin_request_policy" "dashboard" {
  count = local.dashboard_stack_count
  name  = "${var.project_name}-dashboard-origin"

  cookies_config {
    cookie_behavior = "all"
  }

  headers_config {
    header_behavior = "allExcept"
    headers {
      items = ["Host"]
    }
  }

  query_strings_config {
    query_string_behavior = "all"
  }
}

resource "aws_cloudfront_distribution" "dashboard" {
  count           = var.publish_dashboard && local.dashboard_auth_enabled ? 1 : 0
  enabled         = var.publish_dashboard && local.dashboard_auth_enabled
  comment         = "${var.project_name} invite-only Streamlit dashboard"
  is_ipv6_enabled = true
  price_class     = "PriceClass_100"

  origin {
    domain_name = aws_lb.dashboard[0].dns_name
    origin_id   = "${var.project_name}-dashboard-alb"

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "http-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  default_cache_behavior {
    allowed_methods = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods  = ["GET", "HEAD"]

    target_origin_id         = "${var.project_name}-dashboard-alb"
    viewer_protocol_policy   = "redirect-to-https"
    cache_policy_id          = aws_cloudfront_cache_policy.dashboard[0].id
    origin_request_policy_id = aws_cloudfront_origin_request_policy.dashboard[0].id
    compress                 = true
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }

  tags = local.common_tags

  lifecycle {
    precondition {
      condition     = !var.publish_dashboard || local.dashboard_auth_enabled
      error_message = "Enable Cognito authentication before publishing the dashboard."
    }
  }
}

resource "aws_cognito_user_pool" "dashboard" {
  count                    = local.dashboard_stack_count
  name                     = "${var.project_name}-dashboard"
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]

  admin_create_user_config {
    allow_admin_create_user_only = true
  }

  password_policy {
    minimum_length                   = 12
    require_lowercase                = true
    require_numbers                  = true
    require_symbols                  = true
    require_uppercase                = true
    temporary_password_validity_days = 7
  }

  tags = local.common_tags
}

resource "aws_cognito_user_pool_domain" "dashboard" {
  count        = local.dashboard_stack_count
  domain       = local.cognito_domain_prefix
  user_pool_id = aws_cognito_user_pool.dashboard[0].id
}

resource "aws_cognito_user_pool_client" "dashboard" {
  count                                = local.dashboard_stack_count
  name                                 = "${var.project_name}-dashboard"
  user_pool_id                         = aws_cognito_user_pool.dashboard[0].id
  generate_secret                      = true
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile"]
  callback_urls                        = var.publish_dashboard ? ["https://${aws_cloudfront_distribution.dashboard[0].domain_name}/oauth2callback"] : ["https://dashboard-disabled.invalid/oauth2callback"]
  logout_urls                          = var.publish_dashboard ? ["https://${aws_cloudfront_distribution.dashboard[0].domain_name}/"] : ["https://dashboard-disabled.invalid/"]
  supported_identity_providers         = ["COGNITO"]
  prevent_user_existence_errors        = "ENABLED"
  enable_token_revocation              = true
  access_token_validity                = 60
  id_token_validity                    = 60
  refresh_token_validity               = 1

  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "days"
  }
}

resource "aws_secretsmanager_secret" "dashboard_auth_client_secret" {
  count                   = local.dashboard_stack_count
  name                    = "${var.project_name}/dashboard/cognito-client-secret"
  description             = "Cognito OIDC client secret for the Streamlit dashboard"
  recovery_window_in_days = 7
  tags                    = local.common_tags
}

resource "aws_secretsmanager_secret" "dashboard_auth_cookie_secret" {
  count                   = local.dashboard_stack_count
  name                    = "${var.project_name}/dashboard/auth-cookie-secret"
  description             = "Streamlit OIDC identity-cookie signing secret"
  recovery_window_in_days = 7
  tags                    = local.common_tags
}
