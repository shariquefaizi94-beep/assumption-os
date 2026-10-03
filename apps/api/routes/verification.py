"""Verification endpoints."""

from pathlib import Path
from typing import Any

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apps.api.routes.analysis import _analysis_store
from src.invariants.compiler import InvariantCompiler
from src.verification.engine import VerificationEngine

logger = structlog.get_logger()

router = APIRouter()


class VerifyRequest(BaseModel):
    """Request to verify invariants."""
    
    analysis_id: str = Field(..., description="ID of completed analysis")
    invariant_ids: list[str] | None = Field(None, description="Specific invariants to verify (all if None)")
    parallel: bool = Field(False, description="Run verifications in parallel")


class VerificationResponse(BaseModel):
    """Verification response."""
    
    analysis_id: str
    verified: int
    failed: int
    skipped: int
    errors: int
    results: list[dict]


@router.post("/verify", response_model=VerificationResponse)
async def verify_invariants(request: VerifyRequest):
    """Verify invariants deterministically.
    
    This endpoint runs the verification engine to prove or disprove invariants.
    ONLY the verification engine can mark invariants as VERIFIED or VIOLATED.
    """
    if request.analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {request.analysis_id}")
    
    data = _analysis_store[request.analysis_id]
    kg = data.get("knowledge_graph")
    
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")
    
    # Get repository path from analysis
    repo_path = Path(data.get("repository_path", "."))
    
    # Create verification engine
    engine = VerificationEngine(
        evidence_store=kg.evidence_store,
        repository_path=repo_path if repo_path.exists() else None,
    )
    
    # Get invariants to verify
    if request.invariant_ids:
        invariants = [
            kg.get_invariant(inv_id)
            for inv_id in request.invariant_ids
            if kg.get_invariant(inv_id)
        ]
    else:
        invariants = list(kg.invariants.values())
    
    if not invariants:
        return VerificationResponse(
            analysis_id=request.analysis_id,
            verified=0,
            failed=0,
            skipped=0,
            errors=0,
            results=[],
        )
    
    # Run verification
    try:
        results = await engine.verify_all(invariants, parallel=request.parallel)
    except Exception as e:
        logger.error("verification_error", error=str(e))
        raise HTTPException(status_code=500, detail=f"Verification failed: {str(e)}")
    
    # Update knowledge graph with results
    for result in results:
        kg.add_verification_result(result)
    
    # Build summary
    summary = engine.get_summary()
    
    return VerificationResponse(
        analysis_id=request.analysis_id,
        verified=summary["passed"],
        failed=summary["failed"],
        skipped=summary["skipped"],
        errors=summary["error"],
        results=[
            {
                "invariant_id": r.invariant_id,
                "status": r.status.value,
                "strategy": r.strategy_used.value,
                "duration_ms": r.duration_ms,
                "error": r.error_message,
                "evidence": [
                    {"source": e.source, "result": e.result}
                    for e in r.evidence
                ],
            }
            for r in results
        ],
    )


@router.get("/invariants/{analysis_id}")
async def list_invariants(analysis_id: str, status: str | None = None):
    """List all invariants for an analysis."""
    if analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {analysis_id}")
    
    data = _analysis_store[analysis_id]
    kg = data.get("knowledge_graph")
    
    if not kg:
        return {"invariants": []}
    
    invariants = list(kg.invariants.values())
    
    # Filter by status
    if status:
        invariants = [i for i in invariants if i.status.value == status]
    
    return {
        "analysis_id": analysis_id,
        "total": len(invariants),
        "invariants": [
            {
                "id": i.id,
                "title": i.title,
                "assumption_id": i.assumption_id,
                "given": i.given,
                "when": i.when,
                "then": i.then,
                "status": i.status.value,
                "verification_strategy": i.verification_strategy.value,
                "last_verification": i.last_verification_run.isoformat() if i.last_verification_run else None,
            }
            for i in invariants
        ],
    }


@router.get("/invariants/{analysis_id}/{invariant_id}")
async def get_invariant(analysis_id: str, invariant_id: str):
    """Get a specific invariant with full details."""
    if analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {analysis_id}")
    
    data = _analysis_store[analysis_id]
    kg = data.get("knowledge_graph")
    
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")
    
    invariant = kg.get_invariant(invariant_id)
    if not invariant:
        raise HTTPException(status_code=404, detail=f"Invariant not found: {invariant_id}")
    
    # Get verification history
    history = kg.get_verification_history(invariant_id)
    
    # Compile to get artifacts
    compiler = InvariantCompiler(kg.evidence_store)
    compiled = compiler.compile(invariant)
    
    return {
        "invariant": {
            "id": invariant.id,
            "title": invariant.title,
            "assumption_id": invariant.assumption_id,
            "given": invariant.given,
            "when": invariant.when,
            "then": invariant.then,
            "status": invariant.status.value,
            "verification_strategy": invariant.verification_strategy.value,
            "last_verification": invariant.last_verification_run.isoformat() if invariant.last_verification_run else None,
        },
        "compiled_artifacts": compiled.to_dict(),
        "verification_history": [
            {
                "id": str(r.id),
                "status": r.status.value,
                "strategy": r.strategy_used.value,
                "duration_ms": r.duration_ms,
                "executed_at": r.executed_at.isoformat(),
                "error": r.error_message,
            }
            for r in history
        ],
    }


@router.get("/verification/summary/{analysis_id}")
async def get_verification_summary(analysis_id: str):
    """Get verification summary for an analysis."""
    if analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {analysis_id}")
    
    data = _analysis_store[analysis_id]
    kg = data.get("knowledge_graph")
    
    if not kg:
        return {"error": "Knowledge graph not available"}
    
    stats = kg.stats()
    
    return {
        "analysis_id": analysis_id,
        "assumptions": stats["assumptions"],
        "invariants": stats["invariants"],
        "verification_runs": stats["verification_runs"],
        "evidence": stats["evidence"],
    }
