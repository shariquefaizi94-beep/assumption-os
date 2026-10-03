"""Architecture extraction module.

Extracts system architecture from parsed code, building a graph of
components (services, classes, databases, Kafka topics) and their relationships.
"""

from .extractor import ArchitectureExtractor
from .models import SystemArchitecture

__all__ = ["ArchitectureExtractor", "SystemArchitecture"]
