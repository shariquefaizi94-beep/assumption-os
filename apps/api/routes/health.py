"""Health check endpoints."""

from datetime import datetime

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health_check():
    """Basic health check."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "service": "assumption-os",
    }


@router.get("/health/ready")
async def readiness_check():
    """Readiness check for kubernetes."""
    return {
        "status": "ready",
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/health/live")
async def liveness_check():
    """Liveness check for kubernetes."""
    return {
        "status": "alive",
        "timestamp": datetime.utcnow().isoformat(),
    }
