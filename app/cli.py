from __future__ import annotations
import json
import sys
from pathlib import Path
import typer
from rich.console import Console
from rich.table import Table
from rich import print as rprint

app = typer.Typer(
    name="w2-validator",
    help="Validate Virginia W2 EFW2 files and manage validation rules",
    add_completion=False,
)
console = Console()


@app.command("validate")
def validate(
    file: Path = typer.Argument(..., help="Path to EFW2 fixed-width file", exists=True),
    rules: list[str] = typer.Option(None, "--rules", "-r", help="Rule files to use (default: all)"),
    warnings: bool = typer.Option(True, "--warnings/--no-warnings", help="Show warnings"),
    output_json: bool = typer.Option(False, "--json", help="Output as JSON"),
    explain: bool = typer.Option(False, "--explain", help="Use AI to explain issues (requires Ollama)"),
):
    """Validate an EFW2 fixed-width W2 file against federal and Virginia rules."""
    from app.parser.efw2_parser import parse_file
    from app.validator.engine import ValidationEngine

    with console.status(f"Parsing {file.name}..."):
        parse_result = parse_file(file)

    if parse_result.parse_errors:
        console.print("[red]Parse errors:[/red]")
        for err in parse_result.parse_errors:
            console.print(f"  [red]✗[/red] {err}")
        raise typer.Exit(1)

    with console.status("Running validation rules..."):
        engine = ValidationEngine(rules or None)
        result = engine.validate(parse_result, file_path=str(file))

    if not warnings:
        result.issues = [i for i in result.issues if i.severity.value == "error"]

    if output_json:
        print(result.model_dump_json(indent=2))
        raise typer.Exit(0 if result.is_valid else 1)

    _print_validation_result(result)

    if explain and result.issues:
        from app.ai.validator_chain import explain_issues
        with console.status("Asking AI to explain issues..."):
            explanation = explain_issues(result)
        console.print("\n[bold cyan]AI Explanation:[/bold cyan]")
        console.print(explanation)

    raise typer.Exit(0 if result.is_valid else 1)


@app.command("rules")
def list_rules(
    file: str = typer.Option(None, "--file", "-f", help="Filter by specific rules file"),
):
    """List all validation rules and their counts."""
    from app.validator.rules_loader import get_rules_summary, load_rules

    summary = get_rules_summary()
    table = Table(title="Validation Rules Summary")
    table.add_column("File", style="cyan")
    table.add_column("Total", justify="right")
    table.add_column("Errors", justify="right", style="red")
    table.add_column("Warnings", justify="right", style="yellow")
    table.add_column("Description")

    for fname, info in summary.items():
        if file and file not in fname:
            continue
        table.add_row(
            fname,
            str(info["total"]),
            str(info["errors"]),
            str(info["warnings"]),
            info["description"][:60],
        )
    console.print(table)

    if file:
        rules = load_rules([file])
        detail_table = Table(title=f"Rules in {file}")
        detail_table.add_column("ID", style="cyan")
        detail_table.add_column("Severity", style="bold")
        detail_table.add_column("Record")
        detail_table.add_column("Field")
        detail_table.add_column("Name")
        for rule in rules:
            sev_style = "red" if rule["severity"] == "error" else "yellow"
            detail_table.add_row(
                rule["id"],
                f"[{sev_style}]{rule['severity']}[/{sev_style}]",
                rule.get("record", "-"),
                rule.get("field", "-"),
                rule.get("name", ""),
            )
        console.print(detail_table)


@app.command("add-rule")
def add_rule(
    description: str = typer.Argument(..., help="Plain English description of the new rule"),
    record: str = typer.Option("RW", "--record", "-rec", help="EFW2 record type"),
    target: str = typer.Option("virginia_validations.json", "--target", "-t", help="Target rules file"),
    save: bool = typer.Option(False, "--save/--preview", help="Save rule to file or just preview"),
):
    """Generate a new validation rule from a plain English description using AI."""
    from app.models.schemas import RuleGenerationRequest
    from app.ai.rule_generator import generate_rule

    with console.status("Generating rule with AI..."):
        request = RuleGenerationRequest(
            natural_language_rule=description,
            record_type=record,
            target_file=target,
        )
        result = generate_rule(request, save=save)

    console.print("\n[bold green]Generated Rule:[/bold green]")
    console.print(json.dumps(result.generated_rule, indent=2))
    console.print(f"\n[cyan]{result.explanation}[/cyan]")

    if save:
        console.print(f"[green]✓ Saved to {result.target_file}[/green]")
    else:
        console.print("[yellow]Run with --save to add this rule to the file[/yellow]")


@app.command("ask")
def ask(
    question: str = typer.Argument(..., help="Question about EFW2 or Virginia W2 validation"),
):
    """Ask a question about EFW2 validation (uses Ollama)."""
    from app.ai.validator_chain import ask_validation_question
    with console.status("Thinking..."):
        answer = ask_validation_question(question)
    console.print(f"\n[bold]Q:[/bold] {question}")
    console.print(f"\n[bold cyan]A:[/bold cyan] {answer}")


def _print_validation_result(result) -> None:
    status = "[green]✓ VALID[/green]" if result.is_valid else "[red]✗ INVALID[/red]"
    console.print(f"\nResult: {status}")
    console.print(f"[dim]{result.summary}[/dim]\n")

    if not result.issues:
        console.print("[green]No issues found.[/green]")
        return

    table = Table(title="Validation Issues")
    table.add_column("Rule", style="cyan", no_wrap=True)
    table.add_column("Sev", width=7)
    table.add_column("Record", width=6)
    table.add_column("Line", justify="right", width=5)
    table.add_column("Field")
    table.add_column("Message")

    for issue in result.issues:
        sev_style = "red" if issue.severity.value == "error" else "yellow"
        table.add_row(
            issue.rule_id,
            f"[{sev_style}]{issue.severity.value}[/{sev_style}]",
            issue.record_type,
            str(issue.record_line),
            issue.field,
            issue.message,
        )

    console.print(table)


if __name__ == "__main__":
    app()
