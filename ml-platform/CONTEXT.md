# Contexto del Proyecto — ML Platform MVP

## Descripción

Plataforma MLOps que permite a un usuario subir un notebook de Jupyter a GitHub
y recibir automáticamente un endpoint REST con su modelo desplegado, sin tocar
infraestructura.

El usuario solo hace dos cosas:
1. Sube un `notebook.ipynb` con tags en sus celdas
2. Sube un `mlops.yaml` con sus parámetros

La plataforma se encarga de todo lo demás automáticamente.

---

## Stack Tecnológico

| Componente | Tecnología |
|---|---|
| Orquestación | Kubernetes (ya instalado) |
| Eventos | Argo Events |
| Pipelines | Argo Workflows |
| Ejecución de notebooks | Papermill |
| Almacenamiento | MinIO |
| API y serving | FastAPI |
| Base de datos | PostgreSQL |
| Dashboard | React |
| Contenedores | Docker / Docker Hub |
| Ingress | Nginx Ingress Controller |

**Frameworks ML soportados en el MVP:** Scikit-learn y PyTorch.

---

## Contrato con el Usuario

### 1. `notebook.ipynb`

Celdas etiquetadas con estos **tags obligatorios**:

| Tag | Descripción |
|---|---|
| `parameters` | Variables configurables (epochs, learning_rate, etc.) |
| `preprocess` | Limpieza y preparación de datos |
| `process` | Feature engineering, splits |
| `train` | Entrenamiento del modelo |
| `evaluate` | Métricas del modelo, guarda `metrics.json` |
| `save-model` | Serializa el modelo |

La celda `save-model` debe guardar así:
```python
# Sklearn:
joblib.dump(model, "/outputs/model/model.pkl")

# PyTorch:
torch.save(model, "/outputs/model/model.pt")
```

La celda `evaluate` debe guardar métricas así:
```python
import json, os
os.makedirs("/outputs/metrics", exist_ok=True)
with open("/outputs/metrics/metrics.json", "w") as f:
    json.dump({"accuracy": 0.91, "f1_score": 0.87}, f)
```

### 2. `mlops.yaml`

```yaml
version: "1.0"
project:
  name: "mi-modelo"
  notebook: "notebook.ipynb"
pipeline:
  stages:
    - name: preprocessing
      enabled: true
      tag: "preprocess"
    - name: processing
      enabled: true
      tag: "process"
    - name: training
      enabled: true
      tag: "train"
    - name: evaluation
      enabled: true
      tag: "evaluate"
      thresholds:
        accuracy: 0.70
        f1_score: 0.65
    - name: deployment
      enabled: true
      tag: "save-model"
parameters:
  epochs: 10
  learning_rate: 0.001
  test_size: 0.2
resources:
  memory: "4Gi"
  cpu: "2"
  gpu: 0
```

---

## Estructura de MinIO

```
minio/
  platform-data/
    {user_id}/          ← usuario sube sus datos aquí
  platform-outputs/
    {user_id}/
      preprocess/       ← notebooks ejecutados por Papermill
      process/
      train/
      evaluate/
  platform-models/
    {user_id}/
      latest/           ← model.pkl o model.pt listo para serving
```

---

## Flujo Completo

```
1. Usuario se registra en la app web y pega su GitHub URL
2. Backend crea su bucket en MinIO
3. Backend crea un webhook en GitHub apuntando a Argo Events
4. Backend crea un EventSource y Sensor de Argo Events para ese usuario
5. Usuario sube notebook.ipynb y mlops.yaml a GitHub
6. Argo Events detecta el push y dispara el Workflow
7. Argo Workflows ejecuta el pipeline:
   a. git clone del repo
   b. detector.py     → detecta framework (sklearn o pytorch)
   c. validator.py    → valida que existan todos los tags obligatorios
   d. smoke test      → Papermill ejecuta el notebook con epochs=1
   e. executor.py     → ejecuta cada etapa por separado con Papermill
   f. metrics_reader.py → lee metrics.json y valida umbrales
   g. Argo crea Deployment + Service + Ingress del modelo en namespace "serving"
   h. notify          → llama al backend con el resultado
8. Backend guarda el endpoint en PostgreSQL
9. Backend notifica al dashboard via WebSocket
10. Usuario ve su endpoint en el dashboard:
    https://api.tuplataforma.com/predict/{user_id}
```

---

## Estructura de Archivos del Proyecto

