"""Assumption management module.

Provides evidence validation and assumption lifecycle management.
Ensures assumptions are properly grounded in evidence.
"""

from .validator import EvidenceValidator, ValidationResult

__all__ = ["EvidenceValidator", "ValidationResult"]
