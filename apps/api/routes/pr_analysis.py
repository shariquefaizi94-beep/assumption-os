"""PR impact analysis endpoints."""

from pathlib import Path
from typing import Any

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apps.api.routes.analysis import _analysis_store
from src.pr_analysis.analyzer import PRImpactAnalyzer

logger = structlog.get_logger()

router = APIRouter()


class PRAnalyzeRequest(BaseModel):
    """Request to analyze PR impact."""
    
    analysis_id: str = Field(..., description="ID of completed analysis")
    base_commit: str = Field(..., description="Base commit SHA (e.g., main)")
    head_commit: str = Field(..., description="Head commit SHA (e.g., feature branch)")


class QuickCheckRequest(BaseModel):
    """Request for quick file impact check."""
    
    analysis_id: str = Field(..., description="ID of completed analysis")
    file_paths: list[str] = Field(..., description="Files to check")


class PRAnalysisResponse(BaseModel):
    """PR analysis response."""
    
    analysis_id: str
    base_commit: str
    head_commit: str
    changed_files: int
    high_risk_count: int
    medium_risk_count: int
    low_risk_count: int
    verification_required: bool
    impacts: list[dict]
    report_markdown: str


@router.post("/pr/analyze", response_model=PRAnalysisResponse)
async def analyze_pr_impact(request: PRAnalyzeRequest):
    """Analyze the impact of a PR on assumptions.
    
    Identifies which assumptions are affected by changes,
    assesses risk levels, and generates recommendations.
    """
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
    
    repo_path = Path(data.get("repository_path", "."))
    
    # Create analyzer
    analyzer = PRImpactAnalyzer(kg, repo_path if repo_path.exists() else None)
    
    # Run analysis
    try:
        result = analyzer.analyze(request.base_commit, request.head_commit)
    except Exception as e:
        logger.error("pr_analysis_error", error=str(e))
        raise HTTPException(status_code=500, detail=f"PR analysis failed: {str(e)}")
    
    return PRAnalysisResponse(
        analysis_id=request.analysis_id,
        base_commit=result.base_commit,
        head_commit=result.head_commit,
        changed_files=len(result.changed_files),
        high_risk_count=result.high_risk_count,
        medium_risk_count=result.medium_risk_count,
        low_risk_count=result.low_risk_count,
        verification_required=result.verification_required,
        impacts=[
            {
                "assumption_id": i.assumption_id,
                "invariant_id": i.invariant_id,
                "risk_level": i.risk_level.value,
                "title": i.title,
                "description": i.description,
                "changed_files": i.changed_files,
                "recommended_action": i.recommended_action,
                "verification_required": i.verification_required,
            }
            for i in result.impacts
        ],
        report_markdown=result.report_markdown or "",
    )


@router.post("/pr/quick-check")
async def quick_check_files(request: QuickCheckRequest):
    """Quick check if files affect any assumptions.
    
    Useful for pre-commit hooks or IDE integration.
    """
    if request.analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {request.analysis_id}")
    
    data = _analysis_store[request.analysis_id]
    kg = data.get("knowledge_graph")
    
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")
    
    repo_path = Path(data.get("repository_path", "."))
    
    analyzer = PRImpactAnalyzer(kg, repo_path if repo_path.exists() else None)
    result = analyzer.quick_check(request.file_paths)
    
    return result


@router.get("/pr/report/{analysis_id}")
async def get_pr_report(
    analysis_id: str,
    base_commit: str,
    head_commit: str,
):
    """Get PR impact report as markdown.
    
    Returns a markdown-formatted report suitable for posting
    as a PR comment.
    """
    if analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {analysis_id}")
    
    data = _analysis_store[analysis_id]
    kg = data.get("knowledge_graph")
    
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")
    
    repo_path = Path(data.get("repository_path", "."))
    
    analyzer = PRImpactAnalyzer(kg, repo_path if repo_path.exists() else None)
    result = analyzer.analyze(base_commit, head_commit)
    
    return {
        "analysis_id": analysis_id,
        "report": result.report_markdown,
    }
