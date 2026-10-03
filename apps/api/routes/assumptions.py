"""Assumption discovery and management endpoints."""

import os
from typing import Any

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apps.api.routes.analysis import _analysis_store
from src.agents.discovery import AssumptionDiscoveryAgent
from src.assumptions.validator import EvidenceValidator
from src.domain.models import AssumptionCategory, AssumptionStatus
from src.llm.factory import create_llm_provider

logger = structlog.get_logger()

router = APIRouter()


class DiscoverAssumptionsRequest(BaseModel):
    """Request to discover assumptions."""
    
    analysis_id: str = Field(..., description="ID of completed analysis")
    context: str = Field("", description="Additional context about the repository")
    max_assumptions: int = Field(20, description="Maximum assumptions to generate")
    llm_provider: str = Field("openai", description="LLM provider (openai, anthropic, ollama)")
    llm_model: str | None = Field(None, description="LLM model (uses provider default if not specified)")
    temperature: float = Field(0.7, ge=0.0, le=2.0, description="LLM temperature")


class AssumptionResponse(BaseModel):
    """Assumption response."""
    
    id: str
    title: str
    category: str
    statement: str
    status: str
    confidence: float
    evidence_count: int
    invariant_id: str | None


class DiscoveryResponse(BaseModel):
    """Discovery response."""
    
    analysis_id: str
    assumptions_discovered: int
    assumptions_validated: int
    assumptions_rejected: int
    tokens_used: int
    assumptions: list[AssumptionResponse]


