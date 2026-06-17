import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.ws_manager import manager

logger = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/api/ws/{session_id}")
async def review_ws(session_id: str, ws: WebSocket):
    await manager.connect(session_id, ws)
    try:
        # Keep connection open — messages arrive via manager.notify()
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(session_id, ws)
