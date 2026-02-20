"""
main.py
-------
Punto de entrada del backend de la plataforma ML.

Stack: FastAPI + SQLAlchemy async + PostgreSQL

Arranca con:
  uvicorn main:app --host 0.0.0.0 --port 8000 --reload

Variables de entorno requeridas:
  DATABASE_URL           → postgresql://user:pass@host/mlplatform
  MINIO_ENDPOINT         → http://minio.minio.svc.cluster.local:9000
  MINIO_USER             → access key
  MINIO_PASSWORD         → secret key
  GITHUB_TOKEN           → ghp_xxx (para crear webhooks)
  GITHUB_WEBHOOK_SECRET  → secreto HMAC
  JWT_SECRET             → secreto para firmar tokens JWT
  BACKEND_INTERNAL_TOKEN → token para autenticar notificaciones de Argo
  BACKEND_URL            → URL pública del backend (para registrar webhooks)
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import init_db
from routers import auth, internal, projects, websocket


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializar la base de datos al arrancar."""
    await init_db()
    yield


app = FastAPI(
    title="ML Platform API",
    description=(
        "Plataforma MLOps: sube un notebook de Jupyter a GitHub y "
        "recibe automáticamente un endpoint REST con tu modelo desplegado."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ───────────────────────────────────────────────────────────────────────
# En producción, reemplazar "*" con el dominio del frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(internal.router)
app.include_router(websocket.router)


# ── Health check del backend ───────────────────────────────────────────────────
@app.get("/health", tags=["Sistema"])
async def health():
    return {"status": "ok", "service": "ml-platform-backend"}
