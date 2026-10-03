"""Invariant compiler.

Compiles invariants into executable verification artifacts:
- Static rules for static analysis
- Test code for runtime verification
- SQL checks for schema verification
"""

from dataclasses import dataclass, field
from typing import Any

import structlog

from src.domain.models import (
    Evidence,
    EvidenceType,
    Invariant,
    InvariantStatus,
    VerificationStrategy,
)
from src.evidence.store import EvidenceStore

logger = structlog.get_logger()


@dataclass
class CompiledInvariant:
    """A compiled invariant with verification artifacts."""
    
    invariant_id: str
    strategy: VerificationStrategy
    
    # Static verification
    static_rule: str | None = None
    static_rule_type: str | None = None  # regex, ast_pattern, schema
    
    # Runtime verification
    test_code: str | None = None
    test_framework: str | None = None  # pytest, junit, testcontainers
    test_dependencies: list[str] = field(default_factory=list)
    
    # SQL verification
    sql_check: str | None = None
    
    # Config verification
    config_check: dict[str, Any] | None = None
    
    # Architecture verification
    arch_rules: list[str] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "invariant_id": self.invariant_id,
            "strategy": self.strategy.value,
            "static_rule": self.static_rule,
            "static_rule_type": self.static_rule_type,
            "test_code": self.test_code,
            "test_framework": self.test_framework,
            "test_dependencies": self.test_dependencies,
            "sql_check": self.sql_check,
            "config_check": self.config_check,
            "arch_rules": self.arch_rules,
        }


