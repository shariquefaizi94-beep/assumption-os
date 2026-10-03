"""SQL migration parser.

Extracts:
- Table definitions
- Column constraints (UNIQUE, NOT NULL, PRIMARY KEY, FOREIGN KEY)
- Indexes
- Check constraints
"""

import re
from dataclasses import dataclass, field
from enum import Enum

import structlog

logger = structlog.get_logger()


class ConstraintType(str, Enum):
    """Types of SQL constraints."""

    PRIMARY_KEY = "primary_key"
    FOREIGN_KEY = "foreign_key"
    UNIQUE = "unique"
    NOT_NULL = "not_null"
    CHECK = "check"
    DEFAULT = "default"


@dataclass
class SQLColumn:
    """A SQL table column."""

    name: str
    data_type: str
    nullable: bool = True
    default: str | None = None
    constraints: list["SQLConstraint"] = field(default_factory=list)


@dataclass
class SQLConstraint:
    """A SQL constraint."""

    constraint_type: ConstraintType
    name: str | None = None
    columns: list[str] = field(default_factory=list)
    reference_table: str | None = None
    reference_columns: list[str] = field(default_factory=list)
    check_expression: str | None = None
    line: int | None = None


@dataclass
class SQLIndex:
    """A SQL index."""

    name: str
    table_name: str
    columns: list[str]
    unique: bool = False
    line: int | None = None


@dataclass
class SQLTable:
    """A SQL table definition."""

    name: str
    columns: list[SQLColumn] = field(default_factory=list)
    constraints: list[SQLConstraint] = field(default_factory=list)
    indexes: list[SQLIndex] = field(default_factory=list)
    line: int | None = None


@dataclass
class SQLParseResult:
    """Result of parsing SQL files."""

    file_path: str
    tables: list[SQLTable] = field(default_factory=list)
    indexes: list[SQLIndex] = field(default_factory=list)
    alterations: list[dict] = field(default_factory=list)
    parse_errors: list[str] = field(default_factory=list)


