"""Delete runtime resources created by this project; requires explicit confirmation."""
import argparse
import boto3
from botocore.exceptions import ClientError


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--project', required=True)
    p.add_argument('--yes', action='store_true', required=True)
    args = p.parse_args()
    prefix = args.project
    sm = boto3.client('sagemaker')
    endpoint = prefix + '-endpoint'
    try:
        sm.describe_endpoint(EndpointName=endpoint)
    except ClientError as exc:
        if exc.response['Error']['Code'] != 'ValidationException' or 'could not find' not in str(exc).lower():
            raise
    else:
        sm.delete_endpoint(EndpointName=endpoint)
        sm.get_waiter('endpoint_deleted').wait(EndpointName=endpoint, WaiterConfig={'Delay': 30, 'MaxAttempts': 120})
    for operation, collection, name, delete in [('list_endpoint_configs', 'EndpointConfigs', 'EndpointConfigName', 'delete_endpoint_config'),
            ('list_models', 'Models', 'ModelName', 'delete_model')]:
        items = [item[name] for page in sm.get_paginator(operation).paginate(NameContains=prefix + '-') for item in page[collection] if item[name].startswith(prefix + '-')]
        for item in items:
            getattr(sm, delete)(**{name: item})
    group = prefix + '-models'
    packages = [x['ModelPackageArn'] for page in sm.get_paginator('list_model_packages').paginate(ModelPackageGroupName=group) for x in page['ModelPackageSummaryList']]
    for arn in packages:
        sm.delete_model_package(ModelPackageName=arn)
    print('Runtime resources removed. Review S3/ECR data before Terraform destroy.')


if __name__ == '__main__':
    main()
