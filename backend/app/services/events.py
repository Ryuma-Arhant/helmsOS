from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any


def make_event(run_id: int, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    """The one SSE event shape: {type, run_id, timestamp, data}."""
    return {
        "type": event_type,
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": payload,
    }


class RunEventBus:
    """In-memory async pub/sub per CEO run for Server-Sent Events."""

    def __init__(self) -> None:
        self._subscribers: dict[int, list[asyncio.Queue[dict[str, Any]]]] = defaultdict(list)
        self._history: dict[int, list[dict[str, Any]]] = defaultdict(list)

    def subscribe(self, run_id: int) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        for past in self._history.get(run_id, []):
            q.put_nowait(past)
        self._subscribers[run_id].append(q)
        return q

    def unsubscribe(self, run_id: int, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(run_id, [])
        if q in subs:
            subs.remove(q)

    def history(self, run_id: int) -> list[dict[str, Any]]:
        return list(self._history.get(run_id, []))

    async def publish(self, run_id: int, event_type: str, payload: dict[str, Any]) -> None:
        event = make_event(run_id, event_type, payload)
        self._history[run_id].append(event)
        for q in list(self._subscribers.get(run_id, [])):
            await q.put(event)


event_bus = RunEventBus()
