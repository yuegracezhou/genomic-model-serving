# Deploy the classifier

Start in the repository root. The current API and Helm chart default to
`0.2.0`. Use the same MLflow run throughout. The original deployment used
Docker Desktop on an Intel Mac, kind 0.33.0, Kubernetes 1.36.4 and Helm 4.3.3.
This local demo has no authentication. Bind ports to localhost and load
only trusted model artifacts.

## Run locally

Use Python 3.10 with Bash or Zsh. Run the commands from the repository root.
The first training run downloads the public dataset and checks its SHA-256.
No MLflow server or cloud credentials are required.

```bash
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --only-binary=:all: -r requirements.txt
python scripts/train.py
python scripts/verify_model.py
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, open the repository and check the running API.

```bash
source .venv/bin/activate
curl -fsS http://127.0.0.1:8000/version
python scripts/verify_api.py
```

Open [the interactive API docs](http://127.0.0.1:8000/docs) to try a request.
The verifier checks six held-out examples from the same training run.
Keep `artifacts/latest.txt` and its run directory together until the checks finish.

| Endpoint | Purpose |
| --- | --- |
| `POST /predict` | Accept one JSON field, `sequence`, containing 60 uppercase characters from `ACGTNDRS`. Return a class, probabilities and run ID. |
| `GET /health` | Check that the HTTP process responds. |
| `GET /ready` | Check that the model has loaded and return its run ID. |
| `GET /version` | Return the application version and run ID. Available from `0.2.0`. |

Stop Uvicorn with Ctrl+C before moving on to Docker.

## Package one model

```bash
source .venv/bin/activate
python scripts/check_env.py
export MODEL_RUN_ID="$(cat artifacts/latest.txt)"
docker build --build-arg MODEL_RUN_ID="$MODEL_RUN_ID" -t genomic-model-serving:0.2.0 .
docker run -d --name genomic-local -p 127.0.0.1:8001:8000 genomic-model-serving:0.2.0
python scripts/verify_api.py --url http://127.0.0.1:8001
curl -fsS http://127.0.0.1:8001/version
```

The [Dockerfile](../Dockerfile) installs Linux dependencies, copies the API
and includes only the selected run's model directory. The process runs as
UID 10001. The training data, MLflow history and reference predictions stay
on the host. A run ID mismatch usually means the local model changed after
the image was built.

After verifying the standalone container, stop and remove that container.

```bash
docker stop genomic-local
docker rm genomic-local
```

## Load the image into kind

Run the create command once. If `genomic-serving` already exists, skip it.
Use a fresh cluster for a clean reproduction. Creating a cluster may change
your active kubectl context. The commands below target it explicitly.

```bash
kind get clusters
kind create cluster --name genomic-serving --image kindest/node:v1.36.4 --wait 5m
```

```bash
kubectl --context kind-genomic-serving get nodes
kind load docker-image genomic-model-serving:0.2.0 --name genomic-serving
docker exec genomic-serving-control-plane crictl images | grep genomic-model-serving
```

The cluster uses a local image with pull policy `Never`. Each Pod requests
250m CPU and 384 MiB of memory with limits of 1 CPU and 1 GiB. Three probes
check startup, readiness and liveness. Startup allows roughly two minutes
for imports and model loading. Readiness controls traffic to the Pod.

## Install the Helm chart

The release name is `genomic`. The namespace `genomic-demo` is separate from
the [upgrade exercise](rollout.md). For the exercise alone, skip this install
and follow that guide after loading the image.

```bash
chart=./charts/genomic-model-serving
helm lint "$chart" --strict
helm template genomic "$chart" -n genomic-demo
helm install genomic "$chart" --kube-context kind-genomic-serving \
  -n genomic-demo --create-namespace --wait --timeout 3m
kubectl --context kind-genomic-serving -n genomic-demo get deploy,pods,svc
kubectl --context kind-genomic-serving -n genomic-demo port-forward \
  --address 127.0.0.1 service/genomic 8003:80
```

In a second terminal, from the project root, run

```bash
source .venv/bin/activate
python scripts/verify_api.py --url http://127.0.0.1:8003
```

The tunnel reaches one selected Pod. To exercise cluster DNS and the Service
itself, send a request from inside the cluster.

```bash
kubectl --context kind-genomic-serving -n genomic-demo exec deployment/genomic -- \
  python -c 'import requests; r=requests.get("http://genomic/ready",timeout=10); r.raise_for_status(); print(r.json())'
```

## Alternative deployment with plain manifests

The [manifests](../k8s) run the same application in `genomic-plain`. They
can coexist with the Helm release. Forward the Service in one terminal.

```bash
kubectl --context kind-genomic-serving apply -f k8s/
kubectl --context kind-genomic-serving -n genomic-plain rollout status deployment/genomic-model-serving --timeout=180s
kubectl --context kind-genomic-serving -n genomic-plain port-forward \
  --address 127.0.0.1 service/genomic-model-serving 8002:80
```

From another terminal with the virtual environment active, run
`python scripts/verify_api.py --url http://127.0.0.1:8002`.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `ErrImageNeverPull` | Compare the requested tag with `crictl images` on the kind node. Load the missing tag into the named cluster. |
| Pod stuck in `Pending` | Inspect scheduling events and available CPU and memory. A rolling update may need room for an additional Pod. |
| Port forwarding stopped | Restart the tunnel if the selected Pod was replaced. |
| `/version` returns 404 | Check the actual image. Only the newer application implements that route. |

Use the appropriate namespace and resource name when diagnosing a different release.

```bash
kubectl --context kind-genomic-serving -n genomic-demo describe pods
kubectl --context kind-genomic-serving -n genomic-demo logs deployment/genomic --tail=50
helm status genomic --kube-context kind-genomic-serving -n genomic-demo
```

## Cleanup

Stop each tunnel with Ctrl+C. Run only the commands for resources created by
this guide. The plain manifests use a dedicated namespace. The commands leave
the kind cluster and namespaces in place.

```bash
helm uninstall genomic --kube-context kind-genomic-serving -n genomic-demo
kubectl --context kind-genomic-serving delete -f k8s/service.yaml -f k8s/deployment.yaml
```
