locals {
  services = { pipeline = "codepipeline.amazonaws.com", build = "codebuild.amazonaws.com", train = "codebuild.amazonaws.com", deploy = "codebuild.amazonaws.com", sagemaker = "sagemaker.amazonaws.com" }
  bucket_access = [
    { Effect = "Allow", Action = ["s3:GetBucketLocation", "s3:ListBucket", "s3:GetBucketVersioning"], Resource = [aws_s3_bucket.data.arn] },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:GetObjectVersion", "s3:PutObject", "s3:AbortMultipartUpload"], Resource = ["${aws_s3_bucket.data.arn}/*"] },
    { Effect = "Allow", Action = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey*", "kms:DescribeKey", "kms:ReEncrypt*"], Resource = [aws_kms_key.data.arn] }
  ]
  sm_storage = [
    { Effect = "Allow", Action = ["s3:ListBucket", "s3:GetBucketLocation"], Resource = [aws_s3_bucket.data.arn] },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:GetObjectVersion"], Resource = ["${aws_s3_bucket.data.arn}/datasets/*", "${aws_s3_bucket.data.arn}/models/*"] },
    { Effect = "Allow", Action = ["s3:PutObject", "s3:AbortMultipartUpload"], Resource = ["${aws_s3_bucket.data.arn}/models/*"] },
    { Effect = "Allow", Action = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey*", "kms:DescribeKey"], Resource = [aws_kms_key.data.arn] }
  ]
  ecr_read = [
    { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = ["*"] },
    { Effect = "Allow", Action = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability", "ecr:DescribeImages"], Resource = [aws_ecr_repository.image.arn] }
  ]
  pass_role = { Effect = "Allow", Action = ["iam:PassRole"], Resource = [aws_iam_role.roles["sagemaker"].arn], Condition = { StringEquals = { "iam:PassedToService" = "sagemaker.amazonaws.com" } } }
  registry_resources = ["${local.sm_base}:model-package-group/${local.group}", "${local.sm_base}:model-package/${local.group}/*"]
}
resource "aws_iam_role" "roles" {
  for_each = local.services
  name     = "${var.project}-${each.key}"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { Service = each.value }, Action = "sts:AssumeRole" }] })
}
resource "aws_iam_role_policy" "common" {
  for_each = toset(["pipeline", "build", "train", "deploy"])
  role     = aws_iam_role.roles[each.key].id
  name     = "artifact-access"
  policy   = jsonencode({ Version = "2012-10-17", Statement = local.bucket_access })
}
resource "aws_iam_role_policy" "build_logs" {
  for_each = toset(["build", "train", "deploy"])
  role     = aws_iam_role.roles[each.key].id
  name     = "build-logs"
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"], Resource = ["arn:${local.part}:logs:${var.region}:${local.account}:log-group:/aws/codebuild/${var.project}-${each.key}*"] }] })
}
resource "aws_iam_role_policy" "pipeline" {
  role = aws_iam_role.roles["pipeline"].id
  name = "pipeline-actions"
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["codeconnections:UseConnection", "codestar-connections:UseConnection"], Resource = [var.connection_arn] },
    { Effect = "Allow", Action = ["codebuild:StartBuild", "codebuild:BatchGetBuilds"], Resource = [for project in aws_codebuild_project.jobs : project.arn] }
  ] })
}
resource "aws_iam_role_policy" "build" {
  role = aws_iam_role.roles["build"].id
  name = "image-build"
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(local.ecr_read, [
    { Effect = "Allow", Action = ["ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload", "ecr:PutImage", "ecr:DescribeImageScanFindings"], Resource = [aws_ecr_repository.image.arn] }
  ]) })
}
resource "aws_iam_role_policy" "train" {
  role = aws_iam_role.roles["train"].id
  name = "training-and-registry"
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(local.ecr_read, [local.pass_role,
    { Effect = "Allow", Action = ["sagemaker:CreateTrainingJob", "sagemaker:DescribeTrainingJob", "sagemaker:AddTags"], Resource = ["${local.sm_base}:training-job/${var.project}-*"] },
    { Effect = "Allow", Action = ["sagemaker:CreateModelPackage", "sagemaker:DescribeModelPackage", "sagemaker:DescribeModelPackageGroup", "sagemaker:AddTags"], Resource = local.registry_resources }
  ]) })
}
resource "aws_iam_role_policy" "deploy" {
  role = aws_iam_role.roles["deploy"].id
  name = "deployment"
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(local.ecr_read, [local.pass_role,
    { Effect = "Allow", Action = ["sagemaker:DescribeModelPackage", "sagemaker:UpdateModelPackage"], Resource = local.registry_resources },
    { Effect = "Allow", Action = ["sagemaker:CreateModel", "sagemaker:DescribeModel", "sagemaker:AddTags"], Resource = ["${local.sm_base}:model/${var.project}-*"] },
    { Effect = "Allow", Action = ["sagemaker:CreateEndpointConfig", "sagemaker:DescribeEndpointConfig", "sagemaker:AddTags"], Resource = ["${local.sm_base}:endpoint-config/${var.project}-*"] },
    { Effect = "Allow", Action = ["sagemaker:CreateEndpoint", "sagemaker:UpdateEndpoint", "sagemaker:DescribeEndpoint", "sagemaker:DeleteEndpoint", "sagemaker:InvokeEndpoint", "sagemaker:AddTags"], Resource = ["${local.sm_base}:endpoint/${local.endpoint}"] },
    { Effect = "Allow", Action = ["cloudwatch:DescribeAlarms"], Resource = ["*"] }
  ]) })
}
resource "aws_iam_role_policy" "sagemaker" {
  role = aws_iam_role.roles["sagemaker"].id
  name = "training-hosting"
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(local.sm_storage, local.ecr_read, [
    { Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"], Resource = ["arn:${local.part}:logs:${var.region}:${local.account}:log-group:/aws/sagemaker/*"] },
    { Effect = "Allow", Action = ["cloudwatch:PutMetricData"], Resource = ["*"] },
    { Effect = "Allow", Action = ["sagemaker:DescribeModelPackage"], Resource = local.registry_resources }
  ]) })
}
