"""Check the running HTTP service against the saved reference predictions."""
import argparse
import json
import math
from pathlib import Path
import time

import requests


def check(condition, message):
    if not condition:
        raise SystemExit(f"FAIL: {message}")


def wait_ready(url):
    deadline = time.monotonic() + 60
    while True:
        try:
            response = requests.get(url + "/ready", timeout=3)
            if response.status_code == 200:
                return response.json()
            error = f"HTTP {response.status_code}"
        except requests.RequestException as exc:
            error = str(exc)
        if time.monotonic() >= deadline:
            raise SystemExit(f"FAIL: {url}/ready unavailable ({error}). Check server logs.")
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    url = parser.parse_args().url.rstrip("/")
    root = Path(__file__).resolve().parents[1] / "artifacts"
    run_id = (root / "latest.txt").read_text().strip()
    cases = json.loads((root / run_id / "reference.json").read_text())
    check(len(cases) == 6, "expected six reference cases")
    status = wait_ready(url)
    check(status.get("status") == "ready", "service not ready")
    check(status.get("run_id") == run_id, f"expected run {run_id}, got {status.get('run_id')}")
    health = requests.get(url + "/health", timeout=5)
    check(health.status_code == 200 and health.json().get("status") == "ok", "health check")
    print(f"PASS: health and readiness, run {run_id}")

    for n, case in enumerate(cases, 1):
        response = requests.post(url + "/predict", json={"sequence": case["sequence"]}, timeout=10)
        check(response.status_code == 200, f"case {n} returned HTTP {response.status_code}")
        result = response.json()
        check(result["run_id"] == run_id, f"case {n}: wrong model")
        check(result["prediction"] == case["prediction"], f"case {n}: wrong label")
        actual, expected = result["probabilities"], case["probabilities"]
        check(actual.keys() == expected.keys(), f"case {n}: class mismatch")
        for label, score in expected.items():
            check(math.isclose(actual[label], score, rel_tol=0, abs_tol=1e-6),
                  f"case {n}: probability mismatch for {label}")
    print("PASS: 6/6 API predictions and probabilities match.")

    for invalid in ("A" * 59, "A" * 61, "!" * 60):
        response = requests.post(url + "/predict", json={"sequence": invalid}, timeout=5)
        check(response.status_code == 422, "invalid input should return HTTP 422")
    print("PASS: 3/3 invalid requests returned HTTP 422.")


if __name__ == "__main__":
    main()
