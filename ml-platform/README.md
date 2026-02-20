# ML Platform — MVP

Plataforma MLOps que convierte un notebook de Jupyter en un endpoint REST
desplegado automáticamente, sin que el usuario toque infraestructura.

## Estructura del proyecto

```
ml-platform/
  docker/
    runner-sklearn/   → imagen para ejecutar notebooks sklearn
    runner-pytorch/   → imagen para ejecutar notebooks pytorch
    platform/         → detector, validator, executor, metrics_reader
    serving/          → servidor FastAPI de predicciones
  k8s/
    argo/             → WorkflowTemplate principal del pipeline
    argo-events/      → EventSource y Sensor (plantillas por usuario)
    ingress/          → Nginx Ingress Controller
    rbac/             → permisos de Argo en Kubernetes
    serving/          → namespace de los modelos desplegados
  backend/            → API FastAPI + PostgreSQL
  frontend/           → Dashboard React
```

## Instalación

### 1. Pre-requisitos en el cluster

```bash
# Namespace de Argo
kubectl create namespace argo
kubectl create namespace argo-events

# Argo Workflows
kubectl apply -n argo -f https://github.com/argoproj/argo-workflows/releases/latest/download/install.yaml

# Argo Events
kubectl apply -f https://raw.githubusercontent.com/argoproj/argo-events/stable/manifests/install.yaml
kubectl apply -n argo-events -f https://raw.githubusercontent.com/argoproj/argo-events/stable/examples/eventbus/native.yaml

# Nginx Ingress Controller
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.10.1/deploy/static/provider/cloud/deploy.yaml

# Namespace serving para los modelos
kubectl apply -f k8s/serving/namespace.yaml

# RBAC
kubectl apply -f k8s/rbac/argo-rbac.yaml

# Ingress del backend y frontend
kubectl apply -f k8s/ingress/ingress-controller.yaml
```

### 2. Secrets necesarios

```bash
# Credenciales de MinIO (en namespace argo)
kubectl create secret generic minio-credentials -n argo \
  --from-literal=MINIO_ENDPOINT=http://minio.minio.svc.cluster.local:9000 \
  --from-literal=MINIO_USER=admin \
  --from-literal=MINIO_PASSWORD=supersecret

# Token interno del backend
kubectl create secret generic platform-secrets -n argo \
  --from-literal=BACKEND_INTERNAL_TOKEN=mi-token-secreto-interno
```

### 3. WorkflowTemplate

```bash
kubectl apply -f k8s/argo/workflow-template.yaml
```

### 4. Backend

```bash
cd backend
pip install -r requirements.txt

export DATABASE_URL=postgresql://user:pass@localhost/mlplatform
export MINIO_ENDPOINT=http://localhost:9000
export MINIO_USER=admin
export MINIO_PASSWORD=supersecret
export GITHUB_TOKEN=ghp_xxx
export GITHUB_WEBHOOK_SECRET=secreto123
export JWT_SECRET=jwt_secreto_seguro
export BACKEND_INTERNAL_TOKEN=mi-token-secreto-interno
export BACKEND_URL=https://api.tuplataforma.com

uvicorn main:app --host 0.0.0.0 --port 8000
```

### 5. Frontend

```bash
cd frontend
npm install
npm run dev        # desarrollo
npm run build      # producción (genera dist/)
```

### 6. Imágenes Docker

```bash
# Construir y publicar las 4 imágenes
cd docker/platform  && docker build -t tudockerhub/platform:latest .        && docker push tudockerhub/platform:latest
cd docker/serving   && docker build -t tudockerhub/serving:latest .         && docker push tudockerhub/serving:latest
cd docker/runner-sklearn && docker build -t tudockerhub/runner-sklearn:latest . && docker push tudockerhub/runner-sklearn:latest
cd docker/runner-pytorch && docker build -t tudockerhub/runner-pytorch:latest . && docker push tudockerhub/runner-pytorch:latest
```

> Reemplaza `tudockerhub` con tu usuario de Docker Hub en los Dockerfiles
> y en el WorkflowTemplate.

## Contrato con el usuario

El usuario sube a su repositorio GitHub:

1. **notebook.ipynb** con celdas etiquetadas (tags en metadata):
   - `parameters` → variables configurables
   - `preprocess`  → limpieza de datos
   - `process`     → feature engineering
   - `train`       → entrenamiento
   - `evaluate`    → métricas (guarda en `/outputs/metrics/metrics.json`)
   - `save-model`  → serialización (guarda en `/outputs/model/model.pkl` o `.pt`)

2. **mlops.yaml** → ver `mlops.yaml.example`

Al hacer push, el pipeline se ejecuta automáticamente y el endpoint queda disponible en:
```
https://api.tuplataforma.com/predict/{user_id}
```

## Flujo del pipeline (Argo Workflows)

```
clone → detect → validate → smoke-test
     → preprocess → process → train
     → evaluate → check-metrics
     → save-model → deploy → notify
```
