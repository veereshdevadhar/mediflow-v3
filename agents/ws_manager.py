"""
WebSocket connection manager.
Each workflow gets its own broadcast channel.
Agents emit events; the React frontend receives them live.
"""
import json
import asyncio
import logging
from typing import Dict, List, Set
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WSManager:
    """Manages WebSocket connections grouped by workflow_id."""

    def __init__(self):
        # workflow_id -> set of connected websockets
        self._connections: Dict[str, Set[WebSocket]] = {}
        # Global listeners (dashboard)
        self._global: Set[WebSocket] = set()
        # Bedside-monitoring subscribers (vitals + alerts); authorised by role in the endpoint
        self._monitor: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket, workflow_id: str = None):
        await ws.accept()
        if workflow_id:
            self._connections.setdefault(workflow_id, set()).add(ws)
        else:
            self._global.add(ws)
        logger.info(f"WS connected: workflow={workflow_id or 'global'}")

    def disconnect(self, ws: WebSocket, workflow_id: str = None):
        if workflow_id:
            self._connections.get(workflow_id, set()).discard(ws)
        else:
            self._global.discard(ws)

    async def emit(self, event: str, data: dict, workflow_id: str):
        """Send event to all clients watching this workflow."""
        msg = json.dumps({"event": event, "workflow_id": workflow_id, "data": data})
        dead = set()

        # Targeted subscribers
        for ws in list(self._connections.get(workflow_id, set())):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.add(ws)

        # Global dashboard listeners
        for ws in list(self._global):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.add(ws)

        # Clean up dead connections
        for ws in dead:
            self._connections.get(workflow_id, set()).discard(ws)
            self._global.discard(ws)

    async def emit_global(self, event: str, data: dict):
        """Broadcast to all connected clients (e.g. new workflow created)."""
        msg = json.dumps({"event": event, "data": data})
        dead = set()
        for ws in list(self._global):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.add(ws)
        for ws in dead:
            self._global.discard(ws)


    async def connect_monitor(self, ws: WebSocket):
        await ws.accept(); self._monitor.add(ws)

    def disconnect_monitor(self, ws: WebSocket):
        self._monitor.discard(ws)

    async def emit_monitor(self, event: str, data: dict):
        msg = json.dumps({"event": event, "data": data}, default=str)
        dead = set()
        for ws in list(self._monitor):
            try: await ws.send_text(msg)
            except Exception: dead.add(ws)
        for ws in dead: self._monitor.discard(ws)


# Singleton
ws_manager = WSManager()
