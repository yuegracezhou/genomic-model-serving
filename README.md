# Genomic Model Serving

A local deployment project for a small research model using MLflow, Docker, Kubernetes (kind) and Helm.

## Environment check

Run `python3 scripts/check_env.py` from the project directory (Windows: `py -3 scripts/check_env.py`). The check uses the Python standard library. It does not install packages, create clusters, or change Git settings. GitHub CLI and Conda are optional.

## Planned verification

- Compare local and container predictions on fixed test inputs.
- Deploy to a local kind cluster and verify service readiness.
- Test replica scaling, a Helm upgrade and a rollback to the original image.
