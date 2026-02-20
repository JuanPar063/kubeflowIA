"""
minio_client.py
---------------
Cliente reutilizable para interactuar con MinIO.
Lee credenciales de variables de entorno:
  MINIO_ENDPOINT  - ej: http://minio.minio.svc.cluster.local:9000
  MINIO_USER      - access key
  MINIO_PASSWORD  - secret key

Buckets usados:
  platform-data     → datos subidos por el usuario
  platform-outputs  → notebooks ejecutados por Papermill por stage
  platform-models   → modelos serializados listos para serving
"""

import os
import json
from pathlib import Path
from urllib.parse import urlparse

from minio import Minio
from minio.error import S3Error

# ── Buckets del sistema ────────────────────────────────────────────────────────
BUCKET_DATA    = "platform-data"
BUCKET_OUTPUTS = "platform-outputs"
BUCKET_MODELS  = "platform-models"

ALL_BUCKETS = [BUCKET_DATA, BUCKET_OUTPUTS, BUCKET_MODELS]


def _get_client() -> Minio:
    """Construye un cliente MinIO a partir de variables de entorno."""
    raw_endpoint = os.environ["MINIO_ENDPOINT"]
    parsed = urlparse(raw_endpoint)
    # Minio SDK espera host:port sin esquema
    endpoint = parsed.netloc or parsed.path
    secure = parsed.scheme == "https"
    return Minio(
        endpoint,
        access_key=os.environ["MINIO_USER"],
        secret_key=os.environ["MINIO_PASSWORD"],
        secure=secure,
    )


def _ensure_bucket(client: Minio, bucket: str) -> None:
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)


# ── API pública ────────────────────────────────────────────────────────────────

def create_user_buckets(user_id: str) -> None:
    """
    Crea los tres buckets de plataforma si no existen.
    Se llama una sola vez al registrar al usuario.
    """
    client = _get_client()
    for bucket in ALL_BUCKETS:
        _ensure_bucket(client, bucket)
    print(f"[minio] Buckets listos para user_id={user_id}")


def upload_output(user_id: str, stage: str, file_path: str) -> str:
    """
    Sube un notebook ejecutado por Papermill a:
      platform-outputs/{user_id}/{stage}/{filename}

    Retorna la object key completa.
    """
    client = _get_client()
    _ensure_bucket(client, BUCKET_OUTPUTS)
    filename = Path(file_path).name
    object_key = f"{user_id}/{stage}/{filename}"
    client.fput_object(BUCKET_OUTPUTS, object_key, file_path)
    print(f"[minio] Output subido: {BUCKET_OUTPUTS}/{object_key}")
    return object_key


def upload_model(user_id: str, model_path: str) -> str:
    """
    Sube el modelo serializado a:
      platform-models/{user_id}/latest/{filename}

    Retorna la object key completa.
    """
    client = _get_client()
    _ensure_bucket(client, BUCKET_MODELS)
    filename = Path(model_path).name
    object_key = f"{user_id}/latest/{filename}"
    client.fput_object(BUCKET_MODELS, object_key, model_path)
    print(f"[minio] Modelo subido: {BUCKET_MODELS}/{object_key}")
    return object_key


def download_file(bucket: str, key: str, dest_path: str) -> None:
    """
    Descarga un objeto de MinIO a dest_path (ruta local).
    Crea el directorio destino si no existe.
    """
    client = _get_client()
    Path(dest_path).parent.mkdir(parents=True, exist_ok=True)
    client.fget_object(bucket, key, dest_path)
    print(f"[minio] Descargado: {bucket}/{key} → {dest_path}")


def download_model(user_id: str, dest_dir: str) -> str:
    """
    Descarga el modelo más reciente del usuario desde:
      platform-models/{user_id}/latest/

    Busca model.pkl (sklearn) o model.pt (pytorch).
    Retorna la ruta local del archivo descargado.
    Lanza FileNotFoundError si no encuentra ninguno.
    """
    client = _get_client()
    prefix = f"{user_id}/latest/"
    dest_dir_path = Path(dest_dir)
    dest_dir_path.mkdir(parents=True, exist_ok=True)

    objects = list(client.list_objects(BUCKET_MODELS, prefix=prefix))
    if not objects:
        raise FileNotFoundError(
            f"No se encontró modelo en {BUCKET_MODELS}/{prefix}"
        )

    for obj in objects:
        filename = Path(obj.object_name).name
        if filename in ("model.pkl", "model.pt"):
            dest_path = str(dest_dir_path / filename)
            client.fget_object(BUCKET_MODELS, obj.object_name, dest_path)
            print(f"[minio] Modelo descargado: {dest_path}")
            return dest_path

    raise FileNotFoundError(
        f"No se encontró model.pkl ni model.pt en {BUCKET_MODELS}/{prefix}"
    )


def upload_metrics(user_id: str, metrics_path: str) -> str:
    """
    Sube metrics.json a:
      platform-outputs/{user_id}/evaluate/metrics.json
    """
    client = _get_client()
    _ensure_bucket(client, BUCKET_OUTPUTS)
    object_key = f"{user_id}/evaluate/metrics.json"
    client.fput_object(BUCKET_OUTPUTS, object_key, metrics_path)
    print(f"[minio] Métricas subidas: {BUCKET_OUTPUTS}/{object_key}")
    return object_key
