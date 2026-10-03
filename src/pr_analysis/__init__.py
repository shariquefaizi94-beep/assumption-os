"""PR impact analysis module.

Analyzes the impact of code changes on assumptions and invariants:
- Which assumptions are affected by changes
- Risk assessment for changes
- Re-verification requirements
"""

from .analyzer import PRImpactAnalyzer

__all__ = ["PRImpactAnalyzer"]
