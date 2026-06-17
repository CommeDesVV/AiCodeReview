"""Simple in-memory WebSocket connection manager.

Keeps track of connected clients per session_id.
When a review completes, the task notifies the manager,
which pushes the update to all connected clients.
"""

import json
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self):
        # session_id -> list[WebSocket]
        self._connections: dict[str, list[WebSocket]] = {}

    async def connect(self, session_id: str, ws: WebSocket):
        await ws.accept()
        self._connections.setdefault(session_id, []).append(ws)
        logger.debug("WS connected: session=%s", session_id)

    def disconnect(self, session_id: str, ws: WebSocket):
        conns = self._connections.get(session_id, [])
        if ws in conns:
            conns.remove(ws)
        if not conns:
            self._connections.pop(session_id, None)
        logger.debug("WS disconnected: session=%s", session_id)

    async def notify(self, session_id: str, data: dict[str, Any]):
        """Send a message to all clients watching this session."""
        conns = self._connections.get(session_id, [])
        if not conns:
            return
        message = json.dumps(data)
        stale = []
        for ws in conns:
            try:
                await ws.send_text(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(session_id, ws)


manager = ConnectionManager()
