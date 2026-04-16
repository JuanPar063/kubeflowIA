# kubeflowIA - Plataforma MLOps con Kubernetes y Argo Workflows

Plataforma MLOps que convierte notebooks de Jupyter en endpoints REST desplegados automaticamente, sin que el usuario toque infraestructura. Orquestada con Argo Workflows y Argo Events sobre Kubernetes.

## Descripcion

**kubeflowIA** es un MVP de plataforma MLOps que automatiza el ciclo de vida completo de un modelo de machine learning: desde el push de un notebook en GitHub hasta el despliegue del modelo como endpoint REST, pasando por entrenamiento, evaluacion y publicacion.

## Estructura del Repositorio

```
kubeflowIA/
└── ml-platform/
    ├── backend/          # API FastAPI + PostgreSQL (gestion de usuarios y pipelines)
    ├── frontend/         # Dashboard React para monitoreo de modelos
    ├── docker/
    │   ├── platform/     # Imagen Docker del detector/validador/ejecutor
    │   ├── serving/      # Servidor FastAPI de predicciones
    │   ├── runner-sklearn/  # Runner para notebooks scikit-learn
    │   └── runner-pytorch/  # Runner para notebooks PyTorch
    └── k8s/
        ├── argo/         # WorkflowTemplate principal del pipeline
        ├── argo-events/  # EventSource y Sensor (webhook GitHub)
        ├── ingress/      # Configuracion Nginx Ingress Controller
        ├── rbac/         # Permisos de Argo en Kubernetes
        └── serving/      # Namespace para los modelos desplegados
```

## Tecnologias Utilizadas

- **Python / FastAPI** - Backend API y servidores de prediccion
- **React** - Dashboard frontend
- **Kubernetes** - Orquestacion de contenedores
- **Argo Workflows** - Pipeline de entrenamiento y despliegue
- **Argo Events** - Disparo automatico via GitHub webhook
- **PostgreSQL** - Base de datos de la plataforma
- **MinIO** - Almacenamiento de modelos y artefactos
- **MLflow** - Tracking de experimentos y registro de modelos
- **Papermill** - Ejecucion parametrizada de notebooks
- **Docker** - Contenedorizacion

## Flujo del Pipeline

```
push a GitHub --> GitHub Webhook --> Argo Events --> Argo Workflows
     |
     v
clone --> detect --> validate --> smoke-test --> preprocess -->
process --> train --> evaluate --> check-metrics --> save-model -->
deploy --> notify
```

Al completarse, el endpoint queda disponible en:
`https://api.tuplataforma.com/predict/{user_id}`

## Contrato con el Usuario

El usuario sube a su repositorio GitHub dos archivos:

**`notebook.ipynb`** con celdas etiquetadas (tags en metadata):
- `parameters` - Variables configurables
- `preprocess` - Limpieza de datos
- `process` - Feature engineering
- `train` - Entrenamiento del modelo
- `evaluate` - Metricas (guarda en `/outputs/metrics/metrics.json`)
- `save-model` - Serializacion (guarda en `/outputs/model/model.pkl` o `.pt`)

**`mlops.yaml`** - Configuracion del pipeline MLOps

## Requisitos

- Kubernetes cluster >= 1.25
- Docker Hub account
- kubectl configurado

## Instalacion Rapida

```bash
# 1. Namespaces y controladores
kubectl create namespace argo
kubectl apply -n argo -f https://github.com/argoproj/argo-workflows/releases/latest/download/install.yaml

# 2. Aplicar configuraciones
kubectl apply -f ml-platform/k8s/argo/workflow-template.yaml
kubectl apply -f ml-platform/k8s/ingress/ingress-controller.yaml
kubectl apply -f ml-platform/k8s/rbac/argo-rbac.yaml

# 3. Backend
cd ml-platform/backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000

# 4. Frontend
cd ml-platform/frontend
npm install && npm run dev
```

Ver el README completo en [ml-platform/](ml-platform/) para instrucciones detalladas de instalacion.

## Autor

Juan Sebastian Pardo Anzola - [@JuanPar063](https://github.com/JuanPar063)