@router.post("/assumptions/discover", response_model=DiscoveryResponse)
async def discover_assumptions(request: DiscoverAssumptionsRequest):
    """Discover assumptions using AI based on evidence.
    
    This endpoint uses an LLM to analyze evidence and propose assumptions.
    All assumptions start as PROPOSED - they are NOT verified by AI.
    
    Requires LLM API key in environment (OPENAI_API_KEY, ANTHROPIC_API_KEY, etc.)
    """
    # Get analysis
    if request.analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {request.analysis_id}")
    
    data = _analysis_store[request.analysis_id]
    
    if data.get("status") != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Analysis not complete. Status: {data.get('status')}"
        )
    
    kg = data.get("knowledge_graph")
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")
    
    # Create LLM provider
    try:
        llm = create_llm_provider(
            provider=request.llm_provider,
            model=request.llm_model,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    # Run discovery
    agent = AssumptionDiscoveryAgent(llm, kg)
    
    try:
        assumptions = await agent.discover_assumptions(
            context=request.context,
            max_assumptions=request.max_assumptions,
            temperature=request.temperature,
        )
    except Exception as e:
        logger.error("discovery_error", error=str(e))
        raise HTTPException(status_code=500, detail=f"Discovery failed: {str(e)}")
    
    # Validate assumptions
    validator = EvidenceValidator(kg.evidence_store)
    valid_assumptions, validation_results = validator.validate_all(assumptions)
    
    # Update assumption statuses
    rejected_count = 0
    for assumption, result in zip(assumptions, validation_results):
        if not result.is_valid:
            rejected_count += 1
    
    # Build response
    assumption_responses = [
        AssumptionResponse(
            id=a.id,
            title=a.title,
            category=a.category.value,
            statement=a.statement,
            status=a.status.value,
            confidence=a.confidence,
            evidence_count=len(a.evidence_ids),
            invariant_id=a.invariant_id,
        )
        for a in kg.assumptions.values()
    ]
    
    return DiscoveryResponse(
        analysis_id=request.analysis_id,
        assumptions_discovered=len(assumptions),
        assumptions_validated=len(valid_assumptions),
        assumptions_rejected=rejected_count,
        tokens_used=agent.total_tokens_used,
        assumptions=assumption_responses,
    )


@router.get("/assumptions/{analysis_id}")
async def list_assumptions(
    analysis_id: str,
    category: str | None = None,
    status: str | None = None,
):
    """List assumptions for an analysis."""
    if analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {analysis_id}")
    
    data = _analysis_store[analysis_id]
    kg = data.get("knowledge_graph")
    
    if not kg:
        return {"assumptions": []}
    
    assumptions = list(kg.assumptions.values())
    
    # Filter by category
    if category:
        try:
            cat = AssumptionCategory(category)
            assumptions = [a for a in assumptions if a.category == cat]
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid category: {category}")
    
    # Filter by status
    if status:
        try:
            stat = AssumptionStatus(status)
            assumptions = [a for a in assumptions if a.status == stat]
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    
    return {
        "analysis_id": analysis_id,
        "total": len(assumptions),
        "assumptions": [
            {
                "id": a.id,
                "title": a.title,
                "category": a.category.value,
                "statement": a.statement,
                "rationale": a.rationale,
                "risk_if_violated": a.risk_if_violated,
                "status": a.status.value,
                "confidence": a.confidence,
                "evidence_count": len(a.evidence_ids),
                "invariant_id": a.invariant_id,
                "verification_strategy": a.verification_strategy.value,
            }
            for a in assumptions
        ],
    }


@router.get("/assumptions/{analysis_id}/{assumption_id}")
async def get_assumption(analysis_id: str, assumption_id: str):
    """Get a specific assumption with full details."""
    if analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {analysis_id}")
    
    data = _analysis_store[analysis_id]
    kg = data.get("knowledge_graph")
    
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")
    
    assumption = kg.get_assumption(assumption_id)
    if not assumption:
        raise HTTPException(status_code=404, detail=f"Assumption not found: {assumption_id}")
    
    # Get supporting evidence
    evidence = kg.get_evidence_for_assumption(assumption_id)
    
    # Get invariant if exists
    invariant = None
    if assumption.invariant_id:
        invariant = kg.get_invariant(assumption.invariant_id)
    
    return {
        "assumption": {
            "id": assumption.id,
            "title": assumption.title,
            "category": assumption.category.value,
            "statement": assumption.statement,
            "rationale": assumption.rationale,
            "risk_if_violated": assumption.risk_if_violated,
            "status": assumption.status.value,
            "confidence": assumption.confidence,
            "verification_strategy": assumption.verification_strategy.value,
            "created_at": assumption.created_at.isoformat(),
        },
        "evidence": [
            {
                "id": str(e.id),
                "type": e.evidence_type.value,
                "description": e.description,
                "location": str(e.location),
                "confidence": e.confidence,
            }
            for e in evidence
        ],
        "invariant": {
            "id": invariant.id,
            "title": invariant.title,
            "given": invariant.given,
            "when": invariant.when,
            "then": invariant.then,
            "status": invariant.status.value,
        } if invariant else None,
    }


@router.post("/assumptions/{analysis_id}/generate-invariants")
async def generate_invariants(
    analysis_id: str,
    llm_provider: str = "openai",
    temperature: float = 0.5,
):
    """Generate invariants for all assumptions without one."""
    if analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {analysis_id}")
    
    data = _analysis_store[analysis_id]
    kg = data.get("knowledge_graph")
    
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")
    
    # Create LLM provider
    try:
        llm = create_llm_provider(provider=llm_provider)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    agent = AssumptionDiscoveryAgent(llm, kg)
    
    try:
        invariants = await agent.generate_all_invariants(temperature=temperature)
    except Exception as e:
        logger.error("invariant_generation_error", error=str(e))
        raise HTTPException(status_code=500, detail=f"Invariant generation failed: {str(e)}")
    
    return {
        "analysis_id": analysis_id,
        "invariants_generated": len(invariants),
        "tokens_used": agent.total_tokens_used,
        "invariants": [
            {
                "id": i.id,
                "assumption_id": i.assumption_id,
                "title": i.title,
                "given": i.given,
                "when": i.when,
                "then": i.then,
            }
            for i in invariants
        ],
    }
