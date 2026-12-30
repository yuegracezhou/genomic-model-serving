# Genomic Model Serving

Python and FastAPI service that classifies DNA splice junctions. The FastAPI endpoint
accepts a 60-base sequence and returns the predicted class, class probabilities
and the MLflow run ID.

The deployment uses Docker and Helm on a local, single-node Kubernetes cluster
created with kind. The same trained model ran across two API versions. After
a rolling upgrade and rollback, all three replicas were ready and the six
reference predictions still matched.

[API](app/main.py) · [Helm chart](charts/genomic-model-serving) · [Deployment guide](docs/deployment.md) · [Rollout results](docs/rollout.md#observed-results) · [Project structure](#project-structure)

## Implementation

- **Training and evaluation.** A scikit-learn pipeline combines position-wise
  one-hot encoding with logistic regression. The [training script](scripts/train.py)
  logs parameters and test metrics in MLflow and saves the fitted pipeline.
- **Model serving.** Each FastAPI process loads the model once at startup.
  Pydantic validates incoming requests. Separate health and readiness endpoints
  report whether the process responds and whether the model has loaded.
- **Deployment.** The [Docker image](Dockerfile) packages the API and model
  together and runs as a non-root user. The [Kubernetes manifests](k8s)
  define startup, readiness and liveness probes. The [Helm chart](charts/genomic-model-serving/values.yaml)
  exposes the image tag, replica count, service port and CPU and memory settings.

## Deployment checks

| Test | Observed result |
| --- | --- |
| [Prediction consistency](scripts/verify_api.py) | All six class predictions matched across local Python, Docker and Kubernetes. Class probabilities agreed within an absolute tolerance of `1e-6`. |
| [Input validation](app/main.py) | All three malformed requests returned HTTP 422. |
| [Scaling](docs/rollout.md#scale-and-replace-one-pod) | The Deployment scaled from one to three ready replicas. The Service had three endpoints. |
| [Pod replacement](docs/rollout.md#scale-and-replace-one-pod) | Kubernetes replaced the deleted Pod. The other two Pods kept their original UIDs. |
| [Upgrade and rollback](docs/rollout.md#observed-results) | Helm revision 4 restored revision 2. All three replicas ran `0.1.0` again. The `/version` endpoint introduced in `0.2.0` returned HTTP 404 as expected. |

The [rollout notes](docs/rollout.md#observed-results) cover an image-loading
error during the upgrade and how to check the running image against Helm metadata.

## Architecture

```mermaid
flowchart LR
    T["Training pipeline"] --> M["MLflow model"]
    M --> B["Docker image"]
    B --> D["Deployment"]
    H["Helm chart"] --> D
    H --> S["ClusterIP Service"]
    D -->|Manages| P["FastAPI Pods"]
    S -->|Routes requests| P
```

## Project structure

```text
genomic-model-serving/
├── app/
│   ├── __init__.py
│   └── main.py                  # FastAPI routes and model loading
├── scripts/
│   ├── train.py                 # Training, evaluation and MLflow tracking
│   ├── verify_model.py          # Check the reloaded model
│   ├── verify_api.py            # Test predictions and input validation
│   ├── check_env.py             # Check local deployment tools
│   └── build_baseline.sh        # Build the earlier API for rollback tests
├── charts/
│   └── genomic-model-serving/
│       ├── Chart.yaml           # Helm chart metadata
│       ├── values.yaml          # Default deployment settings
│       └── templates/
│           ├── deployment.yaml  # Pod configuration and health probes
│           └── service.yaml     # Service ports and Pod selection
├── k8s/                         # Standalone Kubernetes manifests
│   ├── 00-namespace.yaml
│   ├── deployment.yaml
│   └── service.yaml
├── docs/
│   ├── deployment.md            # Setup, deployment and troubleshooting
│   └── rollout.md               # Scaling, recovery and release history
├── examples/
│   └── baseline.patch           # Restore the original API in a build copy
├── Dockerfile                   # Build the model serving image
├── requirements.txt             # Python dependencies
├── .dockerignore
├── .gitignore
└── README.md
```

## Model evaluation

The [UCI splice junction dataset](https://doi.org/10.24432/C5M888)
(1991, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) contains
3,190 records. The three classes are exon–intron (EI), intron–exon (IE)
and neither (N). Some record names reveal the label, so the classifier
uses only sequence data. Removing duplicates and excluding one sequence
with conflicting labels left 3,004 examples.

The classifier achieved **96.17% accuracy** and **0.9567 macro F1** on 601
held-out examples after training on 2,403 examples. The stratified split
used seed 42. Related sequences may occur in both sets, so these results
do not establish performance on unseen genes.

## Run locally

[Start the API with Python 3.10](docs/deployment.md#run-locally) or
[build and deploy the Docker image](docs/deployment.md#package-one-model).
The [rollout guide](docs/rollout.md) covers both application versions.
