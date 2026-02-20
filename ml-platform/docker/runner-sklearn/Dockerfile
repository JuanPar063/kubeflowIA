# runner-sklearn/Dockerfile
# Imagen para ejecutar notebooks con Scikit-learn vía Papermill.
# Se usa en los steps: smoke-test, preprocess, process, train, evaluate, save-model
# cuando el framework detectado es sklearn.

FROM python:3.11-slim

LABEL maintainer="ml-platform"
LABEL description="Runner de Papermill para modelos Scikit-learn"

# Dependencias del sistema mínimas
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instalar dependencias Python
RUN pip install --no-cache-dir \
    papermill==2.6.0 \
    nbformat==5.10.4 \
    nbconvert==7.16.4 \
    ipykernel==6.29.4 \
    scikit-learn==1.5.0 \
    pandas==2.2.2 \
    numpy==1.26.4 \
    joblib==1.4.2 \
    matplotlib==3.9.0 \
    seaborn==0.13.2 \
    minio==7.2.7 \
    pyyaml==6.0.1

# Registrar el kernel de Python para Papermill
RUN python -m ipykernel install --sys-prefix --name python3 --display-name "Python 3"

# Copiar el cliente de MinIO (compartido entre runners y plataforma)
COPY ../platform/minio_client.py /app/minio_client.py

# Directorios de salida que los notebooks escriben
RUN mkdir -p /outputs/model /outputs/metrics /workspace

WORKDIR /workspace

# Papermill se invoca como comando del container
ENTRYPOINT ["python"]
