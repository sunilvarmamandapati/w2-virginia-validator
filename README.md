# W2 Virginia EFW2 Validator

Validate Virginia W2 EFW2 fixed-width files with trainable JSON rules and AI-assisted rule authoring via Ollama + LangChain.

## Features
- Parses SSA EFW2 fixed-width format (RA/RE/RW/RS/RT/RF records)
- 36+ built-in federal + Virginia-specific validation rules
- Rules stored in human-readable JSON — no code changes needed to add/edit rules
- AI rule generator: describe a rule in plain English, get a JSON rule back
- FastAPI REST endpoints + Typer CLI with rich terminal output
- AI explanation of validation failures using local Ollama models (no data leaves your machine)

## Quick Start

```bash
# 1. Set up environment
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# 2. Start Ollama (separate terminal)
ollama serve
ollama pull llama3.2:3b

# 3. Validate a file
python -m app.cli validate path/to/file.txt

# 4. Start REST API
uvicorn app.main:app --reload
```

See [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) for full setup instructions including model recommendations.

## Adding New Rules

No code required. Edit `rules/virginia_validations.json` directly, or use the CLI/API:

```bash
python -m app.cli add-rule "Box 16 state wages must be non-zero for all full-time Virginia employees" --save
```

## Project Structure

```
app/
  parser/       ← EFW2 fixed-width parser
  validator/    ← Rule engine + JSON rules loader
  ai/           ← Ollama/LangChain rule generator and explainer
  models/       ← Pydantic schemas
rules/
  efw2_field_specs.json       ← Field positions (SSA 2024 spec)
  federal_validations.json    ← Federal W2 rules
  virginia_validations.json   ← Virginia-specific rules
docs/
  SETUP_GUIDE.md              ← Ollama + LangChain setup for macOS
tests/
  fixtures/sample_efw2.txt    ← Sample file for testing
```

## Virginia EFW2 Reference
- [SSA EFW2 Specifications](https://www.ssa.gov/employer/EFW2&EFW2C.htm)
- [Virginia Tax W2 Requirements](https://www.tax.virginia.gov/employer-withholding)
- Virginia Publication 770
