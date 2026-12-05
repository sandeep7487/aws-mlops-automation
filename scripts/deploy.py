"""Deploy only a registered candidate after CodePipeline manual approval."""
import json
import os
from pathlib import Path
import boto3
from botocore.exceptions import ClientError
from mlops.data import SAMPLE
from mlops.gate import validate


def smoke(runtime, endpoint):
    result = runtime.invoke_endpoint(EndpointName=endpoint, ContentType="application/json",
        Body=json.dumps({"instances": SAMPLE}).encode())
    payload = json.loads(result["Body"].read())
    if len(payload["predictions"]) != 1 or payload["predictions"][0] not in (0, 1) or not 0 <= payload["probabilities"][0] <= 1:
        raise RuntimeError(f"Smoke test failed: {payload}")
    print(payload)


def wait(sm, endpoint, expected):
    sm.get_waiter("endpoint_in_service").wait(EndpointName=endpoint, WaiterConfig={"Delay": 30, "MaxAttempts": 120})
    actual = sm.describe_endpoint(EndpointName=endpoint)["EndpointConfigName"]
    if actual != expected:
        raise RuntimeError(f"Endpoint rolled back or unexpected config: {actual}")


def main():
    release = json.loads(Path(os.environ["CODEBUILD_SRC_DIR_Release"], "release.json").read_text())
    validate(release["metrics"], float(os.environ["MIN_F1"]))
    sm, runtime = boto3.client("sagemaker"), boto3.client("sagemaker-runtime")
    endpoint, run = os.environ["ENDPOINT"], release["run"]
    package = sm.describe_model_package(ModelPackageName=release["package"])
    container = package["InferenceSpecification"]["Containers"][0]
    if package["ModelPackageGroupName"] != os.environ["MODEL_GROUP"] or container["Image"] != release["image"] or container["ModelDataUrl"] != release["artifact"]:
        raise ValueError("Registry package does not match release")
    if package["ModelApprovalStatus"] == "Rejected":
        raise ValueError("Registry candidate was rejected")
    # This build is reached only after the manual CodePipeline approval action.
    sm.update_model_package(ModelPackageArn=release["package"], ModelApprovalStatus="Approved")
    previous = None
    try:
        existing = sm.describe_endpoint(EndpointName=endpoint)
        if existing["EndpointStatus"] != "InService":
            raise RuntimeError("Endpoint is not InService; inspect before redeploying")
        previous = existing["EndpointConfigName"]
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ValidationException" or "could not find" not in str(exc).lower():
            raise
    sm.create_model(ModelName=run, ExecutionRoleArn=os.environ["SM_ROLE"],
                    PrimaryContainer={"ModelPackageName": release["package"]}, EnableNetworkIsolation=True)
    sm.create_endpoint_config(EndpointConfigName=run, ProductionVariants=[{"VariantName": "AllTraffic", "ModelName": run,
        "InitialInstanceCount": 1, "InstanceType": os.environ["INFERENCE_INSTANCE"], "InitialVariantWeight": 1.0}])
    try:
        if previous:
            sm.update_endpoint(EndpointName=endpoint, EndpointConfigName=run, DeploymentConfig={
                "BlueGreenUpdatePolicy": {"TrafficRoutingConfiguration": {"Type": "ALL_AT_ONCE", "WaitIntervalInSeconds": 300},
                    "TerminationWaitInSeconds": 300, "MaximumExecutionTimeoutInSeconds": 3600},
                "AutoRollbackConfiguration": {"Alarms": [{"AlarmName": os.environ["ERROR_ALARM"]}, {"AlarmName": os.environ["LATENCY_ALARM"]}]}})
        else:
            sm.create_endpoint(EndpointName=endpoint, EndpointConfigName=run)
        wait(sm, endpoint, run)
        smoke(runtime, endpoint)
    except Exception:
        # Avoid competing with an ongoing deployment or SageMaker-managed rollback.
        status = sm.describe_endpoint(EndpointName=endpoint)
        if status["EndpointStatus"] == "InService" and status["EndpointConfigName"] == run and previous:
            sm.update_endpoint(EndpointName=endpoint, EndpointConfigName=previous)
            wait(sm, endpoint, previous)
        elif not previous and status["EndpointStatus"] in {"InService", "Failed"}:
            sm.delete_endpoint(EndpointName=endpoint)
        raise


if __name__ == "__main__":
    main()
