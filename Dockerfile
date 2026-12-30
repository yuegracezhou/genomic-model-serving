FROM python:3.10-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 GIT_PYTHON_REFRESH=quiet \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HOME=/tmp
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt && python -m pip check
COPY app/ ./app/
ARG MODEL_RUN_ID
RUN test -n "$MODEL_RUN_ID"
ENV MODEL_RUN_ID=${MODEL_RUN_ID}
COPY --chown=10001:10001 artifacts/${MODEL_RUN_ID}/model/ ./artifacts/${MODEL_RUN_ID}/model/
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
