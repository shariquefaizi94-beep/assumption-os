"""Evidence validator.

Validates that assumptions are properly backed by evidence.
Rejects assumptions with fabricated or insufficient evidence.

Core principle: AI may propose, evidence must prove.
This validator ensures evidence actually exists and supports the assumption.
"""

from dataclasses import dataclass, field
from enum import Enum
from uuid import UUID

import structlog

from src.domain.models import (
    Assumption,
    AssumptionCategory,
    AssumptionStatus,
    Evidence,
    EvidenceType,
)
from src.evidence.store import EvidenceStore

logger = structlog.get_logger()


class ValidationIssue(str, Enum):
    """Types of validation issues."""
    
    NO_EVIDENCE = "no_evidence"  # Assumption has no linked evidence
    EVIDENCE_NOT_FOUND = "evidence_not_found"  # Linked evidence doesn't exist
    WEAK_EVIDENCE = "weak_evidence"  # Evidence is weak or indirect
    EVIDENCE_MISMATCH = "evidence_mismatch"  # Evidence doesn't match assumption category
    DUPLICATE_ASSUMPTION = "duplicate_assumption"  # Similar assumption exists
    OVERLY_BROAD = "overly_broad"  # Assumption is too generic
    MISSING_LOCATION = "missing_location"  # Evidence lacks source location


@dataclass
class ValidationResult:
    """Result of validating an assumption's evidence."""
    
    assumption_id: str
    is_valid: bool
    issues: list[ValidationIssue] = field(default_factory=list)
    issue_details: list[str] = field(default_factory=list)
    evidence_score: float = 0.0  # 0-1 score of evidence quality
    missing_evidence_ids: list[UUID] = field(default_factory=list)
    weak_evidence_ids: list[UUID] = field(default_factory=list)
    recommendation: str = ""
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "assumption_id": self.assumption_id,
            "is_valid": self.is_valid,
            "issues": [i.value for i in self.issues],
            "issue_details": self.issue_details,
            "evidence_score": self.evidence_score,
            "missing_evidence_ids": [str(id) for id in self.missing_evidence_ids],
            "weak_evidence_ids": [str(id) for id in self.weak_evidence_ids],
            "recommendation": self.recommendation,
        }


# Mapping of assumption categories to relevant evidence types
CATEGORY_EVIDENCE_MAPPING: dict[AssumptionCategory, list[EvidenceType]] = {
    AssumptionCategory.CONCURRENCY: [
        EvidenceType.ANNOTATION,
        EvidenceType.CODE_PATTERN,
        EvidenceType.TRANSACTION_BOUNDARY,
    ],
    AssumptionCategory.MESSAGING: [
        EvidenceType.KAFKA_CONFIG,
        EvidenceType.CONFIG_VALUE,
        EvidenceType.ANNOTATION,
    ],
    AssumptionCategory.DATA_CONSISTENCY: [
        EvidenceType.SQL_CONSTRAINT,
        EvidenceType.SQL_INDEX,
        EvidenceType.TRANSACTION_BOUNDARY,
    ],
    AssumptionCategory.ORDERING: [
        EvidenceType.KAFKA_CONFIG,
        EvidenceType.CODE_PATTERN,
        EvidenceType.TEST_ASSERTION,
    ],
    AssumptionCategory.TRANSACTIONAL_INTEGRITY: [
        EvidenceType.TRANSACTION_BOUNDARY,
        EvidenceType.ANNOTATION,
        EvidenceType.SQL_CONSTRAINT,
    ],
    AssumptionCategory.RELIABILITY: [
        EvidenceType.RETRY_CONFIG,
        EvidenceType.TIMEOUT_CONFIG,
        EvidenceType.CONFIG_VALUE,
    ],
    AssumptionCategory.RETRY_SAFETY: [
        EvidenceType.RETRY_CONFIG,
        EvidenceType.TRANSACTION_BOUNDARY,
        EvidenceType.SQL_CONSTRAINT,
    ],
    AssumptionCategory.IDEMPOTENCY: [
        EvidenceType.SQL_CONSTRAINT,
        EvidenceType.KAFKA_CONFIG,
        EvidenceType.ANNOTATION,
    ],
    AssumptionCategory.CACHE_CONSISTENCY: [
        EvidenceType.CACHE_CONFIG,
        EvidenceType.CONFIG_VALUE,
        EvidenceType.ANNOTATION,
    ],
    AssumptionCategory.API_CONTRACT: [
        EvidenceType.API_DEFINITION,
        EvidenceType.ANNOTATION,
        EvidenceType.TEST_ASSERTION,
    ],
    AssumptionCategory.ERROR_HANDLING: [
        EvidenceType.ANNOTATION,
        EvidenceType.CODE_PATTERN,
        EvidenceType.RETRY_CONFIG,
    ],
}


