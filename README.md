# AWS MLOps Automation Pipeline

[![Repository checks](https://img.shields.io/badge/CI-GitHub%20Actions-blue)](.github/workflows/ci.yml) ![Python](https://img.shields.io/badge/Python-3.12-blue) ![Terraform](https://img.shields.io/badge/Terraform-IaC-7B42BC) ![AWS](https://img.shields.io/badge/AWS-SageMaker%20AI-FF9900)

An end-to-end, production-oriented **reference implementation** demonstrating how DevOps practices can automate the machine learning lifecycle on AWS. It trains a reproducible binary classifier, packages a custom container, enforces quality and image-security gates, registers model versions, and deploys approved candidates to a SageMaker AI endpoint.

This is a standalone portfolio demonstration using generated data, not a claim of a production deployment or an implementation at any employer. No proprietary code, credentials, or customer data are required.

## Architecture

```mermaid
flowchart TD
    G[GitHub repository] --> P[AWS CodePipeline]
    P --> B[CodeBuild: unit tests and Docker build]
    B --> E[Amazon ECR: immutable image and scan]
    E --> T[CodeBuild: orchestrate training]
    T --> D[Amazon S3: versioned dataset]
    D --> S[SageMaker AI training job]
    E --> S
    S --> A[Amazon S3: model artifact and metrics]
    A --> V{Quality gate}
    V -->|Fail| F[Stop pipeline]
    V -->|Pass| R[SageMaker Model Registry]
    R --> M{Manual approval}
    M -->|Approved| C[CodeBuild: deploy and smoke test]
    M -->|Rejected| F
    C --> H[SageMaker real-time endpoint]
    H --> W[CloudWatch metrics and alarms]
    W -. Update rollback .-> H
    I[Terraform: IAM, KMS, S3, ECR, pipeline, alarms] -. Provisions .-> P
    I -. Provisions .-> R
```

## Technology stack

| Layer | Implementation |
|---|---|
| Source and CI | GitHub, GitHub Actions, AWS CodeConnections |
| Release orchestration | AWS CodePipeline V2, three CodeBuild projects |
| Machine learning | Python, NumPy, scikit-learn, SageMaker AI training |
| Containers | Docker, Amazon ECR with immutable tags and basic scanning |
| Storage | Amazon S3 versioning, AWS KMS encryption |
| Governance | Model Registry, F1 and baseline gate, manual release approval |
| Serving | SageMaker real-time endpoint, /ping and /invocations |
| Observability | CloudWatch logs, 5xx and p95 model latency alarms |
| Infrastructure | Terraform, separate IAM roles for pipeline/build/train/deploy/runtime |

AWS CodeDeploy is not used: SageMaker's native CreateEndpoint/UpdateEndpoint and deployment guardrails manage model releases. Terraform is applied separately by an infrastructure operator, rather than granting the application pipeline broad infrastructure permissions.

## Repository structure

```text
aws-mlops-automation/
├── .github/workflows/ci.yml
├── buildspec/
│   ├── build.yml
│   ├── train.yml
│   └── deploy.yml
├── docs/
│   ├── architecture.md
│   └── runbook.md
├── mlops/
│   ├── data.py
│   ├── train.py
│   ├── gate.py
│   ├── serve.py
│   └── entrypoint.py
├── scripts/
│   ├── build.sh
│   ├── scan.py
│   ├── train_register.py
│   ├── deploy.py
│   └── cleanup.py
├── terraform/
├── tests/test_mlops.py
├── Dockerfile
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

## 1. Run locally (no AWS account required)

Prerequisites: Python 3.12, Git, and optionally Docker. Run from the repository root using Bash, macOS/Linux or Windows Git Bash/WSL.

```bash
git clone https://github.com/sandeep7487/aws-mlops-automation.git
cd aws-mlops-automation
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m mlops.data --output local-output/dataset.npz
python -m mlops.entrypoint train --dataset local-output/dataset.npz --model-dir local-output/model
```

The model uses a deterministic synthetic dataset of 2,400 rows and eight numerical features. A stratified 75/25 split keeps evaluation data out of training. The scaler and classifier are fitted together to prevent preprocessing leakage. The quality gate requires F1 >= 0.75 and an improvement of at least 0.05 over a most-frequent-class baseline.

Outputs: local-output/model/model.joblib and local-output/model/metrics.json. These files are excluded from Git.

### Local inference

```bash
SM_MODEL_DIR=local-output/model python -m mlops.entrypoint serve
```

In another terminal:

```bash
curl -fsS http://localhost:8080/ping
curl -fsS -X POST http://localhost:8080/invocations -H 'Content-Type: application/json' -d '{"instances":[[0,0,0,0,0,0,0,0]]}'
```

The response contains a binary prediction and a probability for class 1. Stop the local server with Ctrl+C.

### Docker smoke test (optional)

```bash
docker build -t aws-mlops:local .
docker run --rm -p 8080:8080 -v "$(pwd)/local-output/model:/opt/ml/model:ro" aws-mlops:local serve
```

Run the same curl requests. Only load model artifacts you trust: joblib uses pickle-based serialization.

## 2. Continuous integration

GitHub Actions runs tests, builds the Docker image and validates Terraform without deploying AWS resources. Use branch protection and mandatory review on main before connecting it to AWS.

## 3. Provision AWS infrastructure (optional; billable)

Use a disposable AWS account/environment. Install AWS CLI v2 and Terraform 1.6+. Configure temporary AWS credentials or SSO; never commit access keys. Confirm identity and region:

```bash
aws sts get-caller-identity
export AWS_DEFAULT_REGION=us-east-1
```

1. In the AWS Developer Tools console, create a GitHub connection and complete authorization. It must be AVAILABLE, in the selected region, with repository access.
2. Confirm SageMaker training/endpoint instance quotas and regional availability. Defaults are ml.m5.large for both.
3. Ensure ECR basic scanning with scan-on-push. HIGH or CRITICAL findings block the demo; remediate rather than bypass.
4. Copy the example variables and set github_repository to sandeep7487/aws-mlops-automation and connection_arn to your authorized connection ARN.

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars before running the following commands.
terraform init
terraform fmt -recursive
terraform validate
terraform plan -out=tfplan
terraform apply tfplan
terraform output
cd ..
```

Review the plan and IAM policies against account guardrails. Save the Terraform lock file in Git after initialization; keep state and plan files private. For team usage, configure an encrypted remote state backend with locking.

## 4. Run the AWS pipeline

A push to the configured GitHub branch triggers the pipeline. You can also start it manually:

```bash
aws codepipeline start-pipeline-execution --name aws-mlops-demo
```

| Stage | Operation | Failure behavior |
|---|---|---|
| Source | Pull exact GitHub revision | Stop if connection fails |
| BuildAndScan | Run tests, build/push image, check ECR scan | Stop if tests or security gate fail |
| TrainValidateRegister | Upload unique dataset, train, enforce gate, register pending package | Stop if job or gate fails |
| Approval | Review metrics, image scan, candidate and cost | No deployment without approval |
| DeployAndSmokeTest | Approve package, create/update endpoint, invoke test request | Fail build; attempt rollback on failed smoke test |

Inspect CodeBuild logs and Model Registry before approving. A rejected pipeline approval leaves the registry candidate pending; mark it rejected separately if required. Do not start deploy builds directly. CodePipeline uses queued executions to avoid overlapping normal releases.

The registered package captures source revision, image digest and evaluation F1. Image tags are immutable and dataset/artifact keys are unique per training run. Retain these objects for rollback.

## 5. Invoke the deployed model

Only run after successful deployment. IAM credentials need sagemaker:InvokeEndpoint on the demo endpoint.

```bash
aws sagemaker describe-endpoint --endpoint-name aws-mlops-demo-endpoint
printf '%s' '{"instances":[[0,0,0,0,0,0,0,0]]}' > request.json
aws sagemaker-runtime invoke-endpoint --endpoint-name aws-mlops-demo-endpoint --content-type application/json --body fileb://request.json response.json
cat response.json
```

See the [operational runbook](docs/runbook.md) for monitoring, failures and cleanup.

## 6. Security and governance

- Separate IAM roles and resource-scoped permissions where supported.
- Private, versioned S3 bucket encrypted with a customer-managed KMS key, TLS-only policy, encrypted pipeline artifacts.
- Immutable ECR tags, vulnerability scanning and blocking gate.
- SageMaker training and model containers use network isolation.
- Manual approval, model registry and traceable release manifests.
- No stored credentials; use temporary credentials and AWS CodeConnections.
- Privileged Docker builds are isolated to the build project. Only connect a trusted repository.

These are baseline controls, not a compliance certification. Production environments should additionally use separate accounts, private networking, artifact signing, protected release pipelines, secrets management and IAM policy validation.

## 7. Monitoring and cost management

CloudWatch alarms track model 5xx errors and p95 model latency above 500 ms. On endpoint updates, SageMaker blue/green deployment guardrails use these alarms to initiate rollback when applicable. Missing data is treated as non-breaching, so meaningful rollback monitoring requires traffic. The first deployment has no previous version to restore.

**Cost warning:** real-time endpoints incur charges even when idle. Training, CodeBuild, CodePipeline, S3, ECR, KMS and CloudWatch can also incur charges. Configure a budget and remove resources when finished.

### Cleanup

Stop source changes and ensure the pipeline is not executing before cleanup.

```bash
python -m scripts.cleanup --project aws-mlops-demo --yes
```

This permanently removes matching demo resources. Use a unique project name and isolated account. For a disposable environment, explicitly set force_destroy_demo_data = true in terraform.tfvars, then:

```bash
terraform -chdir=terraform destroy
```

The default is false to protect S3 objects and ECR images. Export required data before deleting the encryption key. Check retained CloudWatch logs, training jobs and the separately created connection.

## Validation status

**9 local tests passed** in the authoring environment. The synthetic-data run produced accuracy 0.8300, precision 0.8119, recall 0.8605, F1 0.8355 and baseline F1 0.6681 (600 held-out samples). These are demonstration results, not production performance. Docker builds, Terraform provider validation and live AWS deployment were not executed in the authoring environment. GitHub Actions is configured to perform Docker/Terraform checks; cloud deployment requires account-specific validation.

## Roadmap

- SageMaker Model Monitor and scheduled drift checks with ground truth.
- Independent evaluation dataset and real business KPI thresholds.
- EventBridge-triggered retraining, managed spot training and endpoint autoscaling.
- Separate dev/acceptance/prod accounts and private networking.
- Production HTTP server, load testing, canary traffic and alert notifications.
- Dedicated infrastructure pipeline with Terraform plan, approval and apply.

## References

- [SageMaker custom inference container contract](https://docs.aws.amazon.com/sagemaker/latest/dg/your-algorithms-inference-code.html)
- [SageMaker CreateTrainingJob API](https://docs.aws.amazon.com/sagemaker/latest/APIReference/API_CreateTrainingJob.html)
- [GitHub connection source action](https://docs.aws.amazon.com/codepipeline/latest/userguide/action-reference-CodestarConnectionSource.html)
- [SageMaker blue/green deployment guardrails](https://docs.aws.amazon.com/sagemaker/latest/dg/deployment-guardrails-blue-green.html)
- [SageMaker CloudWatch metrics](https://docs.aws.amazon.com/sagemaker/latest/dg/monitoring-cloudwatch.html)
