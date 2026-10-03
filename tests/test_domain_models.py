"""Tests for domain models."""

import pytest
from datetime import datetime

from src.domain.models import (
    Evidence, EvidenceType, EvidenceSource, SourceLocation,
    Assumption, AssumptionCategory, AssumptionStatus, VerificationStrategy,
    Invariant, InvariantStatus,
    ArchitectureComponent, ComponentType, Relationship, RelationshipType,
)


class TestSourceLocation:
    """Tests for SourceLocation."""
    
    def test_str_file_only(self):
        loc = SourceLocation(file="test.java")
        assert str(loc) == "test.java"
    
    def test_str_with_line(self):
        loc = SourceLocation(file="test.java", line=42)
        assert str(loc) == "test.java:42"
    
    def test_str_with_column(self):
        loc = SourceLocation(file="test.java", line=42, column=10)
        assert str(loc) == "test.java:42:10"


class TestEvidence:
    """Tests for Evidence."""
    
    def test_evidence_creation(self):
        evidence = Evidence(
            evidence_type=EvidenceType.SQL_CONSTRAINT,
            source=EvidenceSource.SQL_PARSING,
            location=SourceLocation(file="schema.sql"),
            description="Test constraint",
        )
        
        assert evidence.id is not None
        assert evidence.evidence_type == EvidenceType.SQL_CONSTRAINT
        assert evidence.confidence == 1.0  # Default
    
    def test_evidence_with_parsed_data(self):
        evidence = Evidence(
            evidence_type=EvidenceType.KAFKA_CONFIG,
            source=EvidenceSource.CONFIG_PARSING,
            location=SourceLocation(file="app.yml"),
            description="Kafka config",
            parsed_data={"topic": "orders", "group_id": "test"},
        )
        
        assert evidence.parsed_data["topic"] == "orders"


class TestAssumption:
    """Tests for Assumption."""
    
    def test_assumption_creation(self):
        assumption = Assumption(
            id="ASM-001",
            title="Test assumption",
            category=AssumptionCategory.IDEMPOTENCY,
            statement="The system handles duplicates",
            rationale="Because of unique constraint",
            risk_if_violated="Duplicate processing",
            verification_strategy=VerificationStrategy.SQL_CONSTRAINT,
            confidence=0.85,
        )
        
        assert assumption.id == "ASM-001"
        assert assumption.status == AssumptionStatus.PROPOSED
        assert assumption.confidence == 0.85
    
    def test_assumption_id_pattern(self):
        # Valid IDs
        Assumption(
            id="ASM-001",
            title="Test",
            category=AssumptionCategory.RELIABILITY,
            statement="Test",
            rationale="Test",
            risk_if_violated="Test",
            verification_strategy=VerificationStrategy.MANUAL,
            confidence=0.5,
        )
        
        Assumption(
            id="ASM-999",
            title="Test",
            category=AssumptionCategory.RELIABILITY,
            statement="Test",
            rationale="Test",
            risk_if_violated="Test",
            verification_strategy=VerificationStrategy.MANUAL,
            confidence=0.5,
        )


class TestInvariant:
    """Tests for Invariant."""
    
    def test_invariant_creation(self):
        invariant = Invariant(
            id="INV-001",
            title="Test invariant",
            assumption_id="ASM-001",
            given="A payment with eventId 'evt-123'",
            when="The same event is delivered twice",
            then="Only one payment record exists",
            verification_strategy=VerificationStrategy.RUNTIME_TEST,
        )
        
        assert invariant.id == "INV-001"
        assert invariant.status == InvariantStatus.UNKNOWN
        assert invariant.assumption_id == "ASM-001"


class TestArchitectureComponent:
    """Tests for ArchitectureComponent."""
    
    def test_component_creation(self):
        component = ArchitectureComponent(
            name="PaymentService",
            component_type=ComponentType.SERVICE,
            qualified_name="com.example.PaymentService",
        )
        
        assert component.id is not None
        assert component.name == "PaymentService"
        assert component.component_type == ComponentType.SERVICE


class TestRelationship:
    """Tests for Relationship."""
    
    def test_relationship_creation(self):
        from uuid import uuid4
        
        source_id = uuid4()
        target_id = uuid4()
        
        rel = Relationship(
            source_id=source_id,
            target_id=target_id,
            relationship_type=RelationshipType.PRODUCES,
        )
        
        assert rel.source_id == source_id
        assert rel.target_id == target_id
        assert rel.relationship_type == RelationshipType.PRODUCES
