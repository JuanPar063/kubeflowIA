"""
models.py
---------
Modelos de SQLAlchemy para la base de datos de la plataforma.

Tablas:
  users    → usuarios registrados
  projects → repositorios GitHub asociados a usuarios
  runs     → historial de ejecuciones del pipeline
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    api_key: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, default=_uuid)

    # Datos de GitHub para crear el webhook
    github_owner: Mapped[str | None] = mapped_column(String(255), nullable=True)
    github_repo: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    projects: Mapped[list["Project"]] = relationship("Project", back_populates="user")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    github_url: Mapped[str] = mapped_column(Text, nullable=False)

    # Estado del pipeline: pending, running, success, failed
    status: Mapped[str] = mapped_column(String(50), default="pending")

    # Endpoint REST del modelo desplegado
    endpoint: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="projects")
    runs: Mapped[list["Run"]] = relationship("Run", back_populates="project", order_by="Run.started_at.desc()")


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False, index=True)

    # Estado: pending, running, success, failed
    status: Mapped[str] = mapped_column(String(50), default="pending")

    # Métricas del último evaluate
    accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    f1_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Métricas extra almacenadas como JSON string
    extra_metrics: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Endpoint activo cuando el run terminó con éxito
    endpoint: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Stage actual en progreso (para el dashboard en tiempo real)
    current_stage: Mapped[str | None] = mapped_column(String(100), nullable=True)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped["Project"] = relationship("Project", back_populates="runs")
