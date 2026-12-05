locals {
  build_env = {
    PROJECT            = var.project
    BUCKET             = aws_s3_bucket.data.id
    ECR_URI            = aws_ecr_repository.image.repository_url
    ECR_REPOSITORY     = aws_ecr_repository.image.name
    SM_ROLE            = aws_iam_role.roles["sagemaker"].arn
    TRAIN_INSTANCE     = var.training_instance
    INFERENCE_INSTANCE = var.inference_instance
    MODEL_GROUP        = aws_sagemaker_model_package_group.models.model_package_group_name
    ENDPOINT           = local.endpoint
    MIN_F1             = tostring(var.min_f1)
    ERROR_ALARM        = aws_cloudwatch_metric_alarm.errors.alarm_name
    LATENCY_ALARM      = aws_cloudwatch_metric_alarm.latency.alarm_name
  }
}
resource "aws_codebuild_project" "jobs" {
  for_each      = toset(["build", "train", "deploy"])
  name          = "${var.project}-${each.key}"
  service_role  = aws_iam_role.roles[each.key].arn
  build_timeout = each.key == "deploy" ? 120 : 70
  artifacts {
    type = "CODEPIPELINE"
  }
  source {
    type      = "CODEPIPELINE"
    buildspec = "buildspec/${each.key}.yml"
  }
  environment {
    compute_type   = "BUILD_GENERAL1_SMALL"
    image          = "aws/codebuild/standard:7.0"
    type           = "LINUX_CONTAINER"
    privileged_mode = each.key == "build"
    dynamic "environment_variable" {
      for_each = local.build_env
      content {
        name  = environment_variable.key
        value = environment_variable.value
      }
    }
  }
  depends_on = [aws_iam_role_policy.common, aws_iam_role_policy.build_logs, aws_iam_role_policy.build, aws_iam_role_policy.train, aws_iam_role_policy.deploy, aws_iam_role_policy.sagemaker]
}
resource "aws_codepipeline" "mlops" {
  name           = var.project
  role_arn       = aws_iam_role.roles["pipeline"].arn
  pipeline_type  = "V2"
  execution_mode = "QUEUED"
  artifact_store {
    location = aws_s3_bucket.data.bucket
    type     = "S3"
    encryption_key {
      id   = aws_kms_key.data.arn
      type = "KMS"
    }
  }
  stage {
    name = "Source"
    action {
      name             = "GitHub"
      category         = "Source"
      owner            = "AWS"
      provider         = "CodeStarSourceConnection"
      version          = "1"
      output_artifacts = ["Source"]
      namespace        = "SourceVariables"
      configuration = {
        ConnectionArn        = var.connection_arn
        FullRepositoryId     = var.github_repository
        BranchName           = var.github_branch
        DetectChanges        = "true"
        OutputArtifactFormat = "CODE_ZIP"
      }
    }
  }
  stage {
    name = "BuildAndScan"
    action {
      name             = "Build"
      category         = "Build"
      owner            = "AWS"
      provider         = "CodeBuild"
      version          = "1"
      input_artifacts  = ["Source"]
      output_artifacts = ["Candidate"]
      configuration = {
        ProjectName = aws_codebuild_project.jobs["build"].name
        EnvironmentVariables = jsonencode([{ name = "SOURCE_REVISION", value = "#{SourceVariables.CommitId}", type = "PLAINTEXT" }])
      }
    }
  }
  stage {
    name = "TrainValidateRegister"
    action {
      name             = "Train"
      category         = "Build"
      owner            = "AWS"
      provider         = "CodeBuild"
      version          = "1"
      input_artifacts  = ["Source", "Candidate"]
      output_artifacts = ["Release"]
      configuration = { ProjectName = aws_codebuild_project.jobs["train"].name, PrimarySource = "Source" }
    }
  }
  stage {
    name = "Approval"
    action {
      name     = "ReviewCandidate"
      category = "Approval"
      owner    = "AWS"
      provider = "Manual"
      version  = "1"
      configuration = { CustomData = "Review model metrics, ECR scan, model registry candidate and estimated endpoint cost before approving." }
    }
  }
  stage {
    name = "DeployAndSmokeTest"
    action {
      name            = "Deploy"
      category        = "Build"
      owner           = "AWS"
      provider        = "CodeBuild"
      version         = "1"
      input_artifacts = ["Source", "Release"]
      configuration = { ProjectName = aws_codebuild_project.jobs["deploy"].name, PrimarySource = "Source" }
    }
  }
  depends_on = [aws_iam_role_policy.pipeline, aws_iam_role_policy.common, aws_s3_bucket_server_side_encryption_configuration.data, aws_s3_bucket_policy.tls, aws_s3_bucket_public_access_block.data]
}
