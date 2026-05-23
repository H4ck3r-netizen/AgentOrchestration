"""Enhanced authentication middleware with key revalidation."""

import time
import logging
from typing import Callable, Optional, Set
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger(__name__)


class RevokedKeyStore:
    """In-memory store of revoked API keys with TTL."""

    def __init__(self):
        self._revoked: dict[str, float] = {}  # key -> revoked_at timestamp

    def revoke(self, key: str):
        self._revoked[key] = time.time()

    def is_revoked(self, key: str) -> bool:
        return key in self._revoked

    def cleanup(self, max_age: int = 86400):
        """Remove entries older than max_age seconds."""
        cutoff = time.time() - max_age
        self._revoked = {k: v for k, v in self._revoked.items() if v > cutoff}


class EnhancedAuthMiddleware(BaseHTTPMiddleware):
    """Auth middleware with periodic key revalidation for long connections."""

    # Paths that don't require auth
    PUBLIC_PATHS = {"/health", "/api/docs", "/api/redoc", "/openapi.json", "/api/v2/auth/token"}
    PUBLIC_PREFIXES = ("/static/", "/public/")

    def __init__(self, app, key_store: Optional[RevokedKeyStore] = None):
        super().__init__(app)
        self.key_store = key_store or RevokedKeyStore()
        self._last_cleanup = time.time()

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path

        # Skip public paths
        if path in self.PUBLIC_PATHS or path.startswith(self.PUBLIC_PREFIXES):
            return await call_next(request)

        # Check authentication for API paths
        if path.startswith("/api/v2"):
            token = request.headers.get("Authorization", "")
            if not token.startswith("Bearer "):
                return Response(status_code=401, content="Unauthorized")

            api_key = token[7:].strip()

            # Check if key is revoked
            if self.key_store.is_revoked(api_key):
                logger.warning(f"Revoked API key used: {api_key[:8]}...")
                return Response(status_code=401, content="API key has been revoked")

            # For long-polling / SSE endpoints, add revalidation header
            if self._is_long_poll_endpoint(path):
                request.state.api_key = api_key
                request.state.key_check_interval = 60  # seconds

        # Periodic cleanup of old revocation entries
        now = time.time()
        if now - self._last_cleanup > 300:  # Every 5 minutes
            self.key_store.cleanup()
            self._last_cleanup = now

        return await call_next(request)

    def _is_long_poll_endpoint(self, path: str) -> bool:
        """Check if endpoint uses long-polling or SSE."""
        long_poll_paths = [
            "/api/v2/events",
            "/api/v2/notifications",
            "/api/v2/agents/updates",
        ]
        return any(path.startswith(lp) for lp in long_poll_paths)
