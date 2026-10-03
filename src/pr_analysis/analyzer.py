"""PR impact analyzer.

Analyzes how code changes in a PR affect assumptions and invariants:
- Identifies affected assumptions based on changed files
- Assesses risk level of changes
- Generates verification recommendations
- Produces human-readable reports
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import structlog

from src.domain.models import (
    Assumption,
    AssumptionCategory,
    AssumptionStatus,
    Invariant,
    PRAnalysisResult,
    PRImpact,
    RiskLevel,
)
from src.git_analysis.analyzer import GitAnalyzer
from src.graph.knowledge_graph import KnowledgeGraph

logger = structlog.get_logger()


# Risk keywords by category
RISK_KEYWORDS: dict[AssumptionCategory, list[str]] = {
    AssumptionCategory.CONCURRENCY: [
        "synchronized", "lock", "thread", "concurrent", "atomic",
        "volatile", "ReentrantLock", "Semaphore",
    ],
    AssumptionCategory.MESSAGING: [
        "kafka", "producer", "consumer", "topic", "partition",
        "offset", "commit", "acknowledge",
    ],
    AssumptionCategory.DATA_CONSISTENCY: [
        "constraint", "unique", "foreign key", "index", "transaction",
    ],
    AssumptionCategory.TRANSACTIONAL_INTEGRITY: [
        "@Transactional", "commit", "rollback", "propagation", "isolation",
    ],
    AssumptionCategory.IDEMPOTENCY: [
        "idempotent", "duplicate", "dedup", "exactly-once", "at-least-once",
    ],
    AssumptionCategory.ORDERING: [
        "order", "sequence", "partition", "key", "timestamp",
    ],
    AssumptionCategory.RETRY_SAFETY: [
        "retry", "@Retryable", "backoff", "maxAttempts",
    ],
}


@dataclass
class FileImpact:
    """Impact assessment for a single file."""
    
    file_path: str
    risk_level: RiskLevel
    affected_assumptions: list[str] = field(default_factory=list)
    affected_invariants: list[str] = field(default_factory=list)
    risk_factors: list[str] = field(default_factory=list)
    lines_changed: int = 0
    is_new_file: bool = False
    is_deleted: bool = False


class PRImpactAnalyzer:
    """Analyzes impact of PRs on assumptions.
    
    When code changes, this analyzer:
    1. Identifies which files changed
    2. Maps changes to affected assumptions/invariants
    3. Assesses risk based on change type and affected assumptions
    4. Generates recommendations for verification
    """
    
    def __init__(
        self,
        knowledge_graph: KnowledgeGraph,
        repository_path: Path | None = None,
    ) -> None:
        self.kg = knowledge_graph
        self.repository_path = repository_path
        self.git_analyzer = GitAnalyzer(repository_path) if repository_path else None
    
    def analyze(
        self,
        base_commit: str,
        head_commit: str,
        diff_content: str | None = None,
    ) -> PRAnalysisResult:
        """Analyze impact of changes between two commits.
        
        Args:
            base_commit: Base commit SHA (e.g., main branch)
            head_commit: Head commit SHA (e.g., PR branch)
            diff_content: Optional pre-fetched diff content
            
        Returns:
            PRAnalysisResult with impact analysis
        """
        logger.info(
            "analyzing_pr_impact",
            base=base_commit[:8],
            head=head_commit[:8],
        )
        
        # Get changed files
        changed_files: list[str] = []
        if self.git_analyzer:
            changed_files = self.git_analyzer.get_changed_files(base_commit, head_commit)
        
        if not changed_files:
            logger.info("no_changed_files")
            return PRAnalysisResult(
                repository_id=uuid4(),
                base_commit=base_commit,
                head_commit=head_commit,
                changed_files=[],
                impacts=[],
                report_markdown="No files changed.",
            )
        
        logger.info("files_changed", count=len(changed_files))
        
        # Analyze impact per file
        file_impacts = [
            self._analyze_file_impact(f, diff_content)
            for f in changed_files
        ]
        
        # Map to affected assumptions and invariants
        impacts = self._map_to_assumptions(file_impacts, changed_files)
        
        # Calculate risk counts
        high_risk = sum(1 for i in impacts if i.risk_level == RiskLevel.HIGH)
        critical_risk = sum(1 for i in impacts if i.risk_level == RiskLevel.CRITICAL)
        medium_risk = sum(1 for i in impacts if i.risk_level == RiskLevel.MEDIUM)
        low_risk = sum(1 for i in impacts if i.risk_level == RiskLevel.LOW)
        
        # Determine if verification required
        verification_required = critical_risk > 0 or high_risk > 0
        
        # Generate markdown report
        report = self._generate_report(
            base_commit, head_commit, changed_files, impacts, file_impacts
        )
        
        result = PRAnalysisResult(
            repository_id=uuid4(),  # Would come from actual repo in production
            base_commit=base_commit,
            head_commit=head_commit,
            changed_files=changed_files,
            impacts=impacts,
            high_risk_count=high_risk + critical_risk,
            medium_risk_count=medium_risk,
            low_risk_count=low_risk,
            verification_required=verification_required,
            report_markdown=report,
        )
        
        logger.info(
            "pr_analysis_complete",
            changed_files=len(changed_files),
            impacts=len(impacts),
            high_risk=high_risk + critical_risk,
            verification_required=verification_required,
        )
        
        return result
    
    def _analyze_file_impact(
        self,
        file_path: str,
        diff_content: str | None = None,
    ) -> FileImpact:
        """Analyze impact of changes to a single file."""
        risk_factors: list[str] = []
        risk_level = RiskLevel.LOW
        
        # Check file type
        if file_path.endswith((".java", ".kt")):
            risk_level = RiskLevel.MEDIUM  # Java files are important
        elif file_path.endswith((".sql",)):
            risk_level = RiskLevel.HIGH  # Schema changes are high risk
            risk_factors.append("Database schema change")
        elif file_path.endswith((".yml", ".yaml", ".properties")):
            if "application" in file_path.lower():
                risk_level = RiskLevel.MEDIUM
                risk_factors.append("Application configuration change")
        
        # Check for high-risk patterns in path
        high_risk_paths = [
            "kafka", "messaging", "event", "consumer", "producer",
            "transaction", "payment", "order", "security", "auth",
        ]
        
        path_lower = file_path.lower()
        for pattern in high_risk_paths:
            if pattern in path_lower:
                risk_level = max(risk_level, RiskLevel.HIGH, key=lambda x: x.value)
                risk_factors.append(f"High-risk path pattern: {pattern}")
        
        # Get affected assumptions from knowledge graph
        affected_assumptions = []
        affected_invariants = []
        
        # Use evidence graph to find affected components
        components = self.kg.evidence_graph.get_components_affected_by_file(file_path)
        for comp in components:
            comp_id = comp.get("component_id")
            if comp_id:
                try:
                    assumptions = self.kg.evidence_graph.get_assumptions_for_component(
                        UUID(comp_id)
                    )
                    for asm in assumptions:
                        asm_id = asm.get("assumption_id")
                        if asm_id and asm_id not in affected_assumptions:
                            affected_assumptions.append(asm_id)
                except ValueError:
                    pass
        
        # Find invariants for affected assumptions
        for asm_id in affected_assumptions:
            assumption = self.kg.get_assumption(asm_id)
            if assumption and assumption.invariant_id:
                affected_invariants.append(assumption.invariant_id)
        
        # Elevate risk if affects verified assumptions
        for asm_id in affected_assumptions:
            assumption = self.kg.get_assumption(asm_id)
            if assumption and assumption.status == AssumptionStatus.VERIFIED:
                risk_level = max(risk_level, RiskLevel.HIGH, key=lambda x: x.value)
                risk_factors.append(f"Affects verified assumption: {asm_id}")
        
        return FileImpact(
            file_path=file_path,
            risk_level=risk_level,
            affected_assumptions=affected_assumptions,
            affected_invariants=affected_invariants,
            risk_factors=risk_factors,
        )
    
    def _map_to_assumptions(
        self,
        file_impacts: list[FileImpact],
        changed_files: list[str],
    ) -> list[PRImpact]:
        """Map file impacts to PRImpact objects."""
        impacts: list[PRImpact] = []
        
        # Group by assumption
        assumptions_affected: dict[str, list[FileImpact]] = {}
        
        for fi in file_impacts:
            for asm_id in fi.affected_assumptions:
                if asm_id not in assumptions_affected:
                    assumptions_affected[asm_id] = []
                assumptions_affected[asm_id].append(fi)
        
        # Create PRImpact for each affected assumption
        for asm_id, file_impacts_list in assumptions_affected.items():
            assumption = self.kg.get_assumption(asm_id)
            if not assumption:
                continue
            
            # Calculate aggregate risk
            max_risk = max(
                (fi.risk_level for fi in file_impacts_list),
                key=lambda x: x.value,
                default=RiskLevel.LOW,
            )
            
            # Collect changed files
            affected_files = [fi.file_path for fi in file_impacts_list]
            
            # Generate description
            description = self._generate_impact_description(
                assumption, file_impacts_list
            )
            
            # Generate recommendation
            recommendation = self._generate_recommendation(assumption, max_risk)
            
            impacts.append(PRImpact(
                assumption_id=asm_id,
                invariant_id=assumption.invariant_id,
                risk_level=max_risk,
                title=f"Change affects: {assumption.title}",
                description=description,
                changed_files=affected_files,
                recommended_action=recommendation,
                verification_required=max_risk in (RiskLevel.HIGH, RiskLevel.CRITICAL),
            ))
        
        # Also check for changes that don't map to existing assumptions
        # but might indicate new assumption-relevant code
        for fi in file_impacts:
            if not fi.affected_assumptions and fi.risk_factors:
                # This is a change in risk area without mapped assumptions
                impacts.append(PRImpact(
                    assumption_id="NEW",
                    risk_level=fi.risk_level,
                    title=f"Unmapped high-risk change: {fi.file_path}",
                    description=f"Change in {fi.file_path} with risk factors: {', '.join(fi.risk_factors)}. No existing assumption covers this area.",
                    changed_files=[fi.file_path],
                    recommended_action="Consider running assumption discovery on this file to identify implicit assumptions.",
                    verification_required=fi.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL),
                ))
        
        # Sort by risk level
        impacts.sort(key=lambda x: x.risk_level.value, reverse=True)
        
        return impacts
    
    def _generate_impact_description(
        self,
        assumption: Assumption,
        file_impacts: list[FileImpact],
    ) -> str:
        """Generate human-readable impact description."""
        files = [fi.file_path for fi in file_impacts]
        risk_factors = []
        for fi in file_impacts:
            risk_factors.extend(fi.risk_factors)
        
        parts = [
            f"Changes to {len(files)} file(s) affect assumption '{assumption.title}'.",
            f"\nCategory: {assumption.category.value}",
            f"\nStatus before change: {assumption.status.value}",
        ]
        
        if risk_factors:
            parts.append(f"\nRisk factors: {', '.join(set(risk_factors))}")
        
        if assumption.invariant_id:
            invariant = self.kg.get_invariant(assumption.invariant_id)
            if invariant:
                parts.append(f"\nInvariant {invariant.id} status: {invariant.status.value}")
        
        return "".join(parts)
    
    def _generate_recommendation(
        self,
        assumption: Assumption,
        risk_level: RiskLevel,
    ) -> str:
        """Generate actionable recommendation."""
        if risk_level == RiskLevel.CRITICAL:
            return (
                f"CRITICAL: Re-run full verification for {assumption.id}. "
                f"This change affects a {assumption.category.value} assumption "
                f"that was previously verified. Block merge until verification passes."
            )
        
        elif risk_level == RiskLevel.HIGH:
            return (
                f"HIGH RISK: Run verification for invariant {assumption.invariant_id or 'N/A'}. "
                f"Review the change carefully for {assumption.category.value} implications."
            )
        
        elif risk_level == RiskLevel.MEDIUM:
            return (
                f"Review change for impact on {assumption.category.value}. "
                f"Consider running targeted tests."
            )
        
        else:
            return "Low risk change. Standard review process applies."
    
    def _generate_report(
        self,
        base_commit: str,
        head_commit: str,
        changed_files: list[str],
        impacts: list[PRImpact],
        file_impacts: list[FileImpact],
    ) -> str:
        """Generate markdown report."""
        lines = [
            "# PR Impact Analysis Report",
            "",
            f"**Base Commit:** `{base_commit[:8]}`",
            f"**Head Commit:** `{head_commit[:8]}`",
            f"**Files Changed:** {len(changed_files)}",
            f"**Assumptions Affected:** {len([i for i in impacts if i.assumption_id != 'NEW'])}",
            "",
        ]
        
        # Risk summary
        critical = sum(1 for i in impacts if i.risk_level == RiskLevel.CRITICAL)
        high = sum(1 for i in impacts if i.risk_level == RiskLevel.HIGH)
        medium = sum(1 for i in impacts if i.risk_level == RiskLevel.MEDIUM)
        low = sum(1 for i in impacts if i.risk_level == RiskLevel.LOW)
        
        lines.extend([
            "## Risk Summary",
            "",
            f"| Risk Level | Count |",
            f"|------------|-------|",
            f"| 🔴 Critical | {critical} |",
            f"| 🟠 High | {high} |",
            f"| 🟡 Medium | {medium} |",
            f"| 🟢 Low | {low} |",
            "",
        ])
        
        # Verification recommendation
        if critical > 0 or high > 0:
            lines.extend([
                "## ⚠️ Verification Required",
                "",
                "This PR requires re-verification of affected invariants before merge.",
                "",
            ])
        
        # Impact details
        if impacts:
            lines.extend([
                "## Impact Details",
                "",
            ])
            
            for impact in impacts:
                risk_emoji = {
                    RiskLevel.CRITICAL: "🔴",
                    RiskLevel.HIGH: "🟠",
                    RiskLevel.MEDIUM: "🟡",
                    RiskLevel.LOW: "🟢",
                    RiskLevel.INFO: "ℹ️",
                }.get(impact.risk_level, "")
                
                lines.extend([
                    f"### {risk_emoji} {impact.title}",
                    "",
                    impact.description,
                    "",
                    f"**Recommendation:** {impact.recommended_action}",
                    "",
                    f"**Affected files:** `{', '.join(impact.changed_files[:3])}`"
                    + (f" and {len(impact.changed_files) - 3} more" if len(impact.changed_files) > 3 else ""),
                    "",
                ])
        
        # Changed files summary
        lines.extend([
            "## Changed Files",
            "",
        ])
        
        for fi in sorted(file_impacts, key=lambda x: x.risk_level.value, reverse=True)[:20]:
            risk_emoji = {
                RiskLevel.CRITICAL: "🔴",
                RiskLevel.HIGH: "🟠",
                RiskLevel.MEDIUM: "🟡",
                RiskLevel.LOW: "🟢",
            }.get(fi.risk_level, "")
            lines.append(f"- {risk_emoji} `{fi.file_path}`")
        
        if len(file_impacts) > 20:
            lines.append(f"- ... and {len(file_impacts) - 20} more files")
        
        lines.append("")
        lines.append(f"*Report generated at {datetime.utcnow().isoformat()}Z*")
        
        return "\n".join(lines)
    
    def quick_check(self, file_paths: list[str]) -> dict:
        """Quick check if files affect any assumptions.
        
        Useful for pre-commit hooks or IDE integration.
        """
        affected_assumptions: set[str] = set()
        affected_invariants: set[str] = set()
        max_risk = RiskLevel.INFO
        
        for file_path in file_paths:
            components = self.kg.evidence_graph.get_components_affected_by_file(file_path)
            for comp in components:
                comp_id = comp.get("component_id")
                if comp_id:
                    try:
                        assumptions = self.kg.evidence_graph.get_assumptions_for_component(
                            UUID(comp_id)
                        )
                        for asm in assumptions:
                            asm_id = asm.get("assumption_id")
                            if asm_id:
                                affected_assumptions.add(asm_id)
                                assumption = self.kg.get_assumption(asm_id)
                                if assumption and assumption.invariant_id:
                                    affected_invariants.add(assumption.invariant_id)
                    except ValueError:
                        pass
        
        return {
            "files_checked": len(file_paths),
            "affected_assumptions": list(affected_assumptions),
            "affected_invariants": list(affected_invariants),
            "requires_verification": len(affected_assumptions) > 0,
        }
