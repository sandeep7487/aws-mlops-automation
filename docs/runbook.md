# Operational runbook

## Before approval

1. Confirm the source revision is reviewed and expected.
2. Inspect CodeBuild test and ECR scan results. The build must pass with zero HIGH and CRITICAL findings under the configured basic scanner.
3. Review training job status, metrics and baseline comparison in the train build logs. Check candidate metadata in SageMaker Model Registry.
4. Confirm the expected endpoint size, quotas and budget. Approve only the intended execution.

## Monitoring

- CodePipeline: stage/action statuses and manual approvals.
- CodeBuild: `/aws/codebuild/<project>-build`, `-train`, `-deploy` logs.
- SageMaker: training and endpoint logs under `/aws/sagemaker/`.
- CloudWatch: endpoint variant `AllTraffic`, `Invocation5XXErrors`, `ModelLatency` (microseconds), and `Invocations`.
- Review alarm thresholds and test realistic traffic. The demo does not send SNS notifications and does not generate continuous load.

## Failure recovery

| Failure | Suggested action |
|---|---|
| Source connection pending | Complete GitHub authorization and verify repository permissions. |
| ECR scan blocked | Inspect findings, update base image/dependencies, commit and rebuild. |
| Training failed | Review SageMaker logs, IAM/KMS access, instance quotas, and input artifacts. |
| Gate failed | Review data and metric thresholds; do not bypass a failed gate. |
| Approval rejected or expired | Review the candidate, mark rejected in registry if appropriate, start a fresh run. |
| Deployment failed | Inspect endpoint status, CloudWatch alarms and CodeBuild logs. If rollback succeeded, prior config should be active. |
| CodeBuild timeout or interrupted release | Check the actual SageMaker job/endpoint status before retrying. A build timeout does not necessarily stop a remote job. |

For manual rollback on an existing InService endpoint, identify a known-good retained endpoint configuration:

```bash
aws sagemaker describe-endpoint --endpoint-name aws-mlops-demo-endpoint
aws sagemaker list-endpoint-configs --name-contains aws-mlops-demo-
# Replace the value below with the verified prior config name.
aws sagemaker update-endpoint --endpoint-name aws-mlops-demo-endpoint --endpoint-config-name VERIFIED_PREVIOUS_CONFIG
aws sagemaker wait endpoint-in-service --endpoint-name aws-mlops-demo-endpoint
```

Do not delete models, configurations, images or S3 objects still needed for deployment or rollback.

## Shutdown checklist

- Ensure no pipeline executions or training jobs are running. Disable new triggers or stop source changes first.
- Delete endpoint, endpoint configs, models and package versions using the cleanup script, after confirming the project prefix is dedicated to this demo.
- If you need to stop billing for inference immediately, delete the endpoint directly and wait for deletion; keep the other resources for later analysis.
- Export required S3 data before deleting its encryption key. Review and explicitly allow destructive cleanup for S3 versions and ECR images if appropriate.
- Run Terraform destroy. Check retained CloudWatch logs, externally created connection, training jobs, and Cost Explorer for remaining charges.
