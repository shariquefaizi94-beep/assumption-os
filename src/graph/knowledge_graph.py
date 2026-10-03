"""Knowledge graph.

Unified graph that integrates:
- System architecture (components and relationships)
- Evidence (facts extracted from code)
- Assumptions (AI-proposed hypotheses)
- Invariants (testable assertions)

This is the central data structure that enables:
- Evidence-backed assumption discovery
- Invariant verification tracking
- PR impact analysis
"""

from uuid import UUID

import structlog

from src.architecture.extractor import ArchitectureExtractor
from src.architecture.models import SystemArchitecture
from src.domain.models import (
    Assumption,
    Evidence,
    Invariant,
    VerificationResult,
)
from src.evidence.graph import EvidenceGraph
from src.evidence.store import EvidenceStore
from src.parsers.config.parser import ConfigParseResult
from src.parsers.java.models import JavaParseResult
from src.parsers.sql.parser import SQLParseResult

logger = structlog.get_logger()


class KnowledgeGraph:
    """Unified knowledge graph for a repository.
    
    Combines:
    - Architecture: Components and their relationships
    - Evidence: Facts extracted from code with source locations
    - Assumptions: AI-proposed hypotheses
    - Invariants: Testable assertions derived from assumptions
    - Verification: Results of invariant verification
    
    Core principle: AI may propose, evidence must prove.
    """
    
    def __init__(self) -> None:
        self.architecture = SystemArchitecture()
        self.evidence_store = EvidenceStore()
        self.evidence_graph = EvidenceGraph()
        
        # Storage for assumptions and invariants
        self.assumptions: dict[str, Assumption] = {}  # ASM-xxx -> Assumption
        self.invariants: dict[str, Invariant] = {}  # INV-xxx -> Invariant
        self.verification_results: dict[str, list[VerificationResult]] = {}  # INV-xxx -> results
        
        # Counters for ID generation
        self._assumption_counter = 0
        self._invariant_counter = 0
    
    def build_from_parse_results(
        self,
        java_results: list[JavaParseResult],
        sql_results: list[SQLParseResult],
        config_results: list[ConfigParseResult],
    ) -> None:
        """Build the knowledge graph from parse results.
        
        This is the primary entry point for populating the graph
        with data extracted from a repository.
        """
        logger.info(
            "building_knowledge_graph",
            java_files=len(java_results),
            sql_files=len(sql_results),
            config_files=len(config_results),
        )
        
        # Extract architecture and evidence
        extractor = ArchitectureExtractor()
        self.architecture, evidence_list = extractor.extract(
            java_results, sql_results, config_results
        )
        
        # Store evidence
        self.evidence_store.add_many(evidence_list)
        
        # Build evidence graph
        self._build_evidence_graph(evidence_list)
        
        logger.info(
            "knowledge_graph_built",
            components=len(self.architecture.components),
            relationships=len(self.architecture.relationships),
            evidence=len(self.evidence_store),
        )
    
    def _build_evidence_graph(self, evidence_list: list[Evidence]) -> None:
        """Build the evidence graph from architecture and evidence."""
        # Add components to graph
        for component in self.architecture.components.values():
            self.evidence_graph.add_component(component)
        
        # Add relationships to graph
        for relationship in self.architecture.relationships:
            self.evidence_graph.add_relationship(relationship)
        
        # Add evidence to graph
        for evidence in evidence_list:
            self.evidence_graph.add_evidence(evidence)
    
    def add_assumption(self, assumption: Assumption) -> str:
        """Add an assumption to the knowledge graph.
        
        If the assumption doesn't have an ID, one will be generated.
        
        Returns:
            The assumption ID
        """
        if not assumption.id or not assumption.id.startswith("ASM-"):
            self._assumption_counter += 1
            # Create new assumption with generated ID
            assumption = Assumption(
                id=f"ASM-{self._assumption_counter:03d}",
                title=assumption.title,
                category=assumption.category,
                statement=assumption.statement,
                rationale=assumption.rationale,
                risk_if_violated=assumption.risk_if_violated,
                verification_strategy=assumption.verification_strategy,
                status=assumption.status,
                evidence_ids=assumption.evidence_ids,
                component_ids=assumption.component_ids,
                confidence=assumption.confidence,
            )
        
        self.assumptions[assumption.id] = assumption
        self.evidence_graph.add_assumption(assumption)
        
        logger.info(
            "assumption_added",
            assumption_id=assumption.id,
            title=assumption.title,
            category=assumption.category.value,
        )
        
        return assumption.id
    
    def add_invariant(self, invariant: Invariant) -> str:
        """Add an invariant to the knowledge graph.
        
        If the invariant doesn't have an ID, one will be generated.
        
        Returns:
            The invariant ID
        """
        if not invariant.id or not invariant.id.startswith("INV-"):
            self._invariant_counter += 1
            # Create new invariant with generated ID
            invariant = Invariant(
                id=f"INV-{self._invariant_counter:03d}",
                title=invariant.title,
                assumption_id=invariant.assumption_id,
                given=invariant.given,
                when=invariant.when,
                then=invariant.then,
                verification_strategy=invariant.verification_strategy,
                status=invariant.status,
                evidence_ids=invariant.evidence_ids,
                test_code=invariant.test_code,
                static_rule=invariant.static_rule,
            )
        
        self.invariants[invariant.id] = invariant
        self.evidence_graph.add_invariant(invariant)
        
        # Update assumption with invariant reference
        if invariant.assumption_id in self.assumptions:
            assumption = self.assumptions[invariant.assumption_id]
            self.assumptions[invariant.assumption_id] = Assumption(
                id=assumption.id,
                title=assumption.title,
                category=assumption.category,
                statement=assumption.statement,
                rationale=assumption.rationale,
                risk_if_violated=assumption.risk_if_violated,
                verification_strategy=assumption.verification_strategy,
                status=assumption.status,
                evidence_ids=assumption.evidence_ids,
                component_ids=assumption.component_ids,
                confidence=assumption.confidence,
                invariant_id=invariant.id,
                first_detected_commit=assumption.first_detected_commit,
                last_verified_commit=assumption.last_verified_commit,
            )
        
        logger.info(
            "invariant_added",
            invariant_id=invariant.id,
            assumption_id=invariant.assumption_id,
            title=invariant.title,
        )
        
        return invariant.id
    
    def add_verification_result(self, result: VerificationResult) -> None:
        """Add a verification result for an invariant."""
        if result.invariant_id not in self.verification_results:
            self.verification_results[result.invariant_id] = []
        
        self.verification_results[result.invariant_id].append(result)
        
        # Update invariant status based on result
        if result.invariant_id in self.invariants:
            from src.domain.models import InvariantStatus, VerificationStatus
            
            invariant = self.invariants[result.invariant_id]
            
            new_status = invariant.status
            if result.status == VerificationStatus.PASSED:
                new_status = InvariantStatus.VERIFIED
            elif result.status == VerificationStatus.FAILED:
                new_status = InvariantStatus.VIOLATED
            
            # Update invariant
            self.invariants[result.invariant_id] = Invariant(
                id=invariant.id,
                title=invariant.title,
                assumption_id=invariant.assumption_id,
                given=invariant.given,
                when=invariant.when,
                then=invariant.then,
                verification_strategy=invariant.verification_strategy,
                status=new_status,
                evidence_ids=invariant.evidence_ids,
                test_code=invariant.test_code,
                static_rule=invariant.static_rule,
                last_verification_run=result.executed_at,
            )
            
            # Update assumption status if invariant is verified
            if invariant.assumption_id in self.assumptions:
                from src.domain.models import AssumptionStatus
                
                assumption = self.assumptions[invariant.assumption_id]
                new_assumption_status = assumption.status
                
                if new_status == InvariantStatus.VERIFIED:
                    new_assumption_status = AssumptionStatus.VERIFIED
                elif new_status == InvariantStatus.VIOLATED:
                    new_assumption_status = AssumptionStatus.VIOLATED
                
                self.assumptions[invariant.assumption_id] = Assumption(
                    id=assumption.id,
                    title=assumption.title,
                    category=assumption.category,
                    statement=assumption.statement,
                    rationale=assumption.rationale,
                    risk_if_violated=assumption.risk_if_violated,
                    verification_strategy=assumption.verification_strategy,
                    status=new_assumption_status,
                    evidence_ids=assumption.evidence_ids,
                    component_ids=assumption.component_ids,
                    confidence=assumption.confidence,
                    invariant_id=assumption.invariant_id,
                    first_detected_commit=assumption.first_detected_commit,
                    last_verified_commit=assumption.last_verified_commit,
                )
        
        logger.info(
            "verification_result_added",
            invariant_id=result.invariant_id,
            status=result.status.value,
        )
    
    # Query methods
    
    def get_assumption(self, assumption_id: str) -> Assumption | None:
        """Get an assumption by ID."""
        return self.assumptions.get(assumption_id)
    
    def get_invariant(self, invariant_id: str) -> Invariant | None:
        """Get an invariant by ID."""
        return self.invariants.get(invariant_id)
    
    def get_evidence(self, evidence_id: UUID) -> Evidence | None:
        """Get evidence by ID."""
        return self.evidence_store.get(evidence_id)
    
    def get_evidence_for_assumption(self, assumption_id: str) -> list[Evidence]:
        """Get all evidence supporting an assumption."""
        assumption = self.assumptions.get(assumption_id)
        if not assumption:
            return []
        
        return [
            e for e in [self.evidence_store.get(eid) for eid in assumption.evidence_ids]
            if e is not None
        ]
    
    def get_assumptions_by_category(self, category: str) -> list[Assumption]:
        """Get all assumptions in a category."""
        return [
            a for a in self.assumptions.values()
            if a.category.value == category
        ]
    
    def get_assumptions_by_status(self, status: str) -> list[Assumption]:
        """Get all assumptions with a specific status."""
        return [
            a for a in self.assumptions.values()
            if a.status.value == status
        ]
    
    def get_unverified_assumptions(self) -> list[Assumption]:
        """Get all assumptions that haven't been verified yet."""
        from src.domain.models import AssumptionStatus
        
        return [
            a for a in self.assumptions.values()
            if a.status not in (
                AssumptionStatus.VERIFIED,
                AssumptionStatus.VIOLATED,
                AssumptionStatus.REJECTED,
            )
        ]
    
    def get_verification_history(self, invariant_id: str) -> list[VerificationResult]:
        """Get verification history for an invariant."""
        return self.verification_results.get(invariant_id, [])
    
    def impact_analysis(self, changed_files: list[str]) -> dict:
        """Analyze the impact of file changes on assumptions and invariants."""
        return self.evidence_graph.impact_analysis(changed_files)
    
    def stats(self) -> dict:
        """Get statistics about the knowledge graph."""
        from src.domain.models import AssumptionStatus, InvariantStatus
        
        assumption_status_counts = {}
        for assumption in self.assumptions.values():
            status = assumption.status.value
            assumption_status_counts[status] = assumption_status_counts.get(status, 0) + 1
        
        invariant_status_counts = {}
        for invariant in self.invariants.values():
            status = invariant.status.value
            invariant_status_counts[status] = invariant_status_counts.get(status, 0) + 1
        
        category_counts = {}
        for assumption in self.assumptions.values():
            category = assumption.category.value
            category_counts[category] = category_counts.get(category, 0) + 1
        
        return {
            "architecture": {
                "components": len(self.architecture.components),
                "relationships": len(self.architecture.relationships),
            },
            "evidence": self.evidence_store.stats(),
            "assumptions": {
                "total": len(self.assumptions),
                "by_status": assumption_status_counts,
                "by_category": category_counts,
            },
            "invariants": {
                "total": len(self.invariants),
                "by_status": invariant_status_counts,
            },
            "verification_runs": sum(
                len(results) for results in self.verification_results.values()
            ),
            "graph": self.evidence_graph.stats(),
        }
    
    def to_dict(self) -> dict:
        """Convert the knowledge graph to a dictionary for serialization."""
        return {
            "architecture": self.architecture.to_dict(),
            "evidence_graph": self.evidence_graph.to_dict(),
            "assumptions": [
                {
                    "id": a.id,
                    "title": a.title,
                    "category": a.category.value,
                    "statement": a.statement,
                    "status": a.status.value,
                    "confidence": a.confidence,
                    "evidence_ids": [str(eid) for eid in a.evidence_ids],
                    "invariant_id": a.invariant_id,
                }
                for a in self.assumptions.values()
            ],
            "invariants": [
                {
                    "id": i.id,
                    "title": i.title,
                    "assumption_id": i.assumption_id,
                    "given": i.given,
                    "when": i.when,
                    "then": i.then,
                    "status": i.status.value,
                    "verification_strategy": i.verification_strategy.value,
                }
                for i in self.invariants.values()
            ],
            "stats": self.stats(),
        }
