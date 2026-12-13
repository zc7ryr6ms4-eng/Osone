"""Work that runs next to a turn without being waited for.

asyncio keeps only a weak reference to a task: one that nobody holds can be cleaned up before it has
finished. So every such task is held here until it is done, and what it raised is logged, not lost.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

log = logging.getLogger("osone.tasks")
_running: set[asyncio.Task[Any]] = set()


def in_background(work: Coroutine[Any, Any, Any]) -> asyncio.Task[Any]:
    task = asyncio.ensure_future(work)
    _running.add(task)

    def done(finished: asyncio.Task[Any]) -> None:
        _running.discard(finished)
        if not finished.cancelled() and finished.exception() is not None:
            log.warning("background work failed: %r", finished.exception())

    task.add_done_callback(done)
    return task
