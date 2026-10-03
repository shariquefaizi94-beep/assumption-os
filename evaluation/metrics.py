"""Evaluation metrics for assumption discovery."""

from dataclasses import dataclass, field

import structlog

from src.domain.models import Assumption, Invariant, InvariantStatus

logger = structlog.get_logger()


@dataclass
class GroundTruth:
    """Ground truth assumption for evaluation."""
    
    id: str
    title: str
    category: str
    keywords: list[str]
    expected_evidence_types: list[str]
    
    def matches(self, assumption: Assumption) -> bool:
        """Check if an assumption matches this ground truth."""
        if assumption.category.value != self.category:
            return False
        
        assumption_text = (assumption.title.lower() + " " + assumption.statement.lower())
        matches = sum(1 for kw in self.keywords if kw.lower() in assumption_text)
        return matches >= len(self.keywords) / 2


@dataclass
class EvaluationResult:
    """Result of evaluating assumption discovery."""
    
    total_ground_truth: int = 0
    total_discovered: int = 0
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    avg_confidence: float = 0.0
    avg_evidence_count: float = 0.0
    verified_count: int = 0
    violated_count: int = 0
    discovery_time_ms: int = 0
    verification_time_ms: int = 0
    matched_assumptions: list[dict] = field(default_factory=list)
    unmatched_ground_truth: list[str] = field(default_factory=list)
    
    @property
    def precision(self) -> float:
        return self.true_positives / self.total_discovered if self.total_discovered else 0.0
    
    @property
    def recall(self) -> float:
        return self.true_positives / self.total_ground_truth if self.total_ground_truth else 0.0
    
    @property
    def f1_score(self) -> float:
        p, r = self.precision, self.recall
        return 2 * (p * r) / (p + r) if (p + r) else 0.0
    
    def to_dict(self) -> dict:
        return {
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1_score": round(self.f1_score, 4),
            "true_positives": self.true_positives,
            "false_positives": self.false_positives,
            "false_negatives": self.false_negatives,
            "avg_confidence": round(self.avg_confidence, 4),
            "verified": self.verified_count,
            "violated": self.violated_count,
        }


class EvaluationMetrics:
    """Calculates evaluation metrics."""
    
    def __init__(self, ground_truth: list[GroundTruth]) -> None:
        self.ground_truth = ground_truth
    
    def evaluate(
        self,
        assumptions: list[Assumption],
        invariants: list[Invariant] | None = None,
    ) -> EvaluationResult:
        result = EvaluationResult(
            total_ground_truth=len(self.ground_truth),
            total_discovered=len(assumptions),
        )
        
        matched_gt = set()
        for assumption in assumptions:
            for gt in self.ground_truth:
                if gt.id not in matched_gt and gt.matches(assumption):
                    matched_gt.add(gt.id)
                    result.matched_assumptions.append({"gt": gt.id, "asm": assumption.id})
                    break
        
        result.true_positives = len(matched_gt)
        result.false_positives = len(assumptions) - result.true_positives
        result.false_negatives = len(self.ground_truth) - result.true_positives
        result.unmatched_ground_truth = [gt.id for gt in self.ground_truth if gt.id not in matched_gt]
        
        if assumptions:
            result.avg_confidence = sum(a.confidence for a in assumptions) / len(assumptions)
            result.avg_evidence_count = sum(len(a.evidence_ids) for a in assumptions) / len(assumptions)
        
        if invariants:
            result.verified_count = sum(1 for i in invariants if i.status == InvariantStatus.VERIFIED)
            result.violated_count = sum(1 for i in invariants if i.status == InvariantStatus.VIOLATED)
        
        return result


SAMPLE_SYSTEM_GROUND_TRUTH = [
    GroundTruth("GT-001", "Payment idempotency", "idempotency", 
                ["payment", "idempotent", "external_reference", "duplicate"], ["sql_constraint"]),
    GroundTruth("GT-002", "Kafka ordering", "ordering",
                ["kafka", "partition", "order", "key"], ["kafka_config"]),
    GroundTruth("GT-003", "Transaction boundary", "transactional_integrity",
                ["transactional", "transaction", "payment"], ["transaction_boundary"]),
    GroundTruth("GT-004", "Order state machine", "data_consistency",
                ["order", "state", "transition", "status"], ["code_pattern"]),
    GroundTruth("GT-005", "Duplicate message handling", "retry_safety",
                ["consumer", "duplicate", "retry"], ["kafka_config"]),
]