class SQLParser:
    """Parser for SQL migration/schema files.

    Uses regex-based parsing since tree-sitter SQL support is limited.
    Focuses on constraint extraction for assumption discovery.
    """

    # Patterns for SQL parsing
    CREATE_TABLE_PATTERN = re.compile(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]?(\w+)[`\"]?\s*\(",
        re.IGNORECASE,
    )

    CREATE_INDEX_PATTERN = re.compile(
        r"CREATE\s+(UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]?(\w+)[`\"]?\s+ON\s+[`\"]?(\w+)[`\"]?\s*\(([^)]+)\)",
        re.IGNORECASE,
    )

    ALTER_TABLE_PATTERN = re.compile(
        r"ALTER\s+TABLE\s+[`\"]?(\w+)[`\"]?\s+(.*?);",
        re.IGNORECASE | re.DOTALL,
    )

    ADD_CONSTRAINT_PATTERN = re.compile(
        r"ADD\s+CONSTRAINT\s+[`\"]?(\w+)[`\"]?\s+(UNIQUE|PRIMARY\s+KEY|FOREIGN\s+KEY|CHECK)\s*\(([^)]+)\)",
        re.IGNORECASE,
    )

    def parse(self, source_code: str, file_path: str = "<unknown>") -> SQLParseResult:
        """Parse SQL source code and extract schema information.

        Args:
            source_code: SQL source code
            file_path: Path to the source file

        Returns:
            SQLParseResult with extracted information
        """
        result = SQLParseResult(file_path=file_path)

        try:
            # Extract CREATE TABLE statements
            for match in self.CREATE_TABLE_PATTERN.finditer(source_code):
                body = self._extract_paren_body(source_code, match.end() - 1)
                if body is not None:
                    table = self._parse_create_table(match, body, source_code)
                    if table:
                        result.tables.append(table)

            # Extract CREATE INDEX statements
            for match in self.CREATE_INDEX_PATTERN.finditer(source_code):
                index = self._parse_create_index(match, source_code)
                if index:
                    result.indexes.append(index)
                    # Add index to corresponding table
                    for table in result.tables:
                        if table.name.lower() == index.table_name.lower():
                            table.indexes.append(index)

            # Extract ALTER TABLE statements
            for match in self.ALTER_TABLE_PATTERN.finditer(source_code):
                alteration = self._parse_alter_table(match, source_code)
                if alteration:
                    result.alterations.append(alteration)
                    # Apply alterations to existing tables
                    self._apply_alteration(result.tables, alteration)

        except Exception as e:
            logger.error("sql_parse_error", file=file_path, error=str(e))
            result.parse_errors.append(str(e))

        return result

    def _extract_paren_body(self, source_code: str, open_paren_pos: int) -> str | None:
        """Extract content between matching parentheses starting at open_paren_pos."""
        if open_paren_pos >= len(source_code) or source_code[open_paren_pos] != "(":
            return None
        depth = 0
        start = open_paren_pos + 1
        for i in range(open_paren_pos, len(source_code)):
            if source_code[i] == "(":
                depth += 1
            elif source_code[i] == ")":
                depth -= 1
                if depth == 0:
                    return source_code[start:i]
        return None

    def _parse_create_table(self, match: re.Match, body: str, source_code: str) -> SQLTable | None:
        """Parse a CREATE TABLE statement."""
        table_name = match.group(1)
        line = source_code[: match.start()].count("\n") + 1

        table = SQLTable(name=table_name, line=line)

        # Split body by commas, but handle nested parentheses
        parts = self._split_columns(body)

        for part in parts:
            part = part.strip()
            if not part:
                continue

            # Check if it's a table-level constraint
            constraint = self._parse_table_constraint(part)
            if constraint:
                table.constraints.append(constraint)
            else:
                # It's a column definition
                column = self._parse_column_definition(part)
                if column:
                    table.columns.append(column)

        return table

    def _split_columns(self, body: str) -> list[str]:
        """Split column definitions, respecting nested parentheses."""
        parts = []
        current = []
        depth = 0

        for char in body:
            if char == "(":
                depth += 1
                current.append(char)
            elif char == ")":
                depth -= 1
                current.append(char)
            elif char == "," and depth == 0:
                parts.append("".join(current))
                current = []
            else:
                current.append(char)

        if current:
            parts.append("".join(current))

        return parts

    def _parse_column_definition(self, definition: str) -> SQLColumn | None:
        """Parse a column definition."""
        # Basic pattern: column_name data_type [constraints...]
        pattern = re.compile(
            r"[`\"]?(\w+)[`\"]?\s+(\w+(?:\([^)]+\))?)\s*(.*)",
            re.IGNORECASE,
        )

        match = pattern.match(definition.strip())
        if not match:
            return None

        name = match.group(1)
        data_type = match.group(2)
        constraints_str = match.group(3) if match.group(3) else ""

        column = SQLColumn(name=name, data_type=data_type)

        # Parse inline constraints
        constraints_upper = constraints_str.upper()

        if "NOT NULL" in constraints_upper:
            column.nullable = False
            column.constraints.append(
                SQLConstraint(constraint_type=ConstraintType.NOT_NULL, columns=[name])
            )

        if "PRIMARY KEY" in constraints_upper:
            column.constraints.append(
                SQLConstraint(constraint_type=ConstraintType.PRIMARY_KEY, columns=[name])
            )

        if "UNIQUE" in constraints_upper:
            column.constraints.append(
                SQLConstraint(constraint_type=ConstraintType.UNIQUE, columns=[name])
            )

        # Check for DEFAULT
        default_match = re.search(r"DEFAULT\s+([^\s,]+)", constraints_str, re.IGNORECASE)
        if default_match:
            column.default = default_match.group(1)
            column.constraints.append(
                SQLConstraint(
                    constraint_type=ConstraintType.DEFAULT,
                    columns=[name],
                    check_expression=default_match.group(1),
                )
            )

        # Check for REFERENCES (foreign key)
        ref_match = re.search(
            r"REFERENCES\s+[`\"]?(\w+)[`\"]?\s*\(([^)]+)\)", constraints_str, re.IGNORECASE
        )
        if ref_match:
            ref_table = ref_match.group(1)
            ref_cols = [c.strip().strip("`\"") for c in ref_match.group(2).split(",")]
            column.constraints.append(
                SQLConstraint(
                    constraint_type=ConstraintType.FOREIGN_KEY,
                    columns=[name],
                    reference_table=ref_table,
                    reference_columns=ref_cols,
                )
            )

        return column

    def _parse_table_constraint(self, definition: str) -> SQLConstraint | None:
        """Parse a table-level constraint."""
        definition_upper = definition.upper().strip()

        # Named constraint
        constraint_name = None
        name_match = re.match(r"CONSTRAINT\s+[`\"]?(\w+)[`\"]?\s+", definition, re.IGNORECASE)
        if name_match:
            constraint_name = name_match.group(1)
            definition = definition[name_match.end() :]
            definition_upper = definition.upper().strip()

        # PRIMARY KEY
        if definition_upper.startswith("PRIMARY KEY"):
            cols_match = re.search(r"\(([^)]+)\)", definition)
            if cols_match:
                columns = [c.strip().strip("`\"") for c in cols_match.group(1).split(",")]
                return SQLConstraint(
                    constraint_type=ConstraintType.PRIMARY_KEY,
                    name=constraint_name,
                    columns=columns,
                )

        # UNIQUE
        if definition_upper.startswith("UNIQUE"):
            cols_match = re.search(r"\(([^)]+)\)", definition)
            if cols_match:
                columns = [c.strip().strip("`\"") for c in cols_match.group(1).split(",")]
                return SQLConstraint(
                    constraint_type=ConstraintType.UNIQUE,
                    name=constraint_name,
                    columns=columns,
                )

        # FOREIGN KEY
        if definition_upper.startswith("FOREIGN KEY"):
            fk_match = re.search(
                r"FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+[`\"]?(\w+)[`\"]?\s*\(([^)]+)\)",
                definition,
                re.IGNORECASE,
            )
            if fk_match:
                columns = [c.strip().strip("`\"") for c in fk_match.group(1).split(",")]
                ref_table = fk_match.group(2)
                ref_cols = [c.strip().strip("`\"") for c in fk_match.group(3).split(",")]
                return SQLConstraint(
                    constraint_type=ConstraintType.FOREIGN_KEY,
                    name=constraint_name,
                    columns=columns,
                    reference_table=ref_table,
                    reference_columns=ref_cols,
                )

        # CHECK
        if definition_upper.startswith("CHECK"):
            check_match = re.search(r"CHECK\s*\((.+)\)", definition, re.IGNORECASE | re.DOTALL)
            if check_match:
                return SQLConstraint(
                    constraint_type=ConstraintType.CHECK,
                    name=constraint_name,
                    check_expression=check_match.group(1).strip(),
                )

        return None

    def _parse_create_index(self, match: re.Match, source_code: str) -> SQLIndex | None:
        """Parse a CREATE INDEX statement."""
        unique = bool(match.group(1))
        index_name = match.group(2)
        table_name = match.group(3)
        columns_str = match.group(4)

        columns = [c.strip().strip("`\"") for c in columns_str.split(",")]

        line = source_code[: match.start()].count("\n") + 1

        return SQLIndex(
            name=index_name,
            table_name=table_name,
            columns=columns,
            unique=unique,
            line=line,
        )

    def _parse_alter_table(self, match: re.Match, source_code: str) -> dict | None:
        """Parse an ALTER TABLE statement."""
        table_name = match.group(1)
        alterations = match.group(2)

        line = source_code[: match.start()].count("\n") + 1

        result = {
            "table": table_name,
            "line": line,
            "constraints": [],
            "columns": [],
        }

        # Look for ADD CONSTRAINT
        for constraint_match in self.ADD_CONSTRAINT_PATTERN.finditer(alterations):
            constraint_name = constraint_match.group(1)
            constraint_type = constraint_match.group(2).upper().replace(" ", "_")
            columns = [c.strip().strip("`\"") for c in constraint_match.group(3).split(",")]

            result["constraints"].append({
                "name": constraint_name,
                "type": constraint_type,
                "columns": columns,
            })

        # Look for ADD COLUMN
        add_col_pattern = re.compile(
            r"ADD\s+(?:COLUMN\s+)?[`\"]?(\w+)[`\"]?\s+(\w+(?:\([^)]+\))?)",
            re.IGNORECASE,
        )
        for col_match in add_col_pattern.finditer(alterations):
            result["columns"].append({
                "name": col_match.group(1),
                "type": col_match.group(2),
            })

        return result if result["constraints"] or result["columns"] else None

    def _apply_alteration(self, tables: list[SQLTable], alteration: dict) -> None:
        """Apply an alteration to existing tables."""
        for table in tables:
            if table.name.lower() == alteration["table"].lower():
                for constraint_info in alteration.get("constraints", []):
                    constraint_type_str = constraint_info["type"]
                    constraint_type = ConstraintType.UNIQUE  # default
                    if "PRIMARY" in constraint_type_str:
                        constraint_type = ConstraintType.PRIMARY_KEY
                    elif "FOREIGN" in constraint_type_str:
                        constraint_type = ConstraintType.FOREIGN_KEY
                    elif "CHECK" in constraint_type_str:
                        constraint_type = ConstraintType.CHECK

                    table.constraints.append(
                        SQLConstraint(
                            constraint_type=constraint_type,
                            name=constraint_info["name"],
                            columns=constraint_info["columns"],
                            line=alteration.get("line"),
                        )
                    )
                break
