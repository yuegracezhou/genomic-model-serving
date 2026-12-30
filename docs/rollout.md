# Upgrade and rollback on kind

This exercise changes the application while holding the trained model fixed.
Use a fresh Helm release in the dedicated `genomic-rollout` namespace. The
[deployment guide](deployment.md) covers training prerequisites, the current
image build and loading it into the `genomic-serving` kind cluster.

## Observed results

The original run used a single-node kind cluster. The table summarises the
Helm history and the Kubernetes checks for the `genomic` release.

| Helm revision | Action | Application image tag | Ready replicas |
| --- | --- | --- | --- |
| 1 | Install | `0.1.0` | 1 |
| 2 | Scale up | `0.1.0` | 3 |
| 3 | Rolling upgrade | `0.2.0` | 3 |
| 4 | Roll back to revision 2 | `0.1.0` | 3 |

- After scaling, the EndpointSlice listed three addresses. Deleting a Pod
  changed one UID while the other two stayed the same.
- During the upgrade a new Pod initially reported `ErrImageNeverPull`.
  With pull policy `Never`, the target image must already exist on the node.
  The three existing Pods were still ready at that observation.
- After rollback the old ReplicaSet had three ready Pods and the newer one
  had zero. The new route returned HTTP 404. All six reference predictions
  matched and all three invalid requests returned HTTP 422.

Helm history showed `APP VERSION 0.1.0` even for revision 3. That field comes
from Chart.yaml. The Pod template selects its image using `image.tag`.
Inspect the rendered manifest and actual Pod images when checking a rollout.
The current chart defaults to `0.2.0`, so its metadata differs from the original run.

These checks covered Pod replacement on one node. They did not measure
throughput, uninterrupted availability or recovery from a node failure.

## Prepare both versions

From the repository root, keep the same virtual environment and training run.
The [baseline build](../scripts/build_baseline.sh) applies a small
[patch](../examples/baseline.patch) to a temporary copy of the app. It removes
`/version` and sets the API version to `0.1.0`. The two builds share the same
dependency list and model. This rebuilds local tags for a fresh exercise.

```bash
source .venv/bin/activate
bash scripts/build_baseline.sh
kind load docker-image genomic-model-serving:0.1.0 genomic-model-serving:0.2.0 --name genomic-serving
docker exec genomic-serving-control-plane crictl images | grep genomic-model-serving
```

Keep these functions in the same terminal for the remaining commands.

```bash
demo_helm() { helm --kube-context kind-genomic-serving -n genomic-rollout "$@"; }
demo_kube() { kubectl --context kind-genomic-serving -n genomic-rollout "$@"; }
chart=./charts/genomic-model-serving
demo_helm install genomic "$chart" --create-namespace --set-string image.tag=0.1.0 --wait --timeout 3m
demo_kube get deploy,rs,pods -o wide
```

## Scale and replace one Pod

```bash
demo_helm upgrade genomic "$chart" --reuse-values --set replicaCount=3 --wait --timeout 3m
demo_kube rollout status deployment/genomic --timeout=180s
demo_kube get endpointslices -l kubernetes.io/service-name=genomic
demo_kube get pods -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,IMAGE:.spec.containers[0].image'
demo_helm history genomic
```

The next command intentionally deletes one disposable Pod. Run it only
after the Deployment reaches 3/3. Compare the UIDs before and after.

```bash
replace_demo_pod() {
  local victim
  [ "$(demo_kube get deployment genomic -o jsonpath='{.status.readyReplicas}')" = 3 ] || return 1
  victim=$(demo_kube get pods -l app.kubernetes.io/instance=genomic -o jsonpath='{.items[0].metadata.name}') || return 1
  [ -n "$victim" ] || return 1
  demo_kube delete pod "$victim" --timeout=90s
}
replace_demo_pod
demo_kube rollout status deployment/genomic --timeout=180s
demo_kube get pods -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,IMAGE:.spec.containers[0].image'
```

## Upgrade, verify, then roll back

Capture the deployed revision after scaling. This preserves three replicas
when rolling back. In a separate terminal, watch the transition with
`kubectl --context kind-genomic-serving -n genomic-rollout get pods -w`.

```bash
scaled=$(demo_helm history genomic -o json | python -c 'import json,sys; print(next(r["revision"] for r in json.load(sys.stdin) if r["status"]=="deployed"))')
demo_helm get values genomic --revision "${scaled:?Check release history}" --all
demo_helm upgrade genomic "$chart" --reuse-values --set-string image.tag=0.2.0 --wait --timeout 5m
demo_kube rollout status deployment/genomic --timeout=300s
demo_helm get manifest genomic | grep 'image:'
demo_kube get deploy,rs,pods -o wide
```

Run the API checks below before rollback. Confirm the saved revision has
three replicas and image tag `0.1.0`. Then restore it and repeat the checks.

```bash
demo_helm rollback genomic "${scaled:?Check release history}" --wait --timeout 5m
demo_kube rollout status deployment/genomic --timeout=300s
demo_helm history genomic
demo_kube get deploy,rs,pods -o wide
```

### API checks for each version

Open a fresh tunnel in another terminal. Ctrl+C ends the tunnel. Restart
it after the selected Pod is replaced.

```bash
kubectl --context kind-genomic-serving -n genomic-rollout port-forward --address 127.0.0.1 service/genomic 8004:80
```

In the original terminal, expect HTTP 200 on `0.2.0` and HTTP 404 on `0.1.0`.
Both versions should pass the prediction and validation checks.

```bash
curl -sS -w '\nHTTP %{http_code}\n' http://127.0.0.1:8004/version
python scripts/verify_api.py --url http://127.0.0.1:8004
```

When finished, `demo_helm uninstall genomic` removes the exercise release.
