"""Task queue abstraction supporting FastAPI BackgroundTasks and Celery/Redis swap-in."""

from collections.abc import Callable
from typing import Any, Protocol

from fastapi import BackgroundTasks


class TaskQueue(Protocol):
    """Protocol for background task dispatchers."""

    def enqueue(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """Enqueue a callable for asynchronous execution."""


class FastAPIBackgroundQueue:
    """MVP task queue backed by FastAPI BackgroundTasks."""

    def __init__(self, background_tasks: BackgroundTasks) -> None:
        self._background_tasks = background_tasks

    def enqueue(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """Schedule task in FastAPI's background worker."""
        self._background_tasks.add_task(fn, *args, **kwargs)
