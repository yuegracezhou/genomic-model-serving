#!/usr/bin/env bash
# Build the original API in a temporary context without editing the checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
run_id=$(cat artifacts/latest.txt)
[[ "$run_id" =~ ^[0-9a-f]{32}$ && -f "artifacts/$run_id/model/MLmodel" ]] || {
    echo 'Train the model first.' >&2
    exit 1
}
context=$(mktemp -d)
trap 'rm -rf "$context"' EXIT
mkdir -p "$context/artifacts/$run_id" "$context/app"
cp Dockerfile .dockerignore requirements.txt "$context/"
cp app/*.py "$context/app/"
cp -R "artifacts/$run_id/model" "$context/artifacts/$run_id/"
(cd "$context" && git apply --no-index -) < examples/baseline.patch
docker build --build-arg MODEL_RUN_ID="$run_id" -t genomic-model-serving:0.1.0 "$context"
