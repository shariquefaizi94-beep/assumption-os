"""Evidence graph.

A knowledge graph that connects evidence to components, assumptions, and invariants.
Uses NetworkX for in-memory graph operations.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import UUID

import networkx as nx
import structlog

from src.domain.models import (
    ArchitectureComponent,
    Assumption,
    Evidence,
    Invariant,
    Relationship,
)

logger = structlog.get_logger()


class NodeType(str, Enum):
    """Types of nodes in the evidence graph."""
    
    EVIDENCE = "evidence"
    COMPONENT = "component"
    ASSUMPTION = "assumption"
    INVARIANT = "invariant"
    FILE = "file"
    SYMBOL = "symbol"


class EdgeType(str, Enum):
    """Types of edges in the evidence graph."""
    
    # Evidence relationships
    FOUND_IN = "found_in"  # Evidence -> File
    REFERENCES = "references"  # Evidence -> Symbol
    SUPPORTS = "supports"  # Evidence -> Assumption
    VERIFIES = "verifies"  # Evidence -> Invariant
    
    # Component relationships
    COMPONENT_IN = "component_in"  # Component -> File
    COMPONENT_HAS = "component_has"  # Component -> Evidence
    
    # Assumption relationships
    ASSUMPTION_FOR = "assumption_for"  # Assumption -> Component
    GENERATES = "generates"  # Assumption -> Invariant
    
    # Architecture relationships (mapped from Relationship types)
    PRODUCES = "produces"
    CONSUMES = "consumes"
    WRITES = "writes"
    READS = "reads"
    CALLS = "calls"
    USES = "uses"
    DEPENDS_ON = "depends_on"


@dataclass
class EvidenceGraph:
    """Knowledge graph connecting evidence, components, assumptions, and invariants.
    
    This graph enables:
    - Tracing evidence back to source locations
    - Finding all evidence supporting an assumption
    - Understanding component dependencies
    - Impact analysis for changes
    """
    
    graph: nx.MultiDiGraph = field(default_factory=nx.MultiDiGraph)
    
    # Quick lookup tables
    _evidence_nodes: dict[UUID, str] = field(default_factory=dict)
    _component_nodes: dict[UUID, str] = field(default_factory=dict)
    _assumption_nodes: dict[str, str] = field(default_factory=dict)  # ASM-xxx -> node_id
    _invariant_nodes: dict[str, str] = field(default_factory=dict)  # INV-xxx -> node_id
    _file_nodes: dict[str, str] = field(default_factory=dict)
    _symbol_nodes: dict[str, str] = field(default_factory=dict)
    
    def _node_id(self, node_type: NodeType, identifier: str) -> str:
        """Generate a unique node ID."""
        return f"{node_type.value}:{identifier}"
    
    def add_evidence(self, evidence: Evidence) -> str:
        """Add evidence to the graph.
        
        Creates:
        - Evidence node
        - File node (if not exists)
        - Symbol node (if symbol present)
        - FOUND_IN edge to file
        - REFERENCES edge to symbol
        
        Returns:
            Node ID for the evidence
        """
        node_id = self._node_id(NodeType.EVIDENCE, str(evidence.id))
        
        self.graph.add_node(
            node_id,
            node_type=NodeType.EVIDENCE.value,
            evidence_id=str(evidence.id),
            evidence_type=evidence.evidence_type.value,
            source=evidence.source.value,
            description=evidence.description,
            file=evidence.location.file,
            line=evidence.location.line,
            data=evidence.parsed_data,
        )
        
        self._evidence_nodes[evidence.id] = node_id
        
        # Add file node and edge
        file_node_id = self._ensure_file_node(evidence.location.file)
        self.graph.add_edge(
            node_id,
            file_node_id,
            edge_type=EdgeType.FOUND_IN.value,
            line=evidence.location.line,
        )
        
        # Add symbol node and edge if present
        if evidence.location.symbol:
            symbol_node_id = self._ensure_symbol_node(evidence.location.symbol)
            self.graph.add_edge(
                node_id,
                symbol_node_id,
                edge_type=EdgeType.REFERENCES.value,
            )
        
        return node_id
    
    def add_component(self, component: ArchitectureComponent) -> str:
        """Add a component to the graph.
        
        Returns:
            Node ID for the component
        """
        node_id = self._node_id(NodeType.COMPONENT, str(component.id))
        
        self.graph.add_node(
            node_id,
            node_type=NodeType.COMPONENT.value,
            component_id=str(component.id),
            component_type=component.component_type.value,
            name=component.name,
            qualified_name=component.qualified_name,
            properties=component.properties,
        )
        
        self._component_nodes[component.id] = node_id
        
        # Add file edge if location present
        if component.location:
            file_node_id = self._ensure_file_node(component.location.file)
            self.graph.add_edge(
                node_id,
                file_node_id,
                edge_type=EdgeType.COMPONENT_IN.value,
                line=component.location.line,
            )
        
        return node_id
    
    def add_relationship(self, relationship: Relationship) -> None:
        """Add an architecture relationship to the graph."""
        source_node = self._component_nodes.get(relationship.source_id)
        target_node = self._component_nodes.get(relationship.target_id)
        
        if not source_node or not target_node:
            logger.warning(
                "relationship_missing_node",
                source_id=str(relationship.source_id),
                target_id=str(relationship.target_id),
            )
            return
        
        # Map relationship type to edge type
        edge_type = relationship.relationship_type.value
        
        self.graph.add_edge(
            source_node,
            target_node,
            edge_type=edge_type,
            relationship_id=str(relationship.id),
            properties=relationship.properties,
        )
    
    def add_assumption(self, assumption: Assumption) -> str:
        """Add an assumption to the graph.
        
        Returns:
            Node ID for the assumption
        """
        node_id = self._node_id(NodeType.ASSUMPTION, assumption.id)
        
        self.graph.add_node(
            node_id,
            node_type=NodeType.ASSUMPTION.value,
            assumption_id=assumption.id,
            title=assumption.title,
            category=assumption.category.value,
            statement=assumption.statement,
            status=assumption.status.value,
            confidence=assumption.confidence,
        )
        
        self._assumption_nodes[assumption.id] = node_id
        
        # Link to supporting evidence
        for evidence_id in assumption.evidence_ids:
            evidence_node = self._evidence_nodes.get(evidence_id)
            if evidence_node:
                self.graph.add_edge(
                    evidence_node,
                    node_id,
                    edge_type=EdgeType.SUPPORTS.value,
                )
        
        # Link to related components
        for component_id in assumption.component_ids:
            component_node = self._component_nodes.get(component_id)
            if component_node:
                self.graph.add_edge(
                    node_id,
                    component_node,
                    edge_type=EdgeType.ASSUMPTION_FOR.value,
                )
        
        return node_id
    
    def add_invariant(self, invariant: Invariant) -> str:
        """Add an invariant to the graph.
        
        Returns:
            Node ID for the invariant
        """
        node_id = self._node_id(NodeType.INVARIANT, invariant.id)
        
        self.graph.add_node(
            node_id,
            node_type=NodeType.INVARIANT.value,
            invariant_id=invariant.id,
            title=invariant.title,
            status=invariant.status.value,
            given=invariant.given,
            when=invariant.when,
            then=invariant.then,
            verification_strategy=invariant.verification_strategy.value,
        )
        
        self._invariant_nodes[invariant.id] = node_id
        
        # Link to source assumption
        assumption_node = self._assumption_nodes.get(invariant.assumption_id)
        if assumption_node:
            self.graph.add_edge(
                assumption_node,
                node_id,
                edge_type=EdgeType.GENERATES.value,
            )
        
        # Link to supporting evidence
        for evidence_id in invariant.evidence_ids:
            evidence_node = self._evidence_nodes.get(evidence_id)
            if evidence_node:
                self.graph.add_edge(
                    evidence_node,
                    node_id,
                    edge_type=EdgeType.VERIFIES.value,
                )
        
        return node_id
    
    def link_evidence_to_component(self, evidence_id: UUID, component_id: UUID) -> None:
        """Link evidence to a component."""
        evidence_node = self._evidence_nodes.get(evidence_id)
        component_node = self._component_nodes.get(component_id)
        
        if evidence_node and component_node:
            self.graph.add_edge(
                component_node,
                evidence_node,
                edge_type=EdgeType.COMPONENT_HAS.value,
            )
    
    def _ensure_file_node(self, file_path: str) -> str:
        """Ensure a file node exists, creating if necessary."""
        if file_path in self._file_nodes:
            return self._file_nodes[file_path]
        
        node_id = self._node_id(NodeType.FILE, file_path)
        self.graph.add_node(
            node_id,
            node_type=NodeType.FILE.value,
            file_path=file_path,
        )
        self._file_nodes[file_path] = node_id
        return node_id
    
    def _ensure_symbol_node(self, symbol: str) -> str:
        """Ensure a symbol node exists, creating if necessary."""
        if symbol in self._symbol_nodes:
            return self._symbol_nodes[symbol]
        
        node_id = self._node_id(NodeType.SYMBOL, symbol)
        self.graph.add_node(
            node_id,
            node_type=NodeType.SYMBOL.value,
            symbol=symbol,
        )
        self._symbol_nodes[symbol] = node_id
        return node_id
    
    # Query methods
    
    def get_evidence_for_file(self, file_path: str) -> list[dict]:
        """Get all evidence found in a file."""
        file_node = self._file_nodes.get(file_path)
        if not file_node:
            return []
        
        results = []
        for predecessor in self.graph.predecessors(file_node):
            node_data = self.graph.nodes[predecessor]
            if node_data.get("node_type") == NodeType.EVIDENCE.value:
                results.append(node_data)
        
        return results
    
    def get_evidence_for_component(self, component_id: UUID) -> list[dict]:
        """Get all evidence associated with a component."""
        component_node = self._component_nodes.get(component_id)
        if not component_node:
            return []
        
        results = []
        for _, successor, edge_data in self.graph.out_edges(component_node, data=True):
            if edge_data.get("edge_type") == EdgeType.COMPONENT_HAS.value:
                node_data = self.graph.nodes[successor]
                results.append(node_data)
        
        return results
    
    def get_evidence_supporting_assumption(self, assumption_id: str) -> list[dict]:
        """Get all evidence supporting an assumption."""
        assumption_node = self._assumption_nodes.get(assumption_id)
        if not assumption_node:
            return []
        
        results = []
        for predecessor in self.graph.predecessors(assumption_node):
            node_data = self.graph.nodes[predecessor]
            if node_data.get("node_type") == NodeType.EVIDENCE.value:
                results.append(node_data)
        
        return results
    
    def get_assumptions_for_component(self, component_id: UUID) -> list[dict]:
        """Get all assumptions related to a component."""
        component_node = self._component_nodes.get(component_id)
        if not component_node:
            return []
        
        results = []
        for predecessor in self.graph.predecessors(component_node):
            node_data = self.graph.nodes[predecessor]
            if node_data.get("node_type") == NodeType.ASSUMPTION.value:
                results.append(node_data)
        
        return results
    
    def get_components_affected_by_file(self, file_path: str) -> list[dict]:
        """Get all components defined in or affected by a file."""
        file_node = self._file_nodes.get(file_path)
        if not file_node:
            return []
        
        results = []
        for predecessor in self.graph.predecessors(file_node):
            node_data = self.graph.nodes[predecessor]
            if node_data.get("node_type") == NodeType.COMPONENT.value:
                results.append(node_data)
        
        return results
    
    def get_downstream_components(self, component_id: UUID) -> list[dict]:
        """Get components that depend on a given component."""
        component_node = self._component_nodes.get(component_id)
        if not component_node:
            return []
        
        results = []
        for predecessor in self.graph.predecessors(component_node):
            node_data = self.graph.nodes[predecessor]
            if node_data.get("node_type") == NodeType.COMPONENT.value:
                results.append(node_data)
        
        return results
    
    def get_upstream_components(self, component_id: UUID) -> list[dict]:
        """Get components that a given component depends on."""
        component_node = self._component_nodes.get(component_id)
        if not component_node:
            return []
        
        results = []
        for _, successor, edge_data in self.graph.out_edges(component_node, data=True):
            node_data = self.graph.nodes[successor]
            if node_data.get("node_type") == NodeType.COMPONENT.value:
                results.append(node_data)
        
        return results
    
    def find_path(self, from_id: str, to_id: str) -> list[str] | None:
        """Find a path between two nodes.
        
        Args:
            from_id: Source node ID
            to_id: Target node ID
            
        Returns:
            List of node IDs in the path, or None if no path exists
        """
        try:
            return nx.shortest_path(self.graph, from_id, to_id)
        except nx.NetworkXNoPath:
            return None
    
    def get_subgraph_for_assumption(self, assumption_id: str, depth: int = 2) -> dict:
        """Get a subgraph centered on an assumption.
        
        Returns all nodes within `depth` hops of the assumption,
        useful for visualization.
        """
        assumption_node = self._assumption_nodes.get(assumption_id)
        if not assumption_node:
            return {"nodes": [], "edges": []}
        
        # BFS to find nodes within depth
        visited: set[str] = set()
        to_visit = [(assumption_node, 0)]
        nodes = []
        edges = []
        
        while to_visit:
            node_id, current_depth = to_visit.pop(0)
            if node_id in visited or current_depth > depth:
                continue
            
            visited.add(node_id)
            nodes.append({
                "id": node_id,
                **self.graph.nodes[node_id],
            })
            
            # Add successors
            for _, successor, edge_data in self.graph.out_edges(node_id, data=True):
                edges.append({
                    "source": node_id,
                    "target": successor,
                    **edge_data,
                })
                if successor not in visited:
                    to_visit.append((successor, current_depth + 1))
            
            # Add predecessors
            for predecessor, _, edge_data in self.graph.in_edges(node_id, data=True):
                edges.append({
                    "source": predecessor,
                    "target": node_id,
                    **edge_data,
                })
                if predecessor not in visited:
                    to_visit.append((predecessor, current_depth + 1))
        
        return {"nodes": nodes, "edges": edges}
    
    def impact_analysis(self, changed_files: list[str]) -> dict:
        """Analyze the impact of changes to files.
        
        Returns:
            Dictionary with affected components, assumptions, and invariants
        """
        affected_components: set[str] = set()
        affected_assumptions: set[str] = set()
        affected_invariants: set[str] = set()
        affected_evidence: set[str] = set()
        
        for file_path in changed_files:
            file_node = self._file_nodes.get(file_path)
            if not file_node:
                continue
            
            # Find components in this file
            for predecessor in self.graph.predecessors(file_node):
                node_data = self.graph.nodes[predecessor]
                node_type = node_data.get("node_type")
                
                if node_type == NodeType.COMPONENT.value:
                    affected_components.add(predecessor)
                    # Find assumptions for this component
                    for comp_pred in self.graph.predecessors(predecessor):
                        comp_data = self.graph.nodes[comp_pred]
                        if comp_data.get("node_type") == NodeType.ASSUMPTION.value:
                            affected_assumptions.add(comp_pred)
                            # Find invariants from this assumption
                            for _, inv_succ, _ in self.graph.out_edges(comp_pred, data=True):
                                inv_data = self.graph.nodes[inv_succ]
                                if inv_data.get("node_type") == NodeType.INVARIANT.value:
                                    affected_invariants.add(inv_succ)
                
                elif node_type == NodeType.EVIDENCE.value:
                    affected_evidence.add(predecessor)
                    # Find assumptions this evidence supports
                    for _, ev_succ, edge_data in self.graph.out_edges(predecessor, data=True):
                        if edge_data.get("edge_type") == EdgeType.SUPPORTS.value:
                            affected_assumptions.add(ev_succ)
        
        return {
            "changed_files": changed_files,
            "affected_components": len(affected_components),
            "affected_assumptions": len(affected_assumptions),
            "affected_invariants": len(affected_invariants),
            "affected_evidence": len(affected_evidence),
            "component_ids": [
                self.graph.nodes[n].get("component_id") 
                for n in affected_components
            ],
            "assumption_ids": [
                self.graph.nodes[n].get("assumption_id") 
                for n in affected_assumptions
            ],
            "invariant_ids": [
                self.graph.nodes[n].get("invariant_id") 
                for n in affected_invariants
            ],
        }
    
    def stats(self) -> dict:
        """Get statistics about the graph."""
        node_counts = {}
        for node_id, node_data in self.graph.nodes(data=True):
            node_type = node_data.get("node_type", "unknown")
            node_counts[node_type] = node_counts.get(node_type, 0) + 1
        
        edge_counts = {}
        for _, _, edge_data in self.graph.edges(data=True):
            edge_type = edge_data.get("edge_type", "unknown")
            edge_counts[edge_type] = edge_counts.get(edge_type, 0) + 1
        
        return {
            "total_nodes": self.graph.number_of_nodes(),
            "total_edges": self.graph.number_of_edges(),
            "nodes_by_type": node_counts,
            "edges_by_type": edge_counts,
            "evidence_count": len(self._evidence_nodes),
            "component_count": len(self._component_nodes),
            "assumption_count": len(self._assumption_nodes),
            "invariant_count": len(self._invariant_nodes),
            "file_count": len(self._file_nodes),
        }
    
    def to_dict(self) -> dict:
        """Convert graph to a dictionary for serialization."""
        nodes = []
        for node_id, node_data in self.graph.nodes(data=True):
            nodes.append({"id": node_id, **node_data})
        
        edges = []
        for source, target, edge_data in self.graph.edges(data=True):
            edges.append({"source": source, "target": target, **edge_data})
        
        return {
            "nodes": nodes,
            "edges": edges,
            "stats": self.stats(),
        }
