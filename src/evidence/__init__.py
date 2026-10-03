"""Evidence management module.

Provides storage, indexing, and querying of evidence collected from repositories.
Evidence is the foundation for assumption discovery - it represents facts extracted
from code, not AI inferences.
"""

from .graph import EvidenceGraph
from .store import EvidenceStore

__all__ = ["EvidenceGraph", "EvidenceStore"]
