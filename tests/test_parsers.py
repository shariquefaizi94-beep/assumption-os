"""Tests for parsers."""

import pytest

from src.parsers.sql.parser import SQLParser, ConstraintType
from src.parsers.config.parser import ConfigParser


class TestSQLParser:
    """Tests for SQL parser."""
    
    def test_parse_create_table(self, sample_sql_schema):
        parser = SQLParser()
        result = parser.parse(sample_sql_schema, "test.sql")
        
        assert len(result.tables) == 1
        assert result.tables[0].name == "payments"
        assert len(result.tables[0].columns) >= 3
    
    def test_parse_unique_constraint(self, sample_sql_schema):
        parser = SQLParser()
        result = parser.parse(sample_sql_schema, "test.sql")
        
        constraints = result.tables[0].constraints
        unique_constraints = [c for c in constraints if c.constraint_type == ConstraintType.UNIQUE]
        assert len(unique_constraints) >= 1
        assert "external_reference" in unique_constraints[0].columns
    
    def test_parse_index(self, sample_sql_schema):
        parser = SQLParser()
        result = parser.parse(sample_sql_schema, "test.sql")
        
        assert len(result.indexes) >= 1
        assert result.indexes[0].table_name == "payments"
    
    def test_parse_primary_key(self, sample_sql_schema):
        parser = SQLParser()
        result = parser.parse(sample_sql_schema, "test.sql")
        
        columns = result.tables[0].columns
        pk_column = next((c for c in columns if c.name == "id"), None)
        assert pk_column is not None
        
        pk_constraints = [
            c for c in pk_column.constraints 
            if c.constraint_type == ConstraintType.PRIMARY_KEY
        ]
        assert len(pk_constraints) == 1


class TestConfigParser:
    """Tests for config parser."""
    
    def test_parse_yaml(self, sample_config):
        parser = ConfigParser()
        result = parser.parse(sample_config, "application.yml")
        
        assert result.file_type == "yaml"
        assert not result.parse_errors
    
    def test_extract_kafka_config(self, sample_config):
        parser = ConfigParser()
        result = parser.parse(sample_config, "application.yml")
        
        assert result.kafka_config is not None
        assert result.kafka_config.consumer_group_id == "test-group"
        assert result.kafka_config.enable_auto_commit is False
    
    def test_extract_idempotence_config(self, sample_config):
        parser = ConfigParser()
        result = parser.parse(sample_config, "application.yml")
        
        assert result.kafka_config is not None
        assert result.kafka_config.idempotence_enabled is True


class TestConfigParserProperties:
    """Tests for properties file parsing."""
    
    def test_parse_properties(self):
        properties = """
spring.kafka.bootstrap-servers=localhost:9092
spring.kafka.consumer.group-id=my-group
"""
        parser = ConfigParser()
        result = parser.parse(properties, "application.properties")
        
        assert result.file_type == "properties"
        assert len(result.all_values) > 0
