# platform/Dockerfile
# Imagen de la plataforma: contiene detector.py, validator.py,
# executor.py, metrics_reader.py y minio_client.py.
#
# Se usa en los steps de Argo que NO ejecutan el notebook del usuario:
#   - validate     → python validator.py
#   - check-metrics → python metrics_reader.py
#   - (detector.py se llama en el step clone para determinar la imagen runner)

FROM python:3.11-slim

LABEL maintainer="ml-platform"
LABEL description="Scripts de plataforma: detector, validator, executor, metrics_reader"

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instalar dependencias Python
RUN pip install --no-cache-dir \
    minio==7.2.7 \
    pyyaml==6.0.1 \
    nbformat==5.10.4 \
    papermill==2.6.0 \
    ipykernel==6.29.4

# Copiar todos los scripts de la plataforma
COPY detector.py       /app/detector.py
COPY validator.py      /app/validator.py
COPY executor.py       /app/executor.py
COPY metrics_reader.py /app/metrics_reader.py
COPY minio_client.py   /app/minio_client.py

ENV PYTHONPATH=/app

ENTRYPOINT ["python"]
