"""Git history analysis module.

Extracts evidence from git history:
- File change patterns
- Commit message patterns
- Co-change relationships
- Author expertise
"""

from .analyzer import GitAnalyzer, GitEvidence

__all__ = ["GitAnalyzer", "GitEvidence"]
