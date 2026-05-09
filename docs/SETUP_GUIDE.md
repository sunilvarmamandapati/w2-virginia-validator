# Setup Guide — Ollama + LangChain on macOS

## Prerequisites
- macOS 13+ (Apple Silicon or Intel)
- Python 3.11+
- Homebrew (`/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"`)

---

## 1. Install Ollama

```bash
brew install ollama
```

Or download directly from https://ollama.com/download/mac

Verify the install:
```bash
ollama --version
```

---

## 2. Start Ollama Service

```bash
ollama serve
```

Keep this running in a terminal tab, or register it as a background service:
```bash
brew services start ollama
```

Ollama listens on `http://localhost:11434` by default.

---

## 3. Pull a Model

### Option A — Fast & Lightweight (Recommended for development)
**llama3.2:3b** (~2GB RAM, very fast responses)
```bash
ollama pull llama3.2:3b
```

### Option B — More Capable (Better rule generation quality)
**llama3.1:8b** (~5GB RAM, slower but more accurate)
```bash
ollama pull llama3.1:8b
```

### Option C — Best Quality (Recommended for production rule generation)
**mistral:7b** (~4GB RAM, strong reasoning for structured JSON output)
```bash
ollama pull mistral:7b
```

> **Recommendation for this project:**
> - Day-to-day validation + quick questions: `llama3.2:3b`
> - Generating new validation rules from plain English: `mistral:7b` or `llama3.1:8b`

Test that the model works:
```bash
ollama run llama3.2:3b "What is Box 1 on a W2 form?"
```

---

## 4. Set Up Python Environment

```bash
cd ~/w2-virginia-validator

# Create virtual environment
python3 -m venv .venv

# Activate it
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

---

## 5. Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env`:
```dotenv
# Ollama settings
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b        # change to llama3.1:8b or mistral:7b for better rule generation

# API settings
API_HOST=0.0.0.0
API_PORT=8000
```

---

## 6. Run the Validator

### CLI Usage

```bash
# Validate a file
python -m app.cli validate path/to/your/w2file.txt

# Validate with AI explanation of issues
python -m app.cli validate path/to/your/w2file.txt --explain

# List all loaded rules
python -m app.cli rules

# Add a new rule from plain English
python -m app.cli add-rule "Box 16 state wages must be present for all Virginia employees" --save

# Ask a question about EFW2
python -m app.cli ask "What is the 2024 Social Security wage base?"
```

### REST API

```bash
# Start the API server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open API docs: http://localhost:8000/docs

```bash
# Validate a file via API
curl -X POST http://localhost:8000/validate \
  -F "file=@path/to/your/w2file.txt"

# Generate a new rule
curl -X POST http://localhost:8000/rules/generate \
  -H "Content-Type: application/json" \
  -d '{"natural_language_rule": "SS wages must not exceed the 2024 wage base of $168,600", "record_type": "RW"}'

# Generate and save a rule
curl -X POST "http://localhost:8000/rules/generate?save=true" \
  -H "Content-Type: application/json" \
  -d '{"natural_language_rule": "Virginia locality name must not contain special characters"}'
```

---

## 7. Run Tests

```bash
pytest tests/ -v
```

---

## 8. Adding New Validation Rules (No Code Required)

### Option 1: Edit JSON directly
Open `rules/virginia_validations.json` or `rules/federal_validations.json`.
Copy an existing rule block, give it a new unique `id`, and adjust the fields.

### Option 2: Plain English via CLI
```bash
python -m app.cli add-rule "State income tax must be non-zero when state wages exceed $3,000" \
  --record RS \
  --target virginia_validations.json \
  --save
```

### Option 3: REST API
```bash
curl -X POST "http://localhost:8000/rules/generate?save=true" \
  -H "Content-Type: application/json" \
  -d '{
    "natural_language_rule": "State income tax must be non-zero when state wages exceed $3,000",
    "record_type": "RS",
    "target_file": "virginia_validations.json"
  }'
```

---

## 9. Switching Models

Edit `.env` and change `OLLAMA_MODEL`:

| Model | RAM | Best for |
|-------|-----|----------|
| `llama3.2:3b` | ~2GB | Fast validation Q&A |
| `llama3.1:8b` | ~5GB | Better rule generation |
| `mistral:7b`  | ~4GB | Structured JSON output (best for rule gen) |
| `deepseek-r1:8b` | ~5GB | Complex reasoning about tax rules |

Pull a new model:
```bash
ollama pull mistral:7b
```

Then update `.env`:
```dotenv
OLLAMA_MODEL=mistral:7b
```

---

## 10. Troubleshooting

| Problem | Fix |
|---------|-----|
| `Connection refused localhost:11434` | Run `ollama serve` or `brew services start ollama` |
| `Model not found` | Run `ollama pull <model-name>` |
| Slow rule generation | Switch to `llama3.2:3b` or reduce input size |
| `ImportError: langchain_ollama` | Run `pip install -r requirements.txt` inside `.venv` |
| JSON parse error from AI | Try `mistral:7b` — it produces more structured output |

---

## Architecture Overview

```
EFW2 File (.txt)
     │
     ▼
efw2_parser.py          ← Fixed-width parser using field specs from JSON
     │
     ▼
ValidationEngine         ← Loads rules from JSON files, evaluates conditions
     │
     ├─── federal_validations.json    ← Federal W2 rules (editable)
     └─── virginia_validations.json   ← Virginia-specific rules (editable)
     │
     ▼
ValidationResult         ← Errors/warnings with rule IDs and line numbers
     │
     ├── CLI (cli.py)                 ← Typer CLI with rich output
     ├── REST API (main.py)           ← FastAPI endpoints
     └── AI Explainer (validator_chain.py) ← Ollama/LangChain explanations
```
