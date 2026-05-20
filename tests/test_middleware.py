"""Tests for the API middleware module."""

import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from starlette.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.requests import Request

from src.api.middleware import CORSMiddleware, AuthMiddleware, RateLimitMiddleware


async def homepage(request: Request):
    return JSONResponse({"status": "ok"})


class TestCORSMiddleware:
    """Tests for CORS middleware — issue #158."""

    def test_options_preflight_returns_200(self):
        """OPTIONS preflight should return 200 with CORS headers."""
        app = Starlette()
        app.add_middleware(CORSMiddleware)
        app.add_route("/", homepage)
        client = TestClient(app)
        response = client.options("/", headers={"Origin": "http://example.com"})
        assert response.status_code == 200
        assert "Access-Control-Allow-Origin" in response.headers

    def test_options_does_not_bypass_auth(self):
        """OPTIONS preflight should not trigger auth middleware on real calls."""
        app = Starlette()
        app.add_middleware(AuthMiddleware)
        app.add_middleware(CORSMiddleware)
        app.add_route("/api/v2/test", homepage)
        client = TestClient(app)
        # OPTIONS should get CORS response, not auth challenge
        response = client.options("/api/v2/test", headers={"Origin": "http://example.com"})
        assert response.status_code == 200

    def test_real_request_gets_cors_header(self):
        """Real (non-OPTIONS) requests should include CORS header in response."""
        app = Starlette()
        app.add_middleware(CORSMiddleware)
        app.add_route("/", homepage)
        client = TestClient(app)
        response = client.get("/")
        assert response.status_code == 200
        assert response.headers.get("Access-Control-Allow-Origin") == "*"

    def test_cors_headers_include_methods(self):
        """CORS preflight response should list allowed methods."""
        app = Starlette()
        app.add_middleware(CORSMiddleware)
        app.add_route("/", homepage)
        client = TestClient(app)
        response = client.options("/", headers={"Origin": "http://example.com"})
        assert "GET" in response.headers.get("Access-Control-Allow-Methods", "")
        assert "POST" in response.headers.get("Access-Control-Allow-Methods", "")
