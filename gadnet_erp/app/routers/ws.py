from __future__ import annotations

import asyncio
import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from ..spoof import spoofer

router = APIRouter()

class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception:
                pass

manager = ConnectionManager()

# Hook into the spoofer to broadcast updates
def broadcast_speeds(updates: dict):
    # This is called from a thread, so we need to run it in the main loop or use a queue
    # However, for simplicity and performance in this context, we'll just store the latest
    # and have the WS loop poll it, OR use asyncio.run_coroutine_threadsafe.
    pass

@router.websocket("/ws/traffic")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # Periodically send the latest speeds from the spoofer
            if spoofer.running:
                with spoofer._lock:
                    data = {
                        ip: {"dl": t.download_speed, "ul": t.upload_speed}
                        for ip, t in spoofer.targets.items()
                    }
                await websocket.send_text(json.dumps(data))
            await asyncio.sleep(1) # Send updates every second
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)
