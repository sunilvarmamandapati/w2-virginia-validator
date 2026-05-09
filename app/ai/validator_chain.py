from __future__ import annotations
import os
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage
from app.models.schemas import ValidationResult

_EXPLAIN_SYSTEM = """\
You are a W2 tax compliance expert. Given a list of validation issues found in an EFW2 file,
provide a clear, concise explanation of what each problem means and what action the filer should take.
Be specific, reference box numbers and field names, and keep explanations under 2 sentences each.
Format your response as a numbered list.
"""


def _build_client() -> ChatOllama:
    model = os.getenv("OLLAMA_MODEL", "llama3.2")
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    return ChatOllama(model=model, base_url=base_url, temperature=0)


def explain_issues(validation_result: ValidationResult) -> str:
    """Use Ollama to explain validation issues in plain English."""
    if not validation_result.issues:
        return "No validation issues found — the file appears to be valid."

    client = _build_client()

    issues_text = "\n".join(
        f"[{i.severity.upper()}] Rule {i.rule_id} | Record {i.record_type} line {i.record_line} | "
        f"Field: {i.field} | Value: {i.value} | {i.message}"
        for i in validation_result.issues[:20]  # cap to avoid context overflow
    )

    prompt = (
        f"The following validation issues were found in a Virginia W2 EFW2 file:\n\n"
        f"{issues_text}\n\n"
        f"Please explain each issue and what the filer should do to fix it."
    )

    response = client.invoke([
        SystemMessage(content=_EXPLAIN_SYSTEM),
        HumanMessage(content=prompt),
    ])
    return response.content.strip()


def ask_validation_question(question: str, context: str = "") -> str:
    """Answer a free-form question about EFW2 validation using Ollama."""
    client = _build_client()
    system = (
        "You are an expert in SSA EFW2 W2 electronic filing format and Virginia state tax withholding. "
        "Answer questions accurately and concisely. If unsure, say so."
    )
    full_question = f"{question}\n\nContext:\n{context}" if context else question
    response = client.invoke([
        SystemMessage(content=system),
        HumanMessage(content=full_question),
    ])
    return response.content.strip()
