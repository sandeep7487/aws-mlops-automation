#!/usr/bin/env bash
set -euo pipefail
registry="${ECR_URI%%/*}"
tag="build-$(python -c 'import uuid; print(uuid.uuid4().hex)')"
image="$ECR_URI:$tag"
aws ecr get-login-password | docker login --username AWS --password-stdin "$registry"
docker build -t "$image" .
docker push "$image"
python -m scripts.scan --tag "$tag"
IMAGE_TAG="$tag" python - <<'PY'
import json, os, boto3
repo = os.environ['ECR_REPOSITORY']
tag = os.environ['IMAGE_TAG']
digest = boto3.client('ecr').describe_images(repositoryName=repo, imageIds=[{'imageTag': tag}])['imageDetails'][0]['imageDigest']
with open('candidate.json', 'w') as f:
    json.dump({'image': os.environ['ECR_URI'] + ':' + tag, 'digest': digest,
               'revision': os.environ.get('SOURCE_REVISION') or os.environ.get('CODEBUILD_RESOLVED_SOURCE_VERSION', 'unknown')}, f, indent=2)
PY
