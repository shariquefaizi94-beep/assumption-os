"""Architecture extractor.

Extracts system architecture from parsed code artifacts, building a graph
of components and their relationships.
"""

from uuid import UUID, uuid4

import structlog

from src.domain.models import (
    ArchitectureComponent,
    ComponentType,
    Evidence,
    EvidenceSource,
    EvidenceType,
    Relationship,
    RelationshipType,
    SourceLocation,
)
from src.parsers.config.parser import ConfigParseResult
from src.parsers.java.models import (
    DatabaseEntity,
    JavaClass,
    JavaParseResult,
    KafkaConsumer,
    KafkaProducer,
    SpringComponent,
    TransactionBoundary,
)
from src.parsers.sql.parser import SQLParseResult, SQLTable

from .models import SystemArchitecture

logger = structlog.get_logger()


class ArchitectureExtractor:
    """Extracts system architecture from parsed code.
    
    Takes parsed Java, SQL, and config files and builds a unified
    system architecture graph with components and relationships.
    """
    
    def __init__(self) -> None:
        self.architecture = SystemArchitecture()
        self.evidence: list[Evidence] = []
        
        # Track created components for relationship building
        self._class_components: dict[str, UUID] = {}  # qualified_name -> component_id
        self._topic_components: dict[str, UUID] = {}  # topic_name -> component_id
        self._table_components: dict[str, UUID] = {}  # table_name -> component_id
    
    def extract(
        self,
        java_results: list[JavaParseResult],
        sql_results: list[SQLParseResult],
        config_results: list[ConfigParseResult],
    ) -> tuple[SystemArchitecture, list[Evidence]]:
        """Extract architecture from parsed results.
        
        Args:
            java_results: Parsed Java files
            sql_results: Parsed SQL files
            config_results: Parsed configuration files
            
        Returns:
            Tuple of (SystemArchitecture, list of Evidence)
        """
        logger.info(
            "extracting_architecture",
            java_files=len(java_results),
            sql_files=len(sql_results),
            config_files=len(config_results),
        )
        
        # Reset state
        self.architecture = SystemArchitecture()
        self.evidence = []
        self._class_components = {}
        self._topic_components = {}
        self._table_components = {}
        
        # Extract from Java
        for java_result in java_results:
            self._extract_from_java(java_result)
        
        # Extract from SQL
        for sql_result in sql_results:
            self._extract_from_sql(sql_result)
        
        # Extract from config
        for config_result in config_results:
            self._extract_from_config(config_result)
        
        # Build cross-component relationships
        self._build_relationships(java_results)
        
        logger.info(
            "architecture_extracted",
            components=len(self.architecture.components),
            relationships=len(self.architecture.relationships),
            evidence_count=len(self.evidence),
        )
        
        return self.architecture, self.evidence
    
    def _extract_from_java(self, result: JavaParseResult) -> None:
        """Extract architecture from a Java parse result."""
        # Extract Spring components
        for spring_comp in result.spring_components:
            self._add_spring_component(spring_comp, result.file_path)
        
        # Extract classes (if not already added as Spring components)
        for java_class in result.classes:
            if java_class.qualified_name not in self._class_components:
                self._add_java_class(java_class, result.file_path)
        
        # Extract Kafka topics from producers
        for producer in result.kafka_producers:
            self._add_kafka_producer(producer, result.file_path)
        
        # Extract Kafka consumers
        for consumer in result.kafka_consumers:
            self._add_kafka_consumer(consumer, result.file_path)
        
        # Extract database entities
        for entity in result.database_entities:
            self._add_database_entity(entity, result.file_path)
        
        # Extract transaction boundaries as evidence
        for tx_boundary in result.transaction_boundaries:
            self._add_transaction_boundary_evidence(tx_boundary, result.file_path)
    
    def _add_spring_component(self, spring_comp: SpringComponent, file_path: str) -> None:
        """Add a Spring component to the architecture."""
        java_class = spring_comp.java_class
        
        component = ArchitectureComponent(
            name=java_class.name,
            component_type=ComponentType.SERVICE,  # Default to service
            qualified_name=java_class.qualified_name,
            location=SourceLocation(
                file=file_path,
                line=java_class.start_line,
                end_line=java_class.end_line,
                symbol=java_class.name,
            ),
            properties={
                "spring_type": spring_comp.component_type.value,
                "bean_name": spring_comp.bean_name,
                "annotations": [a.name for a in java_class.annotations],
                "implements": java_class.implements,
                "extends": java_class.extends,
            },
        )
        
        self.architecture.add_component(component)
        self._class_components[java_class.qualified_name] = component.id
        
        # Create evidence for Spring component
        self.evidence.append(Evidence(
            evidence_type=EvidenceType.ANNOTATION,
            source=EvidenceSource.AST_PARSING,
            location=SourceLocation(
                file=file_path,
                line=java_class.start_line,
                symbol=java_class.name,
            ),
            description=f"Spring {spring_comp.component_type.value} component: {java_class.name}",
            raw_value=spring_comp.component_type.value,
            parsed_data={
                "component_type": spring_comp.component_type.value,
                "class_name": java_class.qualified_name,
                "annotations": [a.name for a in java_class.annotations],
            },
        ))
    
    def _add_java_class(self, java_class: JavaClass, file_path: str) -> None:
        """Add a Java class to the architecture."""
        component = ArchitectureComponent(
            name=java_class.name,
            component_type=ComponentType.CLASS,
            qualified_name=java_class.qualified_name,
            location=SourceLocation(
                file=file_path,
                line=java_class.start_line,
                end_line=java_class.end_line,
                symbol=java_class.name,
            ),
            properties={
                "is_interface": java_class.is_interface,
                "is_abstract": java_class.is_abstract,
                "implements": java_class.implements,
                "extends": java_class.extends,
                "method_count": len(java_class.methods),
                "field_count": len(java_class.fields),
            },
        )
        
        self.architecture.add_component(component)
        self._class_components[java_class.qualified_name] = component.id
    
    def _add_kafka_producer(self, producer: KafkaProducer, file_path: str) -> None:
        """Add a Kafka producer relationship."""
        # Ensure topic component exists
        if producer.topic and producer.topic not in self._topic_components:
            topic_component = ArchitectureComponent(
                name=producer.topic,
                component_type=ComponentType.KAFKA_TOPIC,
                properties={
                    "discovered_from": "producer",
                },
            )
            self.architecture.add_component(topic_component)
            self._topic_components[producer.topic] = topic_component.id
        
        # Create producer component
        producer_component = ArchitectureComponent(
            name=f"{producer.class_name}.{producer.method_name}",
            component_type=ComponentType.KAFKA_PRODUCER,
            location=SourceLocation(
                file=file_path,
                line=producer.line,
                symbol=producer.method_name,
            ),
            properties={
                "class_name": producer.class_name,
                "method_name": producer.method_name,
                "topic": producer.topic,
                "key_expression": producer.key_expression,
                "value_type": producer.value_type,
            },
        )
        self.architecture.add_component(producer_component)
        
        # Create PRODUCES relationship
        if producer.topic and producer.topic in self._topic_components:
            relationship = Relationship(
                source_id=producer_component.id,
                target_id=self._topic_components[producer.topic],
                relationship_type=RelationshipType.PRODUCES,
                properties={
                    "key_expression": producer.key_expression,
                },
            )
            self.architecture.add_relationship(relationship)
        
        # Create evidence for Kafka producer
        self.evidence.append(Evidence(
            evidence_type=EvidenceType.KAFKA_CONFIG,
            source=EvidenceSource.AST_PARSING,
            location=SourceLocation(
                file=file_path,
                line=producer.line,
                symbol=f"{producer.class_name}.{producer.method_name}",
            ),
            description=f"Kafka producer in {producer.class_name}.{producer.method_name} -> topic '{producer.topic}'",
            raw_value=producer.topic,
            parsed_data={
                "type": "producer",
                "class_name": producer.class_name,
                "method_name": producer.method_name,
                "topic": producer.topic,
                "key_expression": producer.key_expression,
                "value_type": producer.value_type,
            },
        ))
    
    def _add_kafka_consumer(self, consumer: KafkaConsumer, file_path: str) -> None:
        """Add a Kafka consumer relationship."""
        # Ensure topic components exist
        for topic in consumer.topics:
            if topic not in self._topic_components:
                topic_component = ArchitectureComponent(
                    name=topic,
                    component_type=ComponentType.KAFKA_TOPIC,
                    properties={
                        "discovered_from": "consumer",
                    },
                )
                self.architecture.add_component(topic_component)
                self._topic_components[topic] = topic_component.id
        
        # Create consumer component
        consumer_component = ArchitectureComponent(
            name=f"{consumer.class_name}.{consumer.method_name}",
            component_type=ComponentType.KAFKA_CONSUMER,
            location=SourceLocation(
                file=file_path,
                line=consumer.line,
                symbol=consumer.method_name,
            ),
            properties={
                "class_name": consumer.class_name,
                "method_name": consumer.method_name,
                "topics": consumer.topics,
                "group_id": consumer.group_id,
                "container_factory": consumer.container_factory,
                "value_type": consumer.value_type,
            },
        )
        self.architecture.add_component(consumer_component)
        
        # Create CONSUMES relationships
        for topic in consumer.topics:
            if topic in self._topic_components:
                relationship = Relationship(
                    source_id=consumer_component.id,
                    target_id=self._topic_components[topic],
                    relationship_type=RelationshipType.CONSUMES,
                    properties={
                        "group_id": consumer.group_id,
                    },
                )
                self.architecture.add_relationship(relationship)
        
        # Create evidence for Kafka consumer
        self.evidence.append(Evidence(
            evidence_type=EvidenceType.KAFKA_CONFIG,
            source=EvidenceSource.AST_PARSING,
            location=SourceLocation(
                file=file_path,
                line=consumer.line,
                symbol=f"{consumer.class_name}.{consumer.method_name}",
            ),
            description=f"Kafka consumer in {consumer.class_name}.{consumer.method_name} <- topics {consumer.topics}",
            raw_value=",".join(consumer.topics),
            parsed_data={
                "type": "consumer",
                "class_name": consumer.class_name,
                "method_name": consumer.method_name,
                "topics": consumer.topics,
                "group_id": consumer.group_id,
                "container_factory": consumer.container_factory,
            },
        ))
    
    def _add_database_entity(self, entity: DatabaseEntity, file_path: str) -> None:
        """Add a database entity to the architecture."""
        java_class = entity.java_class
        table_name = entity.table_name or java_class.name.lower()
        
        # Create table component
        if table_name not in self._table_components:
            table_component = ArchitectureComponent(
                name=table_name,
                component_type=ComponentType.TABLE,
                properties={
                    "entity_class": java_class.qualified_name,
                    "columns": entity.columns,
                    "unique_constraints": entity.unique_constraints,
                    "indexes": entity.indexes,
                },
            )
            self.architecture.add_component(table_component)
            self._table_components[table_name] = table_component.id
        
        # Create WRITES relationship from class to table
        if java_class.qualified_name in self._class_components:
            relationship = Relationship(
                source_id=self._class_components[java_class.qualified_name],
                target_id=self._table_components[table_name],
                relationship_type=RelationshipType.WRITES,
                properties={
                    "entity_class": java_class.qualified_name,
                },
            )
            self.architecture.add_relationship(relationship)
        
        # Create evidence for unique constraints
        for constraint_cols in entity.unique_constraints:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.SQL_CONSTRAINT,
                source=EvidenceSource.AST_PARSING,
                location=SourceLocation(
                    file=file_path,
                    line=java_class.start_line,
                    symbol=java_class.name,
                ),
                description=f"Unique constraint on {table_name}({', '.join(constraint_cols)})",
                raw_value=f"UNIQUE({', '.join(constraint_cols)})",
                parsed_data={
                    "constraint_type": "unique",
                    "table": table_name,
                    "columns": constraint_cols,
                    "source": "jpa_annotation",
                },
            ))
    
    def _add_transaction_boundary_evidence(
        self, tx_boundary: TransactionBoundary, file_path: str
    ) -> None:
        """Add evidence for a transaction boundary."""
        self.evidence.append(Evidence(
            evidence_type=EvidenceType.TRANSACTION_BOUNDARY,
            source=EvidenceSource.AST_PARSING,
            location=SourceLocation(
                file=file_path,
                line=tx_boundary.line,
                symbol=f"{tx_boundary.class_name}.{tx_boundary.method_name}",
            ),
            description=f"Transaction boundary: {tx_boundary.class_name}.{tx_boundary.method_name}",
            raw_value="@Transactional",
            parsed_data={
                "class_name": tx_boundary.class_name,
                "method_name": tx_boundary.method_name,
                "propagation": tx_boundary.propagation,
                "isolation": tx_boundary.isolation,
                "read_only": tx_boundary.read_only,
                "rollback_for": tx_boundary.rollback_for,
            },
        ))
    
    def _extract_from_sql(self, result: SQLParseResult) -> None:
        """Extract architecture from SQL parse result."""
        for table in result.tables:
            self._add_sql_table(table, result.file_path)
    
    def _add_sql_table(self, table: SQLTable, file_path: str) -> None:
        """Add a SQL table to the architecture."""
        # Check if table already exists (from JPA entity)
        if table.name.lower() in self._table_components:
            # Update existing table with SQL constraints
            component_id = self._table_components[table.name.lower()]
            component = self.architecture.components[component_id]
            
            # Merge SQL constraints into properties
            existing_constraints = component.properties.get("sql_constraints", [])
            for constraint in table.constraints:
                existing_constraints.append({
                    "type": constraint.constraint_type.value,
                    "name": constraint.name,
                    "columns": constraint.columns,
                })
            component.properties["sql_constraints"] = existing_constraints
        else:
            # Create new table component
            table_component = ArchitectureComponent(
                name=table.name,
                component_type=ComponentType.TABLE,
                location=SourceLocation(
                    file=file_path,
                    line=table.line,
                    symbol=table.name,
                ),
                properties={
                    "columns": [
                        {
                            "name": col.name,
                            "type": col.data_type,
                            "nullable": col.nullable,
                            "default": col.default,
                        }
                        for col in table.columns
                    ],
                    "sql_constraints": [
                        {
                            "type": c.constraint_type.value,
                            "name": c.name,
                            "columns": c.columns,
                        }
                        for c in table.constraints
                    ],
                },
            )
            self.architecture.add_component(table_component)
            self._table_components[table.name.lower()] = table_component.id
        
        # Create evidence for constraints
        for constraint in table.constraints:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.SQL_CONSTRAINT,
                source=EvidenceSource.SQL_PARSING,
                location=SourceLocation(
                    file=file_path,
                    line=constraint.line or table.line,
                    symbol=table.name,
                ),
                description=f"{constraint.constraint_type.value.upper()} constraint on {table.name}({', '.join(constraint.columns)})",
                raw_value=f"{constraint.constraint_type.value}({', '.join(constraint.columns)})",
                parsed_data={
                    "constraint_type": constraint.constraint_type.value,
                    "constraint_name": constraint.name,
                    "table": table.name,
                    "columns": constraint.columns,
                    "reference_table": constraint.reference_table,
                    "reference_columns": constraint.reference_columns,
                },
            ))
        
        # Create evidence for indexes
        for index in table.indexes:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.SQL_INDEX,
                source=EvidenceSource.SQL_PARSING,
                location=SourceLocation(
                    file=file_path,
                    line=index.line,
                    symbol=table.name,
                ),
                description=f"{'UNIQUE ' if index.unique else ''}INDEX {index.name} on {table.name}({', '.join(index.columns)})",
                raw_value=f"INDEX({', '.join(index.columns)})",
                parsed_data={
                    "index_name": index.name,
                    "table": table.name,
                    "columns": index.columns,
                    "unique": index.unique,
                },
            ))
    
    def _extract_from_config(self, result: ConfigParseResult) -> None:
        """Extract architecture from config parse result."""
        # Extract Kafka configuration
        if result.kafka_config:
            self._add_kafka_config_evidence(result.kafka_config, result.file_path)
        
        # Extract database configuration
        if result.database_config:
            self._add_database_config_evidence(result.database_config, result.file_path)
        
        # Extract retry configuration
        if result.retry_config:
            self._add_retry_config_evidence(result.retry_config, result.file_path)
        
        # Extract timeout configuration
        if result.timeout_config:
            self._add_timeout_config_evidence(result.timeout_config, result.file_path)
    
    def _add_kafka_config_evidence(self, kafka_config, file_path: str) -> None:
        """Add evidence from Kafka configuration."""
        if kafka_config.consumer_group_id:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.KAFKA_CONFIG,
                source=EvidenceSource.CONFIG_PARSING,
                location=SourceLocation(file=file_path),
                description=f"Kafka consumer group: {kafka_config.consumer_group_id}",
                raw_value=kafka_config.consumer_group_id,
                parsed_data={
                    "config_type": "consumer_group_id",
                    "value": kafka_config.consumer_group_id,
                },
            ))
        
        if kafka_config.auto_offset_reset:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.KAFKA_CONFIG,
                source=EvidenceSource.CONFIG_PARSING,
                location=SourceLocation(file=file_path),
                description=f"Kafka auto.offset.reset: {kafka_config.auto_offset_reset}",
                raw_value=kafka_config.auto_offset_reset,
                parsed_data={
                    "config_type": "auto_offset_reset",
                    "value": kafka_config.auto_offset_reset,
                },
            ))
        
        if kafka_config.enable_auto_commit is not None:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.KAFKA_CONFIG,
                source=EvidenceSource.CONFIG_PARSING,
                location=SourceLocation(file=file_path),
                description=f"Kafka enable.auto.commit: {kafka_config.enable_auto_commit}",
                raw_value=str(kafka_config.enable_auto_commit),
                parsed_data={
                    "config_type": "enable_auto_commit",
                    "value": kafka_config.enable_auto_commit,
                },
            ))
        
        if kafka_config.idempotence_enabled is not None:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.KAFKA_CONFIG,
                source=EvidenceSource.CONFIG_PARSING,
                location=SourceLocation(file=file_path),
                description=f"Kafka producer idempotence: {kafka_config.idempotence_enabled}",
                raw_value=str(kafka_config.idempotence_enabled),
                parsed_data={
                    "config_type": "idempotence_enabled",
                    "value": kafka_config.idempotence_enabled,
                },
            ))
    
    def _add_database_config_evidence(self, db_config, file_path: str) -> None:
        """Add evidence from database configuration."""
        if db_config.max_pool_size:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.CONFIG_VALUE,
                source=EvidenceSource.CONFIG_PARSING,
                location=SourceLocation(file=file_path),
                description=f"Database max pool size: {db_config.max_pool_size}",
                raw_value=str(db_config.max_pool_size),
                parsed_data={
                    "config_type": "db_max_pool_size",
                    "value": db_config.max_pool_size,
                },
            ))
        
        if db_config.connection_timeout:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.TIMEOUT_CONFIG,
                source=EvidenceSource.CONFIG_PARSING,
                location=SourceLocation(file=file_path),
                description=f"Database connection timeout: {db_config.connection_timeout}ms",
                raw_value=str(db_config.connection_timeout),
                parsed_data={
                    "config_type": "db_connection_timeout",
                    "value": db_config.connection_timeout,
                },
            ))
    
    def _add_retry_config_evidence(self, retry_config, file_path: str) -> None:
        """Add evidence from retry configuration."""
        if retry_config.max_attempts:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.RETRY_CONFIG,
                source=EvidenceSource.CONFIG_PARSING,
                location=SourceLocation(file=file_path),
                description=f"Retry max attempts: {retry_config.max_attempts}",
                raw_value=str(retry_config.max_attempts),
                parsed_data={
                    "config_type": "retry_max_attempts",
                    "value": retry_config.max_attempts,
                    "initial_interval": retry_config.initial_interval,
                    "multiplier": retry_config.multiplier,
                    "max_interval": retry_config.max_interval,
                },
            ))
    
    def _add_timeout_config_evidence(self, timeout_config, file_path: str) -> None:
        """Add evidence from timeout configuration."""
        if timeout_config.connect_timeout:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.TIMEOUT_CONFIG,
                source=EvidenceSource.CONFIG_PARSING,
                location=SourceLocation(file=file_path),
                description=f"Connect timeout: {timeout_config.connect_timeout}ms",
                raw_value=str(timeout_config.connect_timeout),
                parsed_data={
                    "config_type": "connect_timeout",
                    "value": timeout_config.connect_timeout,
                },
            ))
        
        if timeout_config.read_timeout:
            self.evidence.append(Evidence(
                evidence_type=EvidenceType.TIMEOUT_CONFIG,
                source=EvidenceSource.CONFIG_PARSING,
                location=SourceLocation(file=file_path),
                description=f"Read timeout: {timeout_config.read_timeout}ms",
                raw_value=str(timeout_config.read_timeout),
                parsed_data={
                    "config_type": "read_timeout",
                    "value": timeout_config.read_timeout,
                },
            ))
    
    def _build_relationships(self, java_results: list[JavaParseResult]) -> None:
        """Build cross-component relationships from parsed Java code."""
        # Build class-to-class relationships based on:
        # 1. Inheritance (extends/implements)
        # 2. Field dependencies (injected services)
        # 3. Method calls (if detected)
        
        for java_result in java_results:
            for java_class in java_result.classes:
                self._build_class_relationships(java_class)
    
    def _build_class_relationships(self, java_class: JavaClass) -> None:
        """Build relationships for a Java class."""
        if java_class.qualified_name not in self._class_components:
            return
        
        source_id = self._class_components[java_class.qualified_name]
        
        # Inheritance relationship
        if java_class.extends:
            target_name = java_class.extends
            # Try to find the parent class
            if target_name in self._class_components:
                self.architecture.add_relationship(Relationship(
                    source_id=source_id,
                    target_id=self._class_components[target_name],
                    relationship_type=RelationshipType.DEPENDS_ON,
                    properties={"type": "extends"},
                ))
        
        # Implementation relationships
        for interface in java_class.implements:
            if interface in self._class_components:
                self.architecture.add_relationship(Relationship(
                    source_id=source_id,
                    target_id=self._class_components[interface],
                    relationship_type=RelationshipType.DEPENDS_ON,
                    properties={"type": "implements"},
                ))
        
        # Field injection relationships (look for @Autowired or constructor injection)
        for field in java_class.fields:
            # Check if field type is a known component
            field_type = field.type_name
            if field_type in self._class_components:
                self.architecture.add_relationship(Relationship(
                    source_id=source_id,
                    target_id=self._class_components[field_type],
                    relationship_type=RelationshipType.USES,
                    properties={
                        "field_name": field.name,
                        "injection_type": "field",
                    },
                ))
