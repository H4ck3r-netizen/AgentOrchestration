"""Webhook subscription management with event type validation."""

import logging
import re
from typing import Any, Dict, List, Optional, Set
from uuid import uuid4

logger = logging.getLogger(__name__)

# Valid event type pattern: lowercase alphanumeric with dots and hyphens
EVENT_TYPE_PATTERN = re.compile(r'^[a-z][a-z0-9._-]*[a-z0-9]$')

# Maximum event types per subscription
MAX_EVENT_TYPES = 100


class InvalidEventTypeError(ValueError):
    """Raised when an invalid event type is provided."""
    pass


class EventTypeAllowlistExceededError(ValueError):
    """Raised when too many event types are specified."""
    pass


class WebhookSubscription:
    def __init__(self, url: str, event_types: List[str], secret: Optional[str] = None):
        self.id = str(uuid4())
        self.url = url
        self.event_types = event_types
        self.secret = secret
        self.active = True


def validate_event_type(event_type: str) -> str:
    """Validate a single event type string.

    Rules:
    - Must be a non-empty string
    - Must start with a lowercase letter
    - Must end with a lowercase letter or digit
    - Can contain lowercase letters, digits, dots, hyphens, underscores
    - Must be between 2 and 128 characters long
    """
    if not isinstance(event_type, str):
        raise InvalidEventTypeError(
            f"Event type must be a string, got {type(event_type).__name__}"
        )

    if not event_type:
        raise InvalidEventTypeError("Event type must not be empty")

    if len(event_type) < 2:
        raise InvalidEventTypeError(
            f"Event type '{event_type}' is too short (minimum 2 characters)"
        )

    if len(event_type) > 128:
        raise InvalidEventTypeError(
            f"Event type '{event_type[:20]}...' is too long (maximum 128 characters)"
        )

    if not EVENT_TYPE_PATTERN.match(event_type):
        raise InvalidEventTypeError(
            f"Event type '{event_type}' is invalid. "
            "Must start with a lowercase letter, end with a lowercase letter or digit, "
            "and contain only lowercase letters, digits, dots, hyphens, and underscores."
        )

    return event_type


def validate_event_types(event_types: List[str]) -> List[str]:
    """Validate a list of event types at subscription creation time.

    Rules:
    - Must be a non-empty list
    - Each event type must be valid
    - No duplicate event types allowed
    - Must not exceed MAX_EVENT_TYPES

    Returns the validated list of event types.
    """
    if not isinstance(event_types, list):
        raise InvalidEventTypeError(
            f"event_types must be a list, got {type(event_types).__name__}"
        )

    if not event_types:
        raise InvalidEventTypeError("event_types must not be empty")

    if len(event_types) > MAX_EVENT_TYPES:
        raise EventTypeAllowlistExceededError(
            f"Too many event types: {len(event_types)}. Maximum is {MAX_EVENT_TYPES}."
        )

    validated = []
    seen: Set[str] = set()

    for event_type in event_types:
        validated_type = validate_event_type(event_type)
        if validated_type in seen:
            raise InvalidEventTypeError(
                f"Duplicate event type: '{validated_type}'"
            )
        seen.add(validated_type)
        validated.append(validated_type)

    return validated


class WebhookManager:
    def __init__(self):
        self._subscriptions: Dict[str, WebhookSubscription] = {}
        self._url_index: Dict[str, List[str]] = {}  # url -> [subscription_ids]

    def create_subscription(
        self,
        url: str,
        event_types: List[str],
        secret: Optional[str] = None,
    ) -> WebhookSubscription:
        """Create a new webhook subscription.

        Validates event types at creation time to prevent invalid subscriptions.
        """
        # Validate event types at subscription creation
        validated_types = validate_event_types(event_types)

        subscription = WebhookSubscription(
            url=url,
            event_types=validated_types,
            secret=secret,
        )

        self._subscriptions[subscription.id] = subscription

        # Index by URL
        if url not in self._url_index:
            self._url_index[url] = []
        self._url_index[url].append(subscription.id)

        logger.info(
            "Created webhook subscription %s for %d event types",
            subscription.id,
            len(validated_types),
        )
        return subscription

    def get_subscription(self, subscription_id: str) -> Optional[WebhookSubscription]:
        return self._subscriptions.get(subscription_id)

    def list_subscriptions(self, url: Optional[str] = None) -> List[WebhookSubscription]:
        if url:
            ids = self._url_index.get(url, [])
            return [self._subscriptions[sid] for sid in ids if sid in self._subscriptions]
        return list(self._subscriptions.values())

    def delete_subscription(self, subscription_id: str) -> bool:
        sub = self._subscriptions.pop(subscription_id, None)
        if sub and sub.url in self._url_index:
            self._url_index[sub.url] = [
                sid for sid in self._url_index[sub.url] if sid != subscription_id
            ]
            if not self._url_index[sub.url]:
                del self._url_index[sub.url]
        return sub is not None

    def is_event_allowed(self, subscription_id: str, event_type: str) -> bool:
        """Check if an event type is in a subscription's allowlist."""
        sub = self._subscriptions.get(subscription_id)
        if not sub or not sub.active:
            return False
        return event_type in sub.event_types
