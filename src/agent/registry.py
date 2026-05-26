"""Agent Registry — Manages agent lifecycle and metadata."""

import json
import logging
import time
import uuid
from enum import Enum
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Allowed fields in agent configuration
ALLOWED_CONFIG_FIELDS = {
    "image", "command", "args", "env", "resources",
    "volumes", "network", "labels", "secrets",
    "schedule", "retries", "timeout", "description",
}

# Required fields for agent class
REQUIRED_AGENT_FIELDS = {"name", "type"}
ALLOWED_AGENT_FIELDS = {"name", "type", "config", "description", "version"}


class AgentStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    FAILED = "failed"
    TERMINATED = "terminated"


class UnknownRegistryFieldError(ValueError):
    """Raised when an unknown field is provided to the registry."""
    pass


class DuplicateExternalIdError(ValueError):
    """Raised when a service account is created with a duplicate external_id."""
    pass


class AgentRegistry:
    def __init__(self, storage_backend: str = "memory"):
        self.storage_backend = storage_backend
        self._agents: Dict[str, Dict[str, Any]] = {}
        self._index: Dict[str, List[str]] = {}
        self._external_ids: Dict[str, str] = {}  # external_id -> agent_id mapping

    def _validate_config(self, config: Dict) -> Dict:
        """Validate config fields, rejecting unknown keys."""
        if not isinstance(config, dict):
            raise UnknownRegistryFieldError("Config must be a dictionary")
        unknown = set(config.keys()) - ALLOWED_CONFIG_FIELDS
        if unknown:
            logger.warning("Rejecting unknown config fields: %s", unknown)
            raise UnknownRegistryFieldError(
                f"Unknown config fields: {unknown}. "
                f"Allowed fields: {ALLOWED_CONFIG_FIELDS}"
            )
        return config

    def register(self, name: str, agent_type: str, config: Optional[Dict] = None,
                 external_id: Optional[str] = None) -> str:
        # Validate config fields to prevent configuration drift
        validated_config = self._validate_config(config or {})

        # Enforce unique external IDs for service accounts
        if external_id is not None:
            if not isinstance(external_id, str) or not external_id.strip():
                raise ValueError("external_id must be a non-empty string")
            if external_id in self._external_ids:
                existing_agent_id = self._external_ids[external_id]
                raise DuplicateExternalIdError(
                    f"external_id '{external_id}' is already assigned to agent "
                    f"'{existing_agent_id}'. Each service account must have a unique external_id."
                )

        agent_id = str(uuid.uuid4())
        timestamp = time.time()
        self._agents[agent_id] = {
            "id": agent_id,
            "name": name,
            "type": agent_type,
            "status": AgentStatus.PENDING.value,
            "config": validated_config,
            "created_at": timestamp,
            "updated_at": timestamp,
            "version": "1.0.0",
            "metrics": {"tasks_completed": 0, "errors": 0, "uptime": 0},
        }

        # Track external_id if provided
        if external_id is not None:
            self._agents[agent_id]["external_id"] = external_id
            self._external_ids[external_id] = agent_id

        group = agent_type.split(".")[0]
        if group not in self._index:
            self._index[group] = []
        self._index[group].append(agent_id)
        return agent_id

    def get(self, agent_id: str) -> Optional[Dict[str, Any]]:
        return self._agents.get(agent_id)

    def get_by_external_id(self, external_id: str) -> Optional[Dict[str, Any]]:
        """Look up an agent by its external_id."""
        agent_id = self._external_ids.get(external_id)
        if agent_id:
            return self._agents.get(agent_id)
        return None

    def list(self, status: Optional[AgentStatus] = None, group: Optional[str] = None) -> List[Dict[str, Any]]:
        agents = self._agents.values()
        if status:
            agents = [a for a in agents if a["status"] == status.value]
        if group:
            agent_ids = self._index.get(group, [])
            agents = [a for a in agents if a["id"] in agent_ids]
        return list(agents)

    def update_status(self, agent_id: str, status: AgentStatus) -> bool:
        if agent_id not in self._agents:
            return False
        self._agents[agent_id]["status"] = status.value
        self._agents[agent_id]["updated_at"] = time.time()
        return True

    def delete(self, agent_id: str) -> bool:
        if agent_id not in self._agents:
            return False
        agent = self._agents.pop(agent_id)
        # Clean up external_id mapping
        external_id = agent.get("external_id")
        if external_id and external_id in self._external_ids:
            del self._external_ids[external_id]
        group = agent["type"].split(".")[0]
        if group in self._index and agent_id in self._index[group]:
            self._index[group].remove(agent_id)
        return True

    def count(self) -> int:
        return len(self._agents)
