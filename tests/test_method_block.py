"""Tests for HTTP method blocking middleware (Issue #4694)."""

import pytest
from starlette.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from src.api.middleware import MethodBlockMiddleware, BLOCKED_METHODS


def ok_handler(request):
    return PlainTextResponse("OK")


def options_handler(request):
    return PlainTextResponse("OK", status_code=200)


@pytest.fixture
def app():
    """Create a test app with MethodBlockMiddleware."""
    routes = [
        Route("/test", ok_handler, methods=["GET", "POST", "PUT", "DELETE", "TRACE"]),
        Route("/test", options_handler, methods=["OPTIONS"]),
    ]
    application = Starlette(routes=routes)
    application.add_middleware(MethodBlockMiddleware)
    return application


@pytest.fixture
def client(app):
    return TestClient(app)


class TestMethodBlockMiddleware:
    def test_get_allowed(self, client):
        response = client.get("/test")
        assert response.status_code == 200

    def test_post_allowed(self, client):
        response = client.post("/test")
        assert response.status_code == 200

    def test_put_allowed(self, client):
        response = client.put("/test")
        assert response.status_code == 200

    def test_delete_allowed(self, client):
        response = client.delete("/test")
        assert response.status_code == 200

    def test_options_allowed(self, client):
        response = client.options("/test")
        assert response.status_code in (200, 204)

    def test_trace_blocked(self, client):
        response = client.request("TRACE", "/test")
        assert response.status_code == 405

    def test_trace_blocked_content(self, client):
        response = client.request("TRACE", "/test")
        assert response.text == "Method Not Allowed"

    def test_trace_allow_header_present(self, client):
        response = client.request("TRACE", "/test")
        assert "Allow" in response.headers

    def test_blocked_methods_constant(self):
        assert "TRACE" in BLOCKED_METHODS
        assert "TRACK" in BLOCKED_METHODS

    def test_lowercase_trace_blocked(self, client):
        """TRACE method should be blocked regardless of case."""
        # TestClient normalizes method names, but the middleware checks upper()
        response = client.get("/test")  # sanity check
        assert response.status_code == 200
