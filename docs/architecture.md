# Architecture and design decisions

The system separates infrastructure management, candidate creation, quality validation and release approval. Terraform bootstraps shared resources; application commits trigger the model release pipeline. This avoids giving application builds permission to create arbitrary IAM or network resources.

## Artifact contracts

| Artifact | Producer | Consumer | Content |
|---|---|---|---|
| Source | CodeConnections | All builds | Exact GitHub revision |
| Candidate | Build project | Train project | Image URI, digest, source revision |
| Dataset | Train project | SageMaker | Unique S3 path, deterministic synthetic dataset |
| Model | SageMaker | Train gate and endpoint | `model.tar.gz` containing model and metrics |
| Release | Train project | Deploy project | Candidate details, training name, package ARN, metrics |

ECR image tags cannot be overwritten. S3 versions and unique paths preserve lineage. The training role creates a registry package but cannot deploy. The deploy role can mark a package approved and deploy after CodePipeline's approval action; external access to this role and its build project must remain restricted.

## Threat model and limitations

- Protect the trusted source branch and AWS account: modified repository code can execute within CodeBuild roles. Manual approval is not an independent cryptographic attestation.
- Synthetic training data and fixed random seeds are for reproducibility, not evidence of real-world predictive performance.
- Validation runs on a held-out portion of the generated dataset; it is not an independent production evaluation service. Metrics are produced by the same trusted training image.
- The HTTP server uses Python's standard library for a small demo. Replace with a hardened serving stack before exposing it to high-volume production traffic.
- KMS protects S3 and pipeline artifacts, while ECR uses AES-256 server-side encryption. Volume encryption uses service defaults. Additional customer-managed volume keys, VPC controls and multi-account isolation are production decisions.
- CodeDeploy is not required for SageMaker native deployments. Terraform does not own dynamic model and endpoint resources; release and cleanup scripts do.
- CloudWatch alarms cover operational latency and errors; drift detection, ground-truth quality monitoring, automatic retraining, and scaling are extensions.