class EvidenceValidator:
    """Validates that assumptions are properly backed by evidence.
    
    This is a critical safeguard against AI hallucination.
    An assumption without proper evidence should be rejected.
    """
    
    def __init__(
        self,
        evidence_store: EvidenceStore,
        min_evidence_count: int = 1,
        require_location: bool = True,
    ) -> None:
        """Initialize the validator.
        
        Args:
            evidence_store: Store containing all evidence
            min_evidence_count: Minimum evidence items required
            require_location: Whether evidence must have source location
        """
        self.evidence_store = evidence_store
        self.min_evidence_count = min_evidence_count
        self.require_location = require_location
    
    def validate(self, assumption: Assumption) -> ValidationResult:
        """Validate an assumption's evidence.
        
        Checks:
        1. Assumption has at least min_evidence_count evidence items
        2. All linked evidence actually exists in the store
        3. Evidence types are relevant to the assumption category
        4. Evidence has proper source locations (if required)
        
        Args:
            assumption: Assumption to validate
            
        Returns:
            ValidationResult with validation status and issues
        """
        logger.debug(
            "validating_assumption",
            assumption_id=assumption.id,
            evidence_count=len(assumption.evidence_ids),
        )
        
        issues: list[ValidationIssue] = []
        issue_details: list[str] = []
        missing_ids: list[UUID] = []
        weak_ids: list[UUID] = []
        
        # Check 1: Has evidence
        if not assumption.evidence_ids:
            issues.append(ValidationIssue.NO_EVIDENCE)
            issue_details.append("Assumption has no linked evidence")
            return ValidationResult(
                assumption_id=assumption.id,
                is_valid=False,
                issues=issues,
                issue_details=issue_details,
                evidence_score=0.0,
                recommendation="Add evidence linking to support this assumption",
            )
        
        # Check 2: Evidence exists
        existing_evidence: list[Evidence] = []
        for evidence_id in assumption.evidence_ids:
            evidence = self.evidence_store.get(evidence_id)
            if evidence is None:
                missing_ids.append(evidence_id)
            else:
                existing_evidence.append(evidence)
        
        if missing_ids:
            issues.append(ValidationIssue.EVIDENCE_NOT_FOUND)
            issue_details.append(
                f"{len(missing_ids)} evidence items not found in store"
            )
        
        # Check 3: Minimum evidence count
        if len(existing_evidence) < self.min_evidence_count:
            issues.append(ValidationIssue.WEAK_EVIDENCE)
            issue_details.append(
                f"Only {len(existing_evidence)} evidence items, "
                f"minimum required is {self.min_evidence_count}"
            )
        
        # Check 4: Evidence types match category
        relevant_types = CATEGORY_EVIDENCE_MAPPING.get(
            assumption.category, list(EvidenceType)
        )
        
        matching_evidence = 0
        for evidence in existing_evidence:
            if evidence.evidence_type in relevant_types:
                matching_evidence += 1
            else:
                weak_ids.append(evidence.id)
        
        if matching_evidence == 0 and existing_evidence:
            issues.append(ValidationIssue.EVIDENCE_MISMATCH)
            issue_details.append(
                f"No evidence of relevant types for category '{assumption.category.value}'. "
                f"Expected types: {[t.value for t in relevant_types]}"
            )
        
        # Check 5: Evidence has location
        if self.require_location:
            for evidence in existing_evidence:
                if not evidence.location.file:
                    issues.append(ValidationIssue.MISSING_LOCATION)
                    issue_details.append(
                        f"Evidence {evidence.id} lacks source file location"
                    )
                    break
        
        # Check 6: Assumption not overly broad
        if self._is_overly_broad(assumption):
            issues.append(ValidationIssue.OVERLY_BROAD)
            issue_details.append(
                "Assumption statement is too generic to be verifiable"
            )
        
        # Calculate evidence score
        evidence_score = self._calculate_evidence_score(
            assumption, existing_evidence, matching_evidence
        )
        
        # Determine if valid
        critical_issues = {
            ValidationIssue.NO_EVIDENCE,
            ValidationIssue.EVIDENCE_NOT_FOUND,
        }
        has_critical = bool(set(issues) & critical_issues)
        is_valid = not has_critical and evidence_score >= 0.3
        
        # Generate recommendation
        recommendation = self._generate_recommendation(issues, assumption)
        
        result = ValidationResult(
            assumption_id=assumption.id,
            is_valid=is_valid,
            issues=issues,
            issue_details=issue_details,
            evidence_score=evidence_score,
            missing_evidence_ids=missing_ids,
            weak_evidence_ids=weak_ids,
            recommendation=recommendation,
        )
        
        logger.info(
            "assumption_validated",
            assumption_id=assumption.id,
            is_valid=is_valid,
            evidence_score=evidence_score,
            issue_count=len(issues),
        )
        
        return result
    
    def validate_all(
        self,
        assumptions: list[Assumption],
    ) -> tuple[list[Assumption], list[ValidationResult]]:
        """Validate multiple assumptions and return valid ones.
        
        Args:
            assumptions: List of assumptions to validate
            
        Returns:
            Tuple of (valid_assumptions, all_validation_results)
        """
        valid: list[Assumption] = []
        results: list[ValidationResult] = []
        
        for assumption in assumptions:
            result = self.validate(assumption)
            results.append(result)
            
            if result.is_valid:
                valid.append(assumption)
        
        logger.info(
            "batch_validation_complete",
            total=len(assumptions),
            valid=len(valid),
            rejected=len(assumptions) - len(valid),
        )
        
        return valid, results
    
    def update_assumption_status(
        self,
        assumption: Assumption,
        result: ValidationResult,
    ) -> Assumption:
        """Update assumption status based on validation result.
        
        Returns a new Assumption with updated status.
        """
        new_status = assumption.status
        
        if not result.is_valid:
            new_status = AssumptionStatus.REJECTED
        elif result.evidence_score >= 0.5:
            new_status = AssumptionStatus.EVIDENCE_MAPPED
        
        return Assumption(
            id=assumption.id,
            title=assumption.title,
            category=assumption.category,
            statement=assumption.statement,
            rationale=assumption.rationale,
            risk_if_violated=assumption.risk_if_violated,
            verification_strategy=assumption.verification_strategy,
            status=new_status,
            evidence_ids=assumption.evidence_ids,
            component_ids=assumption.component_ids,
            confidence=assumption.confidence,
            invariant_id=assumption.invariant_id,
            first_detected_commit=assumption.first_detected_commit,
            last_verified_commit=assumption.last_verified_commit,
        )
    
    def _calculate_evidence_score(
        self,
        assumption: Assumption,
        existing_evidence: list[Evidence],
        matching_count: int,
    ) -> float:
        """Calculate an evidence quality score."""
        if not existing_evidence:
            return 0.0
        
        # Factors:
        # 1. Number of evidence items (max contribution: 0.3)
        count_score = min(len(existing_evidence) / 5, 1.0) * 0.3
        
        # 2. Matching evidence types (max contribution: 0.4)
        match_ratio = matching_count / len(existing_evidence)
        match_score = match_ratio * 0.4
        
        # 3. Evidence confidence (max contribution: 0.2)
        avg_confidence = sum(e.confidence for e in existing_evidence) / len(existing_evidence)
        confidence_score = avg_confidence * 0.2
        
        # 4. Source diversity (max contribution: 0.1)
        unique_files = len(set(e.location.file for e in existing_evidence))
        diversity_score = min(unique_files / 3, 1.0) * 0.1
        
        return count_score + match_score + confidence_score + diversity_score
    
    def _is_overly_broad(self, assumption: Assumption) -> bool:
        """Check if assumption is too generic."""
        generic_phrases = [
            "always works",
            "never fails",
            "handles everything",
            "is reliable",
            "is safe",
            "works correctly",
        ]
        
        statement_lower = assumption.statement.lower()
        for phrase in generic_phrases:
            if phrase in statement_lower:
                return True
        
        # Check if statement is too short
        if len(assumption.statement.split()) < 10:
            return True
        
        return False
    
    def _generate_recommendation(
        self,
        issues: list[ValidationIssue],
        assumption: Assumption,
    ) -> str:
        """Generate a recommendation based on issues."""
        if not issues:
            return "Assumption is well-supported by evidence"
        
        if ValidationIssue.NO_EVIDENCE in issues:
            return (
                "Link specific evidence from the codebase to support this assumption. "
                f"For category '{assumption.category.value}', look for: "
                f"{[t.value for t in CATEGORY_EVIDENCE_MAPPING.get(assumption.category, [])]}"
            )
        
        if ValidationIssue.EVIDENCE_NOT_FOUND in issues:
            return "Some linked evidence IDs don't exist. Re-run analysis or fix evidence links."
        
        if ValidationIssue.EVIDENCE_MISMATCH in issues:
            return (
                f"Evidence types don't match category '{assumption.category.value}'. "
                "Consider changing the category or finding more relevant evidence."
            )
        
        if ValidationIssue.OVERLY_BROAD in issues:
            return "Make the assumption more specific and testable."
        
        return "Address the identified issues to improve evidence quality."
