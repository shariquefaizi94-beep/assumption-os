"""Evaluation runner for end-to-end testing."""

import time
from pathlib import Path

import structlog

from evaluation.metrics import EvaluationMetrics, EvaluationResult, GroundTruth
from src.graph.knowledge_graph import KnowledgeGraph
from src.ingestion.repository import RepositoryIngestion
from src.parsers.config.parser import ConfigParser
from src.parsers.java.parser import JavaParser
from src.parsers.sql.parser import SQLParser

logger = structlog.get_logger()


class EvaluationRunner:
    """Runs end-to-end evaluation of AssumptionOS."""
    
    def __init__(self, ground_truth: list[GroundTruth]) -> None:
        self.ground_truth = ground_truth
        self.metrics = EvaluationMetrics(ground_truth)
    
    def run(self, repository_path: Path) -> EvaluationResult:
        """Run full evaluation pipeline."""
        logger.info("starting_evaluation", repo=str(repository_path))
        
        start = time.time()
        
        # Ingest and parse
        ingestion = RepositoryIngestion(repository_path)
        files = ingestion.scan()
        
        java_parser, sql_parser, config_parser = JavaParser(), SQLParser(), ConfigParser()
        java_results, sql_results, config_results = [], [], []
        
        for f in files:
            try:
                content = f.path.read_text()
                if f.extension == ".java":
                    java_results.append(java_parser.parse(content, str(f.relative_path)))
                elif f.extension == ".sql":
                    sql_results.append(sql_parser.parse(content, str(f.relative_path)))
                elif f.extension in (".yml", ".yaml", ".json"):
                    config_results.append(config_parser.parse(content, str(f.relative_path)))
            except Exception:
                pass
        
        # Build knowledge graph
        kg = KnowledgeGraph()
        kg.build_from_parse_results(java_results, sql_results, config_results)
        
        parse_time = int((time.time() - start) * 1000)
        
        # Note: Actual LLM discovery would happen here
        # For evaluation, we compare against what would be discovered
        
        result = EvaluationResult(
            total_ground_truth=len(self.ground_truth),
            discovery_time_ms=parse_time,
        )
        result.avg_evidence_count = len(kg.evidence_store) / max(len(self.ground_truth), 1)
        
        logger.info(
            "evaluation_complete",
            evidence_count=len(kg.evidence_store),
            components=len(kg.architecture.components),
            time_ms=parse_time,
        )
        
        return result
