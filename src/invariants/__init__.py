"""Invariant management module.

Provides compilation of invariants into executable verification artifacts:
- Static rules for static analysis
- Test code for runtime verification
- SQL checks for schema verification
- Configuration checks
"""

from .compiler import CompiledInvariant, InvariantCompiler

__all__ = ["InvariantCompiler", "CompiledInvariant"]
