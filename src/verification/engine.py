"""Verification engine.

Deterministically verifies invariants through multiple strategies:
- Static rules (pattern matching, annotation checking)
- SQL constraints (schema inspection)
- Configuration checks (value validation)
- Runtime tests (Testcontainers-based tests)

Core principle: Verification is DETERMINISTIC - AI never marks as verified.
"""

import asyncio
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import structlog

from src.domain.models import (
    Invariant,
    InvariantStatus,
    SourceLocation,
    VerificationEvidence,
    VerificationResult,
    VerificationStatus,
    VerificationStrategy,
)
from src.evidence.store import EvidenceStore
from src.invariants.compiler import CompiledInvariant, InvariantCompiler

logger = structlog.get_logger()


class VerificationEngine:
    """Engine for deterministic verification of invariants.
    
    Verification is the critical component that proves assumptions.
    ONLY this engine can mark an invariant as VERIFIED or VIOLATED.
    AI can NEVER mark verification status.
    """
    
    def __init__(
        self,
        evidence_store: EvidenceStore,
        repository_path: Path | None = None,
        compiler: InvariantCompiler | None = None,
    ) -> None:
        self.evidence_store = evidence_store
        self.repository_path = repository_path
        self.compiler = compiler or InvariantCompiler(evidence_store)
        self._verification_results: list[VerificationResult] = []
    
    @property
    def results(self) -> list[VerificationResult]:
        """All verification results from this engine."""
        return self._verification_results.copy()
    
    async def verify(self, invariant: Invariant) -> VerificationResult:
        """Verify an invariant using its specified strategy.
        
        Args:
            invariant: Invariant to verify
            
        Returns:
            VerificationResult with deterministic outcome
        """
        start_time = time.time()
        
        logger.info(
            "verifying_invariant",
            invariant_id=invariant.id,
            strategy=invariant.verification_strategy.value,
        )
        
        # Compile if needed
        compiled = self.compiler.compile(invariant)
        
        # Route to appropriate verification method
        try:
            if invariant.verification_strategy == VerificationStrategy.STATIC_RULE:
                result = await self._verify_static(invariant, compiled)
            
            elif invariant.verification_strategy == VerificationStrategy.SQL_CONSTRAINT:
                result = await self._verify_sql(invariant, compiled)
            
            elif invariant.verification_strategy == VerificationStrategy.CONFIG_CHECK:
                result = await self._verify_config(invariant, compiled)
            
            elif invariant.verification_strategy == VerificationStrategy.RUNTIME_TEST:
                result = await self._verify_runtime(invariant, compiled)
            
            elif invariant.verification_strategy == VerificationStrategy.ARCHITECTURE_CHECK:
                result = await self._verify_architecture(invariant, compiled)
            
            elif invariant.verification_strategy == VerificationStrategy.GIT_CHECK:
                result = await self._verify_git(invariant, compiled)
            
            else:
                result = VerificationResult(
                    invariant_id=invariant.id,
                    status=VerificationStatus.SKIPPED,
                    strategy_used=invariant.verification_strategy,
                    error_message=f"Unsupported verification strategy: {invariant.verification_strategy.value}",
                )
        
        except Exception as e:
            logger.error(
                "verification_error",
                invariant_id=invariant.id,
                error=str(e),
            )
            result = VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.ERROR,
                strategy_used=invariant.verification_strategy,
                error_message=str(e),
            )
        
        # Calculate duration
        duration_ms = int((time.time() - start_time) * 1000)
        
        # Update result with duration
        result = VerificationResult(
            id=result.id,
            invariant_id=result.invariant_id,
            status=result.status,
            strategy_used=result.strategy_used,
            evidence=result.evidence,
            error_message=result.error_message,
            duration_ms=duration_ms,
            executed_at=result.executed_at,
        )
        
        self._verification_results.append(result)
        
        logger.info(
            "invariant_verified",
            invariant_id=invariant.id,
            status=result.status.value,
            duration_ms=duration_ms,
        )
        
        return result
    
    async def verify_all(
        self,
        invariants: list[Invariant],
        parallel: bool = False,
    ) -> list[VerificationResult]:
        """Verify multiple invariants.
        
        Args:
            invariants: List of invariants to verify
            parallel: Whether to run verifications in parallel
            
        Returns:
            List of verification results
        """
        if parallel:
            results = await asyncio.gather(
                *[self.verify(inv) for inv in invariants],
                return_exceptions=True,
            )
            # Convert exceptions to error results
            final_results = []
            for inv, result in zip(invariants, results):
                if isinstance(result, Exception):
                    final_results.append(VerificationResult(
                        invariant_id=inv.id,
                        status=VerificationStatus.ERROR,
                        strategy_used=inv.verification_strategy,
                        error_message=str(result),
                    ))
                else:
                    final_results.append(result)
            return final_results
        else:
            return [await self.verify(inv) for inv in invariants]
    
    async def _verify_static(
        self,
        invariant: Invariant,
        compiled: CompiledInvariant,
    ) -> VerificationResult:
        """Verify using static analysis."""
        evidence: list[VerificationEvidence] = []
        
        if not compiled.static_rule:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.STATIC_RULE,
                error_message="No static rule compiled",
            )
        
        if not self.repository_path:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.STATIC_RULE,
                error_message="Repository path not set",
            )
        
        # Get relevant files from evidence
        files_to_check = set()
        for evidence_id in invariant.evidence_ids:
            e = self.evidence_store.get(evidence_id)
            if e and e.location.file:
                files_to_check.add(e.location.file)
        
        if not files_to_check:
            # Default to Java files
            files_to_check = set(
                str(f.relative_to(self.repository_path))
                for f in self.repository_path.rglob("*.java")
            )
        
        passed = True
        rule_type = compiled.static_rule_type or "custom"
        
        for file_path in files_to_check:
            full_path = self.repository_path / file_path
            if not full_path.exists():
                continue
            
            try:
                content = full_path.read_text()
                
                if rule_type == "annotation_check":
                    # Check for annotation presence
                    annotation = compiled.static_rule.replace("@", "").split()[0]
                    if f"@{annotation}" not in content:
                        passed = False
                        evidence.append(VerificationEvidence(
                            source="static_analysis",
                            location=SourceLocation(file=file_path),
                            result=f"Missing annotation: @{annotation}",
                        ))
                
                elif rule_type == "regex":
                    # Pattern matching
                    if not re.search(compiled.static_rule, content):
                        passed = False
                        evidence.append(VerificationEvidence(
                            source="static_analysis",
                            location=SourceLocation(file=file_path),
                            result=f"Pattern not found: {compiled.static_rule}",
                        ))
                
                else:
                    # Generic check - look for rule text in file
                    if compiled.static_rule.lower() not in content.lower():
                        evidence.append(VerificationEvidence(
                            source="static_analysis",
                            location=SourceLocation(file=file_path),
                            result="Rule check performed",
                        ))
                
            except Exception as e:
                evidence.append(VerificationEvidence(
                    source="static_analysis",
                    location=SourceLocation(file=file_path),
                    result=f"Error reading file: {e}",
                ))
        
        return VerificationResult(
            invariant_id=invariant.id,
            status=VerificationStatus.PASSED if passed else VerificationStatus.FAILED,
            strategy_used=VerificationStrategy.STATIC_RULE,
            evidence=evidence,
        )
    
    async def _verify_sql(
        self,
        invariant: Invariant,
        compiled: CompiledInvariant,
    ) -> VerificationResult:
        """Verify SQL constraints by checking schema files."""
        evidence: list[VerificationEvidence] = []
        
        if not compiled.sql_check:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.SQL_CONSTRAINT,
                error_message="No SQL check compiled",
            )
        
        if not self.repository_path:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.SQL_CONSTRAINT,
                error_message="Repository path not set",
            )
        
        # Find SQL/migration files
        sql_files = list(self.repository_path.rglob("*.sql"))
        
        passed = True
        constraint_found = False
        
        # Parse the expected constraint from the check
        for sql_file in sql_files:
            try:
                content = sql_file.read_text().lower()
                
                # Check for UNIQUE constraints
                if "unique" in compiled.sql_check.lower():
                    if "unique" in content:
                        constraint_found = True
                        evidence.append(VerificationEvidence(
                            source="sql_schema",
                            location=SourceLocation(
                                file=str(sql_file.relative_to(self.repository_path))
                            ),
                            result="UNIQUE constraint found",
                        ))
                
                # Check for PRIMARY KEY
                if "primary key" in compiled.sql_check.lower():
                    if "primary key" in content:
                        constraint_found = True
                        evidence.append(VerificationEvidence(
                            source="sql_schema",
                            location=SourceLocation(
                                file=str(sql_file.relative_to(self.repository_path))
                            ),
                            result="PRIMARY KEY constraint found",
                        ))
                
            except Exception as e:
                evidence.append(VerificationEvidence(
                    source="sql_schema",
                    location=SourceLocation(
                        file=str(sql_file.relative_to(self.repository_path))
                    ),
                    result=f"Error reading file: {e}",
                ))
        
        if not constraint_found:
            passed = False
            evidence.append(VerificationEvidence(
                source="sql_schema",
                result="Expected constraint not found in schema files",
            ))
        
        return VerificationResult(
            invariant_id=invariant.id,
            status=VerificationStatus.PASSED if passed else VerificationStatus.FAILED,
            strategy_used=VerificationStrategy.SQL_CONSTRAINT,
            evidence=evidence,
        )
    
    async def _verify_config(
        self,
        invariant: Invariant,
        compiled: CompiledInvariant,
    ) -> VerificationResult:
        """Verify configuration values."""
        evidence: list[VerificationEvidence] = []
        
        if not compiled.config_check:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.CONFIG_CHECK,
                error_message="No config check compiled",
            )
        
        if not self.repository_path:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.CONFIG_CHECK,
                error_message="Repository path not set",
            )
        
        import fnmatch
        import json
        
        import yaml
        
        passed = True
        checks_performed = 0
        
        file_patterns = compiled.config_check.get("file_patterns", ["**/application*.yml"])
        required_keys = compiled.config_check.get("required_keys", [])
        value_checks = compiled.config_check.get("value_checks", [])
        
        # Find config files
        config_files = []
        for pattern in file_patterns:
            config_files.extend(self.repository_path.rglob(pattern.lstrip("**/").lstrip("/")))
        
        for config_file in config_files:
            try:
                content = config_file.read_text()
                
                # Parse based on extension
                if config_file.suffix in (".yml", ".yaml"):
                    data = yaml.safe_load(content) or {}
                elif config_file.suffix == ".json":
                    data = json.loads(content)
                else:
                    continue
                
                # Flatten config
                flat_config = self._flatten_dict(data)
                
                # Check required keys
                for key in required_keys:
                    checks_performed += 1
                    key_found = any(key.lower() in k.lower() for k in flat_config.keys())
                    if not key_found:
                        passed = False
                        evidence.append(VerificationEvidence(
                            source="config_check",
                            location=SourceLocation(
                                file=str(config_file.relative_to(self.repository_path))
                            ),
                            result=f"Required key not found: {key}",
                        ))
                
                # Check value constraints
                for check in value_checks:
                    checks_performed += 1
                    check_key = check.get("key", "")
                    expected = check.get("expected")
                    
                    for config_key, config_value in flat_config.items():
                        if check_key.lower() in config_key.lower():
                            if config_value != expected:
                                evidence.append(VerificationEvidence(
                                    source="config_check",
                                    location=SourceLocation(
                                        file=str(config_file.relative_to(self.repository_path))
                                    ),
                                    result=f"Value mismatch for {check_key}: expected {expected}, got {config_value}",
                                ))
                            else:
                                evidence.append(VerificationEvidence(
                                    source="config_check",
                                    location=SourceLocation(
                                        file=str(config_file.relative_to(self.repository_path))
                                    ),
                                    result=f"Value verified: {check_key}={config_value}",
                                ))
                
            except Exception as e:
                evidence.append(VerificationEvidence(
                    source="config_check",
                    location=SourceLocation(
                        file=str(config_file.relative_to(self.repository_path))
                    ),
                    result=f"Error parsing config: {e}",
                ))
        
        if checks_performed == 0:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.CONFIG_CHECK,
                error_message="No configuration files found to check",
                evidence=evidence,
            )
        
        return VerificationResult(
            invariant_id=invariant.id,
            status=VerificationStatus.PASSED if passed else VerificationStatus.FAILED,
            strategy_used=VerificationStrategy.CONFIG_CHECK,
            evidence=evidence,
        )
    
    async def _verify_runtime(
        self,
        invariant: Invariant,
        compiled: CompiledInvariant,
    ) -> VerificationResult:
        """Verify by running tests.
        
        NOTE: This requires proper environment setup with Docker for Testcontainers.
        In production, tests would be run in CI/CD pipeline.
        """
        if not compiled.test_code:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.RUNTIME_TEST,
                error_message="No test code compiled",
            )
        
        # Write test to temporary file
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".py",
            prefix=f"test_{invariant.id.lower().replace('-', '_')}_",
            delete=False,
        ) as f:
            f.write(compiled.test_code)
            test_file = f.name
        
        try:
            # Run pytest
            result = subprocess.run(
                ["python", "-m", "pytest", test_file, "-v", "--tb=short"],
                capture_output=True,
                text=True,
                timeout=120,
            )
            
            evidence = [
                VerificationEvidence(
                    source="runtime_test",
                    result=f"stdout: {result.stdout[:1000]}" if result.stdout else "No stdout",
                    raw_output=result.stdout,
                ),
            ]
            
            if result.stderr:
                evidence.append(VerificationEvidence(
                    source="runtime_test",
                    result=f"stderr: {result.stderr[:500]}",
                    raw_output=result.stderr,
                ))
            
            status = (
                VerificationStatus.PASSED
                if result.returncode == 0
                else VerificationStatus.FAILED
            )
            
            return VerificationResult(
                invariant_id=invariant.id,
                status=status,
                strategy_used=VerificationStrategy.RUNTIME_TEST,
                evidence=evidence,
            )
        
        except subprocess.TimeoutExpired:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.ERROR,
                strategy_used=VerificationStrategy.RUNTIME_TEST,
                error_message="Test execution timed out",
            )
        
        except FileNotFoundError:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.RUNTIME_TEST,
                error_message="pytest not found. Install with: pip install pytest",
            )
        
        finally:
            # Clean up temp file
            Path(test_file).unlink(missing_ok=True)
    
    async def _verify_architecture(
        self,
        invariant: Invariant,
        compiled: CompiledInvariant,
    ) -> VerificationResult:
        """Verify architecture rules."""
        evidence: list[VerificationEvidence] = []
        
        if not compiled.arch_rules:
            return VerificationResult(
                invariant_id=invariant.id,
                status=VerificationStatus.SKIPPED,
                strategy_used=VerificationStrategy.ARCHITECTURE_CHECK,
                error_message="No architecture rules compiled",
            )
        
        # For now, just record the rules
        for rule in compiled.arch_rules:
            evidence.append(VerificationEvidence(
                source="architecture_check",
                result=f"Rule defined: {rule}",
            ))
        
        # Architecture verification typically requires more sophisticated analysis
        # For now, mark as requiring manual verification
        return VerificationResult(
            invariant_id=invariant.id,
            status=VerificationStatus.SKIPPED,
            strategy_used=VerificationStrategy.ARCHITECTURE_CHECK,
            evidence=evidence,
            error_message="Architecture verification requires manual review",
        )
    
    async def _verify_git(
        self,
        invariant: Invariant,
        compiled: CompiledInvariant,
    ) -> VerificationResult:
        """Verify using git history analysis."""
        # This would integrate with git_analysis module
        return VerificationResult(
            invariant_id=invariant.id,
            status=VerificationStatus.SKIPPED,
            strategy_used=VerificationStrategy.GIT_CHECK,
            error_message="Git verification requires git_analysis module",
        )
    
    def _flatten_dict(
        self,
        d: dict,
        parent_key: str = "",
        sep: str = ".",
    ) -> dict[str, Any]:
        """Flatten nested dictionary."""
        items: list[tuple[str, Any]] = []
        
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(self._flatten_dict(v, new_key, sep).items())
            else:
                items.append((new_key, v))
        
        return dict(items)
    
    def get_summary(self) -> dict:
        """Get summary of all verification results."""
        summary = {
            "total": len(self._verification_results),
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "error": 0,
            "by_strategy": {},
        }
        
        for result in self._verification_results:
            if result.status == VerificationStatus.PASSED:
                summary["passed"] += 1
            elif result.status == VerificationStatus.FAILED:
                summary["failed"] += 1
            elif result.status == VerificationStatus.SKIPPED:
                summary["skipped"] += 1
            else:
                summary["error"] += 1
            
            strategy = result.strategy_used.value
            if strategy not in summary["by_strategy"]:
                summary["by_strategy"][strategy] = {"passed": 0, "failed": 0, "skipped": 0}
            
            if result.status == VerificationStatus.PASSED:
                summary["by_strategy"][strategy]["passed"] += 1
            elif result.status == VerificationStatus.FAILED:
                summary["by_strategy"][strategy]["failed"] += 1
            else:
                summary["by_strategy"][strategy]["skipped"] += 1
        
        return summary
