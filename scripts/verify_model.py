"""Verify predictions after loading the saved model in a new process."""
import json
from pathlib import Path

import mlflow.sklearn
import numpy as np
import pandas as pd


def main():
    root = Path(__file__).resolve().parents[1] / "artifacts"
    output = root / (root / "latest.txt").read_text().strip()
    model = mlflow.sklearn.load_model(str(output / "model"))
    cases = json.loads((output / "reference.json").read_text())
    if len(cases) != 6:
        raise ValueError("Expected 6 reference cases")
    x = pd.DataFrame([list(case["sequence"]) for case in cases],
                     columns=[f"p{i}" for i in range(60)])
    expected = [[case["probabilities"][label] for label in model.classes_] for case in cases]
    np.testing.assert_array_equal(model.predict(x), [c["prediction"] for c in cases])
    np.testing.assert_allclose(model.predict_proba(x), expected, atol=1e-6, rtol=0)
    print("PASS: 6/6 reference predictions and probabilities match.")


if __name__ == "__main__":
    main()
