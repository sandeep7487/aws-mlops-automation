"""Train on SageMaker, validate a small JSON artifact, and register a candidate."""
import json
import os
import tarfile
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse
import boto3
from mlops.data import generate
from mlops.gate import validate


def main():
    candidate = json.loads(Path(os.environ["CODEBUILD_SRC_DIR_Candidate"], "candidate.json").read_text())
    bucket, prefix = os.environ["BUCKET"], os.environ["PROJECT"]
    run = f"{prefix}-{uuid.uuid4().hex[:12]}"
    image = candidate["image"]
    s3, sm = boto3.client("s3"), boto3.client("sagemaker")
    key = f"datasets/{run}/dataset.npz"
    with tempfile.TemporaryDirectory() as tmp:
        dataset = Path(tmp, "dataset.npz")
        generate(dataset)
        s3.upload_file(str(dataset), bucket, key)
        sm.create_training_job(TrainingJobName=run, RoleArn=os.environ["SM_ROLE"],
            AlgorithmSpecification={"TrainingImage": image, "TrainingInputMode": "File"},
            InputDataConfig=[{"ChannelName": "train", "DataSource": {"S3DataSource": {
                "S3DataType": "S3Prefix", "S3Uri": f"s3://{bucket}/datasets/{run}/", "S3DataDistributionType": "FullyReplicated"}}}],
            OutputDataConfig={"S3OutputPath": f"s3://{bucket}/models/"},
            ResourceConfig={"InstanceType": os.environ["TRAIN_INSTANCE"], "InstanceCount": 1, "VolumeSizeInGB": 10},
            StoppingCondition={"MaxRuntimeInSeconds": 1800}, EnableNetworkIsolation=True,
            Tags=[{"Key": "Project", "Value": prefix}])
        sm.get_waiter("training_job_completed_or_stopped").wait(TrainingJobName=run, WaiterConfig={"Delay": 30, "MaxAttempts": 100})
        desc = sm.describe_training_job(TrainingJobName=run)
        if desc["TrainingJobStatus"] != "Completed":
            raise RuntimeError(f"Training not completed: {desc['TrainingJobStatus']}")
        artifact = desc["ModelArtifacts"]["S3ModelArtifacts"]
        uri = urlparse(artifact)
        archive = Path(tmp, "model.tar.gz")
        s3.download_file(uri.netloc, uri.path.lstrip("/"), str(archive))
        # Read only metrics, never extract or deserialize untrusted archives in CI.
        with tarfile.open(archive, "r:gz") as tar:
            members = [m for m in tar.getmembers() if m.name in {"metrics.json", "./metrics.json"} and m.isfile()]
            if len(members) != 1 or members[0].size > 16384:
                raise ValueError("Missing or invalid metrics.json")
            metrics = json.load(tar.extractfile(members[0]))
        validate(metrics, float(os.environ["MIN_F1"]))
    result = sm.create_model_package(ModelPackageGroupName=os.environ["MODEL_GROUP"],
        ModelPackageDescription=f"Validated candidate {run}", ModelApprovalStatus="PendingManualApproval",
        InferenceSpecification={"Containers": [{"Image": image, "ModelDataUrl": artifact}],
            "SupportedContentTypes": ["application/json"], "SupportedResponseMIMETypes": ["application/json"]},
        CustomerMetadataProperties={"revision": candidate["revision"][:250], "f1": str(metrics["f1"]), "image_digest": candidate["digest"]})
    package = result["ModelPackageArn"]
    for _ in range(80):
        status = sm.describe_model_package(ModelPackageName=package)["ModelPackageStatus"]
        if status == "Completed":
            break
        if status not in {"Pending", "InProgress"}:
            raise RuntimeError(f"Model registration failed: {status}")
        time.sleep(15)
    else:
        raise TimeoutError("Model package registration timed out")
    release = {**candidate, "run": run, "artifact": artifact, "package": package, "metrics": metrics}
    Path("release.json").write_text(json.dumps(release, indent=2))
    print(json.dumps(release, indent=2))


if __name__ == "__main__":
    main()
