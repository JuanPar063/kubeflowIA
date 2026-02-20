"""
serving/main.py
---------------
Servidor FastAPI para predicciones en tiempo real.

Al arrancar, descarga el modelo del usuario desde MinIO:
  - model.pkl → sklearn  (cargado con joblib)
  - model.pt  → pytorch  (cargado con torch.load)

Endpoints:
  GET  /health   → healthcheck para Kubernetes liveness/readiness probes
  POST /predict  → recibe {"features": [...]} y retorna {"prediction": [...]}

Variables de entorno requeridas:
  USER_ID          → identifica el bucket del usuario en MinIO
  MINIO_ENDPOINT   → ej: http://minio.minio.svc.cluster.local:9000
  MINIO_USER       → access key de MinIO
  MINIO_PASSWORD   → secret key de MinIO
"""

import os
import sys
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [serving] %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

# ── Añadir minio_client al path ────────────────────────────────────────────────
# En el contenedor de serving, copiamos minio_client.py junto a main.py
sys.path.insert(0, str(Path(__file__).parent))
import minio_client as mc

# ── Estado global del servidor ─────────────────────────────────────────────────
_model: Any = None
_framework: str = ""   # "sklearn" o "pytorch"
_user_id: str = ""


# ── Lifespan (startup / shutdown) ──────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Descarga y carga el modelo al arrancar el servidor."""
    global _model, _framework, _user_id

    _user_id = os.environ.get("USER_ID", "")
    if not _user_id:
        logger.error("Variable de entorno USER_ID no definida.")
        sys.exit(1)

    model_dir = "/tmp/model"
    try:
        model_path = mc.download_model(_user_id, model_dir)
    except FileNotFoundError as e:
        logger.error("No se pudo descargar el modelo: %s", e)
        sys.exit(1)

    if model_path.endswith(".pkl"):
        _framework = "sklearn"
        _model = _load_sklearn(model_path)
    elif model_path.endswith(".pt"):
        _framework = "pytorch"
        _model = _load_pytorch(model_path)
    else:
        logger.error("Formato de modelo no reconocido: %s", model_path)
        sys.exit(1)

    logger.info("Modelo cargado: framework=%s, user_id=%s", _framework, _user_id)
    yield
    # Shutdown: nada especial que liberar


def _load_sklearn(model_path: str):
    import joblib
    logger.info("Cargando modelo sklearn desde %s", model_path)
    return joblib.load(model_path)


def _load_pytorch(model_path: str):
    import torch
    logger.info("Cargando modelo pytorch desde %s", model_path)
    return torch.load(model_path, map_location="cpu")


# ── App FastAPI ────────────────────────────────────────────────────────────────
app = FastAPI(
    title="ML Platform - Model Serving",
    description="Endpoint REST automático generado por la plataforma MLOps.",
    version="1.0.0",
    lifespan=lifespan,
)


# ── Schemas ────────────────────────────────────────────────────────────────────
class PredictRequest(BaseModel):
    features: list[list[float]] | list[float]
    """
    Lista de features para una o varias muestras.
    Ejemplos:
      Una muestra:   {"features": [1.2, 3.4, 5.6]}
      Varias:        {"features": [[1.2, 3.4], [5.6, 7.8]]}
    """


class PredictResponse(BaseModel):
    prediction: list[Any]
    framework:  str
    user_id:    str


class HealthResponse(BaseModel):
    status:    str
    framework: str
    user_id:   str


# ── Endpoints ──────────────────────────────────────────────────────────────────
@app.get("/health", response_model=HealthResponse, tags=["Sistema"])
async def health():
    """Healthcheck: indica si el modelo está cargado y listo."""
    if _model is None:
        raise HTTPException(status_code=503, detail="Modelo no cargado aún.")
    return HealthResponse(
        status="ok",
        framework=_framework,
        user_id=_user_id,
    )


@app.post("/predict", response_model=PredictResponse, tags=["Predicción"])
async def predict(request: PredictRequest):
    """
    Realiza predicciones con el modelo cargado.

    - Para sklearn: usa model.predict()
    - Para pytorch: convierte a tensor, ejecuta forward pass en eval mode
    """
    if _model is None:
        raise HTTPException(status_code=503, detail="Modelo no cargado aún.")

    try:
        features = request.features

        # Normalizar a lista de listas (batch)
        if features and not isinstance(features[0], list):
            features = [features]

        if _framework == "sklearn":
            prediction = _predict_sklearn(features)
        elif _framework == "pytorch":
            prediction = _predict_pytorch(features)
        else:
            raise HTTPException(status_code=500, detail=f"Framework desconocido: {_framework}")

        return PredictResponse(
            prediction=prediction,
            framework=_framework,
            user_id=_user_id,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error durante la predicción")
        raise HTTPException(status_code=500, detail=f"Error en predicción: {str(e)}")


def _predict_sklearn(features: list[list[float]]) -> list:
    X = np.array(features)
    result = _model.predict(X)
    return result.tolist()


def _predict_pytorch(features: list[list[float]]) -> list:
    import torch
    X = torch.tensor(features, dtype=torch.float32)
    _model.eval()
    with torch.no_grad():
        output = _model(X)
    # Soporta clasificación (argmax) y regresión (squeeze)
    if output.dim() > 1 and output.shape[1] > 1:
        result = output.argmax(dim=1)
    else:
        result = output.squeeze()
    return result.tolist() if hasattr(result, "tolist") else [result]