class InvariantCompiler:
    """Compiles invariants into verification artifacts.
    
    Takes invariants with Given-When-Then specifications and produces:
    - Static rules for static analysis verification
    - Test code for runtime verification using Testcontainers
    - SQL queries for schema verification
    - Configuration checks
    """
    
    def __init__(self, evidence_store: EvidenceStore) -> None:
        self.evidence_store = evidence_store
    
    def compile(self, invariant: Invariant) -> CompiledInvariant:
        """Compile an invariant into verification artifacts.
        
        Args:
            invariant: Invariant to compile
            
        Returns:
            CompiledInvariant with generated artifacts
        """
        logger.debug(
            "compiling_invariant",
            invariant_id=invariant.id,
            strategy=invariant.verification_strategy.value,
        )
        
        compiled = CompiledInvariant(
            invariant_id=invariant.id,
            strategy=invariant.verification_strategy,
        )
        
        # Get supporting evidence
        evidence = self._get_evidence(invariant)
        
        # Generate artifacts based on strategy
        if invariant.verification_strategy == VerificationStrategy.STATIC_RULE:
            compiled.static_rule, compiled.static_rule_type = self._generate_static_rule(
                invariant, evidence
            )
        
        elif invariant.verification_strategy == VerificationStrategy.SQL_CONSTRAINT:
            compiled.sql_check = self._generate_sql_check(invariant, evidence)
        
        elif invariant.verification_strategy == VerificationStrategy.CONFIG_CHECK:
            compiled.config_check = self._generate_config_check(invariant, evidence)
        
        elif invariant.verification_strategy == VerificationStrategy.RUNTIME_TEST:
            compiled.test_code, compiled.test_framework, compiled.test_dependencies = (
                self._generate_test_code(invariant, evidence)
            )
        
        elif invariant.verification_strategy == VerificationStrategy.ARCHITECTURE_CHECK:
            compiled.arch_rules = self._generate_arch_rules(invariant, evidence)
        
        # If there's a static rule hint in the invariant, use it
        if invariant.static_rule and not compiled.static_rule:
            compiled.static_rule = invariant.static_rule
            compiled.static_rule_type = "custom"
        
        logger.info(
            "invariant_compiled",
            invariant_id=invariant.id,
            strategy=invariant.verification_strategy.value,
            has_test=bool(compiled.test_code),
            has_static_rule=bool(compiled.static_rule),
        )
        
        return compiled
    
    def compile_all(self, invariants: list[Invariant]) -> list[CompiledInvariant]:
        """Compile multiple invariants."""
        return [self.compile(inv) for inv in invariants]
    
    def _get_evidence(self, invariant: Invariant) -> list[Evidence]:
        """Get evidence for an invariant."""
        return [
            e for e in [self.evidence_store.get(eid) for eid in invariant.evidence_ids]
            if e is not None
        ]
    
    def _generate_static_rule(
        self,
        invariant: Invariant,
        evidence: list[Evidence],
    ) -> tuple[str | None, str | None]:
        """Generate a static analysis rule."""
        # Analyze the invariant and evidence to generate an appropriate rule
        
        # Check for annotation-based rules
        for e in evidence:
            if e.evidence_type == EvidenceType.ANNOTATION:
                annotation_name = e.parsed_data.get("annotation_name")
                if annotation_name:
                    return (
                        f"@{annotation_name} annotation must be present",
                        "annotation_check",
                    )
        
        # Check for code pattern rules
        for e in evidence:
            if e.evidence_type == EvidenceType.CODE_PATTERN:
                pattern = e.parsed_data.get("pattern")
                if pattern:
                    return pattern, "regex"
        
        # Generate from invariant specification
        if "transactional" in invariant.then.lower():
            return "Method must have @Transactional annotation", "annotation_check"
        
        if "synchronized" in invariant.then.lower():
            return "Method must be synchronized or use explicit locking", "code_pattern"
        
        return None, None
    
    def _generate_sql_check(
        self,
        invariant: Invariant,
        evidence: list[Evidence],
    ) -> str | None:
        """Generate SQL verification query."""
        checks = []
        
        for e in evidence:
            if e.evidence_type == EvidenceType.SQL_CONSTRAINT:
                table = e.parsed_data.get("table")
                columns = e.parsed_data.get("columns", [])
                constraint_type = e.parsed_data.get("constraint_type")
                
                if constraint_type == "unique" and table and columns:
                    col_list = ", ".join(columns)
                    checks.append(
                        f"-- Check UNIQUE constraint on {table}({col_list})\n"
                        f"SELECT CASE WHEN EXISTS (\n"
                        f"  SELECT 1 FROM information_schema.table_constraints\n"
                        f"  WHERE table_name = '{table}'\n"
                        f"  AND constraint_type = 'UNIQUE'\n"
                        f") THEN 'PASS' ELSE 'FAIL' END AS result;"
                    )
                
                elif constraint_type == "primary_key" and table:
                    checks.append(
                        f"-- Check PRIMARY KEY on {table}\n"
                        f"SELECT CASE WHEN EXISTS (\n"
                        f"  SELECT 1 FROM information_schema.table_constraints\n"
                        f"  WHERE table_name = '{table}'\n"
                        f"  AND constraint_type = 'PRIMARY KEY'\n"
                        f") THEN 'PASS' ELSE 'FAIL' END AS result;"
                    )
        
        # Generate from invariant if no evidence-based checks
        if not checks:
            if "unique" in invariant.then.lower():
                checks.append(
                    "-- Generic uniqueness check\n"
                    "-- Replace TABLE_NAME and COLUMN with actual values\n"
                    "SELECT CASE WHEN COUNT(*) = COUNT(DISTINCT column)\n"
                    "       THEN 'PASS' ELSE 'FAIL' END AS result\n"
                    "FROM table_name;"
                )
        
        return "\n\n".join(checks) if checks else None
    
    def _generate_config_check(
        self,
        invariant: Invariant,
        evidence: list[Evidence],
    ) -> dict[str, Any] | None:
        """Generate configuration check."""
        checks: dict[str, Any] = {
            "file_patterns": [],
            "required_keys": [],
            "value_checks": [],
        }
        
        for e in evidence:
            if e.evidence_type in (
                EvidenceType.CONFIG_VALUE,
                EvidenceType.KAFKA_CONFIG,
                EvidenceType.RETRY_CONFIG,
                EvidenceType.TIMEOUT_CONFIG,
            ):
                config_type = e.parsed_data.get("config_type")
                value = e.parsed_data.get("value")
                
                if config_type:
                    checks["required_keys"].append(config_type)
                    if value is not None:
                        checks["value_checks"].append({
                            "key": config_type,
                            "expected": value,
                        })
        
        # Add file patterns based on invariant content
        if "kafka" in invariant.given.lower():
            checks["file_patterns"].append("**/application*.yml")
            checks["file_patterns"].append("**/application*.yaml")
        
        if "database" in invariant.given.lower() or "datasource" in invariant.given.lower():
            checks["file_patterns"].append("**/application*.yml")
            checks["file_patterns"].append("**/application*.properties")
        
        return checks if any(checks.values()) else None
    
    def _generate_test_code(
        self,
        invariant: Invariant,
        evidence: list[Evidence],
    ) -> tuple[str | None, str | None, list[str]]:
        """Generate runtime test code using Testcontainers.
        
        Returns:
            Tuple of (test_code, test_framework, dependencies)
        """
        dependencies = ["pytest", "testcontainers"]
        
        # Analyze evidence to determine what containers are needed
        needs_postgres = False
        needs_kafka = False
        
        for e in evidence:
            if e.evidence_type == EvidenceType.SQL_CONSTRAINT:
                needs_postgres = True
            elif e.evidence_type == EvidenceType.KAFKA_CONFIG:
                needs_kafka = True
        
        # Also check invariant content
        if "kafka" in invariant.given.lower() or "message" in invariant.given.lower():
            needs_kafka = True
        if "database" in invariant.given.lower() or "sql" in invariant.given.lower():
            needs_postgres = True
        
        if needs_postgres:
            dependencies.append("testcontainers[postgres]")
        if needs_kafka:
            dependencies.append("testcontainers[kafka]")
        
        # Generate test code
        test_code = self._generate_pytest_code(invariant, evidence, needs_postgres, needs_kafka)
        
        return test_code, "pytest", dependencies
    
    def _generate_pytest_code(
        self,
        invariant: Invariant,
        evidence: list[Evidence],
        needs_postgres: bool,
        needs_kafka: bool,
    ) -> str:
        """Generate pytest test code."""
        imports = [
            "import pytest",
        ]
        fixtures = []
        test_body = []
        
        if needs_postgres:
            imports.append("from testcontainers.postgres import PostgresContainer")
            fixtures.append('''
@pytest.fixture(scope="module")
def postgres_container():
    """Start PostgreSQL container for testing."""
    with PostgresContainer("postgres:15") as postgres:
        yield postgres
''')
        
        if needs_kafka:
            imports.append("from testcontainers.kafka import KafkaContainer")
            fixtures.append('''
@pytest.fixture(scope="module")
def kafka_container():
    """Start Kafka container for testing."""
    with KafkaContainer() as kafka:
        yield kafka
''')
        
        # Generate test function
        test_name = f"test_{invariant.id.lower().replace('-', '_')}"
        
        # Build fixture parameters
        fixture_params = []
        if needs_postgres:
            fixture_params.append("postgres_container")
        if needs_kafka:
            fixture_params.append("kafka_container")
        
        fixture_str = ", ".join(fixture_params) if fixture_params else ""
        
        test_body = f'''
def {test_name}({fixture_str}):
    """
    Invariant: {invariant.title}
    
    GIVEN: {invariant.given}
    WHEN: {invariant.when}
    THEN: {invariant.then}
    """
    # TODO: Implement test logic based on invariant specification
    
    # GIVEN: Setup preconditions
    # {invariant.given}
'''
        
        if needs_postgres:
            test_body += '''    
    # Get database connection
    connection_url = postgres_container.get_connection_url()
    # Setup schema and initial data here
'''
        
        if needs_kafka:
            test_body += '''    
    # Get Kafka bootstrap servers
    bootstrap_servers = kafka_container.get_bootstrap_server()
    # Setup producers/consumers here
'''
        
        test_body += f'''    
    # WHEN: Execute the action
    # {invariant.when}
    
    # THEN: Verify the expected outcome
    # {invariant.then}
    
    # TODO: Replace with actual assertion
    assert True, "Implement verification logic"
'''
        
        # Combine all parts
        code = "\n".join(imports)
        code += "\n\n"
        code += "\n".join(fixtures)
        code += "\n"
        code += test_body
        
        return code
    
    def _generate_arch_rules(
        self,
        invariant: Invariant,
        evidence: list[Evidence],
    ) -> list[str]:
        """Generate architecture rules."""
        rules = []
        
        # Generate rules from invariant specification
        if "must not depend on" in invariant.then.lower():
            rules.append(f"# Dependency rule from {invariant.id}")
            rules.append("# Check that no prohibited dependencies exist")
        
        if "must be" in invariant.then.lower() and "layer" in invariant.then.lower():
            rules.append(f"# Layer rule from {invariant.id}")
            rules.append("# Verify component is in correct architectural layer")
        
        # Add rules based on evidence
        for e in evidence:
            if e.evidence_type == EvidenceType.DEPENDENCY:
                rules.append(
                    f"# Dependency: {e.description}"
                )
        
        # Default rules based on common patterns
        if not rules:
            rules.append(
                f"# Architecture rule for {invariant.id}\n"
                f"# GIVEN: {invariant.given}\n"
                f"# THEN: {invariant.then}"
            )
        
        return rules
    
    def update_invariant_with_artifacts(
        self,
        invariant: Invariant,
        compiled: CompiledInvariant,
    ) -> Invariant:
        """Update an invariant with compiled artifacts."""
        return Invariant(
            id=invariant.id,
            title=invariant.title,
            assumption_id=invariant.assumption_id,
            given=invariant.given,
            when=invariant.when,
            then=invariant.then,
            verification_strategy=invariant.verification_strategy,
            status=InvariantStatus.PENDING if compiled.test_code or compiled.static_rule else InvariantStatus.UNKNOWN,
            evidence_ids=invariant.evidence_ids,
            test_code=compiled.test_code or invariant.test_code,
            static_rule=compiled.static_rule or invariant.static_rule,
            last_verification_run=invariant.last_verification_run,
        )
