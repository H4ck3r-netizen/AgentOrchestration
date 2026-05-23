"""Webhook endpoint management with 410 Gone handling."""

import time
import logging
from typing import Dict, Optional
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class EndpointStatus(Enum):
    ACTIVE = "active"
    DISABLED = "disabled"
    ERROR = "error"


@dataclass
class WebhookEndpoint:
    id: str
    url: str
    secret: str
    status: EndpointStatus = EndpointStatus.ACTIVE
    consecutive_failures: int = int = 0
    last_failure_at: Optional[float] = None
    disabled_at: Optional[float] = None
    disabled_reason: Optional[str] = None


class EndpointManager:
    def __init__(self):
        self._endpoints: Dict[str, WebhookEndpoint] = {}

    def register(self, endpoint: WebhookEndpoint):
        self._endpoints[endpoint.id] = endpoint

    def get(self, endpoint_id: str) -> Optional[WebhookEndpoint]:
        return self._endpoints.get(endpoint_id)

    def handle_response(self, endpoint_id: str, status_code: int, body: str = "") -> bool:
        """Handle webhook delivery response. Returns True if endpoint is still active."""
        endpoint = self._endpoints.get(endpoint_id)
        if not endpoint:
            return False

        if 200 <= status_code < 300:
            endpoint.consecutive_failures = 0
            return True

        # Handle 410 Gone - disable endpoint permanently
        if status_code == 410:
            self._disable_endpoint(
                endpoint,
                f"Endpoint returned 410 Gone. Body: {body[:200]}"
            )
            return False

        # Track failures (exponential backoff)
        endpoint.consecutive_failures += 1
        endpoint.last_failure_at = time.time()

        # Auto-disable after 50 consecutive failures
        if endpoint.consecutive_failures >= 50:
            self._disable_endpoint(
                endpoint,
                f"Auto-disabled after {endpoint.consecutive_failures} consecutive failures"
            )
            return False

        return True

    def _disable_endpoint(self, endpoint: WebhookEndpoint, reason: str):
        endpoint.status = EndpointStatus.DISABLED
        endpoint.disabled_at = time.time()
        endpoint.disabled_reason = reason
        logger.warning(
            f"Webhook endpoint {endpoint.id} disabled: {reason}",
            extra={"endpoint_id": endpoint.id, "url": endpoint.url, "reason": reason}
        )

    def re_enable(self, endpoint_id: str) -> bool:
        endpoint = self._endpoints.get(endpoint_id)
        if not endpoint:
            return False
        endpoint.status = EndpointStatus.ACTIVE
        endpoint.consecutive_failures = 0
        endpoint.disabled_at = None
        endpoint.disabled_reason = None
        logger.info(f"Webhook endpoint {endpoint_id} re-enabled")
        return True

    def get_active_endpoints(self) -> list:
        return [ep for ep in self._endpoints.values() if ep.status == EndpointStatus.ACTIVE]

    def list_all(self) -> list:
        return list(self._endpoints.values())
