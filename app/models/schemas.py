from __future__ import annotations
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class Severity(str, Enum):
    error = "error"
    warning = "warning"
    info = "info"


class ValidationIssue(BaseModel):
    rule_id: str
    severity: Severity
    record_type: str
    record_line: int
    field: str
    value: str
    message: str


class ParsedField(BaseModel):
    name: str
    raw_value: str
    value: Any = None
    start: int
    length: int


class ParsedRecord(BaseModel):
    record_type: str
    line_number: int
    raw_line: str
    fields: dict[str, ParsedField] = Field(default_factory=dict)


class ParseResult(BaseModel):
    records: list[ParsedRecord] = Field(default_factory=list)
    parse_errors: list[str] = Field(default_factory=list)
    total_lines: int = 0


class ValidationResult(BaseModel):
    file_path: str
    is_valid: bool
    error_count: int
    warning_count: int
    issues: list[ValidationIssue] = Field(default_factory=list)
    summary: str = ""


class RuleGenerationRequest(BaseModel):
    natural_language_rule: str = Field(
        description="Plain English description of the validation rule you want to add"
    )
    record_type: str = Field(
        default="RW",
        description="EFW2 record type this rule applies to (RA, RE, RW, RS, RT, RF, FILE)"
    )
    target_file: str = Field(
        default="virginia_validations.json",
        description="Which rules file to add the new rule to"
    )


class RuleGenerationResult(BaseModel):
    generated_rule: dict
    explanation: str
    target_file: str
    was_saved: bool = False
