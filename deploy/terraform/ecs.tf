resource "aws_ecs_cluster" "main" {
  name = "sra-${var.env}"
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/sra/${var.env}"
  retention_in_days = 30
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "execution" {
  name               = "sra-exec-${var.env}"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# Least privilege: only this app's secrets.
resource "aws_iam_role_policy" "secrets" {
  role = aws_iam_role.execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = [aws_secretsmanager_secret.app.arn]
    }]
  })
}

locals {
  env = [
    { name = "SRA_LLM", value = "claude" },
    { name = "SRA_MODEL", value = "claude-opus-5-5" },
    { name = "SRA_WEB", value = "tavily" },
    { name = "SRA_RUN_BUDGET_USD", value = "5" },
  ]
  secrets = [
    { name = "DATABASE_URL", valueFrom = "${aws_secretsmanager_secret.app.arn}:DATABASE_URL::" },
    { name = "ANTHROPIC_API_KEY", valueFrom = "${aws_secretsmanager_secret.app.arn}:ANTHROPIC_API_KEY::" },
    { name = "TAVILY_API_KEY", valueFrom = "${aws_secretsmanager_secret.app.arn}:TAVILY_API_KEY::" },
    { name = "SMTP_HOST", valueFrom = "${aws_secretsmanager_secret.app.arn}:SMTP_HOST::" },
    { name = "LANGFUSE_PUBLIC_KEY", valueFrom = "${aws_secretsmanager_secret.app.arn}:LANGFUSE_PUBLIC_KEY::" },
    { name = "LANGFUSE_SECRET_KEY", valueFrom = "${aws_secretsmanager_secret.app.arn}:LANGFUSE_SECRET_KEY::" },
  ]
  log = {
    logDriver = "awslogs"
    options = {
      awslogs-group         = aws_cloudwatch_log_group.app.name
      awslogs-region        = var.region
      awslogs-stream-prefix = "sra"
    }
  }
}

resource "aws_ecs_task_definition" "web" {
  family                   = "sra-web-${var.env}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execution.arn
  container_definitions = jsonencode([
    {
      name             = "api"
      image            = var.image_api
      portMappings     = [{ containerPort = 8000 }]
      environment      = local.env
      secrets          = local.secrets
      logConfiguration = local.log
    },
    {
      # nginx proxies /api to the api container on localhost in the same task
      name             = "web"
      image            = var.image_web
      portMappings     = [{ containerPort = 80 }]
      environment      = [{ name = "API_UPSTREAM", value = "http://127.0.0.1:8000" }]
      logConfiguration = local.log
    },
  ])
}

resource "aws_ecs_task_definition" "worker" {
  family                   = "sra-worker-${var.env}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execution.arn
  container_definitions = jsonencode([{
    name             = "worker"
    image            = var.image_api
    command          = ["python", "-m", "sales_research_agents.worker"]
    environment      = local.env
    secrets          = local.secrets
    logConfiguration = local.log
    stopTimeout      = 30
  }])
}

resource "aws_ecs_service" "web" {
  name            = "web"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.web.arn
  desired_count   = 2
  launch_type     = "FARGATE"
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  network_configuration {
    subnets         = module.vpc.private_subnets
    security_groups = [aws_security_group.app.id]
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.web.arn
    container_name   = "web"
    container_port   = 80
  }
}

resource "aws_ecs_service" "worker" {
  name            = "worker"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.worker.arn
  desired_count   = var.worker_count
  launch_type     = "FARGATE"
  network_configuration {
    subnets         = module.vpc.private_subnets
    security_groups = [aws_security_group.app.id]
  }
}
