"""
routers/auth.py
---------------
Endpoints de autenticación:
  POST /auth/register → registro de nuevo usuario
  POST /auth/login    → login y obtención de JWT
"""

import os
import re
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, status
from jose import jwt
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import User
from services import github as github_svc
from services import kubernetes as k8s_svc
from services import minio as minio_svc

router = APIRouter(prefix="/auth", tags=["Autenticación"])

JWT_SECRET    = os.environ.get("JWT_SECRET", "changeme-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 72


# ── Schemas ────────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    github_url: str   # ej: https://github.com/usuario/repo

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres.")
        return v

    @field_validator("github_url")
    @classmethod
    def valid_github_url(cls, v: str) -> str:
        pattern = r"^https://github\.com/[\w\-\.]+/[\w\-\.]+$"
        if not re.match(pattern, v.rstrip("/")):
            raise ValueError("La URL de GitHub debe tener el formato https://github.com/owner/repo")
        return v.rstrip("/")


class RegisterResponse(BaseModel):
    user_id: str
    api_key: str
    message: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str


# ── Helpers ────────────────────────────────────────────────────────────────────

def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _verify_password(password: str, hash_: str) -> bool:
    return bcrypt.checkpw(password.encode(), hash_.encode())


def _create_jwt(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS)
    payload = {"sub": user_id, "exp": expire}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _parse_github_url(url: str) -> tuple[str, str]:
    """Extrae (owner, repo) de https://github.com/owner/repo"""
    parts = url.replace("https://github.com/", "").split("/")
    return parts[0], parts[1]


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """
    Registra un nuevo usuario:
    1. Verifica que el email no esté en uso.
    2. Crea el usuario en PostgreSQL.
    3. Crea buckets en MinIO.
    4. Crea webhook en GitHub.
    5. Crea EventSource y Sensor en Argo Events.
    """
    # Verificar email único
    existing = await db.scalar(select(User).where(User.email == body.email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario con ese email."
        )

    owner, repo = _parse_github_url(body.github_url)

    user = User(
        email=body.email,
        password_hash=_hash_password(body.password),
        github_owner=owner,
        github_repo=repo,
    )
    db.add(user)
    await db.flush()  # Obtener el user.id antes del commit

    # Crear recursos externos (pueden fallar de forma independiente)
    errors = []

    try:
        await minio_svc.create_user_buckets(user.id)
    except Exception as e:
        errors.append(f"MinIO: {e}")

    try:
        await github_svc.create_webhook(owner, repo, user.id)
    except Exception as e:
        errors.append(f"GitHub webhook: {e}")

    try:
        await k8s_svc.create_user_pipeline(user.id, owner, repo)
    except Exception as e:
        errors.append(f"Kubernetes pipeline: {e}")

    message = "Usuario registrado con éxito."
    if errors:
        message += f" ADVERTENCIAS: {'; '.join(errors)}"

    return RegisterResponse(
        user_id=user.id,
        api_key=user.api_key,
        message=message,
    )


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == body.email))
    if not user or not _verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas."
        )

    return LoginResponse(
        access_token=_create_jwt(user.id),
        user_id=user.id,
    )
