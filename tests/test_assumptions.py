"""Tests for assumption validation."""

import pytest
from uuid import uuid4

from src.domain.models import (
    Assumption, AssumptionCategory, AssumptionStatus, VerificationStrategy,
    Evidence, EvidenceType, EvidenceSource, SourceLocation,
)
from src.evidence.store import EvidenceStore
from src.assumptions.validator import EvidenceValidator, ValidationIssue


class TestEvidenceValidator:
    """Tests for EvidenceValidator."""
    
    @pytest.fixture
    def store(self):
        store = EvidenceStore()
        # Add some evidence
        store.add(Evidence(
            id=uuid4(),
            evidence_type=EvidenceType.SQL_CONSTRAINT,
            source=EvidenceSource.SQL_PARSING,
            location=SourceLocation(file="schema.sql", line=10),
            description="UNIQUE constraint",
        ))
        return store
    
    @pytest.fixture
    def validator(self, store):
        return EvidenceValidator(store, min_evidence_count=1)
    
    def test_valid_assumption(self, validator, store):
        evidence = list(store.all())[0]
        
        assumption = Assumption(
            id="ASM-001",
            title="Payment idempotency via unique constraint",
            category=AssumptionCategory.IDEMPOTENCY,
            statement="Payment processing is idempotent because of UNIQUE constraint on external_reference",
            rationale="Evidence from schema",
            risk_if_violated="Duplicate payments",
            verification_strategy=VerificationStrategy.SQL_CONSTRAINT,
            evidence_ids=[evidence.id],
            confidence=0.8,
        )
        
        result = validator.validate(assumption)
        assert result.is_valid
        assert result.evidence_score > 0
    
    def test_no_evidence_assumption(self, validator):
        assumption = Assumption(
            id="ASM-002",
            title="Some assumption",
            category=AssumptionCategory.RELIABILITY,
            statement="Some statement",
            rationale="No evidence",
            risk_if_violated="Unknown",
            verification_strategy=VerificationStrategy.MANUAL,
            evidence_ids=[],  # No evidence
            confidence=0.5,
        )
        
        result = validator.validate(assumption)
        assert not result.is_valid
        assert ValidationIssue.NO_EVIDENCE in result.issues
    
    def test_missing_evidence(self, validator):
        fake_id = uuid4()  # Doesn't exist in store
        
        assumption = Assumption(
            id="ASM-003",
            title="Some assumption",
            category=AssumptionCategory.RELIABILITY,
            statement="Some statement",
            rationale="Fake evidence",
            risk_if_violated="Unknown",
            verification_strategy=VerificationStrategy.MANUAL,
            evidence_ids=[fake_id],
            confidence=0.5,
        )
        
        result = validator.validate(assumption)
        assert not result.is_valid
        assert ValidationIssue.EVIDENCE_NOT_FOUND in result.issues
        assert fake_id in result.missing_evidence_ids
    
    def test_validate_all(self, validator, store):
        evidence = list(store.all())[0]
        
        valid_assumption = Assumption(
            id="ASM-001",
            title="Valid assumption",
            category=AssumptionCategory.IDEMPOTENCY,
            statement="Valid statement with enough detail",
            rationale="Evidence",
            risk_if_violated="Risk",
            verification_strategy=VerificationStrategy.SQL_CONSTRAINT,
            evidence_ids=[evidence.id],
            confidence=0.8,
        )
        
        invalid_assumption = Assumption(
            id="ASM-002",
            title="Invalid assumption",
            category=AssumptionCategory.RELIABILITY,
            statement="No evidence",
            rationale="None",
            risk_if_violated="Unknown",
            verification_strategy=VerificationStrategy.MANUAL,
            evidence_ids=[],
            confidence=0.5,
        )
        
        valid, results = validator.validate_all([valid_assumption, invalid_assumption])
        
        assert len(valid) == 1
        assert valid[0].id == "ASM-001"
        assert len(results) == 2
