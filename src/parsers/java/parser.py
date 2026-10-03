"""Java AST parser using tree-sitter.

Extracts:
- Classes, interfaces, methods, fields
- Spring annotations (@Service, @Repository, @Controller, etc.)
- Kafka producers and consumers
- Transaction boundaries
- JPA entities
- Retry configurations
"""

import re
from typing import Any

import structlog
import tree_sitter_java as tsjava
from tree_sitter import Language, Parser, Node

from src.parsers.java.models import (
    JavaAnnotation,
    JavaClass,
    JavaField,
    JavaMethod,
    JavaParameter,
    JavaParseResult,
    KafkaConsumer,
    KafkaProducer,
    SpringComponent,
    SpringComponentType,
    DatabaseEntity,
    TransactionBoundary,
    RetryConfiguration,
)

logger = structlog.get_logger()

# Spring annotation to component type mapping
SPRING_COMPONENT_ANNOTATIONS: dict[str, SpringComponentType] = {
    "Service": SpringComponentType.SERVICE,
    "Repository": SpringComponentType.REPOSITORY,
    "Controller": SpringComponentType.CONTROLLER,
    "RestController": SpringComponentType.REST_CONTROLLER,
    "Component": SpringComponentType.COMPONENT,
    "Configuration": SpringComponentType.CONFIGURATION,
}


