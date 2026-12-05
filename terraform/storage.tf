locals {
  account  = data.aws_caller_identity.current.account_id
  part     = data.aws_partition.current.partition
  sm_base  = "arn:${local.part}:sagemaker:${var.region}:${local.account}"
  endpoint = "${var.project}-endpoint"
  group    = "${var.project}-models"
}
resource "aws_kms_key" "data" {
  description             = "${var.project} artifacts and datasets"
  enable_key_rotation     = true
  deletion_window_in_days = 7
}
resource "aws_s3_bucket" "data" {
  bucket        = "${var.project}-${local.account}-${var.region}"
  force_destroy = var.force_destroy_demo_data
}
resource "aws_s3_bucket_public_access_block" "data" {
  bucket                  = aws_s3_bucket.data.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_versioning" "data" {
  bucket = aws_s3_bucket.data.id
  versioning_configuration {
    status = "Enabled"
  }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "data" {
  bucket = aws_s3_bucket.data.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.data.arn
    }
    bucket_key_enabled = true
  }
}
resource "aws_s3_bucket_policy" "tls" {
  bucket = aws_s3_bucket.data.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Deny", Principal = "*", Action = "s3:*", Resource = [aws_s3_bucket.data.arn, "${aws_s3_bucket.data.arn}/*"], Condition = { Bool = { "aws:SecureTransport" = "false" } } }]
  })
}
resource "aws_s3_bucket_lifecycle_configuration" "data" {
  bucket = aws_s3_bucket.data.id
  depends_on = [aws_s3_bucket_versioning.data]
  rule {
    id = "abort-incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}
resource "aws_ecr_repository" "image" {
  name                 = var.project
  image_tag_mutability = "IMMUTABLE"
  force_delete         = var.force_destroy_demo_data
  image_scanning_configuration {
    scan_on_push = true
  }
  encryption_configuration {
    encryption_type = "AES256"
  }
}
resource "aws_sagemaker_model_package_group" "models" {
  model_package_group_name = local.group
  model_package_group_description = "Validated ${var.project} model versions"
}
