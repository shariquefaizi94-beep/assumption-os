"""Repository ingestion service.

Responsible for:
- Scanning repositories for analyzable files
- Language detection
- File categorization
- Security boundaries (path traversal, size limits)
"""

import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import structlog

logger = structlog.get_logger()


class FileType(str, Enum):
    """Types of files that can be analyzed."""

    JAVA = "java"
    PYTHON = "python"
    SQL = "sql"
    YAML = "yaml"
    JSON = "json"
    PROPERTIES = "properties"
    XML = "xml"
    DOCKERFILE = "dockerfile"
    KUBERNETES = "kubernetes"
    GRADLE = "gradle"
    MAVEN = "maven"
    OPENAPI = "openapi"
    MARKDOWN = "markdown"
    UNKNOWN = "unknown"


# File extension to type mapping
EXTENSION_MAP: dict[str, FileType] = {
    ".java": FileType.JAVA,
    ".py": FileType.PYTHON,
    ".sql": FileType.SQL,
    ".yaml": FileType.YAML,
    ".yml": FileType.YAML,
    ".json": FileType.JSON,
    ".properties": FileType.PROPERTIES,
    ".xml": FileType.XML,
    ".gradle": FileType.GRADLE,
    ".kts": FileType.GRADLE,
    ".md": FileType.MARKDOWN,
}

# Special filename patterns
SPECIAL_FILES: dict[str, FileType] = {
    "Dockerfile": FileType.DOCKERFILE,
    "docker-compose.yml": FileType.YAML,
    "docker-compose.yaml": FileType.YAML,
    "pom.xml": FileType.MAVEN,
    "build.gradle": FileType.GRADLE,
    "build.gradle.kts": FileType.GRADLE,
    "settings.gradle": FileType.GRADLE,
    "settings.gradle.kts": FileType.GRADLE,
    "openapi.yaml": FileType.OPENAPI,
    "openapi.yml": FileType.OPENAPI,
    "openapi.json": FileType.OPENAPI,
    "swagger.yaml": FileType.OPENAPI,
    "swagger.yml": FileType.OPENAPI,
    "swagger.json": FileType.OPENAPI,
}

# Directories to skip
SKIP_DIRECTORIES: set[str] = {
    ".git",
    ".svn",
    ".hg",
    "node_modules",
    "target",
    "build",
    "dist",
    ".gradle",
    ".mvn",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "venv",
    ".venv",
    "env",
    ".env",
    ".idea",
    ".vscode",
    "vendor",
}


@dataclass
class RepositoryFile:
    """Represents a file in a repository."""

    path: str  # Relative path from repository root
    absolute_path: str
    file_type: FileType
    size_bytes: int
    content: str | None = None

    @property
    def name(self) -> str:
        return Path(self.path).name

    @property
    def extension(self) -> str:
        return Path(self.path).suffix

    def is_test_file(self) -> bool:
        """Check if this is likely a test file."""
        name_lower = self.name.lower()
        path_lower = self.path.lower()

        # Check common test patterns
        if any(
            pattern in path_lower
            for pattern in ["/test/", "/tests/", "/testing/", "/__tests__/", "/spec/"]
        ):
            return True

        if any(
            pattern in name_lower
            for pattern in ["test_", "_test.", "test.", "spec.", "_spec."]
        ):
            return True

        return False

    def is_migration_file(self) -> bool:
        """Check if this is likely a database migration file."""
        path_lower = self.path.lower()
        return any(
            pattern in path_lower
            for pattern in ["/migration", "/migrations/", "/db/", "/flyway/", "/liquibase/"]
        ) and self.file_type == FileType.SQL

    def is_config_file(self) -> bool:
        """Check if this is likely a configuration file."""
        name_lower = self.name.lower()
        return any(
            pattern in name_lower
            for pattern in [
                "config",
                "application",
                "settings",
                "properties",
                ".env",
                "bootstrap",
            ]
        )


@dataclass
class RepositoryInfo:
    """Information about an ingested repository."""

    path: str
    name: str
    files: list[RepositoryFile] = field(default_factory=list)
    languages: set[str] = field(default_factory=set)
    total_size_bytes: int = 0
    file_count: int = 0

    @property
    def java_files(self) -> list[RepositoryFile]:
        return [f for f in self.files if f.file_type == FileType.JAVA]

    @property
    def python_files(self) -> list[RepositoryFile]:
        return [f for f in self.files if f.file_type == FileType.PYTHON]

    @property
    def sql_files(self) -> list[RepositoryFile]:
        return [f for f in self.files if f.file_type == FileType.SQL]

    @property
    def config_files(self) -> list[RepositoryFile]:
        return [f for f in self.files if f.file_type in {FileType.YAML, FileType.JSON, FileType.PROPERTIES}]

    @property
    def test_files(self) -> list[RepositoryFile]:
        return [f for f in self.files if f.is_test_file()]


