# serving/Dockerfile
# Imagen del servidor de predicciones.
# Se despliega automáticamente en el namespace "serving" por Argo Workflows
# al finalizar el pipeline con éxito.
#
# Soporta sklearn (joblib) y pytorch en la misma imagen.
# Variables de entorno requeridas en runtime:
#   USER_ID, MINIO_ENDPOINT, MINIO_USER, MINIO_PASSWORD

FROM python:3.11-slim

LABEL maintainer="ml-platform"
LABEL description="Servidor FastAPI de predicciones ML"

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instalar dependencias
# torch se instala en versión CPU para mantener la imagen ligera
RUN pip install --no-cache-dir \
    fastapi==0.111.0 \
    uvicorn[standard]==0.30.1 \
    pydantic==2.7.3 \
    numpy==1.26.4 \
    scikit-learn==1.5.0 \
    joblib==1.4.2 \
    minio==7.2.7 \
    torch==2.3.0 \
    --extra-index-url https://download.pytorch.org/whl/cpu

# Copiar la aplicación
COPY main.py          /app/main.py
# minio_client.py es compartido desde docker/platform/
COPY ../platform/minio_client.py /app/minio_client.py

ENV PYTHONPATH=/app

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
