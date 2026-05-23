"""Cache-Control middleware for authenticated responses."""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from typing import Callable


class CacheControlMiddleware(BaseHTTPMiddleware):
    """Set appropriate Cache-Control headers on authenticated responses."""

    # Paths that don't require auth (can be cached)
    PUBLIC_PATHS = {"/health", "/api/docs", "/api/redoc", "/openapi.json"}
    PUBLIC_PREFIXES = ("/static/", "/public/")

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)

        # Skip if already has Cache-Control set
        if "cache-control" in response.headers:
            return response

        path = request.url.path

        # Public paths can use default caching
        if path in self.PUBLIC_PATHS or path.startswith(self.PUBLIC_PREFIXES):
            return response

        # Authenticated paths: never cache
        if path.startswith("/api/v2"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"

        return response
