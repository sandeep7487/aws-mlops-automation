output "pipeline_name" {
  value = aws_codepipeline.mlops.name
}
output "bucket" {
  value = aws_s3_bucket.data.id
}
output "ecr_repository" {
  value = aws_ecr_repository.image.repository_url
}
output "endpoint_name" {
  value = local.endpoint
}
output "model_package_group" {
  value = local.group
}
