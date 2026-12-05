"""Wait for ECR basic scan; block HIGH and CRITICAL findings."""
import argparse
import os
import time
import boto3
from botocore.exceptions import ClientError


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tag", required=True)
    args = p.parse_args()
    ecr = boto3.client("ecr")
    for _ in range(90):
        try:
            result = ecr.describe_image_scan_findings(repositoryName=os.environ["ECR_REPOSITORY"], imageId={"imageTag": args.tag})
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ScanNotFoundException":
                raise
            time.sleep(10)
            continue
        status = result["imageScanStatus"]["status"]
        if status == "COMPLETE":
            counts = result["imageScanFindings"].get("findingSeverityCounts", {})
            print(counts)
            if counts.get("HIGH", 0) or counts.get("CRITICAL", 0):
                raise SystemExit("ECR scan rejected image")
            return
        if status not in {"IN_PROGRESS", "PENDING"}:
            raise SystemExit(f"Unexpected scan status: {status}; check ECR basic scan configuration")
        time.sleep(10)
    raise TimeoutError("ECR scan timed out")


if __name__ == "__main__":
    main()
