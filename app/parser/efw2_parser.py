from __future__ import annotations
import json
from pathlib import Path
from app.models.schemas import ParsedField, ParsedRecord, ParseResult

SPECS_PATH = Path(__file__).parent.parent.parent / "rules" / "efw2_field_specs.json"


def _load_specs() -> dict:
    with open(SPECS_PATH) as f:
        return json.load(f)


def _parse_money(raw: str) -> int | None:
    """EFW2 money fields are stored as cents with no decimal point (right-justified, zero-padded)."""
    stripped = raw.strip()
    if not stripped:
        return None
    try:
        return int(stripped)
    except ValueError:
        return None


def _parse_field(raw_line: str, field_spec: dict) -> ParsedField:
    start = field_spec["start"] - 1  # convert to 0-indexed
    length = field_spec["length"]
    raw_value = raw_line[start : start + length] if len(raw_line) >= start + length else ""

    parsed_value: object
    match field_spec.get("type"):
        case "money":
            parsed_value = _parse_money(raw_value)
        case "numeric":
            stripped = raw_value.strip()
            parsed_value = int(stripped) if stripped.isdigit() else stripped
        case _:
            parsed_value = raw_value.strip()

    return ParsedField(
        name=field_spec["name"],
        raw_value=raw_value,
        value=parsed_value,
        start=field_spec["start"],
        length=length,
    )


def parse_file(file_path: str | Path) -> ParseResult:
    specs = _load_specs()
    record_specs = specs["records"]
    result = ParseResult()

    lines = Path(file_path).read_text(encoding="latin-1").splitlines()
    result.total_lines = len(lines)

    for line_num, line in enumerate(lines, start=1):
        if not line.strip():
            continue

        record_id = line[:2]
        if record_id not in record_specs:
            result.parse_errors.append(
                f"Line {line_num}: Unknown record type '{record_id}'"
            )
            continue

        fields_spec = record_specs[record_id]["fields"]
        parsed_record = ParsedRecord(
            record_type=record_id,
            line_number=line_num,
            raw_line=line,
        )

        for field_spec in fields_spec:
            parsed_field = _parse_field(line, field_spec)
            parsed_record.fields[field_spec["name"]] = parsed_field

        result.records.append(parsed_record)

    return result


def get_records_by_type(parse_result: ParseResult, record_type: str) -> list[ParsedRecord]:
    return [r for r in parse_result.records if r.record_type == record_type]


def get_field_value(record: ParsedRecord, field_name: str) -> object:
    field = record.fields.get(field_name)
    return field.value if field else None


def get_field_raw(record: ParsedRecord, field_name: str) -> str:
    field = record.fields.get(field_name)
    return field.raw_value if field else ""
