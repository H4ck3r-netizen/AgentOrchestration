"""Orchestration Engine — Core execution and coordination logic."""

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4

from src.agent import AgentRegistry, AgentStatus
from src.orchestrator.scheduler import TaskScheduler

logger = logging.getLogger(__name__)


class ReducerError:
    """Represents a reducer error with context for diagnostics."""

    def __init__(self, reducer_id: str, error: Exception, event: Dict[str, Any],
                 timestamp: Optional[float] = None):
        self.id = str(uuid4())
        self.reducer_id = reducer_id
        self.error_type = type(error).__name__
        self.error_message = str(error)
        self.event = event
        self.timestamp = timestamp or time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "reducer_id": self.reducer_id,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "event": self.event,
            "timestamp": self.timestamp,
        }


class ReducerErrorLog:
    """Persistent store for reducer errors, separate from event processing."""

    def __init__(self, max_errors: int = 10000):
        self._errors: List[ReducerError] = []
        self._max_errors = max_errors
        self._index_by_reducer: Dict[str, List[str]] = {}
        self._index_by_type: Dict[str, List[str]] = {}

    def record(self, error: ReducerError) -> None:
        """Record a reducer error, maintaining separate persistence."""
        self._errors.append(error)

        # Index by reducer_id
        if error.reducer_id not in self._index_by_reducer:
            self._index_by_reducer[error.reducer_id] = []
        self._index_by_reducer[error.reducer_id].append(error.id)

        # Index by error type
        if error.error_type not in self._index_by_type:
            self._index_by_type[error.error_type] = []
        self._index_by_type[error.error_type].append(error.id)

        # Evict oldest if over max
        if len(self._errors) > self._max_errors:
            self._evict_oldest()

        logger.warning(
            "Reducer error persisted: [%s] %s - %s",
            error.reducer_id, error.error_type, error.error_message
        )

    def _evict_oldest(self) -> None:
        """Remove the oldest error when capacity is exceeded."""
        if not self._errors:
            return
        oldest = self._errors.pop(0)
        # Clean up indexes
        if oldest.reducer_id in self._index_by_reducer:
            self._index_by_reducer[oldest.reducer_id] = [
                eid for eid in self._index_by_reducer[oldest.reducer_id]
                if eid != oldest.id
            ]
        if oldest.error_type in self._index_by_type:
            self._index_by_type[oldest.error_type] = [
                eid for eid in self._index_by_type[oldest.error_type]
                if eid != oldest.id
            ]

    def get_errors(self, reducer_id: Optional[str] = None,
                   error_type: Optional[str] = None,
                   limit: int = 100) -> List[Dict[str, Any]]:
        """Retrieve reducer errors, optionally filtered."""
        if reducer_id:
            error_ids = self._index_by_reducer.get(reducer_id, [])
            errors = [e for e in self._errors if e.id in error_ids]
        elif error_type:
            error_ids = self._index_by_type.get(error_type, [])
            errors = [e for e in self._errors if e.id in error_ids]
        else:
            errors = self._errors

        # Return most recent first, limited
        return [e.to_dict() for e in reversed(errors[-limit:])]

    def get_error_count(self, reducer_id: Optional[str] = None) -> int:
        """Get total error count, optionally filtered by reducer."""
        if reducer_id:
            return len(self._index_by_reducer.get(reducer_id, []))
        return len(self._errors)

    def clear(self, reducer_id: Optional[str] = None) -> int:
        """Clear errors, optionally filtered by reducer. Returns count cleared."""
        if reducer_id:
            error_ids = self._index_by_reducer.pop(reducer_id, [])
            self._errors = [e for e in self._errors if e.id not in error_ids]
            # Clean type index
            for eid in error_ids:
                for etype, type_ids in self._index_by_type.items():
                    self._index_by_type[etype] = [tid for tid in type_ids if tid != eid]
            return len(error_ids)
        else:
            count = len(self._errors)
            self._errors.clear()
            self._index_by_reducer.clear()
            self._index_by_type.clear()
            return count


class OrchestrationEngine:
    def __init__(self, max_workers: int = 10, agent_timeout: int = 300):
        self.registry = AgentRegistry()
        self.scheduler = TaskScheduler()
        self.executor = ThreadPoolExecutor(max_workers=max_workers)
        self.agent_timeout = agent_timeout
        self._running = False
        self._hooks: Dict[str, List[Callable]] = {
            "pre_execute": [],
            "post_execute": [],
            "on_error": [],
            "on_complete": [],
        }
        self.reducer_errors = ReducerErrorLog()

    def register_hook(self, event: str, callback: Callable) -> None:
        if event in self._hooks:
            self._hooks[event].append(callback)

    async def start(self) -> None:
        self._running = True
        logger.info("Orchestration engine started")
        while self._running:
            task = await self.scheduler.dequeue()
            if task:
                asyncio.create_task(self._execute_task(task))
            await asyncio.sleep(0.1)

    def stop(self) -> None:
        self._running = False
        logger.info("Orchestration engine stopped")

    async def _execute_task(self, task: Dict[str, Any]) -> None:
        task_id = task["id"]
        agent_id = task["target_agent"]
        logger.info(f"Executing task {task_id} on agent {agent_id}")

        for hook in self._hooks["pre_execute"]:
            await hook(task)

        try:
            agent = self.registry.get(agent_id)
            if not agent:
                raise ValueError(f"Agent {agent_id} not found")

            self.registry.update_status(agent_id, AgentStatus.RUNNING)
            result = await asyncio.wait_for(
                self._run_agent_task(agent, task),
                timeout=self.agent_timeout,
            )
            self.registry.update_status(agent_id, AgentStatus.PAUSED)

            for hook in self._hooks["post_execute"]:
                await hook(task, result)

            logger.info(f"Task {task_id} completed successfully")

        except Exception as e:
            logger.error(f"Task {task_id} failed: {e}")
            for hook in self._hooks["on_error"]:
                await hook(task, e)

    async def _run_agent_task(self, agent: Dict, task: Dict) -> Any:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self.executor,
            self._execute_in_thread,
            agent,
            task,
        )

    def _execute_in_thread(self, agent: Dict, task: Dict) -> Any:
        return {"status": "completed", "output": f"Task {task['id']} processed by {agent['name']}"}

    def process_reducer_event(self, reducer_id: str, event: Dict[str, Any]) -> bool:
        """Process a reducer event, persisting errors separately.

        Returns True if processing succeeded, False if an error was caught
        and persisted to the error log.
        """
        try:
            # Attempt to process the reducer event
            self._apply_reducer(reducer_id, event)
            return True
        except Exception as e:
            # Persist the error separately instead of raising
            error = ReducerError(
                reducer_id=reducer_id,
                error=e,
                event=event,
            )
            self.reducer_errors.record(error)
            return False

    def _apply_reducer(self, reducer_id: str, event: Dict[str, Any]) -> None:
        """Apply a reducer to an event. Raises on error."""
        if not reducer_id:
            raise ValueError("reducer_id must not be empty")
        if not isinstance(event, dict):
            raise TypeError(f"event must be a dict, got {type(event).__name__}")
        # Reducer logic would go here
        # For validation purposes, reject events with _simulate_error key
        if event.get("_simulate_error"):
            raise RuntimeError(f"Simulated reducer error in {reducer_id}")
