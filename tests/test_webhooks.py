"""Tests for webhook event type allowlist validation (Issue #4711)."""

import pytest
from src.api.webhooks import (
    validate_event_type,
    validate_event_types,
    WebhookManager,
    InvalidEventTypeError,
    EventTypeAllowlistExceededError,
)


class TestValidateEventType:
    """Tests for single event type validation."""

    def test_valid_simple_event_type(self):
        assert validate_event_type("task.created") == "task.created"

    def test_valid_event_type_with_hyphens(self):
        assert validate_event_type("agent-status-changed") == "agent-status-changed"

    def test_valid_event_type_with_underscores(self):
        assert validate_event_type("task_completed") == "task_completed"

    def test_valid_single_word(self):
        assert validate_event_type("ping") == "ping"

    def test_valid_numeric_suffix(self):
        assert validate_event_type("v1.event2") == "v1.event2"

    def test_rejects_empty_string(self):
        with pytest.raises(InvalidEventTypeError, match="must not be empty"):
            validate_event_type("")

    def test_rejects_too_short(self):
        with pytest.raises(InvalidEventTypeError, match="too short"):
            validate_event_type("a")

    def test_rejects_too_long(self):
        with pytest.raises(InvalidEventTypeError, match="too long"):
            validate_event_type("a" * 129)

    def test_rejects_uppercase(self):
        with pytest.raises(InvalidEventTypeError, match="invalid"):
            validate_event_type("Task.Created")

    def test_rejects_leading_digit(self):
        with pytest.raises(InvalidEventTypeError, match="invalid"):
            validate_event_type("1task.created")

    def test_rejects_leading_dot(self):
        with pytest.raises(InvalidEventTypeError, match="invalid"):
            validate_event_type(".task.created")

    def test_rejects_trailing_dot(self):
        with pytest.raises(InvalidEventTypeError, match="invalid"):
            validate_event_type("task.created.")

    def test_rejects_special_chars(self):
        with pytest.raises(InvalidEventTypeError, match="invalid"):
            validate_event_type("task@created")

    def test_rejects_spaces(self):
        with pytest.raises(InvalidEventTypeError, match="invalid"):
            validate_event_type("task created")

    def test_rejects_non_string(self):
        with pytest.raises(InvalidEventTypeError, match="must be a string"):
            validate_event_type(123)

    def test_rejects_none(self):
        with pytest.raises(InvalidEventTypeError, match="must be a string"):
            validate_event_type(None)


class TestValidateEventTypes:
    """Tests for event type list validation at subscription creation."""

    def test_valid_list(self):
        result = validate_event_types(["task.created", "task.completed"])
        assert result == ["task.created", "task.completed"]

    def test_single_event_type(self):
        result = validate_event_types(["ping"])
        assert result == ["ping"]

    def test_rejects_empty_list(self):
        with pytest.raises(InvalidEventTypeError, match="must not be empty"):
            validate_event_types([])

    def test_rejects_non_list(self):
        with pytest.raises(InvalidEventTypeError, match="must be a list"):
            validate_event_types("task.created")

    def test_rejects_duplicate_event_types(self):
        with pytest.raises(InvalidEventTypeError, match="Duplicate"):
            validate_event_types(["task.created", "task.created"])

    def test_rejects_invalid_event_type_in_list(self):
        with pytest.raises(InvalidEventTypeError):
            validate_event_types(["task.created", ""])

    def test_rejects_too_many_event_types(self):
        types = [f"event.{i}" for i in range(101)]
        with pytest.raises(EventTypeAllowlistExceededError, match="Too many"):
            validate_event_types(types)

    def test_accepts_max_event_types(self):
        types = [f"event.{i}" for i in range(100)]
        result = validate_event_types(types)
        assert len(result) == 100


class TestWebhookManager:
    """Tests for webhook subscription management."""

    def setup_method(self):
        self.manager = WebhookManager()

    def test_create_subscription(self):
        sub = self.manager.create_subscription(
            "https://example.com/webhook",
            ["task.created", "task.completed"],
        )
        assert sub.id is not None
        assert sub.url == "https://example.com/webhook"
        assert sub.event_types == ["task.created", "task.completed"]
        assert sub.active is True

    def test_create_subscription_rejects_invalid_event_type(self):
        with pytest.raises(InvalidEventTypeError):
            self.manager.create_subscription(
                "https://example.com/webhook",
                ["Task.Created"],
            )

    def test_create_subscription_rejects_duplicate_event_types(self):
        with pytest.raises(InvalidEventTypeError, match="Duplicate"):
            self.manager.create_subscription(
                "https://example.com/webhook",
                ["task.created", "task.created"],
            )

    def test_create_subscription_rejects_empty_event_types(self):
        with pytest.raises(InvalidEventTypeError):
            self.manager.create_subscription(
                "https://example.com/webhook",
                [],
            )

    def test_create_subscription_with_secret(self):
        sub = self.manager.create_subscription(
            "https://example.com/webhook",
            ["task.created"],
            secret="whsec_test123",
        )
        assert sub.secret == "whsec_test123"

    def test_get_subscription(self):
        sub = self.manager.create_subscription(
            "https://example.com/webhook", ["task.created"]
        )
        fetched = self.manager.get_subscription(sub.id)
        assert fetched is not None
        assert fetched.id == sub.id

    def test_get_nonexistent_subscription(self):
        assert self.manager.get_subscription("nonexistent") is None

    def test_list_subscriptions(self):
        self.manager.create_subscription(
            "https://example.com/webhook1", ["task.created"]
        )
        self.manager.create_subscription(
            "https://example.com/webhook2", ["task.completed"]
        )
        subs = self.manager.list_subscriptions()
        assert len(subs) == 2

    def test_list_subscriptions_by_url(self):
        self.manager.create_subscription(
            "https://example.com/webhook1", ["task.created"]
        )
        self.manager.create_subscription(
            "https://example.com/webhook1", ["task.completed"]
        )
        self.manager.create_subscription(
            "https://example.com/webhook2", ["agent.started"]
        )
        subs = self.manager.list_subscriptions(url="https://example.com/webhook1")
        assert len(subs) == 2

    def test_delete_subscription(self):
        sub = self.manager.create_subscription(
            "https://example.com/webhook", ["task.created"]
        )
        assert self.manager.delete_subscription(sub.id) is True
        assert self.manager.get_subscription(sub.id) is None

    def test_delete_nonexistent_subscription(self):
        assert self.manager.delete_subscription("nonexistent") is False

    def test_is_event_allowed(self):
        sub = self.manager.create_subscription(
            "https://example.com/webhook",
            ["task.created", "task.completed"],
        )
        assert self.manager.is_event_allowed(sub.id, "task.created") is True
        assert self.manager.is_event_allowed(sub.id, "task.completed") is True
        assert self.manager.is_event_allowed(sub.id, "agent.started") is False

    def test_is_event_allowed_inactive_subscription(self):
        sub = self.manager.create_subscription(
            "https://example.com/webhook", ["task.created"]
        )
        sub.active = False
        assert self.manager.is_event_allowed(sub.id, "task.created") is False
