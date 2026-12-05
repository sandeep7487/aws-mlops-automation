variable "region" {
  type    = string
  default = "us-east-1"
}
variable "project" {
  type    = string
  default = "aws-mlops-demo"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,24}[a-z0-9]$", var.project))
    error_message = "Use 4–26 lowercase letters, digits and hyphens, starting with a letter."
  }
}
variable "github_repository" {
  type        = string
  description = "GitHub owner/repository, not a URL."
}
variable "github_branch" {
  type    = string
  default = "main"
}
variable "connection_arn" {
  type        = string
  description = "Existing AVAILABLE AWS CodeConnections GitHub connection ARN."
}
variable "training_instance" {
  type    = string
  default = "ml.m5.large"
}
variable "inference_instance" {
  type    = string
  default = "ml.m5.large"
}
variable "min_f1" {
  type    = number
  default = 0.75
  validation {
    condition     = var.min_f1 >= 0 && var.min_f1 <= 1
    error_message = "min_f1 must be between 0 and 1."
  }
}
variable "force_destroy_demo_data" {
  type        = bool
  default     = false
  description = "Allow Terraform destroy to permanently delete S3 versions and ECR images. Demo only."
}
