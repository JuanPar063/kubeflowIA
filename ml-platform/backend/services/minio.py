"""
services/minio.py
-----------------
Servicio de MinIO para el backend.
Delega en minio_client.py del módulo de plataforma.

Dependencias de entorno:
  MINIO_ENDPOINT, MINIO_USER, MINIO_PASSWORD
"""

import os
import sys
from pathlib import Path

# Añadir el directorio de platform scripts al path si estamos en dev
# En producción, estos scripts estarán en el PYTHONPATH de la imagen
_platform_dir = Path(__file__).parent.parent.parent / "docker" / "platform"
if _platform_dir.exists():
    sys.path.insert(0, str(_platform_dir))

from minio_client import create_user_buckets as _create_user_buckets


async def create_user_buckets(user_id: str) -> None:
    """
    Crea los buckets de MinIO para un nuevo usuario.
    Se llama una sola vez durante el registro.
    """
    # minio_client usa variables de entorno directamente
    # Verificar que estén presentes
    required = ["MINIO_ENDPOINT", "MINIO_USER", "MINIO_PASSWORD"]
    missing = [k for k in required if not os.environ.get(k)]
    if missing:
        raise EnvironmentError(
            f"Variables de entorno faltantes para MinIO: {missing}"
        )

    # La función es síncrona — correrla en un thread pool en producción
    # Para el MVP la llamamos directamente
    _create_user_buckets(user_id)
