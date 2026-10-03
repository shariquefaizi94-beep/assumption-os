"""Tests for evidence store and graph."""

import pytest
from uuid import uuid4

from src.domain.models import Evidence, EvidenceType, EvidenceSource, SourceLocation
from src.evidence.store import EvidenceStore
from src.evidence.graph import EvidenceGraph, NodeType


class TestEvidenceStore:
    """Tests for EvidenceStore."""
    
    @pytest.fixture
    def store(self):
        return EvidenceStore()
    
    @pytest.fixture
    def sample_evidence(self):
        return Evidence(
            evidence_type=EvidenceType.SQL_CONSTRAINT,
            source=EvidenceSource.SQL_PARSING,
            location=SourceLocation(
                file="schema.sql",
                line=10,
                symbol="payments",
            ),
            description="UNIQUE constraint on external_reference",
            parsed_data={"constraint_type": "unique", "columns": ["external_reference"]},
        )
    
    def test_add_and_get(self, store, sample_evidence):
        store.add(sample_evidence)
        
        retrieved = store.get(sample_evidence.id)
        assert retrieved is not None
        assert retrieved.id == sample_evidence.id
        assert retrieved.description == sample_evidence.description
    
    def test_get_by_file(self, store, sample_evidence):
        store.add(sample_evidence)
        
        results = store.get_by_file("schema.sql")
        assert len(results) == 1
        assert results[0].id == sample_evidence.id
    
    def test_get_by_type(self, store, sample_evidence):
        store.add(sample_evidence)
        
        results = store.get_by_type(EvidenceType.SQL_CONSTRAINT)
        assert len(results) == 1
        assert results[0].evidence_type == EvidenceType.SQL_CONSTRAINT
    
    def test_get_by_symbol(self, store, sample_evidence):
        store.add(sample_evidence)
        
        results = store.get_by_symbol("payments")
        assert len(results) == 1
    
    def test_search(self, store, sample_evidence):
        store.add(sample_evidence)
        
        results = store.search(
            evidence_types=[EvidenceType.SQL_CONSTRAINT],
            description_contains="UNIQUE",
        )
        assert len(results) == 1
    
    def test_stats(self, store, sample_evidence):
        store.add(sample_evidence)
        
        stats = store.stats()
        assert stats["total"] == 1
        assert stats["by_type"]["sql_constraint"] == 1


class TestEvidenceGraph:
    """Tests for EvidenceGraph."""
    
    @pytest.fixture
    def graph(self):
        return EvidenceGraph()
    
    @pytest.fixture
    def sample_evidence(self):
        return Evidence(
            evidence_type=EvidenceType.KAFKA_CONFIG,
            source=EvidenceSource.CONFIG_PARSING,
            location=SourceLocation(file="application.yml", symbol="kafka"),
            description="Kafka idempotence enabled",
        )
    
    def test_add_evidence(self, graph, sample_evidence):
        node_id = graph.add_evidence(sample_evidence)
        
        assert node_id is not None
        assert sample_evidence.id in graph._evidence_nodes
    
    def test_file_node_created(self, graph, sample_evidence):
        graph.add_evidence(sample_evidence)
        
        assert "application.yml" in graph._file_nodes
    
    def test_get_evidence_for_file(self, graph, sample_evidence):
        graph.add_evidence(sample_evidence)
        
        evidence = graph.get_evidence_for_file("application.yml")
        assert len(evidence) == 1
        assert evidence[0]["evidence_type"] == EvidenceType.KAFKA_CONFIG.value
    
    def test_stats(self, graph, sample_evidence):
        graph.add_evidence(sample_evidence)
        
        stats = graph.stats()
        assert stats["evidence_count"] == 1
        assert stats["file_count"] == 1
