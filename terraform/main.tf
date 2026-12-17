terraform {
  required_version = ">= 1.6.0"

  # Remote state backend. Bucket names are global, so none is hard-coded here: supply your own at init time:
  #   terraform init -backend-config="bucket=<your-bucket>" -backend-config="key=eks/terraform.tfstate" \
  #     -backend-config="region=us-east-1" -backend-config="dynamodb_table=<your-lock-table>" -backend-config="encrypt=true"
  # (use `terraform init -backend=false` for offline validation)
  backend "s3" {}

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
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