class JavaParser:
    """Parser for Java source files using tree-sitter."""

    def __init__(self) -> None:
        self._language = Language(tsjava.language())
        self._parser = Parser(self._language)

    def parse(self, source_code: str, file_path: str = "<unknown>") -> JavaParseResult:
        """Parse Java source code and extract structured information.

        Args:
            source_code: Java source code as string
            file_path: Path to the source file (for error reporting)

        Returns:
            JavaParseResult with all extracted information
        """
        result = JavaParseResult(file_path=file_path)

        try:
            tree = self._parser.parse(bytes(source_code, "utf8"))
            root = tree.root_node

            # Extract package
            result.package = self._extract_package(root, source_code)

            # Extract imports
            result.imports = self._extract_imports(root, source_code)

            # Extract classes
            result.classes = self._extract_classes(root, source_code, file_path)

            # Identify Spring components
            result.spring_components = self._identify_spring_components(result.classes)

            # Extract Kafka producers and consumers
            for java_class in result.classes:
                result.kafka_producers.extend(
                    self._extract_kafka_producers(java_class, source_code, file_path)
                )
                result.kafka_consumers.extend(
                    self._extract_kafka_consumers(java_class, source_code, file_path)
                )
                result.transaction_boundaries.extend(
                    self._extract_transaction_boundaries(java_class, file_path)
                )
                result.retry_configurations.extend(
                    self._extract_retry_configurations(java_class, file_path)
                )

                # Check for JPA entities
                entity = self._extract_database_entity(java_class)
                if entity:
                    result.database_entities.append(entity)

        except Exception as e:
            logger.error("java_parse_error", file=file_path, error=str(e))
            result.parse_errors.append(str(e))

        return result

    def _get_node_text(self, node: Node, source_code: str) -> str:
        """Get the text content of a node."""
        return source_code[node.start_byte : node.end_byte]

    def _extract_package(self, root: Node, source_code: str) -> str | None:
        """Extract package declaration."""
        for child in root.children:
            if child.type == "package_declaration":
                for c in child.children:
                    if c.type == "scoped_identifier" or c.type == "identifier":
                        return self._get_node_text(c, source_code)
        return None

    def _extract_imports(self, root: Node, source_code: str) -> list[str]:
        """Extract import statements."""
        imports = []
        for child in root.children:
            if child.type == "import_declaration":
                for c in child.children:
                    if c.type == "scoped_identifier":
                        imports.append(self._get_node_text(c, source_code))
        return imports

    def _extract_classes(
        self, root: Node, source_code: str, file_path: str
    ) -> list[JavaClass]:
        """Extract class declarations."""
        classes = []

        def process_class_node(node: Node, parent_package: str | None) -> JavaClass | None:
            if node.type not in ("class_declaration", "interface_declaration", "enum_declaration"):
                return None

            java_class = JavaClass(
                name="",
                package=parent_package,
                file_path=file_path,
                is_interface=node.type == "interface_declaration",
                is_enum=node.type == "enum_declaration",
                start_line=node.start_point[0] + 1,
                end_line=node.end_point[0] + 1,
            )

            for child in node.children:
                if child.type == "modifiers":
                    java_class.modifiers, java_class.annotations = self._extract_modifiers_and_annotations(
                        child, source_code
                    )
                    java_class.is_abstract = "abstract" in java_class.modifiers
                elif child.type == "identifier":
                    java_class.name = self._get_node_text(child, source_code)
                elif child.type == "superclass":
                    for c in child.children:
                        if c.type in ("type_identifier", "scoped_type_identifier"):
                            java_class.extends = self._get_node_text(c, source_code)
                elif child.type == "super_interfaces" or child.type == "extends_interfaces":
                    java_class.implements = self._extract_type_list(child, source_code)
                elif child.type == "class_body" or child.type == "interface_body" or child.type == "enum_body":
                    java_class.fields, java_class.methods = self._extract_class_body(
                        child, source_code
                    )
                    # Extract inner classes
                    for body_child in child.children:
                        inner = process_class_node(body_child, parent_package)
                        if inner:
                            java_class.inner_classes.append(inner)

            return java_class if java_class.name else None

        # Find top-level class declarations
        package = self._extract_package(root, source_code)
        for child in root.children:
            java_class = process_class_node(child, package)
            if java_class:
                java_class.imports = self._extract_imports(root, source_code)
                classes.append(java_class)

        return classes

    def _extract_modifiers_and_annotations(
        self, modifiers_node: Node, source_code: str
    ) -> tuple[list[str], list[JavaAnnotation]]:
        """Extract modifiers and annotations from a modifiers node."""
        modifiers = []
        annotations = []

        for child in modifiers_node.children:
            if child.type == "marker_annotation":
                name = ""
                for c in child.children:
                    if c.type == "identifier":
                        name = self._get_node_text(c, source_code)
                if name:
                    annotations.append(JavaAnnotation(name=name, line=child.start_point[0] + 1))
            elif child.type == "annotation":
                annotation = self._extract_annotation(child, source_code)
                if annotation:
                    annotations.append(annotation)
            elif child.type in ("public", "private", "protected", "static", "final", "abstract", "synchronized", "volatile", "transient", "native"):
                modifiers.append(self._get_node_text(child, source_code))

        return modifiers, annotations

    def _extract_annotation(self, node: Node, source_code: str) -> JavaAnnotation | None:
        """Extract a full annotation with arguments."""
        name = ""
        arguments: dict[str, str] = {}

        for child in node.children:
            if child.type == "identifier":
                name = self._get_node_text(child, source_code)
            elif child.type == "annotation_argument_list":
                arguments = self._extract_annotation_arguments(child, source_code)

        if name:
            return JavaAnnotation(name=name, arguments=arguments, line=node.start_point[0] + 1)
        return None

    def _extract_annotation_arguments(self, node: Node, source_code: str) -> dict[str, str]:
        """Extract annotation arguments."""
        args: dict[str, str] = {}

        for child in node.children:
            if child.type == "element_value_pair":
                key = ""
                value = ""
                for c in child.children:
                    if c.type == "identifier":
                        key = self._get_node_text(c, source_code)
                    elif c.type in ("string_literal", "decimal_integer_literal", "true", "false", "identifier", "field_access"):
                        value = self._get_node_text(c, source_code).strip('"')
                    elif c.type == "element_value_array_initializer":
                        value = self._get_node_text(c, source_code)
                if key:
                    args[key] = value
            elif child.type == "string_literal":
                # Single value annotation
                args["value"] = self._get_node_text(child, source_code).strip('"')

        return args

    def _extract_type_list(self, node: Node, source_code: str) -> list[str]:
        """Extract a list of type names."""
        types = []
        for child in node.children:
            if child.type in ("type_identifier", "scoped_type_identifier", "generic_type"):
                types.append(self._get_node_text(child, source_code))
        return types

    def _extract_class_body(
        self, body_node: Node, source_code: str
    ) -> tuple[list[JavaField], list[JavaMethod]]:
        """Extract fields and methods from a class body."""
        fields = []
        methods = []

        for child in body_node.children:
            if child.type == "field_declaration":
                field = self._extract_field(child, source_code)
                if field:
                    fields.append(field)
            elif child.type in ("method_declaration", "constructor_declaration"):
                method = self._extract_method(child, source_code)
                if method:
                    methods.append(method)

        return fields, methods

    def _extract_field(self, node: Node, source_code: str) -> JavaField | None:
        """Extract a field declaration."""
        field = JavaField(
            name="",
            type_name="",
            line=node.start_point[0] + 1,
        )

        for child in node.children:
            if child.type == "modifiers":
                field.modifiers, field.annotations = self._extract_modifiers_and_annotations(
                    child, source_code
                )
            elif child.type in ("type_identifier", "scoped_type_identifier", "generic_type", "integral_type", "floating_point_type", "boolean_type", "void_type", "array_type"):
                field.type_name = self._get_node_text(child, source_code)
            elif child.type == "variable_declarator":
                for c in child.children:
                    if c.type == "identifier":
                        field.name = self._get_node_text(c, source_code)

        return field if field.name else None

    def _extract_method(self, node: Node, source_code: str) -> JavaMethod | None:
        """Extract a method declaration."""
        method = JavaMethod(
            name="",
            return_type="void",
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
        )

        for child in node.children:
            if child.type == "modifiers":
                method.modifiers, method.annotations = self._extract_modifiers_and_annotations(
                    child, source_code
                )
            elif child.type in ("type_identifier", "scoped_type_identifier", "generic_type", "integral_type", "floating_point_type", "boolean_type", "void_type", "array_type"):
                method.return_type = self._get_node_text(child, source_code)
            elif child.type == "identifier":
                method.name = self._get_node_text(child, source_code)
            elif child.type == "formal_parameters":
                method.parameters = self._extract_parameters(child, source_code)
            elif child.type == "throws":
                method.throws = self._extract_type_list(child, source_code)
            elif child.type == "block":
                method.body = self._get_node_text(child, source_code)

        return method if method.name else None

    def _extract_parameters(self, node: Node, source_code: str) -> list[JavaParameter]:
        """Extract method parameters."""
        params = []

        for child in node.children:
            if child.type == "formal_parameter" or child.type == "spread_parameter":
                param = JavaParameter(name="", type_name="")
                annotations = []

                for c in child.children:
                    if c.type == "modifiers":
                        _, annotations = self._extract_modifiers_and_annotations(c, source_code)
                    elif c.type in ("type_identifier", "scoped_type_identifier", "generic_type", "integral_type", "floating_point_type", "boolean_type", "array_type"):
                        param.type_name = self._get_node_text(c, source_code)
                    elif c.type == "identifier":
                        param.name = self._get_node_text(c, source_code)

                param.annotations = annotations
                if param.name:
                    params.append(param)

        return params

    def _identify_spring_components(self, classes: list[JavaClass]) -> list[SpringComponent]:
        """Identify Spring components from parsed classes."""
        components = []

        for java_class in classes:
            for annotation in java_class.annotations:
                if annotation.simple_name in SPRING_COMPONENT_ANNOTATIONS:
                    component = SpringComponent(
                        java_class=java_class,
                        component_type=SPRING_COMPONENT_ANNOTATIONS[annotation.simple_name],
                        bean_name=annotation.arguments.get("value"),
                    )
                    components.append(component)
                    break

        return components

    def _extract_kafka_producers(
        self, java_class: JavaClass, source_code: str, file_path: str
    ) -> list[KafkaProducer]:
        """Extract Kafka producer usages from a class."""
        producers = []

        for method in java_class.methods:
            if not method.body:
                continue

            # Look for KafkaTemplate.send() calls
            send_pattern = r'(\w+)\s*\.\s*send\s*\(\s*["\']?(\w+(?:\.\w+)*)["\']?\s*(?:,\s*(\w+))?\s*(?:,\s*(\w+))?\s*\)'
            matches = re.finditer(send_pattern, method.body)

            for match in matches:
                producer = KafkaProducer(
                    class_name=java_class.qualified_name,
                    method_name=method.name,
                    topic=match.group(2) if match.group(2) else None,
                    key_expression=match.group(3) if match.group(3) else None,
                    line=method.start_line,
                    file_path=file_path,
                )
                producers.append(producer)

        return producers

    def _extract_kafka_consumers(
        self, java_class: JavaClass, source_code: str, file_path: str
    ) -> list[KafkaConsumer]:
        """Extract Kafka consumer methods from a class."""
        consumers = []

        for method in java_class.methods:
            kafka_listener = method.get_annotation("KafkaListener")
            if kafka_listener:
                topics = []
                topics_arg = kafka_listener.arguments.get("topics", "")
                # Parse topics from annotation
                if topics_arg:
                    # Handle array syntax
                    topic_matches = re.findall(r'["\']([^"\']+)["\']', topics_arg)
                    topics.extend(topic_matches)
                    # Handle single topic
                    if not topics:
                        topics.append(topics_arg.strip('"\''))

                consumer = KafkaConsumer(
                    class_name=java_class.qualified_name,
                    method_name=method.name,
                    topics=topics,
                    group_id=kafka_listener.arguments.get("groupId"),
                    container_factory=kafka_listener.arguments.get("containerFactory"),
                    line=method.start_line,
                    file_path=file_path,
                )

                # Try to get value type from parameters
                for param in method.parameters:
                    if param.type_name and param.type_name not in ("String", "ConsumerRecord"):
                        consumer.value_type = param.type_name
                        break

                consumers.append(consumer)

        return consumers

    def _extract_transaction_boundaries(
        self, java_class: JavaClass, file_path: str
    ) -> list[TransactionBoundary]:
        """Extract transactional method boundaries."""
        boundaries = []

        # Check class-level @Transactional
        class_transactional = java_class.get_annotation("Transactional")

        for method in java_class.methods:
            transactional = method.get_annotation("Transactional")
            if transactional or class_transactional:
                annotation = transactional or class_transactional
                boundary = TransactionBoundary(
                    class_name=java_class.qualified_name,
                    method_name=method.name,
                    propagation=annotation.arguments.get("propagation") if annotation else None,
                    isolation=annotation.arguments.get("isolation") if annotation else None,
                    read_only=annotation.arguments.get("readOnly", "").lower() == "true" if annotation else False,
                    line=method.start_line,
                    file_path=file_path,
                )
                boundaries.append(boundary)

        return boundaries

    def _extract_retry_configurations(
        self, java_class: JavaClass, file_path: str
    ) -> list[RetryConfiguration]:
        """Extract retry configurations from methods."""
        configs = []

        for method in java_class.methods:
            retryable = method.get_annotation("Retryable")
            if retryable:
                config = RetryConfiguration(
                    class_name=java_class.qualified_name,
                    method_name=method.name,
                    max_attempts=int(retryable.arguments.get("maxAttempts", 3)) if retryable.arguments.get("maxAttempts") else None,
                    line=method.start_line,
                    file_path=file_path,
                )
                configs.append(config)

        return configs

    def _extract_database_entity(self, java_class: JavaClass) -> DatabaseEntity | None:
        """Extract JPA entity information from a class."""
        entity_annotation = java_class.get_annotation("Entity")
        if not entity_annotation:
            return None

        entity = DatabaseEntity(java_class=java_class)

        # Get table name
        table_annotation = java_class.get_annotation("Table")
        if table_annotation:
            entity.table_name = table_annotation.arguments.get("name", java_class.name.lower())

            # Extract unique constraints
            unique_constraints = table_annotation.arguments.get("uniqueConstraints", "")
            if unique_constraints:
                # Parse unique constraint column names
                columns = re.findall(r'columnNames\s*=\s*\{([^}]+)\}', unique_constraints)
                for col_list in columns:
                    cols = [c.strip().strip('"\'') for c in col_list.split(",")]
                    entity.unique_constraints.append(cols)
        else:
            entity.table_name = java_class.name.lower()

        # Extract column information
        for field in java_class.fields:
            id_annotation = field.annotations and any(a.simple_name == "Id" for a in field.annotations)
            if id_annotation:
                entity.id_field = field

            column_annotation = next(
                (a for a in field.annotations if a.simple_name == "Column"), None
            )
            if column_annotation:
                column_name = column_annotation.arguments.get("name", field.name)
                entity.columns[field.name] = column_name

                # Check for unique constraint on column
                if column_annotation.arguments.get("unique", "").lower() == "true":
                    entity.unique_constraints.append([column_name])

        return entity
