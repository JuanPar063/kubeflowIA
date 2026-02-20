# runner-pytorch/Dockerfile
# Imagen para ejecutar notebooks con PyTorch vía Papermill.
# Se usa en los steps: smoke-test, preprocess, process, train, evaluate, save-model
# cuando el framework detectado es pytorch.
#
# Usamos la imagen oficial de PyTorch CPU para mantener el tamaño manejable.
# Si necesitas GPU, cambia la base a pytorch/pytorch:2.3.0-cuda12.1-cudnn8-runtime

FROM pytorch/pytorch:2.3.0-cpu-1

LABEL maintainer="ml-platform"
LABEL description="Runner de Papermill para modelos PyTorch"

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instalar dependencias Python adicionales (PyTorch ya viene en la imagen base)
RUN pip install --no-cache-dir \
    papermill==2.6.0 \
    nbformat==5.10.4 \
    nbconvert==7.16.4 \
    ipykernel==6.29.4 \
    pandas==2.2.2 \
    numpy==1.26.4 \
    matplotlib==3.9.0 \
    scikit-learn==1.5.0 \
    minio==7.2.7 \
    pyyaml==6.0.1 \
    torchvision==0.18.0 \
    tqdm==4.66.4

# Registrar el kernel de Python para Papermill
RUN python -m ipykernel install --sys-prefix --name python3 --display-name "Python 3"

# Copiar el cliente de MinIO (compartido entre runners y plataforma)
COPY ../platform/minio_client.py /app/minio_client.py

# Directorios de salida que los notebooks escriben
RUN mkdir -p /outputs/model /outputs/metrics /workspace

WORKDIR /workspace

ENTRYPOINT ["python"]