```
ml-platform/
  docker/
    runner-sklearn/
      Dockerfile                  ← imagen para notebooks sklearn
    runner-pytorch/
      Dockerfile                  ← imagen para notebooks pytorch
    platform/
      Dockerfile
      detector.py                 ← detecta sklearn o pytorch
      validator.py                ← valida tags obligatorios
      executor.py                 ← ejecuta stages con Papermill
      metrics_reader.py           ← valida métricas contra umbrales
      minio_client.py             ← cliente MinIO reutilizable
    serving/
      Dockerfile
      main.py                     ← FastAPI: /predict y /health
  k8s/
    argo/
      workflow-template.yaml      ← DAG completo del pipeline
    argo-events/
      event-source.yaml           ← recibe webhooks de GitHub
      sensor.yaml                 ← dispara workflows al recibir eventos
    ingress/
      ingress-controller.yaml     ← Nginx Ingress
    rbac/
      argo-rbac.yaml              ← permisos de Argo en K8s
    serving/
      namespace.yaml              ← namespace para modelos desplegados
  backend/
    main.py                       ← FastAPI app principal
    database.py                   ← conexión async PostgreSQL
    models.py                     ← User, Project, Run (SQLAlchemy)
    requirements.txt
    routers/
      auth.py                     ← POST /auth/register, /auth/login
      projects.py                 ← CRUD de proyectos y runs
      internal.py                 ← POST /internal/notify (llamado por Argo)
      websocket.py                ← WS /ws/{user_id}
      deps.py                     ← dependencia JWT compartida
    services/
      github.py                   ← crear/eliminar webhooks en GitHub API
      kubernetes.py               ← crear EventSource, Sensor, Secrets en K8s
      minio.py                    ← wrapper async del minio_client
  frontend/
    index.html
    package.json
    vite.config.js
    src/
      main.jsx
      App.jsx                     ← rutas: /login /register /dashboard
      index.css                   ← estilos completos
      pages/
        Login.jsx
        Register.jsx
        Dashboard.jsx             ← conectado a WebSocket, actualiza en tiempo real
      components/
        PipelineProgress.jsx      ← barra visual de los 6 stages
        MetricsCard.jsx           ← accuracy y f1_score con barras
        EndpointCard.jsx          ← URL del modelo + API Key + curl example
  mlops.yaml.example              ← plantilla para el usuario
  README.md                       ← guía de instalación resumida
  GUIDE.md                        ← guía detallada de ejecución y pruebas
  CONTEXT.md                      ← este archivo
```

---

## Descripción de Cada Script Python

### `detector.py`
- Lee el `notebook.ipynb`
- Busca `import torch` o `from torch` en las celdas
- Retorna `"pytorch"` o `"sklearn"`
- Retorna la imagen Docker correspondiente:
  - sklearn → `tudockerhub/runner-sklearn:latest`
  - pytorch → `tudockerhub/runner-pytorch:latest`

### `validator.py`
- Lee el `notebook.ipynb`
- Verifica que existan los 6 tags obligatorios
- Si falta alguno hace `sys.exit(1)` con mensaje claro indicando cuáles faltan
- Si están todos imprime confirmación y continúa

### `executor.py`
- Recibe: `notebook_path`, `stage`, `user_id`, `params` como argumentos
- Extrae las celdas `[parameters]` + celdas **acumulativas** hasta el stage actual:
  - `preprocess` → parameters + preprocess
  - `process`    → parameters + preprocess + process
  - `train`      → parameters + preprocess + process + train
  - etc.
- Ejecuta el notebook parcial con Papermill pasando los params
- Sube el notebook output a MinIO en `platform-outputs/{user_id}/{stage}/`
- Si Papermill falla, hace `sys.exit(1)` con el error

### `metrics_reader.py`
- Lee `/outputs/metrics/metrics.json`
- Lee los thresholds del `mlops.yaml`
- Compara cada métrica con su umbral
- Si alguna no pasa hace `sys.exit(1)` con mensaje indicando cuál falló
- Si todas pasan continúa

### `minio_client.py`
- Clase/funciones reutilizables para:
  - Conectarse a MinIO usando variables de entorno: `MINIO_ENDPOINT`, `MINIO_USER`, `MINIO_PASSWORD`
  - `upload_output(user_id, stage, file_path)`
  - `upload_model(user_id, model_path)`
  - `download_file(bucket, key, dest_path)`
  - `download_model(user_id, dest_dir)`
  - `create_user_buckets(user_id)`

### `serving/main.py`
- FastAPI con dos endpoints: `POST /predict` y `GET /health`
- Al arrancar descarga el modelo de MinIO:
  - Si existe `model.pkl` lo carga con joblib (sklearn)
  - Si existe `model.pt` lo carga con `torch.load` (pytorch)
- `POST /predict` recibe `{"features": [...]}` y retorna `{"prediction": [...]}`
- Variables de entorno: `USER_ID`, `MINIO_ENDPOINT`, `MINIO_USER`, `MINIO_PASSWORD`

---

## Descripción del Workflow de Argo

**WorkflowTemplate** llamado `"ml-auto-deploy"` en namespace `"argo"`

**Parámetros de entrada:** `repo-url`, `user-id`

