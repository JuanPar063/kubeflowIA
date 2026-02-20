# Guía de Ejecución y Pruebas — ML Platform MVP

Esta guía tiene **tres niveles** según tu situación:

| Nivel | Cuándo usarlo |
|---|---|
| [A. Local sin Kubernetes](#a-desarrollo-local-sin-kubernetes) | Probar scripts Python y backend rápidamente |
| [B. Docker Compose](#b-docker-compose-infraestructura-completa-local) | Probar todo el stack en tu máquina |
| [C. Kubernetes real](#c-despliegue-en-kubernetes-producción) | Despliegue completo con Argo |

---

## A. Desarrollo Local sin Kubernetes

Ideal para iterar rápido sobre los scripts de Python y el backend sin necesitar un cluster.

### A.1 Pre-requisitos

```bash
python --version   # 3.11+
docker --version   # para levantar MinIO y PostgreSQL
```

### A.2 Levantar MinIO y PostgreSQL con Docker

```bash
# MinIO (almacenamiento de modelos y outputs)
docker run -d --name minio \
  -p 9000:9000 -p 9001:9001 \
  -e MINIO_ROOT_USER=admin \
  -e MINIO_ROOT_PASSWORD=supersecret \
  minio/minio server /data --console-address ":9001"

# PostgreSQL
docker run -d --name postgres \
  -p 5432:5432 \
  -e POSTGRES_USER=user \
  -e POSTGRES_PASSWORD=pass \
  -e POSTGRES_DB=mlplatform \
  postgres:16-alpine
```

Verifica que ambos estén corriendo:
```bash
docker ps
# Consola web de MinIO: http://localhost:9001  (admin / supersecret)
```

### A.3 Variables de entorno

Crea un archivo `.env` en `backend/`:

```bash
cat > ml-platform/backend/.env << 'EOF'
DATABASE_URL=postgresql://user:pass@localhost/mlplatform
MINIO_ENDPOINT=http://localhost:9000
MINIO_USER=admin
MINIO_PASSWORD=supersecret
GITHUB_TOKEN=ghp_TU_TOKEN_AQUI
GITHUB_WEBHOOK_SECRET=secreto123
JWT_SECRET=jwt_secreto_muy_largo_y_seguro
BACKEND_INTERNAL_TOKEN=token-interno-secreto
BACKEND_URL=http://localhost:8000
EOF
```

### A.4 Instalar dependencias Python

```bash
cd ml-platform/backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Dependencias extras para los scripts de platform
pip install minio pyyaml nbformat papermill ipykernel
python -m ipykernel install --user --name python3
```

### A.5 Levantar el backend

```bash
cd ml-platform/backend
export $(cat .env | xargs)
uvicorn main:app --reload --port 8000
```

Abre **http://localhost:8000/docs** → verás el Swagger UI con todos los endpoints.

### A.6 Levantar el frontend

```bash
cd ml-platform/frontend
npm install
npm run dev
# → http://localhost:3000
```

### A.7 Probar los scripts de plataforma manualmente

Necesitas un notebook de ejemplo. Crea uno mínimo:

```bash
cd ml-platform
python - << 'EOF'
import nbformat

nb = nbformat.v4.new_notebook()
cells = [
    # parameters
    nbformat.v4.new_code_cell(
        source="epochs = 5\nlearning_rate = 0.01\ntest_size = 0.2",
        metadata={"tags": ["parameters"]}
    ),
    # preprocess
    nbformat.v4.new_code_cell(
        source="import pandas as pd\nimport numpy as np\nX = np.random.rand(100, 4)\ny = (X[:,0] > 0.5).astype(int)\nprint('Preprocess OK')",
        metadata={"tags": ["preprocess"]}
    ),
    # process
    nbformat.v4.new_code_cell(
        source="from sklearn.model_selection import train_test_split\nX_train, X_test, y_train, y_test = train_test_split(X, y, test_size=test_size)\nprint('Process OK')",
        metadata={"tags": ["process"]}
    ),
    # train
    nbformat.v4.new_code_cell(
        source="from sklearn.ensemble import RandomForestClassifier\nmodel = RandomForestClassifier()\nmodel.fit(X_train, y_train)\nprint('Train OK')",
        metadata={"tags": ["train"]}
    ),
    # evaluate
    nbformat.v4.new_code_cell(
        source="import json, os\nfrom sklearn.metrics import accuracy_score, f1_score\ny_pred = model.predict(X_test)\nacc = round(accuracy_score(y_test, y_pred), 4)\nf1  = round(f1_score(y_test, y_pred), 4)\nos.makedirs('/outputs/metrics', exist_ok=True)\nwith open('/outputs/metrics/metrics.json', 'w') as f:\n    json.dump({'accuracy': acc, 'f1_score': f1}, f)\nprint(f'Evaluate OK — acc={acc} f1={f1}')",
        metadata={"tags": ["evaluate"]}
    ),
    # save-model
    nbformat.v4.new_code_cell(
        source="import joblib, os\nos.makedirs('/outputs/model', exist_ok=True)\njoblib.dump(model, '/outputs/model/model.pkl')\nprint('Model saved OK')",
        metadata={"tags": ["save-model"]}
    ),
]
nb.cells = cells
with open("test_notebook.ipynb", "w") as f:
    nbformat.write(nb, f)
print("Notebook creado: test_notebook.ipynb")
EOF
```

**Probar validator:**
```bash
export PYTHONPATH=ml-platform/docker/platform
python ml-platform/docker/platform/validator.py test_notebook.ipynb
# → [validator] OK: Todos los tags obligatorios están presentes
```

**Probar detector:**
```bash
python ml-platform/docker/platform/detector.py test_notebook.ipynb
# → FRAMEWORK=sklearn
# → IMAGE=tudockerhub/runner-sklearn:latest
```

**Probar executor (un stage):**
```bash
export MINIO_ENDPOINT=http://localhost:9000
export MINIO_USER=admin
export MINIO_PASSWORD=supersecret

# Crear directorios de output que espera el script
mkdir -p /outputs/model /outputs/metrics

python ml-platform/docker/platform/executor.py \
  --notebook test_notebook.ipynb \
  --stage    train \
  --user-id  test-user-001 \
  --params   '{"epochs": 1, "learning_rate": 0.01, "test_size": 0.2}'
```

**Probar metrics_reader:**
```bash
# Primero ejecuta el stage evaluate para que genere metrics.json
python ml-platform/docker/platform/executor.py \
  --notebook test_notebook.ipynb \
  --stage    evaluate \
  --user-id  test-user-001 \
  --params   '{"epochs": 1, "learning_rate": 0.01, "test_size": 0.2}'

python ml-platform/docker/platform/metrics_reader.py \
  --metrics /outputs/metrics/metrics.json \
  --config  ml-platform/mlops.yaml.example
# → [metrics_reader] PASS: Todas las métricas superan los umbrales
```

### A.8 Probar el backend con curl

```bash
BASE=http://localhost:8000

# Registro
curl -s -X POST $BASE/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@test.com","password":"password123","github_url":"https://github.com/tu-usuario/tu-repo"}' | jq

# Login
TOKEN=$(curl -s -X POST $BASE/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@test.com","password":"password123"}' | jq -r .access_token)

echo "Token: $TOKEN"

# Crear proyecto
curl -s -X POST $BASE/projects \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Mi Modelo","github_url":"https://github.com/tu-usuario/tu-repo"}' | jq

# Health check
curl -s $BASE/health | jq
```

### A.9 Probar el serving manualmente

```bash
# Primero ejecutar save-model para generar model.pkl
python ml-platform/docker/platform/executor.py \
  --notebook test_notebook.ipynb \
  --stage    save-model \
  --user-id  test-user-001 \
  --params   '{}'

# Levantar el servidor de serving
cd ml-platform/docker/serving
export USER_ID=test-user-001
export MINIO_ENDPOINT=http://localhost:9000
export MINIO_USER=admin
export MINIO_PASSWORD=supersecret

pip install fastapi uvicorn joblib minio numpy scikit-learn
uvicorn main:app --port 8080 --reload

# En otra terminal:
curl -s http://localhost:8080/health | jq

curl -s -X POST http://localhost:8080/predict \
  -H "Content-Type: application/json" \
  -d '{"features": [0.1, 0.2, 0.3, 0.4]}' | jq
```

---

## B. Docker Compose — Infraestructura Completa Local

Prueba el stack completo (backend + frontend + MinIO + PostgreSQL) sin Kubernetes.

### B.1 Crear docker-compose.yml

```bash
cat > ml-platform/docker-compose.yml << 'EOF'
version: "3.9"

services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: user
      POSTGRES_PASSWORD: pass
      POSTGRES_DB: mlplatform
    ports: ["5432:5432"]
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U user -d mlplatform"]
      interval: 5s
      timeout: 5s
      retries: 5

  minio:
    image: minio/minio:latest
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: admin
      MINIO_ROOT_PASSWORD: supersecret
    ports:
      - "9000:9000"
      - "9001:9001"
    volumes:
      - miniodata:/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 10s
      timeout: 5s
      retries: 3

  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile.dev
    ports: ["8000:8000"]
    environment:
      DATABASE_URL: postgresql://user:pass@postgres/mlplatform
      MINIO_ENDPOINT: http://minio:9000
      MINIO_USER: admin
      MINIO_PASSWORD: supersecret
      GITHUB_TOKEN: ${GITHUB_TOKEN}
      GITHUB_WEBHOOK_SECRET: secreto123
      JWT_SECRET: jwt_secreto_desarrollo
      BACKEND_INTERNAL_TOKEN: token-interno-dev
      BACKEND_URL: http://localhost:8000
    depends_on:
      postgres: { condition: service_healthy }
      minio:    { condition: service_healthy }
    volumes:
      - ./backend:/app
    command: uvicorn main:app --host 0.0.0.0 --port 8000 --reload

  frontend:
    image: node:20-alpine
    working_dir: /app
    volumes:
      - ./frontend:/app
    ports: ["3000:3000"]
    command: sh -c "npm install && npm run dev -- --host 0.0.0.0"
    environment:
      VITE_API_URL: http://localhost:8000
      VITE_WS_URL: ws://localhost:8000
    depends_on: [backend]

volumes:
  pgdata:
  miniodata:
EOF
```

### B.2 Dockerfile.dev para el backend

```bash
cat > ml-platform/backend/Dockerfile.dev << 'EOF'
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
EOF
```

### B.3 Levantar todo

```bash
cd ml-platform
export GITHUB_TOKEN=ghp_tu_token
docker compose up --build

# Logs solo del backend:
docker compose logs -f backend
```

Accede a:
- **Frontend**: http://localhost:3000
- **Backend Swagger**: http://localhost:8000/docs
- **MinIO Console**: http://localhost:9001 (admin/supersecret)

### B.4 Test end-to-end con Docker Compose

```bash
# 1. Registrar usuario
curl -s -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"demo@test.com","password":"password123","github_url":"https://github.com/tu-usuario/tu-repo"}' | jq

# 2. Simular notificación de Argo (como si el pipeline hubiera terminado)
curl -s -X POST http://localhost:8000/internal/notify \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer token-interno-dev" \
  -d '{
    "user_id": "USER_ID_DEL_PASO_1",
    "status": "success",
    "metrics": {"accuracy": 0.92, "f1_score": 0.88},
    "endpoint": "https://api.tuplataforma.com/predict/USER_ID_DEL_PASO_1"
  }' | jq
```

Abre el Dashboard en http://localhost:3000/dashboard y verás las métricas y el endpoint actualizarse en tiempo real vía WebSocket.

---

## C. Despliegue en Kubernetes (Producción)

### C.1 Orden de instalación

```bash
# 0. Confirmar que kubectl apunta al cluster correcto
kubectl cluster-info

# 1. Namespaces
kubectl create namespace argo        --dry-run=client -o yaml | kubectl apply -f -
kubectl create namespace argo-events --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/serving/namespace.yaml

# 2. Argo Workflows
kubectl apply -n argo \
  -f https://github.com/argoproj/argo-workflows/releases/download/v3.5.8/install.yaml

# 3. Argo Events
kubectl apply \
  -f https://raw.githubusercontent.com/argoproj/argo-events/v1.9.2/manifests/install.yaml

# EventBus NATS (requerido por los Sensors)
kubectl apply -n argo-events \
  -f https://raw.githubusercontent.com/argoproj/argo-events/v1.9.2/examples/eventbus/native.yaml

# 4. Nginx Ingress Controller
kubectl apply \
  -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.10.1/deploy/static/provider/cloud/deploy.yaml

# Esperar a que el Ingress Controller esté listo
kubectl wait --namespace ingress-nginx \
  --for=condition=ready pod \
  --selector=app.kubernetes.io/component=controller \
  --timeout=120s

# 5. RBAC de Argo
kubectl apply -f k8s/rbac/argo-rbac.yaml

# 6. Secrets
kubectl create secret generic minio-credentials -n argo \
  --from-literal=MINIO_ENDPOINT=http://minio.minio.svc.cluster.local:9000 \
  --from-literal=MINIO_USER=admin \
  --from-literal=MINIO_PASSWORD=supersecret \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic platform-secrets -n argo \
  --from-literal=BACKEND_INTERNAL_TOKEN=mi-token-secreto \
  --dry-run=client -o yaml | kubectl apply -f -

# 7. WorkflowTemplate
kubectl apply -f k8s/argo/workflow-template.yaml

# 8. Ingress del backend/frontend
kubectl apply -f k8s/ingress/ingress-controller.yaml
```

### C.2 Construir y publicar imágenes Docker

```bash
# Sustituye "tudockerhub" con tu usuario real de Docker Hub
REGISTRY=tudockerhub

# Platform (detector, validator, executor, metrics_reader)
docker build -t $REGISTRY/platform:latest ml-platform/docker/platform/
docker push $REGISTRY/platform:latest

# Runner Sklearn
docker build -t $REGISTRY/runner-sklearn:latest ml-platform/docker/runner-sklearn/
docker push $REGISTRY/runner-sklearn:latest

# Runner PyTorch (más grande, puede tardar)
docker build -t $REGISTRY/runner-pytorch:latest ml-platform/docker/runner-pytorch/
docker push $REGISTRY/runner-pytorch:latest

# Serving
docker build -t $REGISTRY/serving:latest ml-platform/docker/serving/
docker push $REGISTRY/serving:latest
```

> Si usas un registry privado, crea el imagePullSecret correspondiente
> y añádelo al ServiceAccount `argo-workflow-sa`.

### C.3 Desplegar el backend en Kubernetes

```bash
# Deployment del backend
cat <<EOF | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ml-platform-backend
  namespace: default
spec:
  replicas: 1
  selector:
    matchLabels:
      app: ml-platform-backend
  template:
    metadata:
      labels:
        app: ml-platform-backend
    spec:
      containers:
        - name: backend
          image: tudockerhub/platform:latest
          command: ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
          ports:
            - containerPort: 8000
          env:
            - name: DATABASE_URL
              value: "postgresql://user:pass@postgres-service/mlplatform"
            - name: MINIO_ENDPOINT
              value: "http://minio.minio.svc.cluster.local:9000"
            - name: MINIO_USER
              valueFrom:
                secretKeyRef:
                  name: minio-credentials
                  key: MINIO_USER
            - name: MINIO_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: minio-credentials
                  key: MINIO_PASSWORD
---
apiVersion: v1
kind: Service
metadata:
  name: ml-platform-backend
  namespace: default
spec:
  selector:
    app: ml-platform-backend
  ports:
    - port: 8000
      targetPort: 8000
EOF
```

### C.4 Probar el WorkflowTemplate manualmente

```bash
# Disparar el pipeline manualmente (sin esperar el webhook de GitHub)
cat <<EOF | kubectl apply -f -
apiVersion: argoproj.io/v1alpha1
kind: Workflow
metadata:
  generateName: ml-pipeline-test-
  namespace: argo
spec:
  workflowTemplateRef:
    name: ml-auto-deploy
  arguments:
    parameters:
      - name: repo-url
        value: "https://github.com/tu-usuario/tu-repo"
      - name: user-id
        value: "test-user-001"
EOF

# Ver el estado del workflow
kubectl get workflows -n argo
kubectl get pods -n argo

# Logs de un step específico
kubectl logs -n argo -l workflows.argoproj.io/workflow=<nombre-del-workflow>
```

### C.5 Acceder a la UI de Argo Workflows

```bash
# Port-forward al servidor de Argo UI
kubectl -n argo port-forward deployment/argo-server 2746:2746

# Abrir en el navegador:
# http://localhost:2746
```

Desde la UI puedes ver el DAG en tiempo real, los logs de cada step y
el estado de cada nodo del pipeline.

### C.6 Verificar los recursos de serving desplegados

```bash
# Ver Deployments de modelos en el namespace serving
kubectl get deployments -n serving
kubectl get services   -n serving
kubectl get ingresses  -n serving

# Logs del servidor de predicciones
kubectl logs -n serving deployment/model-serving-<user-id>

# Test del endpoint (una vez que el Ingress esté configurado)
curl -X POST https://api.tuplataforma.com/predict/<user-id> \
  -H "Content-Type: application/json" \
  -d '{"features": [0.1, 0.5, 0.3, 0.8]}'
```

---

## D. Flujo de prueba end-to-end completo

Este es el flujo que simula lo que hace un usuario real:

### D.1 Preparar el repositorio de prueba

```bash
mkdir mi-modelo && cd mi-modelo
git init

# Copiar el mlops.yaml de ejemplo
cp ml-platform/mlops.yaml.example mlops.yaml

# Crear el notebook de prueba (ejecuta el script del paso A.7)
# → genera test_notebook.ipynb, renómbralo:
mv test_notebook.ipynb notebook.ipynb

git add . && git commit -m "first model"
git remote add origin https://github.com/tu-usuario/mi-modelo
git push -u origin main
```

### D.2 Registrarse en la plataforma

```bash
curl -s -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "usuario@test.com",
    "password": "password123",
    "github_url": "https://github.com/tu-usuario/mi-modelo"
  }' | jq
# Guarda el user_id y api_key de la respuesta
```

### D.3 Observar el dashboard

1. Abre http://localhost:3000/register y crea tu cuenta
2. El sistema:
   - Crea tus buckets en MinIO
   - Registra el webhook en tu repo de GitHub
   - Crea el EventSource y Sensor en Argo Events
3. Haz push a tu repo → el webhook dispara el pipeline

### D.4 Seguir el pipeline en Argo UI

```bash
kubectl -n argo port-forward deployment/argo-server 2746:2746
# → http://localhost:2746
```

Verás el DAG ejecutándose step a step. Cada nodo cambia de color:
- Gris = pendiente
- Amarillo = ejecutando
- Verde = éxito
- Rojo = fallo

### D.5 Verificar el endpoint final

```bash
# El endpoint se genera automáticamente con tu user_id
USER_ID="el-user-id-de-tu-registro"

curl -X GET https://api.tuplataforma.com/predict/$USER_ID/health
# → {"status": "ok", "framework": "sklearn", "user_id": "..."}

curl -X POST https://api.tuplataforma.com/predict/$USER_ID \
  -H "Content-Type: application/json" \
  -d '{"features": [0.1, 0.5, 0.3, 0.8]}'
# → {"prediction": [1], "framework": "sklearn", "user_id": "..."}
```

---

## E. Troubleshooting

### El pipeline falla en el step `clone`
```bash
# Verificar que el repo es público o que tienes credenciales configuradas
kubectl get secret -n argo
# Si el repo es privado, añadir un secret con las credenciales de Git
```

### El step `validate` falla
```bash
# Error típico: faltan tags en el notebook
# Revisar que cada celda tenga su tag en Cell → Cell Metadata en Jupyter
```

### MinIO no acepta conexiones
```bash
kubectl get pods -n minio
kubectl logs -n minio <minio-pod>
# Verificar que el secret minio-credentials esté correcto en namespace argo
kubectl get secret minio-credentials -n argo -o yaml
```

### El Sensor no dispara el Workflow al hacer push
```bash
# 1. Verificar que el EventSource recibe el webhook
kubectl logs -n argo-events -l eventsource-name=github-eventsource-<user-id>

# 2. Verificar que el Sensor está activo
kubectl get sensors -n argo-events
kubectl describe sensor github-sensor-<user-id> -n argo-events

# 3. Verificar que el webhook de GitHub llega al EventSource
#    (necesitas que el cluster sea accesible desde internet, o usar ngrok en dev)
```

### Usar ngrok en desarrollo local para recibir webhooks de GitHub

```bash
# Instalar ngrok: https://ngrok.com/download
ngrok http 8000

# La URL pública de ngrok (ej: https://abc123.ngrok.io) es tu BACKEND_URL
# Actualiza la variable de entorno y vuelve a registrar el usuario
export BACKEND_URL=https://abc123.ngrok.io
```

### El serving no levanta (modelo no encontrado)
```bash
kubectl logs -n serving deployment/model-serving-<user-id>
# Error típico: "No se encontró model.pkl ni model.pt"
# Verificar que el step save-model subió el modelo a MinIO
# Consola MinIO → bucket platform-models → <user-id>/latest/
```

---

## F. Checklist de verificación

```
[ ] MinIO accesible y buckets creados
[ ] PostgreSQL con la tabla users, projects, runs
[ ] Backend responde en /health
[ ] Frontend carga en el navegador
[ ] Registro de usuario crea webhook en GitHub (revisar en Settings → Webhooks)
[ ] EventSource y Sensor creados en namespace argo-events
[ ] WorkflowTemplate "ml-auto-deploy" existe en namespace argo
[ ] Push al repo dispara el Workflow
[ ] Pipeline completa todos los steps en verde
[ ] Modelo disponible en MinIO → platform-models/<user-id>/latest/
[ ] Deployment del serving corriendo en namespace serving
[ ] Endpoint /predict/<user-id> responde correctamente
[ ] Dashboard actualiza en tiempo real vía WebSocket
```
