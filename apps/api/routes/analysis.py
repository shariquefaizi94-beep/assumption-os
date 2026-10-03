"""Repository analysis endpoints."""

import asyncio
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from src.architecture.extractor import ArchitectureExtractor
from src.evidence.store import EvidenceStore
from src.git_analysis.analyzer import GitAnalyzer
from src.graph.knowledge_graph import KnowledgeGraph
from src.ingestion.repository import RepositoryIngestion
from src.parsers.config.parser import ConfigParser
from src.parsers.java.parser import JavaParser
from src.parsers.sql.parser import SQLParser

logger = structlog.get_logger()

router = APIRouter()

# In-memory storage for analysis results (would be database in production)
_analysis_store: dict[str, Any] = {}


class AnalyzeRepositoryRequest(BaseModel):
    """Request to analyze a repository."""
    
    repository_path: str = Field(..., description="Path to the repository to analyze")
    include_git_history: bool = Field(True, description="Include git history analysis")
    max_files: int = Field(1000, description="Maximum files to analyze")


class AnalysisResponse(BaseModel):
    """Analysis response."""
    
    analysis_id: str
    status: str
    repository_path: str
    message: str


class AnalysisStatusResponse(BaseModel):
    """Analysis status response."""
    
    analysis_id: str
    status: str
    progress: dict | None = None
    result: dict | None = None
    error: str | None = None


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze_repository(
    request: AnalyzeRepositoryRequest,
    background_tasks: BackgroundTasks,
):
    """Start repository analysis.
    
    This endpoint starts an async analysis job and returns immediately.
    Use the analysis_id to check status via GET /analyze/{analysis_id}.
    """
    # Validate repository path
    repo_path = Path(request.repository_path)
    if not repo_path.exists():
        raise HTTPException(status_code=404, detail=f"Repository not found: {request.repository_path}")
    
    # Generate analysis ID
    analysis_id = str(uuid4())
    
    # Initialize status
    _analysis_store[analysis_id] = {
        "status": "pending",
        "repository_path": request.repository_path,
        "progress": {"stage": "initializing", "percent": 0},
    }
    
    # Start background analysis
    background_tasks.add_task(
        run_analysis,
        analysis_id,
        repo_path,
        request.include_git_history,
        request.max_files,
    )
    
    return AnalysisResponse(
        analysis_id=analysis_id,
        status="pending",
        repository_path=request.repository_path,
        message="Analysis started. Use GET /api/v1/analyze/{analysis_id} to check status.",
    )


@router.get("/analyze/{analysis_id}", response_model=AnalysisStatusResponse)
async def get_analysis_status(analysis_id: str):
    """Get analysis status and results."""
    if analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {analysis_id}")
    
    data = _analysis_store[analysis_id]
    
    return AnalysisStatusResponse(
        analysis_id=analysis_id,
        status=data.get("status", "unknown"),
        progress=data.get("progress"),
        result=data.get("result"),
        error=data.get("error"),
    )


@router.get("/analyze/{analysis_id}/knowledge-graph")
async def get_knowledge_graph(analysis_id: str):
    """Get the knowledge graph from a completed analysis."""
    if analysis_id not in _analysis_store:
        raise HTTPException(status_code=404, detail=f"Analysis not found: {analysis_id}")
    
    data = _analysis_store[analysis_id]
    
    if data.get("status") != "completed":
        raise HTTPException(
            status_code=400, 
            detail=f"Analysis not complete. Status: {data.get('status')}"
        )
    
    kg = data.get("knowledge_graph")
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")
    
    return kg.to_dict()


async def run_analysis(
    analysis_id: str,
    repo_path: Path,
    include_git_history: bool,
    max_files: int,
):
    """Run the full analysis pipeline."""
    try:
        _analysis_store[analysis_id]["status"] = "running"
        
        # Stage 1: Ingestion
        _analysis_store[analysis_id]["progress"] = {"stage": "ingestion", "percent": 10}
        
        ingestion = RepositoryIngestion(repo_path, max_files=max_files)
        files = await asyncio.to_thread(ingestion.scan)
        
        # Stage 2: Parsing
        _analysis_store[analysis_id]["progress"] = {"stage": "parsing", "percent": 30}
        
        java_parser = JavaParser()
        sql_parser = SQLParser()
        config_parser = ConfigParser()
        
        java_results = []
        sql_results = []
        config_results = []
        
        for file_info in files:
            if file_info.extension == ".java":
                try:
                    content = file_info.path.read_text()
                    result = java_parser.parse(content, str(file_info.relative_path))
                    java_results.append(result)
                except Exception as e:
                    logger.warning("java_parse_error", file=str(file_info.path), error=str(e))
            
            elif file_info.extension == ".sql":
                try:
                    content = file_info.path.read_text()
                    result = sql_parser.parse(content, str(file_info.relative_path))
                    sql_results.append(result)
                except Exception as e:
                    logger.warning("sql_parse_error", file=str(file_info.path), error=str(e))
            
            elif file_info.extension in (".yml", ".yaml", ".json", ".properties"):
                try:
                    content = file_info.path.read_text()
                    result = config_parser.parse(content, str(file_info.relative_path))
                    config_results.append(result)
                except Exception as e:
                    logger.warning("config_parse_error", file=str(file_info.path), error=str(e))
        
        # Stage 3: Build knowledge graph
        _analysis_store[analysis_id]["progress"] = {"stage": "building_graph", "percent": 60}
        
        kg = KnowledgeGraph()
        kg.build_from_parse_results(java_results, sql_results, config_results)
        
        # Stage 4: Git analysis (if enabled)
        if include_git_history:
            _analysis_store[analysis_id]["progress"] = {"stage": "git_analysis", "percent": 80}
            
            try:
                git_analyzer = GitAnalyzer(repo_path)
                git_results = git_analyzer.full_analysis()
                
                # Add git evidence to store
                if git_results.get("domain_evidence"):
                    kg.evidence_store.add_many(git_results["domain_evidence"])
            except Exception as e:
                logger.warning("git_analysis_error", error=str(e))
        
        # Stage 5: Complete
        _analysis_store[analysis_id]["progress"] = {"stage": "complete", "percent": 100}
        _analysis_store[analysis_id]["status"] = "completed"
        _analysis_store[analysis_id]["knowledge_graph"] = kg
        _analysis_store[analysis_id]["result"] = {
            "files_analyzed": len(files),
            "java_files": len(java_results),
            "sql_files": len(sql_results),
            "config_files": len(config_results),
            "components": len(kg.architecture.components),
            "relationships": len(kg.architecture.relationships),
            "evidence_count": len(kg.evidence_store),
        }
        
        logger.info(
            "analysis_complete",
            analysis_id=analysis_id,
            files=len(files),
            components=len(kg.architecture.components),
        )
    
    except Exception as e:
        logger.error("analysis_error", analysis_id=analysis_id, error=str(e))
        _analysis_store[analysis_id]["status"] = "error"
        _analysis_store[analysis_id]["error"] = str(e)