**DAG:**
```
clone → detect → validate → smoke-test
     → preprocess → process → train
     → evaluate → check-metrics
     → save-model → deploy → notify
```

| Step | Imagen | Descripción |
|---|---|---|
| `clone` | `alpine/git` | git clone del repo del usuario |
| `detect` | `platform:latest` | detecta sklearn/pytorch, escribe imagen runner |
| `validate` | `platform:latest` | valida los 6 tags obligatorios |
| `smoke-test` | runner detectado | ejecuta con `epochs=1` para verificar que no explota |
| `preprocess` | runner detectado | stage preprocess acumulativo |
| `process` | runner detectado | stage process acumulativo |
| `train` | runner detectado | stage train acumulativo |
| `evaluate` | runner detectado | stage evaluate acumulativo |
| `check-metrics` | `platform:latest` | valida métricas contra umbrales |
| `save-model` | runner detectado | serializa y sube el modelo a MinIO |
| `deploy` | resource action | crea Deployment+Service+Ingress en namespace `serving` |
| `notify` | `curlimages/curl` | llama a `POST /internal/notify` del backend |

Todos los steps comparten un **PersistentVolumeClaim de 5Gi** montado en `/workspace`.

---

## Descripción del Backend

**FastAPI + PostgreSQL + SQLAlchemy (async)**

### Modelos de base de datos

```python
User:    id, email, password_hash, api_key, github_owner, github_repo, created_at
Project: id, user_id, name, github_url, status, endpoint, created_at
Run:     id, project_id, status, accuracy, f1_score, endpoint, started_at, finished_at
```

### Endpoints

| Método | Path | Descripción |
|---|---|---|
| `POST` | `/auth/register` | Crea usuario, buckets MinIO, webhook GitHub, pipeline Argo |
| `POST` | `/auth/login` | Valida credenciales, retorna JWT |
| `POST` | `/projects` | Registra nuevo repo GitHub |
| `GET`  | `/projects/{id}/runs` | Historial de runs del pipeline |
| `GET`  | `/projects/{id}/status` | Estado actual del pipeline |
| `POST` | `/internal/notify` | Recibe notificación de Argo, actualiza BD y WebSocket |
| `WS`   | `/ws/{user_id}` | WebSocket para updates en tiempo real |

---

## Descripción del Dashboard

**React + React Router + Vite**

### Páginas

| Ruta | Componente | Descripción |
|---|---|---|
| `/login` | `Login.jsx` | Formulario email + password |
| `/register` | `Register.jsx` | Formulario email + password + GitHub URL |
| `/dashboard` | `Dashboard.jsx` | Panel principal con WebSocket |

### Componentes

| Componente | Descripción |
|---|---|
| `PipelineProgress` | Barra visual con los 6 stages y su estado (pending/running/success/failed) |
| `MetricsCard` | Muestra accuracy y f1_score con barras de progreso |
| `EndpointCard` | URL del modelo + API Key + botón copiar + ejemplo curl |
| `RunHistory` | Tabla con los últimos runs y sus métricas |

El dashboard se conecta al WebSocket y actualiza en tiempo real
sin que el usuario recargue la página.

---

## Variables de Entorno

### Backend

```bash
DATABASE_URL=postgresql://user:pass@localhost/mlplatform
MINIO_ENDPOINT=http://minio.minio.svc.cluster.local:9000
MINIO_USER=admin
MINIO_PASSWORD=supersecret
GITHUB_TOKEN=ghp_xxx
GITHUB_WEBHOOK_SECRET=secreto123
JWT_SECRET=jwt_secreto
BACKEND_INTERNAL_TOKEN=token-interno-secreto
BACKEND_URL=https://api.tuplataforma.com
```

### Serving (inyectadas por Argo al crear el Deployment)

```bash
USER_ID
MINIO_ENDPOINT
MINIO_USER
MINIO_PASSWORD
```

---

## Decisiones de Diseño

| Decisión | Razonamiento |
|---|---|
| **Ejecución acumulativa en `executor.py`** | Cada stage incluye todas las celdas anteriores para que las variables estén disponibles (sklearn no serializa el estado intermedio) |
| **WebSocket en memoria** | Suficiente para el MVP; en producción migrar a Redis Pub/Sub para múltiples réplicas del backend |
| **Una imagen `serving` para sklearn y pytorch** | Simplifica el despliegue; el servidor detecta automáticamente el tipo de modelo por extensión del archivo |
| **EventSource/Sensor por usuario** | Aísla los eventos de cada usuario y permite personalizar el filtro de ramas |
| **`smoke-test` con `epochs=1`** | Detecta errores de código antes de ejecutar el pipeline completo, ahorrando tiempo y recursos |
| **Tags acumulativos con `parameters` siempre incluido** | Papermill requiere la celda `parameters` para inyectar parámetros; siempre va primero |
