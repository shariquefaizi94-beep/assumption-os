"""Architecture models.

Models for representing extracted system architecture.
"""

from dataclasses import dataclass, field
from uuid import UUID

from src.domain.models import ArchitectureComponent, Relationship


@dataclass
class SystemArchitecture:
    """Complete system architecture extracted from a repository.
    
    The architecture is represented as a graph where:
    - Nodes are ArchitectureComponents (services, classes, databases, topics, etc.)
    - Edges are Relationships (produces, consumes, writes, reads, etc.)
    """
    
    components: dict[UUID, ArchitectureComponent] = field(default_factory=dict)
    relationships: list[Relationship] = field(default_factory=list)
    
    # Indexes for fast lookup
    _components_by_name: dict[str, UUID] = field(default_factory=dict)
    _components_by_type: dict[str, list[UUID]] = field(default_factory=dict)
    _relationships_by_source: dict[UUID, list[Relationship]] = field(default_factory=dict)
    _relationships_by_target: dict[UUID, list[Relationship]] = field(default_factory=dict)
    
    def add_component(self, component: ArchitectureComponent) -> None:
        """Add a component to the architecture."""
        self.components[component.id] = component
        
        # Index by name
        self._components_by_name[component.name] = component.id
        if component.qualified_name:
            self._components_by_name[component.qualified_name] = component.id
        
        # Index by type
        type_key = component.component_type.value
        if type_key not in self._components_by_type:
            self._components_by_type[type_key] = []
        self._components_by_type[type_key].append(component.id)
    
    def add_relationship(self, relationship: Relationship) -> None:
        """Add a relationship between components."""
        self.relationships.append(relationship)
        
        # Index by source
        if relationship.source_id not in self._relationships_by_source:
            self._relationships_by_source[relationship.source_id] = []
        self._relationships_by_source[relationship.source_id].append(relationship)
        
        # Index by target
        if relationship.target_id not in self._relationships_by_target:
            self._relationships_by_target[relationship.target_id] = []
        self._relationships_by_target[relationship.target_id].append(relationship)
    
    def get_component_by_name(self, name: str) -> ArchitectureComponent | None:
        """Get a component by name or qualified name."""
        component_id = self._components_by_name.get(name)
        if component_id:
            return self.components.get(component_id)
        return None
    
    def get_components_by_type(self, component_type: str) -> list[ArchitectureComponent]:
        """Get all components of a specific type."""
        component_ids = self._components_by_type.get(component_type, [])
        return [self.components[cid] for cid in component_ids if cid in self.components]
    
    def get_outgoing_relationships(self, component_id: UUID) -> list[Relationship]:
        """Get all relationships where the component is the source."""
        return self._relationships_by_source.get(component_id, [])
    
    def get_incoming_relationships(self, component_id: UUID) -> list[Relationship]:
        """Get all relationships where the component is the target."""
        return self._relationships_by_target.get(component_id, [])
    
    def get_connected_components(self, component_id: UUID) -> list[ArchitectureComponent]:
        """Get all components connected to a given component."""
        connected_ids: set[UUID] = set()
        
        for rel in self.get_outgoing_relationships(component_id):
            connected_ids.add(rel.target_id)
        for rel in self.get_incoming_relationships(component_id):
            connected_ids.add(rel.source_id)
        
        return [self.components[cid] for cid in connected_ids if cid in self.components]
    
    def to_dict(self) -> dict:
        """Convert architecture to a dictionary for serialization."""
        return {
            "components": [
                {
                    "id": str(c.id),
                    "name": c.name,
                    "type": c.component_type.value,
                    "qualified_name": c.qualified_name,
                    "properties": c.properties,
                }
                for c in self.components.values()
            ],
            "relationships": [
                {
                    "id": str(r.id),
                    "source_id": str(r.source_id),
                    "target_id": str(r.target_id),
                    "type": r.relationship_type.value,
                    "properties": r.properties,
                }
                for r in self.relationships
            ],
            "stats": {
                "total_components": len(self.components),
                "total_relationships": len(self.relationships),
                "components_by_type": {
                    k: len(v) for k, v in self._components_by_type.items()
                },
            },
        }
