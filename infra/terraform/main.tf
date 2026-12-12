terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" {
  default = "ap-south-1"
}

variable "environment" {
  default = "prod"
}

resource "aws_s3_bucket" "invoice_artifacts" {
  bucket = "invoiceflow-ai-${var.environment}-invoices"
}

resource "aws_ecs_cluster" "main" {
  name = "invoiceflow-${var.environment}"
}

resource "aws_db_instance" "postgres" {
  identifier        = "invoiceflow-${var.environment}-db"
  engine            = "postgres"
  engine_version    = "16.3"
  instance_class    = "db.t4g.micro"
  allocated_storage = 20
  db_name           = "invoiceflow"
  username          = "invoiceflow"
  manage_master_user_password = true
  skip_final_snapshot         = true
}
