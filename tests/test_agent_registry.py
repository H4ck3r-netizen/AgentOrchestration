import pytest
from src.agent.registry import AgentRegistry, AgentStatus, DuplicateExternalIdError


class TestAgentRegistry:
    def setup_method(self):
        self.registry = AgentRegistry()

    def test_register_agent(self):
        agent_id = self.registry.register("test-agent", "worker.processor")
        assert agent_id is not None
        assert self.registry.count() == 1

    def test_get_agent(self):
        agent_id = self.registry.register("test-agent", "worker.processor")
        agent = self.registry.get(agent_id)
        assert agent is not None
        assert agent["name"] == "test-agent"
        assert agent["type"] == "worker.processor"

    def test_get_nonexistent_agent(self):
        agent = self.registry.get("nonexistent-id")
        assert agent is None

    def test_list_agents(self):
        self.registry.register("agent-1", "worker.processor")
        self.registry.register("agent-2", "worker.analyzer")
        self.registry.register("agent-3", "monitor.watcher")
        assert len(self.registry.list()) == 3

    def test_list_agents_by_group(self):
        self.registry.register("agent-1", "worker.processor")
        self.registry.register("agent-2", "monitor.watcher")
        workers = self.registry.list(group="worker")
        assert len(workers) == 1

    def test_update_status(self):
        agent_id = self.registry.register("test-agent", "worker.processor")
        assert self.registry.update_status(agent_id, AgentStatus.RUNNING)
        agent = self.registry.get(agent_id)
        assert agent["status"] == "running"

    def test_delete_agent(self):
        agent_id = self.registry.register("test-agent", "worker.processor")
        assert self.registry.delete(agent_id)
        assert self.registry.count() == 0

    def test_delete_nonexistent_agent(self):
        assert not self.registry.delete("nonexistent-id")

    # Tests for Issue #4844 - Unique external IDs for service accounts

    def test_register_with_unique_external_id(self):
        """Service accounts should accept unique external_id."""
        agent_id = self.registry.register(
            "svc-1", "service.account", external_id="svc-ext-001"
        )
        agent = self.registry.get(agent_id)
        assert agent["external_id"] == "svc-ext-001"

    def test_register_rejects_duplicate_external_id(self):
        """Duplicate external_id should raise DuplicateExternalIdError."""
        self.registry.register(
            "svc-1", "service.account", external_id="svc-ext-001"
        )
        with pytest.raises(DuplicateExternalIdError, match="svc-ext-001"):
            self.registry.register(
                "svc-2", "service.account", external_id="svc-ext-001"
            )

    def test_register_rejects_empty_external_id(self):
        """Empty string external_id should raise ValueError."""
        with pytest.raises(ValueError, match="non-empty string"):
            self.registry.register("svc-1", "service.account", external_id="")

    def test_register_rejects_whitespace_external_id(self):
        """Whitespace-only external_id should raise ValueError."""
        with pytest.raises(ValueError, match="non-empty string"):
            self.registry.register("svc-1", "service.account", external_id="   ")

    def test_register_without_external_id_still_works(self):
        """Agents without external_id should still register normally."""
        agent_id = self.registry.register("agent-1", "worker.processor")
        agent = self.registry.get(agent_id)
        assert "external_id" not in agent

    def test_get_by_external_id(self):
        """Should be able to look up agent by external_id."""
        agent_id = self.registry.register(
            "svc-1", "service.account", external_id="svc-ext-001"
        )
        agent = self.registry.get_by_external_id("svc-ext-001")
        assert agent is not None
        assert agent["id"] == agent_id

    def test_get_by_external_id_nonexistent(self):
        """Looking up non-existent external_id should return None."""
        agent = self.registry.get_by_external_id("nonexistent")
        assert agent is None

    def test_duplicate_external_id_includes_agent_id_in_message(self):
        """Error message should include the existing agent ID for debugging."""
        agent_id = self.registry.register(
            "svc-1", "service.account", external_id="svc-ext-001"
        )
        with pytest.raises(DuplicateExternalIdError, match=agent_id):
            self.registry.register(
                "svc-2", "service.account", external_id="svc-ext-001"
            )

    def test_delete_cleans_up_external_id_mapping(self):
        """Deleting an agent should free its external_id for reuse."""
        agent_id = self.registry.register(
            "svc-1", "service.account", external_id="svc-ext-001"
        )
        self.registry.delete(agent_id)
        # Should be able to reuse the external_id now
        agent_id_2 = self.registry.register(
            "svc-2", "service.account", external_id="svc-ext-001"
        )
        agent = self.registry.get(agent_id_2)
        assert agent["external_id"] == "svc-ext-001"
