"""WebSocket Connection Manager for Real-Time SOC Telemetry Feeds."""

from __future__ import annotations

import logging
from typing import Any, Dict, List
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketConnectionManager:
    """Manages active WebSocket client connections and broadcasts real-time telemetry."""

    def __init__(self) -> None:
        self._active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        """Accept an incoming WebSocket connection and register it."""
        await websocket.accept()
        self._active_connections.append(websocket)
        logger.info(f"WebSocket client connected. Total active: {len(self._active_connections)}")

    def disconnect(self, websocket: WebSocket) -> None:
        """Unregister a disconnected WebSocket client."""
        if websocket in self._active_connections:
            self._active_connections.remove(websocket)
            logger.info(f"WebSocket client disconnected. Total active: {len(self._active_connections)}")

    async def broadcast_json(self, data: Dict[str, Any]) -> None:
        """Broadcast JSON payload to all connected clients, pruning disconnected ones."""
        disconnected: List[WebSocket] = []
        for connection in list(self._active_connections):
            try:
                await connection.send_json(data)
            except Exception:
                disconnected.append(connection)

        for conn in disconnected:
            self.disconnect(conn)

    async def broadcast_text(self, text: str) -> None:
        """Broadcast text message to all connected clients."""
        disconnected: List[WebSocket] = []
        for connection in list(self._active_connections):
            try:
                await connection.send_text(text)
            except Exception:
                disconnected.append(connection)

        for conn in disconnected:
            self.disconnect(conn)

    @property
    def active_connections_count(self) -> int:
        """Count of active WebSocket connections."""
        return len(self._active_connections)


# Global singleton instance
ws_manager = WebSocketConnectionManager()
