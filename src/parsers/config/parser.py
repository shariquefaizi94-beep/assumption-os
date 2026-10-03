"""Configuration file parser.

Extracts relevant configuration from:
- YAML files (application.yml, docker-compose.yml, k8s manifests)
- JSON files
- Properties files
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog
import yaml

logger = structlog.get_logger()


@dataclass
class ConfigValue:
    """A configuration value with its location."""

    key: str
    value: Any
    path: list[str]  # Full path to the value
    file_path: str
    line: int | None = None

    @property
    def full_path(self) -> str:
        """Get dot-separated full path."""
        return ".".join(self.path)


@dataclass
class KafkaConfig:
    """Kafka-related configuration."""

    bootstrap_servers: str | None = None
    consumer_group_id: str | None = None
    auto_offset_reset: str | None = None
    enable_auto_commit: bool | None = None
    max_poll_records: int | None = None
    session_timeout_ms: int | None = None
    heartbeat_interval_ms: int | None = None
    retry_backoff_ms: int | None = None
    topics: list[str] = field(default_factory=list)
    producer_acks: str | None = None
    producer_retries: int | None = None
    producer_batch_size: int | None = None
    idempotence_enabled: bool | None = None


@dataclass
class DatabaseConfig:
    """Database-related configuration."""

    url: str | None = None
    driver_class: str | None = None
    username: str | None = None
    pool_size: int | None = None
    max_pool_size: int | None = None
    connection_timeout: int | None = None
    idle_timeout: int | None = None


@dataclass
class RedisConfig:
    """Redis-related configuration."""

    host: str | None = None
    port: int | None = None
    timeout: int | None = None
    ttl: int | None = None


@dataclass
class RetryConfig:
    """Retry-related configuration."""

    max_attempts: int | None = None
    initial_interval: int | None = None
    multiplier: float | None = None
    max_interval: int | None = None


@dataclass
class TimeoutConfig:
    """Timeout-related configuration."""

    connect_timeout: int | None = None
    read_timeout: int | None = None
    write_timeout: int | None = None


@dataclass
class ConfigParseResult:
    """Result of parsing configuration files."""

    file_path: str
    file_type: str  # yaml, json, properties
    all_values: list[ConfigValue] = field(default_factory=list)
    kafka_config: KafkaConfig | None = None
    database_config: DatabaseConfig | None = None
    redis_config: RedisConfig | None = None
    retry_config: RetryConfig | None = None
    timeout_config: TimeoutConfig | None = None
    parse_errors: list[str] = field(default_factory=list)


class ConfigParser:
    """Parser for configuration files."""

    def parse(self, source_code: str, file_path: str = "<unknown>") -> ConfigParseResult:
        """Parse a configuration file.

        Args:
            source_code: Configuration file content
            file_path: Path to the file

        Returns:
            ConfigParseResult with extracted configuration
        """
        file_type = self._detect_file_type(file_path)
        result = ConfigParseResult(file_path=file_path, file_type=file_type)

        try:
            if file_type == "yaml":
                data = yaml.safe_load(source_code) or {}
            elif file_type == "json":
                data = json.loads(source_code)
            elif file_type == "properties":
                data = self._parse_properties(source_code)
            else:
                result.parse_errors.append(f"Unknown file type: {file_type}")
                return result

            # Flatten and extract all values
            result.all_values = self._flatten_config(data, file_path)

            # Extract specific configurations
            result.kafka_config = self._extract_kafka_config(data)
            result.database_config = self._extract_database_config(data)
            result.redis_config = self._extract_redis_config(data)
            result.retry_config = self._extract_retry_config(data)
            result.timeout_config = self._extract_timeout_config(data)

        except yaml.YAMLError as e:
            logger.error("yaml_parse_error", file=file_path, error=str(e))
            result.parse_errors.append(f"YAML parse error: {e}")
        except json.JSONDecodeError as e:
            logger.error("json_parse_error", file=file_path, error=str(e))
            result.parse_errors.append(f"JSON parse error: {e}")
        except Exception as e:
            logger.error("config_parse_error", file=file_path, error=str(e))
            result.parse_errors.append(str(e))

        return result

    def _detect_file_type(self, file_path: str) -> str:
        """Detect configuration file type from extension."""
        ext = Path(file_path).suffix.lower()
        if ext in (".yaml", ".yml"):
            return "yaml"
        elif ext == ".json":
            return "json"
        elif ext == ".properties":
            return "properties"
        return "unknown"

    def _parse_properties(self, source_code: str) -> dict[str, Any]:
        """Parse Java-style properties file."""
        result: dict[str, Any] = {}

        for line in source_code.split("\n"):
            line = line.strip()
            # Skip comments and empty lines
            if not line or line.startswith("#") or line.startswith("!"):
                continue

            # Handle line continuation
            while line.endswith("\\"):
                line = line[:-1]

            # Split on = or :
            match = re.match(r"([^=:]+)[=:](.*)$", line)
            if match:
                key = match.group(1).strip()
                value = match.group(2).strip()

                # Convert to nested dict based on dots
                parts = key.split(".")
                current = result
                for part in parts[:-1]:
                    if part not in current:
                        current[part] = {}
                    current = current[part]
                current[parts[-1]] = value

        return result

    def _flatten_config(
        self, data: dict | list | Any, file_path: str, path: list[str] | None = None
    ) -> list[ConfigValue]:
        """Flatten nested configuration into a list of values."""
        if path is None:
            path = []

        values: list[ConfigValue] = []

        if isinstance(data, dict):
            for key, value in data.items():
                new_path = path + [str(key)]
                if isinstance(value, (dict, list)):
                    values.extend(self._flatten_config(value, file_path, new_path))
                else:
                    values.append(
                        ConfigValue(
                            key=str(key),
                            value=value,
                            path=new_path,
                            file_path=file_path,
                        )
                    )
        elif isinstance(data, list):
            for i, item in enumerate(data):
                new_path = path + [str(i)]
                if isinstance(item, (dict, list)):
                    values.extend(self._flatten_config(item, file_path, new_path))
                else:
                    values.append(
                        ConfigValue(
                            key=str(i),
                            value=item,
                            path=new_path,
                            file_path=file_path,
                        )
                    )

        return values

    def _get_nested_value(self, data: dict, *keys: str) -> Any:
        """Get a nested value from a dictionary."""
        current = data
        for key in keys:
            if not isinstance(current, dict):
                return None
            current = current.get(key)
            if current is None:
                return None
        return current

    def _extract_kafka_config(self, data: dict) -> KafkaConfig | None:
        """Extract Kafka configuration."""
        kafka = self._get_nested_value(data, "spring", "kafka") or self._get_nested_value(
            data, "kafka"
        )
        if not kafka:
            return None

        config = KafkaConfig()

        # Bootstrap servers
        config.bootstrap_servers = self._get_nested_value(kafka, "bootstrap-servers") or self._get_nested_value(kafka, "bootstrap", "servers")

        # Consumer config
        consumer = kafka.get("consumer", {})
        config.consumer_group_id = consumer.get("group-id")
        config.auto_offset_reset = consumer.get("auto-offset-reset")
        config.enable_auto_commit = consumer.get("enable-auto-commit")
        config.max_poll_records = consumer.get("max-poll-records")

        # Producer config
        producer = kafka.get("producer", {})
        config.producer_acks = producer.get("acks")
        config.producer_retries = producer.get("retries")
        config.producer_batch_size = producer.get("batch-size")

        # Idempotence
        props = producer.get("properties", {})
        if "enable.idempotence" in props:
            config.idempotence_enabled = props["enable.idempotence"] in (True, "true", "True")

        return config

    def _extract_database_config(self, data: dict) -> DatabaseConfig | None:
        """Extract database configuration."""
        datasource = self._get_nested_value(data, "spring", "datasource") or self._get_nested_value(
            data, "datasource"
        )
        if not datasource:
            return None

        config = DatabaseConfig()
        config.url = datasource.get("url")
        config.driver_class = datasource.get("driver-class-name")
        config.username = datasource.get("username")

        # HikariCP pool settings
        hikari = datasource.get("hikari", {})
        config.pool_size = hikari.get("minimum-idle")
        config.max_pool_size = hikari.get("maximum-pool-size")
        config.connection_timeout = hikari.get("connection-timeout")
        config.idle_timeout = hikari.get("idle-timeout")

        return config

    def _extract_redis_config(self, data: dict) -> RedisConfig | None:
        """Extract Redis configuration."""
        redis = self._get_nested_value(data, "spring", "redis") or self._get_nested_value(
            data, "spring", "data", "redis"
        ) or self._get_nested_value(data, "redis")
        if not redis:
            return None

        config = RedisConfig()
        config.host = redis.get("host")
        config.port = redis.get("port")
        config.timeout = redis.get("timeout")

        return config

    def _extract_retry_config(self, data: dict) -> RetryConfig | None:
        """Extract retry configuration."""
        retry = self._get_nested_value(data, "retry") or self._get_nested_value(
            data, "resilience4j", "retry"
        )
        if not retry:
            return None

        config = RetryConfig()

        # Handle direct or instances-based config
        if "instances" in retry:
            # Get first instance
            for instance_config in retry["instances"].values():
                config.max_attempts = instance_config.get("max-attempts") or instance_config.get("maxAttempts")
                config.initial_interval = instance_config.get("wait-duration")
                break
        else:
            config.max_attempts = retry.get("max-attempts") or retry.get("maxAttempts")
            config.initial_interval = retry.get("initial-interval") or retry.get("waitDuration")
            config.multiplier = retry.get("multiplier")
            config.max_interval = retry.get("max-interval")

        return config

    def _extract_timeout_config(self, data: dict) -> TimeoutConfig | None:
        """Extract timeout configuration."""
        # Look in various places for timeout config
        timeout = self._get_nested_value(data, "timeout") or self._get_nested_value(
            data, "resilience4j", "timelimiter"
        )

        if not timeout:
            # Check for HTTP client timeout
            http = self._get_nested_value(data, "http", "client") or self._get_nested_value(
                data, "feign", "client", "config"
            )
            if http:
                timeout = http

        if not timeout:
            return None

        config = TimeoutConfig()
        config.connect_timeout = timeout.get("connect-timeout") or timeout.get("connectTimeout")
        config.read_timeout = timeout.get("read-timeout") or timeout.get("readTimeout")
        config.write_timeout = timeout.get("write-timeout") or timeout.get("writeTimeout")

        return config
