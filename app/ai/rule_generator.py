from __future__ import annotations
import json
import os
from pathlib import Path
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage
from app.models.schemas import RuleGenerationRequest, RuleGenerationResult
from app.validator.rules_loader import save_rule, load_rules

RULES_DIR = Path(__file__).parent.parent.parent / "rules"

_SYSTEM_PROMPT = """\
You are an expert in W2 tax form validation and the SSA EFW2 fixed-width file format.
Your job is to convert plain English validation rules into structured JSON rule objects.

EFW2 Record Types: RA (Submitter), RE (Employer), RW (Employee Wage), RS (State Wage), RT (Total), RF (Final), FILE (whole-file checks)

Supported condition types and their params:
- equals: {"expected_value": "X"}
- not_blank: {}
- regex: {"pattern": "regex_string"}
- value_in: {"allowed_values": ["A", "B"]}
- not_in: {"disallowed_values": ["X"]}
- max_length: {"max_length": N}
- money_gte: {"min_value": N}  (N is in cents)
- money_lte: {"max_value": N}  (N is in cents)
- money_lte_field: {"compare_field": "field_name"}
- money_is_percentage: {"source_field": "field_name", "percentage": 6.2, "tolerance_dollars": 1.0}
- money_lte_percentage: {"source_field": "field_name", "max_percentage": 5.75}
- not_blank_when_other_nonzero: {"trigger_field": "field_name"}
- year_range: {"min_year": 2020, "max_year_offset": 0}

Money fields in EFW2 store cents as integers (e.g., $1,234.56 = 123456).

Common RW record fields: wages_tips_other, federal_income_tax, ss_wages, ss_tax_withheld,
medicare_wages, medicare_tax, employee_ssn, employee_first_name, employee_last_name,
statutory_employee, retirement_plan, third_party_sick_pay

Common RS record fields: state_code, state_wages, state_income_tax, local_wages,
local_income_tax, locality_name, state_employer_id, employee_ssn

Common RE record fields: employer_ein, tax_year, employment_code

Respond ONLY with valid JSON matching this exact structure:
{
  "id": "UNIQUE-ID",
  "name": "Short Rule Name",
  "description": "One sentence description of what this rule checks",
  "record": "RW",
  "field": "field_name",
  "condition": "condition_type",
  "params": {},
  "severity": "error",
  "message": "Human-readable message shown when this rule fails (use {value} for the actual field value)"
}
"""


def _build_ollama_client() -> ChatOllama:
    model = os.getenv("OLLAMA_MODEL", "llama3.2")
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    return ChatOllama(model=model, base_url=base_url, temperature=0)


def _next_rule_id(target_file: str) -> str:
    """Generate the next available rule ID based on existing rules in the target file."""
    try:
        existing = load_rules([target_file])
        prefix = "VA" if "virginia" in target_file else "FED"
        existing_nums = []
        for rule in existing:
            rid = rule.get("id", "")
            if rid.startswith(prefix + "-"):
                try:
                    existing_nums.append(int(rid.split("-")[1]))
                except (IndexError, ValueError):
                    pass
        next_num = max(existing_nums, default=0) + 1
        return f"{prefix}-{next_num:03d}"
    except Exception:
        return "CUSTOM-001"


def generate_rule(request: RuleGenerationRequest, save: bool = False) -> RuleGenerationResult:
    """Convert a plain-English rule description into a JSON rule object using Ollama."""
    client = _build_ollama_client()

    next_id = _next_rule_id(request.target_file)
    user_prompt = (
        f"Convert this validation rule to JSON. Use rule ID '{next_id}'.\n"
        f"Record type: {request.record_type}\n"
        f"Rule description: {request.natural_language_rule}"
    )

    messages = [
        SystemMessage(content=_SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]

    response = client.invoke(messages)
    raw_output = response.content.strip()

    # Extract JSON from the response (handles markdown code blocks)
    json_str = raw_output
    if "```json" in raw_output:
        json_str = raw_output.split("```json")[1].split("```")[0].strip()
    elif "```" in raw_output:
        json_str = raw_output.split("```")[1].split("```")[0].strip()

    generated_rule = json.loads(json_str)

    was_saved = False
    if save:
        save_rule(generated_rule, request.target_file)
        was_saved = True

    return RuleGenerationResult(
        generated_rule=generated_rule,
        explanation=f"Generated rule '{generated_rule.get('id')}' for {request.record_type} record, field '{generated_rule.get('field')}'",
        target_file=request.target_file,
        was_saved=was_saved,
    )
