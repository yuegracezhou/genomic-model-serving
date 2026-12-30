"""Serve one trusted MLflow model per process."""
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

import mlflow.sklearn
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

ARTIFACTS = Path(__file__).resolve().parents[1] / "artifacts"
COLUMNS = [f"p{i}" for i in range(60)]


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sequence: str = Field(min_length=60, max_length=60, pattern="^[ACGTNDRS]+$")


class PredictionResponse(BaseModel):
    run_id: str
    prediction: str
    probabilities: dict[str, float]


@asynccontextmanager
async def lifespan(app: FastAPI):
    run_id = os.getenv("MODEL_RUN_ID") or (ARTIFACTS / "latest.txt").read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{32}", run_id):
        raise ValueError("Invalid MLflow run ID")
    model = mlflow.sklearn.load_model(str(ARTIFACTS / run_id / "model"))
    if list(model.feature_names_in_) != COLUMNS or set(model.classes_) != {"EI", "IE", "N"}:
        raise ValueError("Incompatible model schema")
    app.state.run_id = run_id
    app.state.model = model
    yield
    app.state.model = None


app = FastAPI(title="Genomic Model Serving", version="0.2.0", lifespan=lifespan)


@app.get("/version")
def version():
    return {"app_version": app.version, "run_id": app.state.run_id}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    if getattr(app.state, "model", None) is None:
        raise HTTPException(503, "Model unavailable")
    return {"status": "ready", "run_id": app.state.run_id}


@app.post("/predict")
def predict(payload: PredictionRequest) -> PredictionResponse:
    model = app.state.model
    frame = pd.DataFrame([list(payload.sequence)], columns=COLUMNS)
    scores = model.predict_proba(frame)[0]
    return PredictionResponse(
        run_id=app.state.run_id,
        prediction=model.classes_[scores.argmax()],
        probabilities=dict(zip(model.classes_.tolist(), scores.tolist())),
    )
