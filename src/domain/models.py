"""Core domain models for AssumptionOS.

These models represent the fundamental concepts in assumption discovery and verification:
- Evidence: Facts extracted from code, config, tests, and git history
- Assumptions: AI-proposed hypotheses about implicit system behaviors
- Invariants: Testable assertions derived from assumptions
- Verification: Deterministic proof of invariants
"""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


# =============================================================================
# Enums
# =============================================================================


class EvidenceType(str, Enum):
    """Types of evidence that can be collected from a repository."""

    CODE_PATTERN = "code_pattern"  # Pattern found in source code
    ANNOTATION = "annotation"  # Java/Python annotation or decorator
    CONFIG_VALUE = "config_value"  # Configuration setting
    SQL_CONSTRAINT = "sql_constraint"  # Database constraint
    SQL_INDEX = "sql_index"  # Database index
    KAFKA_CONFIG = "kafka_config"  # Kafka configuration
    API_DEFINITION = "api_definition"  # OpenAPI/REST definition
    TEST_ASSERTION = "test_assertion"  # Assertion in test code
    GIT_HISTORY = "git_history"  # Information from git history
    DEPENDENCY = "dependency"  # Dependency relationship
    TRANSACTION_BOUNDARY = "transaction_boundary"  # Transaction annotation
    RETRY_CONFIG = "retry_config"  # Retry/resilience configuration
    TIMEOUT_CONFIG = "timeout_config"  # Timeout configuration
    CACHE_CONFIG = "cache_config"  # Cache configuration


class EvidenceSource(str, Enum):
    """Source of evidence collection."""

    STATIC_ANALYSIS = "static_analysis"
    AST_PARSING = "ast_parsing"
    CONFIG_PARSING = "config_parsing"
    SQL_PARSING = "sql_parsing"
    GIT_ANALYSIS = "git_analysis"
    TEST_ANALYSIS = "test_analysis"


class ComponentType(str, Enum):
    """Types of architecture components."""

    SERVICE = "service"
    CLASS = "class"
    METHOD = "method"
    DATABASE = "database"
    TABLE = "table"
    COLUMN = "column"
    KAFKA_TOPIC = "kafka_topic"
    KAFKA_CONSUMER = "kafka_consumer"
    KAFKA_PRODUCER = "kafka_producer"
    API_ENDPOINT = "api_endpoint"
    EXTERNAL_SERVICE = "external_service"
    CACHE = "cache"
    CONFIGURATION = "configuration"
    TEST = "test"


class RelationshipType(str, Enum):
    """Types of relationships between components."""

    PRODUCES = "produces"  # Service -> Topic
    CONSUMES = "consumes"  # Service -> Topic
    WRITES = "writes"  # Class -> Table
    READS = "reads"  # Class -> Table
    CALLS = "calls"  # API -> Service
    USES = "uses"  # Service -> Cache/External
    DEPENDS_ON = "depends_on"  # Component -> Component
    CONTAINS = "contains"  # Service -> Class
    TESTS = "tests"  # Test -> Component
    VERIFIES = "verifies"  # Test -> Invariant
    REQUIRES = "requires"  # Method -> Transaction
    CONSTRAINS = "constrains"  # Constraint -> Column


class AssumptionCategory(str, Enum):
    """Categories of software assumptions."""

    CONCURRENCY = "concurrency"
    MESSAGING = "messaging"
    DATA_CONSISTENCY = "data_consistency"
    ORDERING = "ordering"
    TRANSACTIONAL_INTEGRITY = "transactional_integrity"
    RELIABILITY = "reliability"
    RETRY_SAFETY = "retry_safety"
    IDEMPOTENCY = "idempotency"
    CACHE_CONSISTENCY = "cache_consistency"
    SECURITY = "security"
    PERFORMANCE = "performance"
    DEPLOYMENT = "deployment"
    CONFIGURATION = "configuration"
    API_CONTRACT = "api_contract"
    ERROR_HANDLING = "error_handling"


class AssumptionStatus(str, Enum):
    """Status of an assumption in the discovery/verification pipeline."""

    PROPOSED = "proposed"  # AI proposed, not yet verified
    EVIDENCE_MAPPED = "evidence_mapped"  # Has supporting evidence
    INVARIANT_GENERATED = "invariant_generated"  # Invariant compiled
    VERIFIED = "verified"  # Deterministically verified
    VIOLATED = "violated"  # Verification failed
    UNVERIFIABLE = "unverifiable"  # Cannot be deterministically verified
    REJECTED = "rejected"  # Evidence validation failed


class InvariantStatus(str, Enum):
    """Status of an invariant."""

    UNKNOWN = "unknown"  # Not yet verified
    VERIFIED = "verified"  # Deterministically proven true
    VIOLATED = "violated"  # Deterministically proven false
    UNVERIFIABLE = "unverifiable"  # Cannot be verified automatically
    PENDING = "pending"  # Verification in progress


