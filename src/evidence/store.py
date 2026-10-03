"""Evidence store.

Stores and indexes evidence for fast retrieval by various criteria.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Iterator
from uuid import UUID

import structlog

from src.domain.models import Evidence, EvidenceSource, EvidenceType

logger = structlog.get_logger()


@dataclass
class EvidenceStore:
    """In-memory store for evidence with multiple indexes.
    
    Provides fast retrieval of evidence by:
    - ID
    - File path
    - Evidence type
    - Evidence source
    - Component reference
    """
    
    _evidence: dict[UUID, Evidence] = field(default_factory=dict)
    
    # Indexes for fast lookup
    _by_file: dict[str, list[UUID]] = field(default_factory=lambda: defaultdict(list))
    _by_type: dict[EvidenceType, list[UUID]] = field(default_factory=lambda: defaultdict(list))
    _by_source: dict[EvidenceSource, list[UUID]] = field(default_factory=lambda: defaultdict(list))
    _by_symbol: dict[str, list[UUID]] = field(default_factory=lambda: defaultdict(list))
    
    def add(self, evidence: Evidence) -> None:
        """Add evidence to the store."""
        self._evidence[evidence.id] = evidence
        
        # Index by file
        self._by_file[evidence.location.file].append(evidence.id)
        
        # Index by type
        self._by_type[evidence.evidence_type].append(evidence.id)
        
        # Index by source
        self._by_source[evidence.source].append(evidence.id)
        
        # Index by symbol
        if evidence.location.symbol:
            self._by_symbol[evidence.location.symbol].append(evidence.id)
    
    def add_many(self, evidence_list: list[Evidence]) -> int:
        """Add multiple evidence items to the store.
        
        Returns:
            Number of items added
        """
        for evidence in evidence_list:
            self.add(evidence)
        return len(evidence_list)
    
    def get(self, evidence_id: UUID) -> Evidence | None:
        """Get evidence by ID."""
        return self._evidence.get(evidence_id)
    
    def get_by_file(self, file_path: str) -> list[Evidence]:
        """Get all evidence for a specific file."""
        ids = self._by_file.get(file_path, [])
        return [self._evidence[eid] for eid in ids if eid in self._evidence]
    
    def get_by_type(self, evidence_type: EvidenceType) -> list[Evidence]:
        """Get all evidence of a specific type."""
        ids = self._by_type.get(evidence_type, [])
        return [self._evidence[eid] for eid in ids if eid in self._evidence]
    
    def get_by_source(self, source: EvidenceSource) -> list[Evidence]:
        """Get all evidence from a specific source."""
        ids = self._by_source.get(source, [])
        return [self._evidence[eid] for eid in ids if eid in self._evidence]
    
    def get_by_symbol(self, symbol: str) -> list[Evidence]:
        """Get all evidence for a specific symbol (class, method, etc.)."""
        ids = self._by_symbol.get(symbol, [])
        return [self._evidence[eid] for eid in ids if eid in self._evidence]
    
    def search(
        self,
        *,
        file_pattern: str | None = None,
        evidence_types: list[EvidenceType] | None = None,
        sources: list[EvidenceSource] | None = None,
        symbol_pattern: str | None = None,
        description_contains: str | None = None,
    ) -> list[Evidence]:
        """Search evidence with multiple criteria.
        
        Args:
            file_pattern: Glob pattern or substring for file path
            evidence_types: List of evidence types to include
            sources: List of sources to include
            symbol_pattern: Substring to match in symbol names
            description_contains: Substring to find in description
            
        Returns:
            List of matching evidence
        """
        import fnmatch
        
        results = []
        
        for evidence in self._evidence.values():
            # Filter by file pattern
            if file_pattern:
                if not (
                    file_pattern in evidence.location.file
                    or fnmatch.fnmatch(evidence.location.file, file_pattern)
                ):
                    continue
            
            # Filter by evidence type
            if evidence_types and evidence.evidence_type not in evidence_types:
                continue
            
            # Filter by source
            if sources and evidence.source not in sources:
                continue
            
            # Filter by symbol pattern
            if symbol_pattern:
                if not evidence.location.symbol:
                    continue
                if symbol_pattern.lower() not in evidence.location.symbol.lower():
                    continue
            
            # Filter by description
            if description_contains:
                if description_contains.lower() not in evidence.description.lower():
                    continue
            
            results.append(evidence)
        
        return results
    
    def get_related_evidence(self, evidence_id: UUID) -> list[Evidence]:
        """Get evidence related to a given evidence item.
        
        Evidence is related if it:
        - Is in the same file
        - References the same symbol
        - Has the same evidence type in related files
        """
        evidence = self.get(evidence_id)
        if not evidence:
            return []
        
        related: set[UUID] = set()
        
        # Same file evidence
        for eid in self._by_file.get(evidence.location.file, []):
            if eid != evidence_id:
                related.add(eid)
        
        # Same symbol evidence
        if evidence.location.symbol:
            for eid in self._by_symbol.get(evidence.location.symbol, []):
                if eid != evidence_id:
                    related.add(eid)
        
        return [self._evidence[eid] for eid in related if eid in self._evidence]
    
    def __len__(self) -> int:
        return len(self._evidence)
    
    def __iter__(self) -> Iterator[Evidence]:
        return iter(self._evidence.values())
    
    def all(self) -> list[Evidence]:
        """Get all evidence."""
        return list(self._evidence.values())
    
    def clear(self) -> None:
        """Clear all evidence."""
        self._evidence.clear()
        self._by_file.clear()
        self._by_type.clear()
        self._by_source.clear()
        self._by_symbol.clear()
    
    def stats(self) -> dict:
        """Get statistics about stored evidence."""
        return {
            "total": len(self._evidence),
            "by_type": {
                t.value: len(ids) for t, ids in self._by_type.items()
            },
            "by_source": {
                s.value: len(ids) for s, ids in self._by_source.items()
            },
            "files_with_evidence": len(self._by_file),
            "unique_symbols": len(self._by_symbol),
        }
