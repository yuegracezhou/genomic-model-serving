"""Train a small classification baseline and save deployment test cases."""
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import mlflow.sklearn
import pandas as pd
import requests
from mlflow.models import infer_signature
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parents[1]
URL = ("https://archive.ics.uci.edu/static/public/69/"
       "molecular+biology+splice+junction+gene+sequences.zip")
SHA256 = "ebbae10c85d3c285e2a2489a37e42bc2ee8d91d15005e391a9962fa3389a114f"
SEED = 42


def load_data():
    cache = ROOT / "data" / "splice.data"
    if cache.exists():
        raw = cache.read_bytes()
    else:
        response = requests.get(URL, timeout=60)
        response.raise_for_status()
        with ZipFile(io.BytesIO(response.content)) as archive:
            raw = archive.read("splice.data")
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError(f"Unexpected UCI dataset checksum. Check {cache} and the source.")
    if not cache.exists():
        cache.parent.mkdir(exist_ok=True)
        cache.write_bytes(raw)

    # Ignore record names. Some contain the class label.
    labels = {}
    for label, _, sequence in csv.reader(raw.decode("ascii").splitlines()):
        labels.setdefault(sequence.strip(), set()).add(label.strip())
    # Keep one copy per sequence and exclude conflicting annotations.
    clean = {seq: next(iter(y)) for seq, y in labels.items() if len(y) == 1}
    print(f"UCI rows: {len(raw.splitlines())} | unique: {len(labels)} | usable: {len(clean)}")
    x = pd.DataFrame([list(seq) for seq in clean], columns=[f"p{i}" for i in range(60)])
    return x, pd.Series(list(clean.values()))


def main():
    x, y = load_data()
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.2, stratify=y, random_state=SEED
    )
    model = make_pipeline(OneHotEncoder(handle_unknown="ignore"),
                          LogisticRegression(max_iter=500, random_state=SEED))
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)
    metrics = {"accuracy": accuracy_score(y_test, predictions),
               "macro_f1": f1_score(y_test, predictions, average="macro")}

    # Keep two held-out requests per class. These are deployment checks.
    sample = x_test.loc[y_test.groupby(y_test).head(2).index]
    cases = [{"sequence": "".join(row), "prediction": str(pred),
              "probabilities": dict(zip(model.classes_.tolist(), prob.tolist()))}
             for row, pred, prob in zip(sample.values, model.predict(sample),
                                        model.predict_proba(sample))]

    mlflow.set_tracking_uri((ROOT / "mlruns").as_uri())
    mlflow.set_experiment("genomic-model-serving")
    with mlflow.start_run(run_name="splice-logreg") as run:
        mlflow.log_params({"seed": SEED, "train_size": len(x_train), "test_size": len(x_test),
                           "dataset_sha256": SHA256, "model": "onehot-logreg"})
        mlflow.log_metrics(metrics)
        output = ROOT / "artifacts" / run.info.run_id
        output.mkdir(parents=True)
        mlflow.sklearn.save_model(
            model, str(output / "model"),
            signature=infer_signature(sample, model.predict(sample)),
            pip_requirements=str(ROOT / "requirements.txt"),
        )
        (output / "reference.json").write_text(json.dumps(cases, indent=2) + "\n")
        mlflow.log_artifacts(str(output))
    (output.parent / "latest.txt").write_text(run.info.run_id + "\n")
    print(f"Train: {len(x_train)} | test: {len(x_test)}")
    print(f"Accuracy: {metrics['accuracy']:.4f} | macro F1: {metrics['macro_f1']:.4f}")
    print(f"Saved: {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
