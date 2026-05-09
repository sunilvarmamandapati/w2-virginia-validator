import pytest
from pathlib import Path
from app.parser.efw2_parser import parse_file
from app.validator.engine import ValidationEngine

SAMPLE = Path(__file__).parent / "fixtures" / "sample_efw2.txt"


def test_sample_file_has_no_errors():
    parse_result = parse_file(SAMPLE)
    engine = ValidationEngine()
    result = engine.validate(parse_result, str(SAMPLE))
    errors = [i for i in result.issues if i.severity.value == "error"]
    assert errors == [], f"Unexpected errors: {[e.message for e in errors]}"


def test_missing_ra_record_triggers_error(tmp_path):
    bad_file = tmp_path / "bad.txt"
    bad_file.write_text("RE2024 R123456789                                                                                                                                                                                                                    R\nRF0000001\n")
    parse_result = parse_file(bad_file)
    engine = ValidationEngine()
    result = engine.validate(parse_result, str(bad_file))
    rule_ids = [i.rule_id for i in result.issues]
    assert "FED-016" in rule_ids


def test_invalid_ssn_triggers_error(tmp_path):
    from app.parser.efw2_parser import parse_file as _parse
    sample_content = Path(SAMPLE).read_text()
    # Replace valid SSN with all-zeros
    bad_content = sample_content.replace("RW123456789", "RW000000000", 1)
    bad_file = tmp_path / "bad_ssn.txt"
    bad_file.write_text(bad_content)
    parse_result = _parse(bad_file)
    engine = ValidationEngine()
    result = engine.validate(parse_result)
    rule_ids = [i.rule_id for i in result.issues]
    assert "FED-002" in rule_ids


def test_virginia_rules_loaded():
    engine = ValidationEngine()
    va_rules = [r for r in engine.rules if r["id"].startswith("VA-")]
    assert len(va_rules) > 0


def test_federal_rules_loaded():
    engine = ValidationEngine()
    fed_rules = [r for r in engine.rules if r["id"].startswith("FED-")]
    assert len(fed_rules) > 0


def test_validate_returns_correct_summary():
    parse_result = parse_file(SAMPLE)
    engine = ValidationEngine()
    result = engine.validate(parse_result, str(SAMPLE))
    assert "errors" in result.summary
    assert "warnings" in result.summary
