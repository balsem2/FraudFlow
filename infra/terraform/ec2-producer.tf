variable "enable_ec2_producer" {
  description = "Launch a small, SSM-managed EC2 instance to replay BankSim into the transaction queue."
  type        = bool
  default     = false
}

variable "producer_limit" {
  description = "Maximum total EC2 messages across restarts; set to 0 for no cap."
  type        = number
  default     = 100
  validation {
    condition     = var.producer_limit >= 0 && floor(var.producer_limit) == var.producer_limit
    error_message = "producer_limit must be a nonnegative integer."
  }
}

variable "producer_repeat" {
  description = "Replay the eligible BankSim rows continuously after each complete pass."
  type        = bool
  default     = false
}

data "aws_ssm_parameter" "producer_ami" {
  count = var.enable_ec2_producer ? 1 : 0
  name  = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

data "archive_file" "producer" {
  count       = var.enable_ec2_producer ? 1 : 0
  type        = "zip"
  output_path = "${path.module}/.terraform/producer.zip"
  source {
    content  = file("${path.module}/../../fraudflow/__init__.py")
    filename = "fraudflow/__init__.py"
  }
  source {
    content  = file("${path.module}/../../fraudflow/contract.py")
    filename = "fraudflow/contract.py"
  }
  source {
    content  = file("${path.module}/../../fraudflow/ec2_producer.py")
    filename = "fraudflow/ec2_producer.py"
  }
  source {
    content  = file("${path.module}/../../fraudflow/scenario_context.py")
    filename = "fraudflow/scenario_context.py"
  }
  source {
    content  = file("${path.module}/../../fraudflow/aws_scenario_producer.py")
    filename = "fraudflow/aws_scenario_producer.py"
  }
}

resource "aws_s3_object" "producer_code" {
  count                  = var.enable_ec2_producer ? 1 : 0
  bucket                 = aws_s3_bucket.model_artifacts.id
  key                    = "producer/code.zip"
  source                 = data.archive_file.producer[0].output_path
  source_hash            = data.archive_file.producer[0].output_base64sha256
  server_side_encryption = "AES256"
}

resource "aws_s3_object" "producer_data" {
  count                  = var.enable_ec2_producer ? 1 : 0
  bucket                 = aws_s3_bucket.model_artifacts.id
  key                    = "producer/banksim.csv"
  source                 = "${path.module}/../../data/banksim.csv"
  source_hash            = filemd5("${path.module}/../../data/banksim.csv")
  server_side_encryption = "AES256"
}

resource "aws_iam_role" "producer" {
  count = var.enable_ec2_producer ? 1 : 0
  name  = "${var.project_name}-producer-ec2"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })
  tags = local.common_tags
}

resource "aws_iam_role_policy" "producer" {
  count = var.enable_ec2_producer ? 1 : 0
  role  = aws_iam_role.producer[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["sqs:SendMessage"], Resource = [aws_sqs_queue.transactions.arn] },
      {
        Effect = "Allow"
        Action = ["s3:GetObject"]
        Resource = concat(
          [aws_s3_object.producer_code[0].arn, aws_s3_object.producer_data[0].arn],
          var.enable_synthetic_investigation_scenarios ? [
            aws_s3_object.investigation_scenarios[0].arn
          ] : []
        )
      },
    ]
  })
}

resource "aws_iam_role_policy_attachment" "producer_ssm" {
  count      = var.enable_ec2_producer ? 1 : 0
  role       = aws_iam_role.producer[0].name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "producer" {
  count = var.enable_ec2_producer ? 1 : 0
  name  = "${var.project_name}-producer"
  role  = aws_iam_role.producer[0].name
}

resource "aws_security_group" "producer" {
  count       = var.enable_ec2_producer ? 1 : 0
  name        = "${var.project_name}-producer"
  description = "No inbound ports; HTTPS for SSM, S3, SQS and package installation"
  vpc_id      = aws_vpc.dashboard.id
  egress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = local.common_tags
}

resource "aws_instance" "producer" {
  count                       = var.enable_ec2_producer ? 1 : 0
  ami                         = data.aws_ssm_parameter.producer_ami[0].value
  instance_type               = "t3.micro"
  subnet_id                   = aws_subnet.dashboard_public[0].id
  associate_public_ip_address = true
  vpc_security_group_ids      = [aws_security_group.producer[0].id]
  iam_instance_profile        = aws_iam_instance_profile.producer[0].name
  user_data_replace_on_change = false
  metadata_options {
    http_tokens = "required"
  }
  root_block_device {
    volume_size = 12
    volume_type = "gp3"
    encrypted   = true
  }
  credit_specification {
    cpu_credits = "standard"
  }
  user_data = templatefile("${path.module}/producer-user-data.sh.tftpl", {
    bucket    = aws_s3_bucket.model_artifacts.id
    code_key  = aws_s3_object.producer_code[0].key
    data_key  = aws_s3_object.producer_data[0].key
    queue_url = aws_sqs_queue.transactions.url
    region    = var.aws_region
    limit     = var.producer_limit
    repeat    = var.producer_repeat
    code_hash = data.archive_file.producer[0].output_base64sha256
    data_hash = aws_s3_object.producer_data[0].source_hash
  })
  depends_on = [aws_iam_role_policy.producer, aws_iam_role_policy_attachment.producer_ssm,
  aws_route_table_association.dashboard_public]
  tags = merge(local.common_tags, { Name = "${var.project_name}-producer" })
  lifecycle {
    # The running service fetches producer code at start; bootstrap changes must not cycle its public IP.
    ignore_changes = [associate_public_ip_address, user_data]

    precondition {
      condition     = var.enable_sqs_processing && var.enable_sagemaker_endpoint
      error_message = "Enable the detection pipeline before starting the EC2 producer."
    }
  }
}

output "producer_instance_id" {
  value = try(aws_instance.producer[0].id, null)
}
