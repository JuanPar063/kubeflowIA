"""
services/github.py
------------------
Interacción con la API de GitHub para gestionar webhooks.

Dependencias de entorno:
  GITHUB_TOKEN          → Personal Access Token con permisos admin:repo_hook
  GITHUB_WEBHOOK_SECRET → Secreto HMAC para validar los payloads del webhook
  BACKEND_URL           → URL pública del backend (ej: https://api.tuplataforma.com)
"""

import hashlib
import hmac
import os

import httpx

GITHUB_API = "https://api.github.com"


def _headers() -> dict:
    token = os.environ["GITHUB_TOKEN"]
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _webhook_url(user_id: str) -> str:
    """URL pública del EventSource de Argo Events para este usuario."""
    backend_url = os.environ.get("BACKEND_URL", "https://api.tuplataforma.com")
    # El EventSource expone el webhook en esta ruta
    return f"{backend_url}/webhook/{user_id}"


async def create_webhook(owner: str, repo: str, user_id: str) -> dict:
    """
    Crea un webhook en el repositorio de GitHub que apunta al EventSource
    de Argo Events del usuario.

    Returns el objeto webhook creado por GitHub.
    Raises httpx.HTTPStatusError si la API falla.
    """
    secret = os.environ["GITHUB_WEBHOOK_SECRET"]
    url = f"{GITHUB_API}/repos/{owner}/{repo}/hooks"

    payload = {
        "name": "web",
        "active": True,
        "events": ["push"],
        "config": {
            "url": _webhook_url(user_id),
            "content_type": "json",
            "secret": secret,
            "insecure_ssl": "0",
        },
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=payload, headers=_headers())
        response.raise_for_status()
        return response.json()


async def delete_webhook(owner: str, repo: str, hook_id: int) -> None:
    """Elimina un webhook existente (útil si el usuario borra su proyecto)."""
    url = f"{GITHUB_API}/repos/{owner}/{repo}/hooks/{hook_id}"
    async with httpx.AsyncClient() as client:
        response = await client.delete(url, headers=_headers())
        response.raise_for_status()


def verify_webhook_signature(payload_bytes: bytes, signature_header: str) -> bool:
    """
    Verifica la firma HMAC-SHA256 del webhook de GitHub.
    Úsalo en el endpoint que recibe los webhooks si quieres validar
    antes de pasar el evento a Argo Events.
    """
    secret = os.environ["GITHUB_WEBHOOK_SECRET"].encode()
    if not signature_header.startswith("sha256="):
        return False
    expected_sig = "sha256=" + hmac.new(secret, payload_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected_sig, signature_header)
