"""
routers/internal.py
--------------------
Endpoints internos de la plataforma, llamados por Argo Workflows.
NO están expuestos al usuario final.

  POST /internal/notify → Argo llama aquí cuando termina el pipeline

Autenticación: Bearer token fijo (BACKEND_INTERNAL_TOKEN)
"""

import json
import os
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Project, Run
from .websocket import notify_user

router = APIRouter(prefix="/internal", tags=["Interno"])

_bearer = HTTPBearer()
_INTERNAL_TOKEN = os.environ.get("BACKEND_INTERNAL_TOKEN", "")


def _verify_internal_token(credentials: HTTPAuthorizationCredentials = Depends(_bearer)):
    if not _INTERNAL_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="BACKEND_INTERNAL_TOKEN no configurado."
        )
    if credentials.credentials != _INTERNAL_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token interno inválido."
        )


# ── Schemas ────────────────────────────────────────────────────────────────────

class NotifyRequest(BaseModel):
    user_id:  str
    status:   str             # "success" | "failed"
    metrics:  dict[str, Any]  # {"accuracy": 0.91, "f1_score": 0.87, ...}
    endpoint: Optional[str] = None
    stage:    Optional[str] = None   # Útil para updates de progreso


class NotifyResponse(BaseModel):
    ok: bool


# ── Endpoint ───────────────────────────────────────────────────────────────────

@router.post("/notify", response_model=NotifyResponse, dependencies=[Depends(_verify_internal_token)])
async def notify(body: NotifyRequest, db: AsyncSession = Depends(get_db)):
    """
    Recibido desde Argo Workflows al finalizar (o fallar) el pipeline.
    1. Encuentra el proyecto del usuario.
    2. Actualiza el Run más reciente.
    3. Actualiza el estado del Project.
    4. Notifica al frontend vía WebSocket.
    """
    # Encontrar el proyecto del usuario
    project = await db.scalar(
        select(Project).where(Project.user_id == body.user_id)
        .order_by(Project.created_at.desc())
    )
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No se encontró proyecto para user_id={body.user_id}"
        )

    # Encontrar o crear el Run actual
    run = await db.scalar(
        select(Run)
        .where(Run.project_id == project.id, Run.status == "running")
        .order_by(Run.started_at.desc())
    )

    if not run:
        # Primer notify: crear el Run
        run = Run(
            project_id=project.id,
            status=body.status,
        )
        db.add(run)
        await db.flush()

    # Actualizar métricas y estado
    run.status = body.status
    run.accuracy = body.metrics.get("accuracy")
    run.f1_score = body.metrics.get("f1_score")

    # Guardar métricas extra como JSON
    extra = {k: v for k, v in body.metrics.items() if k not in ("accuracy", "f1_score")}
    if extra:
        run.extra_metrics = json.dumps(extra)

    if body.status in ("success", "failed"):
        run.finished_at = datetime.now(timezone.utc)

    if body.endpoint:
        run.endpoint = body.endpoint

    if body.stage:
        run.current_stage = body.stage

    # Actualizar estado del proyecto
    project.status = body.status
    if body.status == "success" and body.endpoint:
        project.endpoint = body.endpoint

    # Notificar al frontend vía WebSocket
    ws_message = {
        "event":     "pipeline_update",
        "status":    body.status,
        "stage":     body.stage,
        "metrics":   body.metrics,
        "endpoint":  body.endpoint,
        "run_id":    run.id,
    }
    await notify_user(body.user_id, ws_message)

    return NotifyResponse(ok=True)