class VerificationStrategy(str, Enum):
    """Strategies for verifying invariants."""

    STATIC_RULE = "static_rule"  # Check against static rules
    SQL_CONSTRAINT = "sql_constraint"  # Verify SQL schema
    CONFIG_CHECK = "config_check"  # Verify configuration
    RUNTIME_TEST = "runtime_test"  # Generate and run tests
    ARCHITECTURE_CHECK = "architecture_check"  # Check architecture rules
    GIT_CHECK = "git_check"  # Check git history
    MANUAL = "manual"  # Requires manual verification


class VerificationStatus(str, Enum):
    """Status of a verification run."""

    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"


class RiskLevel(str, Enum):
    """Risk level for PR impact."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


# =============================================================================
# Core Models
# =============================================================================


class SourceLocation(BaseModel):
    """Precise location in source code."""

    file: str = Field(..., description="File path relative to repository root")
    line: int | None = Field(None, description="Line number (1-indexed)")
    column: int | None = Field(None, description="Column number (1-indexed)")
    end_line: int | None = Field(None, description="End line number")
    end_column: int | None = Field(None, description="End column number")
    symbol: str | None = Field(None, description="Symbol name (class, method, etc.)")
    snippet: str | None = Field(None, description="Code snippet at location")

    def __str__(self) -> str:
        loc = self.file
        if self.line:
            loc += f":{self.line}"
            if self.column:
                loc += f":{self.column}"
        return loc


class Evidence(BaseModel):
    """A piece of evidence extracted from the repository.

    Evidence represents a fact discovered through analysis, not an AI inference.
    Every evidence item must be traceable to a specific location in the repository.
    """

    id: UUID = Field(default_factory=uuid4)
    evidence_type: EvidenceType
    source: EvidenceSource
    location: SourceLocation
    description: str = Field(..., description="Human-readable description of the evidence")
    raw_value: str | None = Field(None, description="Raw value extracted")
    parsed_data: dict[str, Any] = Field(default_factory=dict, description="Structured parsed data")
    confidence: float = Field(
        1.0, ge=0.0, le=1.0, description="Confidence in extraction accuracy (1.0 = deterministic)"
    )
    commit_sha: str | None = Field(None, description="Git commit where evidence was found")
    discovered_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        frozen = True


class ArchitectureComponent(BaseModel):
    """A component in the system architecture graph."""

    id: UUID = Field(default_factory=uuid4)
    name: str
    component_type: ComponentType
    qualified_name: str | None = Field(None, description="Fully qualified name")
    location: SourceLocation | None = None
    properties: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[UUID] = Field(default_factory=list)
    discovered_at: datetime = Field(default_factory=datetime.utcnow)


class Relationship(BaseModel):
    """A relationship between architecture components."""

    id: UUID = Field(default_factory=uuid4)
    source_id: UUID
    target_id: UUID
    relationship_type: RelationshipType
    properties: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[UUID] = Field(default_factory=list)
    discovered_at: datetime = Field(default_factory=datetime.utcnow)


class Assumption(BaseModel):
    """An AI-proposed assumption about system behavior.

    IMPORTANT: An assumption is a HYPOTHESIS proposed by AI analysis.
    It is NOT verified until a corresponding invariant passes deterministic verification.
    The confidence score reflects AI confidence, NOT verification status.
    """

    id: str = Field(..., pattern=r"^ASM-\d{3,}$", description="Unique assumption ID")
    title: str = Field(..., max_length=200)
    category: AssumptionCategory
    statement: str = Field(..., description="Clear statement of the assumption")
    rationale: str = Field(..., description="Why this assumption was proposed")
    risk_if_violated: str = Field(..., description="What happens if this assumption is wrong")
    verification_strategy: VerificationStrategy
    status: AssumptionStatus = AssumptionStatus.PROPOSED
    evidence_ids: list[UUID] = Field(default_factory=list, description="Supporting evidence")
    component_ids: list[UUID] = Field(default_factory=list, description="Related components")
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="AI confidence in the assumption (NOT verification status)",
    )
    invariant_id: str | None = Field(None, description="Generated invariant ID")
    first_detected_commit: str | None = None
    last_verified_commit: str | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        json_schema_extra = {
            "example": {
                "id": "ASM-017",
                "title": "Payment processing must be idempotent",
                "category": "idempotency",
                "statement": "The payment consumer must handle duplicate Kafka messages without creating duplicate payment records",
                "rationale": "Kafka provides at-least-once delivery. The UNIQUE constraint on external_reference and @Transactional annotation suggest idempotency handling.",
                "risk_if_violated": "Duplicate payments could be processed, causing financial loss and customer complaints",
                "verification_strategy": "runtime_test",
                "confidence": 0.86,
            }
        }


class Invariant(BaseModel):
    """A testable assertion derived from an assumption.

    Invariants can be verified through deterministic means:
    - Static analysis
    - SQL schema inspection
    - Configuration checks
    - Runtime tests

    An invariant's status comes ONLY from verification results, never from AI.
    """

    id: str = Field(..., pattern=r"^INV-\d{3,}$", description="Unique invariant ID")
    title: str = Field(..., max_length=200)
    assumption_id: str = Field(..., description="Source assumption")
    given: str = Field(..., description="Given precondition")
    when: str = Field(..., description="When action/event")
    then: str = Field(..., description="Then expected outcome")
    verification_strategy: VerificationStrategy
    status: InvariantStatus = InvariantStatus.UNKNOWN
    evidence_ids: list[UUID] = Field(default_factory=list)
    test_code: str | None = Field(None, description="Generated test code if applicable")
    static_rule: str | None = Field(None, description="Static verification rule if applicable")
    last_verification_run: datetime | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        json_schema_extra = {
            "example": {
                "id": "INV-017",
                "title": "Duplicate payment events must not create duplicate payments",
                "assumption_id": "ASM-017",
                "given": "A payment event with eventId 'evt-123'",
                "when": "The same event is delivered twice to PaymentConsumer",
                "then": "Exactly one payment record exists with external_reference 'evt-123'",
                "verification_strategy": "runtime_test",
                "status": "unknown",
            }
        }


class VerificationEvidence(BaseModel):
    """Evidence collected during verification."""

    source: str = Field(..., description="Source of verification (test, schema, config)")
    location: SourceLocation | None = None
    result: str = Field(..., description="Verification result details")
    raw_output: str | None = None


class VerificationResult(BaseModel):
    """Result of verifying an invariant.

    This is deterministic proof - either the invariant holds or it doesn't.
    """

    id: UUID = Field(default_factory=uuid4)
    invariant_id: str
    status: VerificationStatus
    strategy_used: VerificationStrategy
    evidence: list[VerificationEvidence] = Field(default_factory=list)
    error_message: str | None = None
    duration_ms: int | None = None
    executed_at: datetime = Field(default_factory=datetime.utcnow)


class PRImpact(BaseModel):
    """Impact analysis for a PR on assumptions/invariants."""

    id: UUID = Field(default_factory=uuid4)
    assumption_id: str
    invariant_id: str | None = None
    risk_level: RiskLevel
    title: str
    description: str = Field(..., description="What changed and why it matters")
    changed_files: list[str] = Field(default_factory=list)
    changed_evidence: list[UUID] = Field(default_factory=list)
    before_state: dict[str, Any] = Field(default_factory=dict)
    after_state: dict[str, Any] = Field(default_factory=dict)
    recommended_action: str = Field(..., description="What should be done")
    verification_required: bool = False
    analyzed_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        json_schema_extra = {
            "example": {
                "assumption_id": "ASM-032",
                "invariant_id": "INV-032",
                "risk_level": "high",
                "title": "Order event ordering may be broken",
                "description": "Kafka partition key changed from orderId to eventId. Events for the same order may now land in different partitions.",
                "changed_files": ["OrderEventPublisher.java"],
                "recommended_action": "Re-run ordering verification tests. Consider if eventId partitioning is intentional.",
                "verification_required": True,
            }
        }


# =============================================================================
# Analysis Models
# =============================================================================


class RepositoryInfo(BaseModel):
    """Information about an analyzed repository."""

    id: UUID = Field(default_factory=uuid4)
    path: str
    name: str
    current_commit: str | None = None
    branch: str | None = None
    languages: list[str] = Field(default_factory=list)
    file_count: int = 0
    analyzed_at: datetime = Field(default_factory=datetime.utcnow)


class AnalysisRun(BaseModel):
    """Record of a repository analysis run."""

    id: UUID = Field(default_factory=uuid4)
    repository_id: UUID
    commit_sha: str | None = None
    status: str = "pending"
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None
    files_analyzed: int = 0
    components_found: int = 0
    relationships_found: int = 0
    evidence_collected: int = 0
    assumptions_generated: int = 0
    invariants_compiled: int = 0
    verified_count: int = 0
    violated_count: int = 0
    error_message: str | None = None
    llm_tokens_used: int = 0
    duration_ms: int | None = None


class PRAnalysisRequest(BaseModel):
    """Request for PR impact analysis."""

    repository_path: str
    base_commit: str
    head_commit: str


class PRAnalysisResult(BaseModel):
    """Complete PR analysis result."""

    id: UUID = Field(default_factory=uuid4)
    repository_id: UUID
    base_commit: str
    head_commit: str
    changed_files: list[str] = Field(default_factory=list)
    impacts: list[PRImpact] = Field(default_factory=list)
    high_risk_count: int = 0
    medium_risk_count: int = 0
    low_risk_count: int = 0
    verification_required: bool = False
    report_markdown: str | None = None
    analyzed_at: datetime = Field(default_factory=datetime.utcnow)
