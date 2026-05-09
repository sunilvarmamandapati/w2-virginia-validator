from __future__ import annotations
import re
from datetime import datetime
from app.models.schemas import Severity, ValidationIssue, ValidationResult
from app.parser.efw2_parser import (
    ParseResult,
    get_field_value,
    get_field_raw,
    get_records_by_type,
)
from app.validator.rules_loader import load_rules


def _money_to_dollars(cents: int | None) -> float:
    if cents is None:
        return 0.0
    return cents / 100.0


def _fmt_money(cents: int | None) -> str:
    return f"${_money_to_dollars(cents):,.2f}"


class ValidationEngine:
    def __init__(self, rule_files: list[str] | None = None):
        self.rules = load_rules(rule_files)

    def validate(self, parse_result: ParseResult, file_path: str = "") -> ValidationResult:
        issues: list[ValidationIssue] = []
        issues.extend(self._run_file_level_rules(parse_result))
        issues.extend(self._run_record_level_rules(parse_result))

        errors = sum(1 for i in issues if i.severity == Severity.error)
        warnings = sum(1 for i in issues if i.severity == Severity.warning)

        return ValidationResult(
            file_path=file_path,
            is_valid=errors == 0,
            error_count=errors,
            warning_count=warnings,
            issues=issues,
            summary=f"{errors} errors, {warnings} warnings across {parse_result.total_lines} records",
        )

    def _run_file_level_rules(self, parse_result: ParseResult) -> list[ValidationIssue]:
        issues = []
        file_rules = [r for r in self.rules if r.get("record") == "FILE"]

        for rule in file_rules:
            condition = rule.get("condition")
            severity = Severity(rule.get("severity", "error"))

            if condition == "file_starts_with":
                expected = rule["params"]["expected_identifier"]
                if not parse_result.records or parse_result.records[0].record_type != expected:
                    actual = parse_result.records[0].record_type if parse_result.records else "empty"
                    issues.append(ValidationIssue(
                        rule_id=rule["id"], severity=severity,
                        record_type="FILE", record_line=1,
                        field="first_record", value=actual,
                        message=rule["message"],
                    ))

            elif condition == "file_ends_with":
                expected = rule["params"]["expected_identifier"]
                if not parse_result.records or parse_result.records[-1].record_type != expected:
                    actual = parse_result.records[-1].record_type if parse_result.records else "empty"
                    issues.append(ValidationIssue(
                        rule_id=rule["id"], severity=severity,
                        record_type="FILE", record_line=parse_result.total_lines,
                        field="last_record", value=actual,
                        message=rule["message"],
                    ))

            elif condition == "every_rw_has_va_rs":
                rw_ssns = {
                    get_field_raw(r, "employee_ssn").strip()
                    for r in get_records_by_type(parse_result, "RW")
                }
                rs_ssns = {
                    get_field_raw(r, "employee_ssn").strip()
                    for r in get_records_by_type(parse_result, "RS")
                    if get_field_raw(r, "state_code").strip() == "VA"
                }
                for ssn in rw_ssns - rs_ssns:
                    issues.append(ValidationIssue(
                        rule_id=rule["id"], severity=severity,
                        record_type="FILE", record_line=0,
                        field="rs_coverage", value=ssn,
                        message=rule["message"].replace("{ssn}", ssn),
                    ))

            elif condition == "matches_record_count":
                count_type = rule["params"]["count_record_type"]
                rt_records = get_records_by_type(parse_result, "RT")
                actual_count = len(get_records_by_type(parse_result, count_type))
                for rt in rt_records:
                    stated_count = get_field_value(rt, "number_of_rw_records")
                    if isinstance(stated_count, int) and stated_count != actual_count:
                        msg = rule["message"].replace("{value}", str(stated_count)).replace("{actual_count}", str(actual_count))
                        issues.append(ValidationIssue(
                            rule_id=rule["id"], severity=severity,
                            record_type="RT", record_line=rt.line_number,
                            field="number_of_rw_records", value=str(stated_count),
                            message=msg,
                        ))

        return issues

    def _run_record_level_rules(self, parse_result: ParseResult) -> list[ValidationIssue]:
        issues = []
        record_rules = [r for r in self.rules if r.get("record") not in ("FILE", "*")]
        wildcard_rules = [r for r in self.rules if r.get("record") == "*"]

        for record in parse_result.records:
            applicable = wildcard_rules + [r for r in record_rules if r.get("record") == record.record_type]
            for rule in applicable:
                issue = self._evaluate_rule(rule, record, parse_result)
                if issue:
                    issues.append(issue)

        return issues

    def _evaluate_rule(self, rule: dict, record, parse_result: ParseResult) -> ValidationIssue | None:
        field_name = rule.get("field", "")
        condition = rule.get("condition", "")
        params = rule.get("params", {})
        severity = Severity(rule.get("severity", "error"))

        raw_value = get_field_raw(record, field_name)
        parsed_value = get_field_value(record, field_name)
        str_value = str(parsed_value).strip() if parsed_value is not None else ""

        def make_issue(msg: str) -> ValidationIssue:
            return ValidationIssue(
                rule_id=rule["id"], severity=severity,
                record_type=record.record_type, record_line=record.line_number,
                field=field_name, value=raw_value.strip(),
                message=msg.replace("{value}", str_value),
            )

        match condition:
            case "equals":
                if str_value != params["expected_value"]:
                    return make_issue(rule["message"])

            case "not_blank":
                if not str_value:
                    return make_issue(rule["message"])

            case "regex":
                if not re.match(params["pattern"], str_value):
                    return make_issue(rule["message"])

            case "value_in":
                if str_value not in params["allowed_values"]:
                    return make_issue(rule["message"])

            case "value_in_or_blank":
                if str_value and str_value.upper() not in [v.upper() for v in params["allowed_values"]]:
                    return make_issue(rule["message"])

            case "not_in":
                if str_value in params["disallowed_values"]:
                    return make_issue(rule["message"])

            case "max_length":
                if len(str_value) > params["max_length"]:
                    return make_issue(rule["message"])

            case "money_gte":
                if isinstance(parsed_value, int) and parsed_value < params["min_value"]:
                    return make_issue(rule["message"])

            case "money_lte":
                if isinstance(parsed_value, int) and parsed_value > params["max_value"]:
                    return make_issue(rule["message"])

            case "money_lte_field":
                compare_name = params["compare_field"]
                compare_val = get_field_value(record, compare_name)
                if isinstance(parsed_value, int) and isinstance(compare_val, int):
                    if parsed_value > compare_val:
                        msg = rule["message"].replace("{value}", _fmt_money(parsed_value)).replace("{compare_value}", _fmt_money(compare_val))
                        return ValidationIssue(
                            rule_id=rule["id"], severity=severity,
                            record_type=record.record_type, record_line=record.line_number,
                            field=field_name, value=_fmt_money(parsed_value),
                            message=msg,
                        )

            case "money_gte_field_when_nonzero":
                compare_name = params["compare_field"]
                compare_val = get_field_value(record, compare_name)
                if isinstance(parsed_value, int) and isinstance(compare_val, int):
                    if parsed_value > 0 and compare_val > 0 and parsed_value < compare_val:
                        msg = rule["message"].replace("{value}", _fmt_money(parsed_value)).replace("{compare_value}", _fmt_money(compare_val))
                        return ValidationIssue(
                            rule_id=rule["id"], severity=severity,
                            record_type=record.record_type, record_line=record.line_number,
                            field=field_name, value=_fmt_money(parsed_value),
                            message=msg,
                        )

            case "money_is_percentage":
                source_name = params["source_field"]
                source_val = get_field_value(record, source_name)
                pct = params["percentage"]
                tolerance = int(params.get("tolerance_dollars", 1.00) * 100)
                if isinstance(parsed_value, int) and isinstance(source_val, int) and source_val > 0:
                    expected = int(source_val * pct / 100)
                    if abs(parsed_value - expected) > tolerance:
                        msg = rule["message"].replace("{value}", _fmt_money(parsed_value)).replace("{compare_value}", _fmt_money(source_val))
                        return ValidationIssue(
                            rule_id=rule["id"], severity=severity,
                            record_type=record.record_type, record_line=record.line_number,
                            field=field_name, value=_fmt_money(parsed_value),
                            message=msg,
                        )

            case "money_lte_percentage":
                source_name = params["source_field"]
                source_val = get_field_value(record, source_name)
                max_pct = params["max_percentage"]
                if isinstance(parsed_value, int) and isinstance(source_val, int) and source_val > 0:
                    max_allowed = int(source_val * max_pct / 100)
                    if parsed_value > max_allowed:
                        msg = rule["message"].replace("{value}", _fmt_money(parsed_value)).replace("{compare_value}", _fmt_money(source_val))
                        return ValidationIssue(
                            rule_id=rule["id"], severity=severity,
                            record_type=record.record_type, record_line=record.line_number,
                            field=field_name, value=_fmt_money(parsed_value),
                            message=msg,
                        )

            case "money_min_percentage_when_source_nonzero":
                source_name = params["source_field"]
                source_val = get_field_value(record, source_name)
                min_pct = params["min_percentage"]
                min_source = params.get("min_source_amount", 0)
                if isinstance(parsed_value, int) and isinstance(source_val, int):
                    if source_val > min_source and parsed_value > 0:
                        min_expected = int(source_val * min_pct / 100)
                        if parsed_value < min_expected:
                            msg = rule["message"].replace("{value}", _fmt_money(parsed_value)).replace("{compare_value}", _fmt_money(source_val))
                            return ValidationIssue(
                                rule_id=rule["id"], severity=severity,
                                record_type=record.record_type, record_line=record.line_number,
                                field=field_name, value=_fmt_money(parsed_value),
                                message=msg,
                            )

            case "not_blank_when_other_nonzero":
                trigger_name = params["trigger_field"]
                trigger_val = get_field_value(record, trigger_name)
                if isinstance(trigger_val, int) and trigger_val > 0 and not str_value:
                    return make_issue(rule["message"])

            case "year_range":
                min_year = params.get("min_year", 2000)
                max_year = datetime.now().year + params.get("max_year_offset", 0)
                try:
                    year = int(str_value)
                    if not (min_year <= year <= max_year):
                        return make_issue(rule["message"])
                except ValueError:
                    return make_issue(rule["message"])

            case "matches_rw_field":
                # Cross-record: find matching RW record by SSN
                rw_field = params["rw_field"]
                rs_ssn = str_value
                matching_rw = next(
                    (r for r in get_records_by_type(parse_result, "RW")
                     if get_field_raw(r, "employee_ssn").strip() == rs_ssn),
                    None,
                )
                if matching_rw is None:
                    return make_issue(f"No matching RW record found for SSN {rs_ssn}")
                rw_val = get_field_raw(matching_rw, rw_field).strip()
                if rs_ssn != rw_val:
                    return make_issue(rule["message"].replace("{value}", rs_ssn))

            case "cross_record_money_range":
                rw_field = params["rw_field"]
                max_excess_pct = params["max_excess_percentage"]
                rs_ssn = get_field_raw(record, "employee_ssn").strip()
                matching_rw = next(
                    (r for r in get_records_by_type(parse_result, "RW")
                     if get_field_raw(r, "employee_ssn").strip() == rs_ssn),
                    None,
                )
                if matching_rw and isinstance(parsed_value, int):
                    fed_wages = get_field_value(matching_rw, rw_field)
                    if isinstance(fed_wages, int) and fed_wages > 0:
                        max_allowed = int(fed_wages * (1 + max_excess_pct / 100))
                        if parsed_value > max_allowed:
                            msg = rule["message"].replace("{value}", _fmt_money(parsed_value)).replace("{compare_value}", _fmt_money(fed_wages))
                            return ValidationIssue(
                                rule_id=rule["id"], severity=severity,
                                record_type=record.record_type, record_line=record.line_number,
                                field=field_name, value=_fmt_money(parsed_value),
                                message=msg,
                            )

        return None
