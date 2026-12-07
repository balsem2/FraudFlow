resource "aws_cloudwatch_log_group" "detection" {
  name              = "/aws/lambda/${var.project_name}-detection"
  retention_in_days = 14
  tags              = local.common_tags
}

resource "aws_cloudwatch_log_group" "investigation" {
  name              = "/aws/lambda/${var.project_name}-investigation"
  retention_in_days = 14
  tags              = local.common_tags
}

resource "aws_cloudwatch_log_group" "dashboard" {
  name              = "/ecs/${var.project_name}/dashboard"
  retention_in_days = 14
  tags              = local.common_tags
}

resource "aws_sns_topic" "dlq_alerts" {
  name = "${var.project_name}-dlq-alerts"
  tags = local.common_tags
}

resource "aws_sns_topic" "fraud_alerts" {
  name = "${var.project_name}-fraud-alerts"
  tags = local.common_tags
}

resource "aws_sns_topic_subscription" "fraud_alert_email" {
  count     = var.fraud_alert_email == "" ? 0 : 1
  topic_arn = aws_sns_topic.fraud_alerts.arn
  protocol  = "email"
  endpoint  = var.fraud_alert_email
}

resource "aws_sns_topic_policy" "dlq_alerts" {
  arn = aws_sns_topic.dlq_alerts.arn

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "AllowCloudWatchAlarmNotifications"
      Effect    = "Allow"
      Principal = { Service = "cloudwatch.amazonaws.com" }
      Action    = "sns:Publish"
      Resource  = aws_sns_topic.dlq_alerts.arn
      Condition = {
        StringEquals = {
          "aws:SourceAccount" = data.aws_caller_identity.current.account_id
        }
        ArnLike = {
          "aws:SourceArn" = "arn:aws:cloudwatch:${var.aws_region}:${data.aws_caller_identity.current.account_id}:alarm:${var.project_name}-*"
        }
      }
    }]
  })

}

resource "aws_cloudwatch_metric_alarm" "detection_errors" {
  alarm_name          = "${var.project_name}-detection-errors"
  alarm_description   = "Detection Lambda reported one or more errors."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"

  dimensions = {
    FunctionName = aws_lambda_function.detection.function_name
  }

  tags = local.common_tags
}

resource "aws_cloudwatch_metric_alarm" "transactions_dlq" {
  alarm_name          = "${var.project_name}-transactions-dlq-not-empty"
  alarm_description   = "One or more transaction messages are waiting in the dead-letter queue."
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.dlq_alerts.arn]
  ok_actions          = [aws_sns_topic.dlq_alerts.arn]

  dimensions = {
    QueueName = aws_sqs_queue.transactions_dlq.name
  }

  depends_on = [aws_sns_topic_policy.dlq_alerts]
  tags       = local.common_tags
}

resource "aws_cloudwatch_metric_alarm" "investigation_dlq" {
  alarm_name          = "${var.project_name}-investigation-dlq-not-empty"
  alarm_description   = "One or more investigation messages are waiting in the dead-letter queue."
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.dlq_alerts.arn]
  ok_actions          = [aws_sns_topic.dlq_alerts.arn]

  dimensions = {
    QueueName = aws_sqs_queue.investigation_dlq.name
  }

  depends_on = [aws_sns_topic_policy.dlq_alerts]
  tags       = local.common_tags
}

resource "aws_cloudwatch_metric_alarm" "investigation_errors" {
  alarm_name          = "${var.project_name}-investigation-errors"
  alarm_description   = "Investigation Lambda reported one or more errors."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"

  dimensions = {
    FunctionName = aws_lambda_function.investigation.function_name
  }

  tags = local.common_tags
}
