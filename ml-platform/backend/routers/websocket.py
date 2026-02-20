"""
routers/websocket.py
--------------------
WebSocket manager: mantiene las conexiones activas del frontend
y permite notificar en tiempo real a un usuario específico.

Endpoint:
  WS /ws/{user_id}  → el frontend se conecta aquí

El endpoint /internal/notify llama a notify_user() para
enviar mensajes sin pasar por HTTP.
"""

import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["WebSocket"])

# Diccionario de conexiones activas: user_id → lista de WebSockets
_connections: dict[str, list[WebSocket]] = {}


@router.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str):
    """
    El frontend se conecta a este endpoint para recibir
    actualizaciones en tiempo real del pipeline.

    Soporta múltiples pestañas/sesiones por usuario.
    """
    await websocket.accept()

    if user_id not in _connections:
        _connections[user_id] = []
    _connections[user_id].append(websocket)

    try:
        # Mantener la conexión viva hasta que el cliente la cierre
        while True:
            # Leer mensajes del cliente (ping/pong o nada)
            data = await websocket.receive_text()
            # Ignorar mensajes del cliente en este MVP
            # (podría usarse para suscribirse a proyectos específicos)
    except WebSocketDisconnect:
        pass
    finally:
        if user_id in _connections:
            _connections[user_id] = [
                ws for ws in _connections[user_id] if ws != websocket
            ]
            if not _connections[user_id]:
                del _connections[user_id]


async def notify_user(user_id: str, message: dict[str, Any]) -> int:
    """
    Envía un mensaje JSON a todas las conexiones WebSocket activas del usuario.
    Retorna el número de conexiones notificadas.
    """
    connections = _connections.get(user_id, [])
    payload = json.dumps(message)
    notified = 0

    dead_connections = []
    for ws in connections:
        try:
            await ws.send_text(payload)
            notified += 1
        except Exception:
            dead_connections.append(ws)

    # Limpiar conexiones muertas
    if dead_connections and user_id in _connections:
        _connections[user_id] = [
            ws for ws in _connections[user_id] if ws not in dead_connections
        ]

    return notified
