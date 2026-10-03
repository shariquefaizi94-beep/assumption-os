"""AssumptionOS API.

FastAPI service providing REST endpoints for:
- Repository analysis
- Assumption discovery
- Invariant verification
- PR impact analysis
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from apps.api.routes import analysis, assumptions, health, pr_analysis, verification

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("starting_assumption_os_api")
    
    # Startup: initialize any shared resources
    yield
    
    # Shutdown: cleanup
    logger.info("shutting_down_assumption_os_api")


# Create FastAPI app
app = FastAPI(
    title="AssumptionOS",
    description="AI-Powered Software Assumption Discovery and Verification",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(health.router, tags=["Health"])
app.include_router(analysis.router, prefix="/api/v1", tags=["Analysis"])
app.include_router(assumptions.router, prefix="/api/v1", tags=["Assumptions"])
app.include_router(verification.router, prefix="/api/v1", tags=["Verification"])
app.include_router(pr_analysis.router, prefix="/api/v1", tags=["PR Analysis"])


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "AssumptionOS",
        "version": "0.1.0",
        "description": "AI-Powered Software Assumption Discovery and Verification",
        "core_principle": "AI may propose, evidence must prove",
        "docs": "/docs",
        "health": "/health",
    }
