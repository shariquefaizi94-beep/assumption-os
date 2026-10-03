"""Java parsing models.

Represents parsed Java code structures without executing them.
"""

from dataclasses import dataclass, field
from enum import Enum


class SpringComponentType(str, Enum):
    """Types of Spring components."""

    SERVICE = "service"
    REPOSITORY = "repository"
    CONTROLLER = "controller"
    REST_CONTROLLER = "rest_controller"
    COMPONENT = "component"
    CONFIGURATION = "configuration"
    KAFKA_LISTENER = "kafka_listener"


@dataclass
class JavaAnnotation:
    """A Java annotation."""

    name: str
    qualified_name: str | None = None
    arguments: dict[str, str] = field(default_factory=dict)
    line: int | None = None

    @property
    def simple_name(self) -> str:
        """Get the simple name without package."""
        if "." in self.name:
            return self.name.split(".")[-1]
        return self.name


@dataclass
class JavaParameter:
    """A method parameter."""

    name: str
    type_name: str
    annotations: list[JavaAnnotation] = field(default_factory=list)


@dataclass
class JavaField:
    """A class field."""

    name: str
    type_name: str
    modifiers: list[str] = field(default_factory=list)
    annotations: list[JavaAnnotation] = field(default_factory=list)
    initial_value: str | None = None
    line: int | None = None

    def is_static(self) -> bool:
        return "static" in self.modifiers

    def is_final(self) -> bool:
        return "final" in self.modifiers

    def is_private(self) -> bool:
        return "private" in self.modifiers


@dataclass
class JavaMethod:
    """A Java method."""

    name: str
    return_type: str
    parameters: list[JavaParameter] = field(default_factory=list)
    modifiers: list[str] = field(default_factory=list)
    annotations: list[JavaAnnotation] = field(default_factory=list)
    throws: list[str] = field(default_factory=list)
    body: str | None = None
    start_line: int | None = None
    end_line: int | None = None

    def has_annotation(self, name: str) -> bool:
        """Check if method has a specific annotation."""
        return any(a.simple_name == name or a.name == name for a in self.annotations)

    def get_annotation(self, name: str) -> JavaAnnotation | None:
        """Get a specific annotation by name."""
        for a in self.annotations:
            if a.simple_name == name or a.name == name:
                return a
        return None

    def is_transactional(self) -> bool:
        """Check if method is transactional."""
        return self.has_annotation("Transactional")

    def is_public(self) -> bool:
        return "public" in self.modifiers


@dataclass
class JavaClass:
    """A Java class or interface."""

    name: str
    package: str | None = None
    file_path: str | None = None
    is_interface: bool = False
    is_abstract: bool = False
    is_enum: bool = False
    modifiers: list[str] = field(default_factory=list)
    annotations: list[JavaAnnotation] = field(default_factory=list)
    extends: str | None = None
    implements: list[str] = field(default_factory=list)
    fields: list[JavaField] = field(default_factory=list)
    methods: list[JavaMethod] = field(default_factory=list)
    inner_classes: list["JavaClass"] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    start_line: int | None = None
    end_line: int | None = None

    @property
    def qualified_name(self) -> str:
        """Get fully qualified class name."""
        if self.package:
            return f"{self.package}.{self.name}"
        return self.name

    def has_annotation(self, name: str) -> bool:
        """Check if class has a specific annotation."""
        return any(a.simple_name == name or a.name == name for a in self.annotations)

    def get_annotation(self, name: str) -> JavaAnnotation | None:
        """Get a specific annotation by name."""
        for a in self.annotations:
            if a.simple_name == name or a.name == name:
                return a
        return None


@dataclass
class SpringComponent:
    """A Spring-managed component."""

    java_class: JavaClass
    component_type: SpringComponentType
    bean_name: str | None = None


@dataclass
class KafkaProducer:
    """A Kafka producer detected in code."""

    class_name: str
    method_name: str
    topic: str | None = None
    key_expression: str | None = None
    value_type: str | None = None
    line: int | None = None
    file_path: str | None = None


@dataclass
class KafkaConsumer:
    """A Kafka consumer detected in code."""

    class_name: str
    method_name: str
    topics: list[str] = field(default_factory=list)
    group_id: str | None = None
    container_factory: str | None = None
    value_type: str | None = None
    line: int | None = None
    file_path: str | None = None


@dataclass
class DatabaseEntity:
    """A JPA/database entity."""

    java_class: JavaClass
    table_name: str | None = None
    id_field: JavaField | None = None
    columns: dict[str, str] = field(default_factory=dict)  # field -> column
    unique_constraints: list[list[str]] = field(default_factory=list)
    indexes: list[list[str]] = field(default_factory=list)


@dataclass
class TransactionBoundary:
    """A transactional method boundary."""

    class_name: str
    method_name: str
    propagation: str | None = None
    isolation: str | None = None
    read_only: bool = False
    rollback_for: list[str] = field(default_factory=list)
    no_rollback_for: list[str] = field(default_factory=list)
    line: int | None = None
    file_path: str | None = None


@dataclass
class RetryConfiguration:
    """Retry configuration detected in code."""

    class_name: str
    method_name: str
    max_attempts: int | None = None
    backoff_delay: int | None = None
    backoff_multiplier: float | None = None
    retry_exceptions: list[str] = field(default_factory=list)
    line: int | None = None
    file_path: str | None = None


@dataclass
class JavaParseResult:
    """Complete result of parsing a Java file."""

    file_path: str
    package: str | None = None
    imports: list[str] = field(default_factory=list)
    classes: list[JavaClass] = field(default_factory=list)
    spring_components: list[SpringComponent] = field(default_factory=list)
    kafka_producers: list[KafkaProducer] = field(default_factory=list)
    kafka_consumers: list[KafkaConsumer] = field(default_factory=list)
    database_entities: list[DatabaseEntity] = field(default_factory=list)
    transaction_boundaries: list[TransactionBoundary] = field(default_factory=list)
    retry_configurations: list[RetryConfiguration] = field(default_factory=list)
    parse_errors: list[str] = field(default_factory=list)
