"""
routers/deps.py
---------------
Dependencias compartidas para los routers de FastAPI:
  - get_current_user_id → extrae user_id del JWT en el header Authorization
"""

import os

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

JWT_SECRET    = os.environ.get("JWT_SECRET", "changeme-in-production")
JWT_ALGORITHM = "HS256"

_bearer = HTTPBearer()


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> str:
    """
    Extrae y valida el JWT del header Authorization: Bearer <token>.
    Retorna el user_id (claim 'sub') si el token es válido.
    """
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id: str = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido: falta el subject."
            )
        return user_id
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado."
        )
