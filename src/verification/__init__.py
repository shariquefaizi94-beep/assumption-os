"""Verification engine module.

Provides deterministic verification of invariants through:
- Static analysis
- SQL schema inspection
- Configuration validation
- Runtime testing
"""

from .engine import VerificationEngine

__all__ = ["VerificationEngine"]
