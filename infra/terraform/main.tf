terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.region
}

variable "region" {
  default = "us-east-2"
}

variable "project_name" {
  default = "qa-agent"
}

# Lambda Function
resource "aws_lambda_function" "qa_agent" {
  function_name = var.project_name
  runtime       = "python3.12"
  handler       = "handler.lambda_handler"
  role          = aws_iam_role.lambda_role.arn
  timeout       = 120
  memory_size   = 256

  filename         = "${path.module}/../../function.zip"
  source_code_hash = filebase64sha256("${path.module}/../../function.zip")

  environment {
    variables = {
      CONFIG_PATH = "/var/task/config.json"
    }
  }
}

# IAM Role
resource "aws_iam_role" "lambda_role" {
  name = "${var.project_name}-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "lambda_permissions" {
  name = "${var.project_name}-permissions"
  role = aws_iam_role.lambda_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:Query"
        ]
        Resource = aws_dynamodb_table.dedup.arn
      },
      {
        Effect   = "Allow"
        Action   = "lambda:InvokeFunction"
        Resource = aws_lambda_function.qa_agent.arn
      }
    ]
  })
}

# DynamoDB Table (Dedup)
resource "aws_dynamodb_table" "dedup" {
  name         = "${var.project_name}-dedup"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "dedup_key"

  attribute {
    name = "dedup_key"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}

# API Gateway
resource "aws_apigatewayv2_api" "api" {
  name          = var.project_name
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_stage" "prod" {
  api_id      = aws_apigatewayv2_api.api.id
  name        = "prod"
  auto_deploy = true
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.api.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.qa_agent.invoke_arn
  payload_format_version = "2.0"
}

# Routes for slash commands
locals {
  routes = ["bugs", "health", "triage", "execution", "weekly", "coverage", "regressions"]
}

resource "aws_apigatewayv2_route" "commands" {
  for_each  = toset(local.routes)
  api_id    = aws_apigatewayv2_api.api.id
  route_key = "POST /qa-${each.value}"
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

resource "aws_lambda_permission" "api_gateway" {
  statement_id  = "AllowAPIGateway"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.qa_agent.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.api.execution_arn}/*/*"
}

# EventBridge Rules
resource "aws_cloudwatch_event_rule" "auto_filer" {
  name                = "${var.project_name}-auto-filer"
  schedule_expression = "rate(15 minutes)"
}

resource "aws_cloudwatch_event_rule" "daily_health" {
  name                = "${var.project_name}-daily-health"
  schedule_expression = "cron(0 16 * * ? *)"
}

resource "aws_cloudwatch_event_rule" "daily_execution" {
  name                = "${var.project_name}-daily-execution"
  schedule_expression = "cron(0 0 * * ? *)"
}

resource "aws_cloudwatch_event_rule" "regression_check" {
  name                = "${var.project_name}-regression-check"
  schedule_expression = "cron(0 17,23 * * ? *)"
}

resource "aws_cloudwatch_event_rule" "weekly_summary" {
  name                = "${var.project_name}-weekly-summary"
  schedule_expression = "cron(0 17 ? * FRI *)"
}

# EventBridge Targets
locals {
  rules = {
    "auto_filer"       = aws_cloudwatch_event_rule.auto_filer.arn
    "daily_health"     = aws_cloudwatch_event_rule.daily_health.arn
    "daily_execution"  = aws_cloudwatch_event_rule.daily_execution.arn
    "regression_check" = aws_cloudwatch_event_rule.regression_check.arn
    "weekly_summary"   = aws_cloudwatch_event_rule.weekly_summary.arn
  }
}

resource "aws_cloudwatch_event_target" "lambda_targets" {
  for_each = {
    "auto_filer"       = aws_cloudwatch_event_rule.auto_filer.name
    "daily_health"     = aws_cloudwatch_event_rule.daily_health.name
    "daily_execution"  = aws_cloudwatch_event_rule.daily_execution.name
    "regression_check" = aws_cloudwatch_event_rule.regression_check.name
    "weekly_summary"   = aws_cloudwatch_event_rule.weekly_summary.name
  }
  rule      = each.value
  target_id = "lambda"
  arn       = aws_lambda_function.qa_agent.arn
}

resource "aws_lambda_permission" "eventbridge" {
  for_each      = toset(["auto_filer", "daily_health", "daily_execution", "regression_check", "weekly_summary"])
  statement_id  = "AllowEventBridge-${each.value}"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.qa_agent.function_name
  principal     = "events.amazonaws.com"
}

# Outputs
output "api_endpoint" {
  value = "${aws_apigatewayv2_api.api.api_endpoint}/prod"
}

output "lambda_function_name" {
  value = aws_lambda_function.qa_agent.function_name
}
