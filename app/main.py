from __future__ import annotations
import tempfile
from pathlib import Path
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from app.models.schemas import RuleGenerationRequest, RuleGenerationResult, ValidationResult
from app.parser.efw2_parser import parse_file
from app.validator.engine import ValidationEngine
from app.validator.rules_loader import get_rules_summary, list_rule_files

app = FastAPI(
    title="W2 Virginia EFW2 Validator",
    description="Validate Virginia W2 EFW2 fixed-width files with trainable rules",
    version="1.0.0",
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/rules", summary="List all loaded validation rules")
def list_rules(
    rule_files: list[str] = Query(default=None, description="Specific rule files to load")
):
    return get_rules_summary()


@app.post("/validate", response_model=ValidationResult, summary="Validate an EFW2 file")
async def validate_file(
    file: UploadFile = File(..., description="EFW2 fixed-width file"),
    rule_files: list[str] = Query(default=None, description="Rule files to use (default: all)"),
    include_warnings: bool = Query(default=True),
):
    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    parse_result = parse_file(tmp_path)
    if parse_result.parse_errors:
        raise HTTPException(status_code=422, detail={"parse_errors": parse_result.parse_errors})

    engine = ValidationEngine(rule_files)
    result = engine.validate(parse_result, file_path=file.filename or tmp_path)

    if not include_warnings:
        result.issues = [i for i in result.issues if i.severity.value == "error"]
        result.warning_count = 0

    Path(tmp_path).unlink(missing_ok=True)
    return result


@app.post("/validate/explain", summary="Validate and get AI explanations for issues")
async def validate_and_explain(
    file: UploadFile = File(...),
    rule_files: list[str] = Query(default=None),
):
    from app.ai.validator_chain import explain_issues

    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    parse_result = parse_file(tmp_path)
    engine = ValidationEngine(rule_files)
    result = engine.validate(parse_result, file_path=file.filename or tmp_path)
    explanation = explain_issues(result)
    Path(tmp_path).unlink(missing_ok=True)

    return {"validation": result, "ai_explanation": explanation}


@app.post("/rules/generate", response_model=RuleGenerationResult, summary="Generate a validation rule from plain English")
def generate_rule(
    request: RuleGenerationRequest,
    save: bool = Query(default=False, description="Save generated rule to the target file"),
):
    from app.ai.rule_generator import generate_rule as _generate

    try:
        return _generate(request, save=save)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/ask", summary="Ask a question about EFW2 validation")
def ask_question(question: str, context: str = ""):
    from app.ai.validator_chain import ask_validation_question
    answer = ask_validation_question(question, context)
    return {"question": question, "answer": answer}
