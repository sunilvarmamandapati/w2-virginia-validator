from __future__ import annotations
import json
from pathlib import Path

RULES_DIR = Path(__file__).parent.parent.parent / "rules"


def load_rules(rule_files: list[str] | None = None) -> list[dict]:
    """Load validation rules from one or more JSON files in the rules directory."""
    if rule_files is None:
        rule_files = ["federal_validations.json", "virginia_validations.json"]

    all_rules: list[dict] = []
    for filename in rule_files:
        path = RULES_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Rules file not found: {path}")
        with open(path) as f:
            data = json.load(f)
        rules = data.get("rules", [])
        for rule in rules:
            rule["_source_file"] = filename
        all_rules.extend(rules)

    return all_rules


def save_rule(rule: dict, target_file: str) -> None:
    """Append a new rule to the specified rules file."""
    path = RULES_DIR / target_file
    if not path.exists():
        raise FileNotFoundError(f"Target rules file not found: {path}")

    with open(path) as f:
        data = json.load(f)

    existing_ids = {r["id"] for r in data.get("rules", [])}
    if rule["id"] in existing_ids:
        raise ValueError(f"Rule ID '{rule['id']}' already exists in {target_file}")

    data.setdefault("rules", []).append(rule)

    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def list_rule_files() -> list[str]:
    return [p.name for p in RULES_DIR.glob("*_validations.json")]


def get_rules_summary() -> dict:
    summary = {}
    for filename in list_rule_files():
        path = RULES_DIR / filename
        with open(path) as f:
            data = json.load(f)
        rules = data.get("rules", [])
        summary[filename] = {
            "total": len(rules),
            "errors": sum(1 for r in rules if r.get("severity") == "error"),
            "warnings": sum(1 for r in rules if r.get("severity") == "warning"),
            "description": data.get("_description", ""),
        }
    return summary
