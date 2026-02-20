"""
routers/projects.py
-------------------
Gestión de proyectos (repositorios GitHub) del usuario:
  POST /projects          → registrar nuevo repo
  GET  /projects          → listar proyectos del usuario
  GET  /projects/{id}     → detalle de un proyecto
  GET  /projects/{id}/runs → historial de pipeline runs
  GET  /projects/{id}/status → estado actual del pipeline
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database import get_db
from models import Project, Run
from routers.auth import _parse_github_url
from services import kubernetes as k8s_svc
from .deps import get_current_user_id

router = APIRouter(prefix="/projects", tags=["Proyectos"])


# ── Schemas ────────────────────────────────────────────────────────────────────

class ProjectCreate(BaseModel):
    name: str
    github_url: str


class RunOut(BaseModel):
    id: str
    status: str
    accuracy: Optional[float]
    f1_score: Optional[float]
    endpoint: Optional[str]
    started_at: datetime
    finished_at: Optional[datetime]
    current_stage: Optional[str]

    class Config:
        from_attributes = True


class ProjectOut(BaseModel):
    id: str
    name: str
    github_url: str
    status: str
    endpoint: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class ProjectStatusOut(BaseModel):
    project_id: str
    status: str
    current_run_id: Optional[str]
    current_stage: Optional[str]
    workflow_phase: Optional[str]


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Registra un nuevo repositorio GitHub como proyecto de la plataforma."""
    project = Project(
        user_id=user_id,
        name=body.name,
        github_url=body.github_url,
        status="pending",
    )
    db.add(project)
    await db.flush()
    return project


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Project)
        .where(Project.user_id == user_id)
        .order_by(Project.created_at.desc())
    )
    return result.scalars().all()


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(
    project_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    project = await _get_user_project(project_id, user_id, db)
    return project


@router.get("/{project_id}/runs", response_model=list[RunOut])
async def get_runs(
    project_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Retorna el historial de runs del pipeline para el proyecto."""
    await _get_user_project(project_id, user_id, db)

    result = await db.execute(
        select(Run)
        .where(Run.project_id == project_id)
        .order_by(Run.started_at.desc())
        .limit(50)
    )
    return result.scalars().all()


@router.get("/{project_id}/status", response_model=ProjectStatusOut)
async def get_project_status(
    project_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna el estado actual del pipeline.
    Combina info de PostgreSQL (Run) con el estado real del Workflow en Argo.
    """
    project = await _get_user_project(project_id, user_id, db)

    # Run más reciente
    result = await db.execute(
        select(Run)
        .where(Run.project_id == project_id)
        .order_by(Run.started_at.desc())
        .limit(1)
    )
    latest_run = result.scalar_one_or_none()

    # Consultar estado del Workflow en Argo (opcional, puede fallar silenciosamente)
    workflow_phase = None
    try:
        wf_status = await k8s_svc.get_workflow_status(user_id)
        if wf_status:
            workflow_phase = wf_status.get("phase")
    except Exception:
        pass  # No crítico

    return ProjectStatusOut(
        project_id=project_id,
        status=project.status,
        current_run_id=latest_run.id if latest_run else None,
        current_stage=latest_run.current_stage if latest_run else None,
        workflow_phase=workflow_phase,
    )


# ── Helper ─────────────────────────────────────────────────────────────────────

async def _get_user_project(project_id: str, user_id: str, db: AsyncSession) -> Project:
    project = await db.scalar(
        select(Project).where(Project.id == project_id, Project.user_id == user_id)
    )
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proyecto no encontrado.")
    return project