class RepositoryIngestion:
    """Service for ingesting and scanning repositories.

    Security features:
    - Path traversal protection
    - File size limits
    - Repository size limits
    - Allowed file types
    """

    def __init__(
        self,
        max_repo_size_mb: int = 500,
        max_file_size_kb: int = 1024,
        max_files: int = 10000,
    ):
        self.max_repo_size_bytes = max_repo_size_mb * 1024 * 1024
        self.max_file_size_bytes = max_file_size_kb * 1024
        self.max_files = max_files

    def ingest(self, repo_path: str, load_content: bool = True) -> RepositoryInfo:
        """Ingest a repository from the given path.

        Args:
            repo_path: Path to the repository
            load_content: Whether to load file content (can be memory intensive)

        Returns:
            RepositoryInfo with discovered files

        Raises:
            ValueError: If path is invalid or repository exceeds limits
            PermissionError: If path traversal is detected
        """
        # Normalize and validate path
        repo_path = os.path.abspath(repo_path)

        if not os.path.exists(repo_path):
            raise ValueError(f"Repository path does not exist: {repo_path}")

        if not os.path.isdir(repo_path):
            raise ValueError(f"Repository path is not a directory: {repo_path}")

        repo_name = os.path.basename(repo_path)
        logger.info("ingesting_repository", path=repo_path, name=repo_name)

        # Scan for files
        files: list[RepositoryFile] = []
        total_size = 0
        languages: set[str] = set()

        for root, dirs, filenames in os.walk(repo_path):
            # Skip unwanted directories
            dirs[:] = [d for d in dirs if d not in SKIP_DIRECTORIES]

            for filename in filenames:
                if len(files) >= self.max_files:
                    logger.warning("max_files_reached", limit=self.max_files)
                    break

                file_path = os.path.join(root, filename)
                rel_path = os.path.relpath(file_path, repo_path)

                # Security: Check for path traversal
                if not self._is_safe_path(repo_path, file_path):
                    logger.warning("path_traversal_detected", path=rel_path)
                    continue

                # Get file info
                try:
                    file_size = os.path.getsize(file_path)
                except OSError:
                    continue

                # Skip files that are too large
                if file_size > self.max_file_size_bytes:
                    logger.debug("file_too_large", path=rel_path, size=file_size)
                    continue

                total_size += file_size

                # Check total size limit
                if total_size > self.max_repo_size_bytes:
                    raise ValueError(
                        f"Repository exceeds size limit of {self.max_repo_size_bytes // (1024*1024)}MB"
                    )

                # Determine file type
                file_type = self._detect_file_type(file_path, filename)
                if file_type == FileType.UNKNOWN:
                    continue

                # Track languages
                if file_type == FileType.JAVA:
                    languages.add("java")
                elif file_type == FileType.PYTHON:
                    languages.add("python")

                # Load content if requested
                content = None
                if load_content:
                    try:
                        with open(file_path, encoding="utf-8", errors="replace") as f:
                            content = f.read()
                    except (OSError, UnicodeDecodeError) as e:
                        logger.debug("failed_to_read_file", path=rel_path, error=str(e))
                        continue

                repo_file = RepositoryFile(
                    path=rel_path,
                    absolute_path=file_path,
                    file_type=file_type,
                    size_bytes=file_size,
                    content=content,
                )
                files.append(repo_file)

        logger.info(
            "repository_ingested",
            name=repo_name,
            file_count=len(files),
            total_size_mb=total_size / (1024 * 1024),
            languages=list(languages),
        )

        return RepositoryInfo(
            path=repo_path,
            name=repo_name,
            files=files,
            languages=languages,
            total_size_bytes=total_size,
            file_count=len(files),
        )

    def _is_safe_path(self, base_path: str, target_path: str) -> bool:
        """Check if target path is safely within base path (no path traversal)."""
        base = os.path.abspath(base_path)
        target = os.path.abspath(target_path)
        return target.startswith(base + os.sep) or target == base

    def _detect_file_type(self, file_path: str, filename: str) -> FileType:
        """Detect the type of a file based on name and extension."""
        # Check special filenames first
        if filename in SPECIAL_FILES:
            return SPECIAL_FILES[filename]

        # Check Kubernetes manifests
        if self._is_kubernetes_file(file_path, filename):
            return FileType.KUBERNETES

        # Check extension
        ext = Path(filename).suffix.lower()
        if ext in EXTENSION_MAP:
            return EXTENSION_MAP[ext]

        return FileType.UNKNOWN

    def _is_kubernetes_file(self, file_path: str, filename: str) -> bool:
        """Check if file is a Kubernetes manifest."""
        path_lower = file_path.lower()
        if any(
            pattern in path_lower
            for pattern in ["/k8s/", "/kubernetes/", "/kube/", "/manifests/", "/helm/"]
        ):
            ext = Path(filename).suffix.lower()
            return ext in {".yaml", ".yml"}
        return False
