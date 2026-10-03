"""Git history analyzer.

Extracts evidence and patterns from git history:
- Files that change together (co-change)
- Commit message patterns
- Hotspots (frequently modified files)
- Bug-fix commits that might indicate assumption violations
"""

import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import structlog

from src.domain.models import Evidence, EvidenceSource, EvidenceType, SourceLocation

logger = structlog.get_logger()


@dataclass
class GitCommit:
    """Represents a git commit."""
    
    sha: str
    author: str
    author_email: str
    date: datetime
    message: str
    files_changed: list[str] = field(default_factory=list)
    insertions: int = 0
    deletions: int = 0


@dataclass
class GitEvidence:
    """Evidence extracted from git history."""
    
    evidence_type: str  # co_change, hotspot, bug_fix, pattern
    description: str
    commits: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    confidence: float = 0.5
    data: dict[str, Any] = field(default_factory=dict)


class GitAnalyzer:
    """Analyzes git history to extract evidence for assumptions.
    
    Git history can provide evidence of:
    - Files that should change together (coupling)
    - Patterns indicating bug fixes (potential assumption violations)
    - Code hotspots (complexity indicators)
    - Developer expertise patterns
    """
    
    def __init__(
        self,
        repository_path: Path,
        max_commits: int = 500,
    ) -> None:
        """Initialize the analyzer.
        
        Args:
            repository_path: Path to the git repository
            max_commits: Maximum commits to analyze
        """
        self.repository_path = repository_path
        self.max_commits = max_commits
        self._commits: list[GitCommit] | None = None
    
    def get_current_commit(self) -> str | None:
        """Get the current HEAD commit SHA."""
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=self.repository_path,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception as e:
            logger.warning("git_head_error", error=str(e))
        return None
    
    def get_current_branch(self) -> str | None:
        """Get the current branch name."""
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=self.repository_path,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception as e:
            logger.warning("git_branch_error", error=str(e))
        return None
    
    def get_commits(self, force_refresh: bool = False) -> list[GitCommit]:
        """Get recent commits from the repository.
        
        Args:
            force_refresh: Force re-fetching commits
            
        Returns:
            List of GitCommit objects
        """
        if self._commits is not None and not force_refresh:
            return self._commits
        
        logger.info("fetching_git_commits", max_commits=self.max_commits)
        
        commits = []
        
        try:
            # Get commit logs with stats
            result = subprocess.run(
                [
                    "git", "log",
                    f"-{self.max_commits}",
                    "--format=%H|%an|%ae|%aI|%s",
                    "--name-only",
                ],
                cwd=self.repository_path,
                capture_output=True,
                text=True,
                timeout=60,
            )
            
            if result.returncode != 0:
                logger.warning("git_log_error", stderr=result.stderr)
                return []
            
            # Parse output
            current_commit: GitCommit | None = None
            
            for line in result.stdout.split("\n"):
                line = line.strip()
                if not line:
                    continue
                
                # Check if this is a commit line (contains |)
                if "|" in line and line.count("|") >= 4:
                    # Save previous commit
                    if current_commit:
                        commits.append(current_commit)
                    
                    parts = line.split("|", 4)
                    if len(parts) >= 5:
                        try:
                            current_commit = GitCommit(
                                sha=parts[0],
                                author=parts[1],
                                author_email=parts[2],
                                date=datetime.fromisoformat(parts[3].replace("Z", "+00:00")),
                                message=parts[4],
                            )
                        except Exception:
                            current_commit = None
                else:
                    # This is a file name
                    if current_commit and line:
                        current_commit.files_changed.append(line)
            
            # Don't forget the last commit
            if current_commit:
                commits.append(current_commit)
        
        except subprocess.TimeoutExpired:
            logger.error("git_log_timeout")
        except Exception as e:
            logger.error("git_log_error", error=str(e))
        
        self._commits = commits
        logger.info("git_commits_fetched", count=len(commits))
        
        return commits
    
    def get_file_history(self, file_path: str, max_commits: int = 50) -> list[GitCommit]:
        """Get commit history for a specific file."""
        commits = []
        
        try:
            result = subprocess.run(
                [
                    "git", "log",
                    f"-{max_commits}",
                    "--format=%H|%an|%ae|%aI|%s",
                    "--follow",
                    "--", file_path,
                ],
                cwd=self.repository_path,
                capture_output=True,
                text=True,
                timeout=30,
            )
            
            if result.returncode == 0:
                for line in result.stdout.split("\n"):
                    line = line.strip()
                    if line and "|" in line:
                        parts = line.split("|", 4)
                        if len(parts) >= 5:
                            try:
                                commits.append(GitCommit(
                                    sha=parts[0],
                                    author=parts[1],
                                    author_email=parts[2],
                                    date=datetime.fromisoformat(parts[3].replace("Z", "+00:00")),
                                    message=parts[4],
                                    files_changed=[file_path],
                                ))
                            except Exception:
                                pass
        except Exception as e:
            logger.warning("git_file_history_error", file=file_path, error=str(e))
        
        return commits
    
    def analyze_co_changes(self, min_co_changes: int = 3) -> list[GitEvidence]:
        """Find files that frequently change together.
        
        Co-change patterns can indicate:
        - Files that must be kept in sync
        - Implicit coupling between components
        - Potential missing abstractions
        """
        commits = self.get_commits()
        
        # Build co-change matrix
        co_changes: dict[tuple[str, str], list[str]] = {}
        
        for commit in commits:
            files = commit.files_changed
            if len(files) < 2:
                continue
            
            # Only consider source files
            source_files = [
                f for f in files
                if f.endswith((".java", ".py", ".ts", ".js", ".sql", ".yml", ".yaml"))
            ]
            
            for i, f1 in enumerate(source_files):
                for f2 in source_files[i + 1:]:
                    key = tuple(sorted([f1, f2]))
                    if key not in co_changes:
                        co_changes[key] = []
                    co_changes[key].append(commit.sha)
        
        # Find significant co-changes
        evidence = []
        for (f1, f2), commit_shas in co_changes.items():
            if len(commit_shas) >= min_co_changes:
                evidence.append(GitEvidence(
                    evidence_type="co_change",
                    description=f"Files '{f1}' and '{f2}' changed together {len(commit_shas)} times",
                    commits=commit_shas[:10],
                    files=[f1, f2],
                    confidence=min(len(commit_shas) / 10, 1.0),
                    data={
                        "co_change_count": len(commit_shas),
                        "file1": f1,
                        "file2": f2,
                    },
                ))
        
        # Sort by co-change count
        evidence.sort(key=lambda e: e.data.get("co_change_count", 0), reverse=True)
        
        logger.info("co_changes_analyzed", patterns_found=len(evidence))
        
        return evidence[:50]  # Limit to top 50
    
    def analyze_hotspots(self, min_changes: int = 5) -> list[GitEvidence]:
        """Find files that change frequently (hotspots).
        
        Hotspots can indicate:
        - Complex code that's hard to get right
        - Missing abstractions
        - Code that violates assumptions frequently
        """
        commits = self.get_commits()
        
        # Count changes per file
        file_changes: dict[str, list[str]] = {}
        
        for commit in commits:
            for file_path in commit.files_changed:
                if file_path not in file_changes:
                    file_changes[file_path] = []
                file_changes[file_path].append(commit.sha)
        
        # Find hotspots
        evidence = []
        for file_path, commit_shas in file_changes.items():
            if len(commit_shas) >= min_changes:
                evidence.append(GitEvidence(
                    evidence_type="hotspot",
                    description=f"File '{file_path}' changed {len(commit_shas)} times",
                    commits=commit_shas[:10],
                    files=[file_path],
                    confidence=min(len(commit_shas) / 20, 1.0),
                    data={
                        "change_count": len(commit_shas),
                        "file": file_path,
                    },
                ))
        
        # Sort by change count
        evidence.sort(key=lambda e: e.data.get("change_count", 0), reverse=True)
        
        logger.info("hotspots_analyzed", hotspots_found=len(evidence))
        
        return evidence[:30]  # Limit to top 30
    
    def analyze_bug_fixes(self) -> list[GitEvidence]:
        """Find commits that appear to be bug fixes.
        
        Bug fixes can indicate:
        - Previous assumption violations
        - Areas where implicit assumptions exist
        """
        commits = self.get_commits()
        
        # Patterns that indicate bug fixes
        bug_patterns = [
            r"\bfix(?:es|ed|ing)?\b",
            r"\bbug\b",
            r"\bhotfix\b",
            r"\bpatch\b",
            r"\bcorrect(?:s|ed|ion)?\b",
            r"\bresolved?\b",
            r"\brepair(?:s|ed)?\b",
            r"\bfault\b",
            r"\bregression\b",
            r"#\d+",  # Issue references
        ]
        
        combined_pattern = re.compile(
            "|".join(bug_patterns),
            re.IGNORECASE,
        )
        
        evidence = []
        bug_fix_commits = []
        
        for commit in commits:
            if combined_pattern.search(commit.message):
                bug_fix_commits.append(commit)
                
                # Check for specific patterns
                for file_path in commit.files_changed:
                    evidence.append(GitEvidence(
                        evidence_type="bug_fix",
                        description=f"Bug fix in '{file_path}': {commit.message[:80]}",
                        commits=[commit.sha],
                        files=[file_path],
                        confidence=0.7,
                        data={
                            "commit_message": commit.message,
                            "author": commit.author,
                            "date": commit.date.isoformat(),
                        },
                    ))
        
        logger.info(
            "bug_fixes_analyzed",
            bug_fix_commits=len(bug_fix_commits),
            evidence_items=len(evidence),
        )
        
        return evidence[:50]
    
    def analyze_patterns(self) -> list[GitEvidence]:
        """Find patterns in commit messages related to assumptions.
        
        Looks for:
        - Concurrency fixes
        - Transaction-related changes
        - Kafka/messaging fixes
        - Idempotency changes
        """
        commits = self.get_commits()
        
        # Assumption-related patterns
        assumption_patterns = {
            "concurrency": [r"\brace\b", r"\bthread", r"\block(?:ing)?\b", r"\bconcurren"],
            "transaction": [r"\btransaction", r"\brollback\b", r"\bcommit\b", r"\batomic\b"],
            "messaging": [r"\bkafka\b", r"\bmessage\b", r"\bevent\b", r"\bqueue\b", r"\bconsumer\b", r"\bproducer\b"],
            "idempotency": [r"\bidempoten", r"\bduplicate\b", r"\bretry\b", r"\bonce\b"],
            "ordering": [r"\border(?:ing)?\b", r"\bsequence\b", r"\bout.of.order\b"],
        }
        
        evidence = []
        
        for category, patterns in assumption_patterns.items():
            combined = re.compile("|".join(patterns), re.IGNORECASE)
            
            for commit in commits:
                if combined.search(commit.message):
                    for file_path in commit.files_changed:
                        evidence.append(GitEvidence(
                            evidence_type=f"pattern_{category}",
                            description=f"{category.title()} change in '{file_path}': {commit.message[:60]}",
                            commits=[commit.sha],
                            files=[file_path],
                            confidence=0.6,
                            data={
                                "category": category,
                                "commit_message": commit.message,
                                "date": commit.date.isoformat(),
                            },
                        ))
        
        logger.info("patterns_analyzed", evidence_items=len(evidence))
        
        return evidence[:100]
    
    def get_changed_files(self, base_commit: str, head_commit: str) -> list[str]:
        """Get files changed between two commits."""
        try:
            result = subprocess.run(
                ["git", "diff", "--name-only", base_commit, head_commit],
                cwd=self.repository_path,
                capture_output=True,
                text=True,
                timeout=30,
            )
            
            if result.returncode == 0:
                return [f.strip() for f in result.stdout.split("\n") if f.strip()]
        except Exception as e:
            logger.warning("git_diff_error", error=str(e))
        
        return []
    
    def get_file_at_commit(self, file_path: str, commit: str) -> str | None:
        """Get file content at a specific commit."""
        try:
            result = subprocess.run(
                ["git", "show", f"{commit}:{file_path}"],
                cwd=self.repository_path,
                capture_output=True,
                text=True,
                timeout=30,
            )
            
            if result.returncode == 0:
                return result.stdout
        except Exception as e:
            logger.warning("git_show_error", file=file_path, commit=commit, error=str(e))
        
        return None
    
    def to_domain_evidence(self, git_evidence: list[GitEvidence]) -> list[Evidence]:
        """Convert GitEvidence to domain Evidence objects."""
        domain_evidence = []
        
        for ge in git_evidence:
            for file_path in ge.files:
                domain_evidence.append(Evidence(
                    evidence_type=EvidenceType.GIT_HISTORY,
                    source=EvidenceSource.GIT_ANALYSIS,
                    location=SourceLocation(
                        file=file_path,
                        symbol=ge.evidence_type,
                    ),
                    description=ge.description,
                    raw_value=ge.evidence_type,
                    parsed_data={
                        "git_evidence_type": ge.evidence_type,
                        "commits": ge.commits[:5],
                        **ge.data,
                    },
                    confidence=ge.confidence,
                    commit_sha=ge.commits[0] if ge.commits else None,
                ))
        
        return domain_evidence
    
    def full_analysis(self) -> dict:
        """Run complete git history analysis.
        
        Returns:
            Dictionary with all analysis results
        """
        logger.info("starting_full_git_analysis")
        
        co_changes = self.analyze_co_changes()
        hotspots = self.analyze_hotspots()
        bug_fixes = self.analyze_bug_fixes()
        patterns = self.analyze_patterns()
        
        all_evidence = co_changes + hotspots + bug_fixes + patterns
        
        return {
            "current_commit": self.get_current_commit(),
            "current_branch": self.get_current_branch(),
            "commits_analyzed": len(self.get_commits()),
            "evidence": {
                "co_changes": len(co_changes),
                "hotspots": len(hotspots),
                "bug_fixes": len(bug_fixes),
                "patterns": len(patterns),
                "total": len(all_evidence),
            },
            "details": {
                "co_changes": co_changes,
                "hotspots": hotspots,
                "bug_fixes": bug_fixes,
                "patterns": patterns,
            },
            "domain_evidence": self.to_domain_evidence(all_evidence),
        }
