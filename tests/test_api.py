"""Tests for FastAPI endpoints."""

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestHealthEndpoints:
    """Tests for health check endpoints."""
    
    def test_health(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
    
    def test_readiness(self, client):
        response = client.get("/health/ready")
        assert response.status_code == 200
        assert response.json()["status"] == "ready"
    
    def test_liveness(self, client):
        response = client.get("/health/live")
        assert response.status_code == 200
        assert response.json()["status"] == "alive"


class TestRootEndpoint:
    """Tests for root endpoint."""
    
    def test_root(self, client):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "AssumptionOS"
        assert "core_principle" in data
        assert "AI may propose" in data["core_principle"]


class TestAnalysisEndpoints:
    """Tests for analysis endpoints."""
    
    def test_analyze_nonexistent_repo(self, client):
        response = client.post(
            "/api/v1/analyze",
            json={"repository_path": "/nonexistent/path"}
        )
        assert response.status_code == 404
    
    def test_get_nonexistent_analysis(self, client):
        response = client.get("/api/v1/analyze/nonexistent-id")
        assert response.status_code == 404


class TestAssumptionEndpoints:
    """Tests for assumption endpoints."""
    
    def test_list_assumptions_nonexistent(self, client):
        response = client.get("/api/v1/assumptions/nonexistent-id")
        assert response.status_code == 404
    
    def test_get_assumption_nonexistent(self, client):
        response = client.get("/api/v1/assumptions/nonexistent/ASM-001")
        assert response.status_code == 404
