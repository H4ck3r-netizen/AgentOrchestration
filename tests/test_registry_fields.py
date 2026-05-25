"""Tests for registry unknown field rejection."""

import pytest
from src.agent.registry import AgentRegistry, UnknownRegistryFieldError, ALLOWED_CONFIG_FIELDS


class TestRegistryRejectUnknownFields:
    """Regression tests for #4055 - Reject unknown registry fields."""

    def setup_method(self):
        self.registry = AgentRegistry()

    def test_register_with_valid_config(self):
        """Registering with valid config fields should succeed."""
        agent_id = self.registry.register(
            "test-agent", "worker",
            config={"image": "python:3.11", "command": "run"}
        )
        agent = self.registry.get(agent_id)
        assert agent is not None
        assert agent["config"]["image"] == "python:3.11"

    def test_register_with_empty_config(self):
        """Registering with empty config should succeed."""
        agent_id = self.registry.register("test-agent", "worker")
        agent = self.registry.get(agent_id)
        assert agent is not None
        assert agent["config"] == {}

    def test_register_rejects_unknown_config_field(self):
        """Registering with an unknown config field should raise an error."""
        with pytest.raises(UnknownRegistryFieldError, match="Unknown config fields"):
            self.registry.register(
                "test-agent", "worker",
                config={"image": "python:3.11", "bogus_field_xyz": "value"}
            )

    def test_register_rejects_multiple_unknown_fields(self):
        """Registering with multiple unknown fields should list all of them."""
        with pytest.raises(UnknownRegistryFieldError, match="bogus1"):
            self.registry.register(
                "test-agent", "worker",
                config={"bogus1": 1, "bogus2": 2}
            )

    def test_register_rejects_stale_field(self):
        """A stale/deprecated config field should be rejected (configuration drift)."""
        with pytest.raises(UnknownRegistryFieldError):
            self.registry.register(
                "test-agent", "worker",
                config={"image": "python:3.11", "deprecated_key": "old_value"}
            )

    def test_config_not_mutated(self):
        """Original config dict should not be mutated."""
        config = {"image": "python:3.11"}
        original = config.copy()
        self.registry.register("test-agent", "worker", config=config)
        assert config == original

    def test_all_allowed_fields_accepted(self):
        """All fields in ALLOWED_CONFIG_FIELDS should be accepted."""
        config = {field: f"val_{field}" for field in ALLOWED_CONFIG_FIELDS}
        agent_id = self.registry.register("test-agent", "worker", config=config)
        agent = self.registry.get(agent_id)
        assert agent is not None
        assert set(agent["config"].keys()) == ALLOWED_CONFIG_FIELDS
