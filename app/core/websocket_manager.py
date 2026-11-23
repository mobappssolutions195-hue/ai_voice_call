import json
import asyncio
from typing import Dict, Set, Optional, Any
from collections import defaultdict
from fastapi import WebSocket


class WebSocketManager:
    """
    Tenant-Isolated WebSocket Manager.
    Broadcasts real-time events (incoming calls/chats, queue changes, presence, escalations)
    strictly to agents and supervisors of the matching organisation_id.
    """
    def __init__(self):
        # Maps organisation_id -> set of active WebSockets
        self._tenant_connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, organisation_id: str):
        await websocket.accept()
        async with self._lock:
            self._tenant_connections[organisation_id].add(websocket)

    async def disconnect(self, websocket: WebSocket, organisation_id: str):
        async with self._lock:
            if organisation_id in self._tenant_connections:
                self._tenant_connections[organisation_id].discard(websocket)
                if not self._tenant_connections[organisation_id]:
                    del self._tenant_connections[organisation_id]

    async def broadcast_to_tenant(self, organisation_id: str, event_type: str, data: Any = None):
        """Asynchronously send an event to all connected websockets in the tenant."""
        payload = {
            "event": event_type,
            "data": data or {},
            "timestamp": asyncio.get_event_loop().time()
        }
        text_data = json.dumps(payload)

        async with self._lock:
            sockets = list(self._tenant_connections.get(organisation_id, []))

        dead_sockets = []
        for ws in sockets:
            try:
                await ws.send_text(text_data)
            except Exception:
                dead_sockets.append(ws)

        if dead_sockets:
            async with self._lock:
                for dead in dead_sockets:
                    self._tenant_connections[organisation_id].discard(dead)

    def broadcast_sync(self, organisation_id: str, event_type: str, data: Any = None):
        """Thread-safe synchronous helper to fire-and-forget WebSocket broadcasts."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.broadcast_to_tenant(organisation_id, event_type, data))
        except RuntimeError:
            # No running event loop in current thread
            pass


ws_manager = WebSocketManager()

