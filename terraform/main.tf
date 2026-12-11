terraform {
  required_version = ">= 1.6.0"

  # Remote state backend (configure bucket/region via -backend-config or partial config)
  backend "s3" {
    bucket         = "aegis-terraform-state-bucket"
    key            = "eks/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "aegis-terraform-locks"
    encrypt        = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.40"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "AEGIS"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}
