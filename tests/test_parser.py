import pytest
from pathlib import Path
from app.parser.efw2_parser import parse_file, get_field_value, get_field_raw, get_records_by_type

SAMPLE = Path(__file__).parent / "fixtures" / "sample_efw2.txt"


def test_parse_returns_correct_record_types():
    result = parse_file(SAMPLE)
    types = [r.record_type for r in result.records]
    assert "RA" in types
    assert "RE" in types
    assert "RW" in types
    assert "RS" in types
    assert "RT" in types
    assert "RF" in types


def test_parse_rw_employee_ssn():
    result = parse_file(SAMPLE)
    rw_records = get_records_by_type(result, "RW")
    assert len(rw_records) == 2
    ssns = [get_field_raw(r, "employee_ssn").strip() for r in rw_records]
    assert "123456789" in ssns
    assert "987654321" in ssns


def test_parse_rs_state_code():
    result = parse_file(SAMPLE)
    rs_records = get_records_by_type(result, "RS")
    for rs in rs_records:
        assert get_field_raw(rs, "state_code").strip() == "VA"


def test_parse_no_errors_on_valid_sample():
    result = parse_file(SAMPLE)
    assert result.parse_errors == []


def test_parse_line_numbers():
    result = parse_file(SAMPLE)
    assert result.records[0].line_number == 1
    assert result.total_lines > 0
