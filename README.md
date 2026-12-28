# Safe AI Coding Assistant Pipeline

Mini Project — AI Internship Program (FPT Software Nha Trang · NTU Internship 12/2026)  
**Team (3 members):** Viên (Lead), Đạt, An  
**LLM Models:** Groq Cloud — `openai/gpt-oss-120b` & `openai/gpt-oss-20b` (plus offline `--mock` mode for automated tests)

## 1. Quick Setup (`clone repo -> run code -> run tests`)

```powershell
git clone https://github.com/TV-Vien2005/safe-ai-pipeline.git
cd safe-ai-pipeline
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Fill in FPT_API_KEY and FPT_BASE_URL in .env for live LLM runs (NEVER commit .env)
```

### Run End-to-End Pipeline (1 command)
```powershell
# Offline mock mode (no API key required)
python -m src.cli --task generate --input "Viết hàm calculate_discount theo bảng chiết khấu" --model openai/gpt-oss-120b --mock --oracle

# Batch 10 Session 4 samples -> auto-generates reports/redaction_report.md + audit_log.jsonl
python -m src.cli --batch-redaction --mock

# Live mode against Groq Cloud API (requires FPT_API_KEY in .env)
python -m src.cli --task generate --input "Viết hàm calculate_discount theo bảng chiết khấu" --model openai/gpt-oss-120b --oracle
```

### Run Automated Tests (no API key required)
```powershell
pytest -v
```

### Run Web UI (Streamlit)
```powershell
streamlit run app.py
```
The Web UI calls `src.pipeline.run_pipeline` directly. Supports both offline `--mock` mode and live Groq Cloud API mode (`openai/gpt-oss-120b` & `openai/gpt-oss-20b`), preloaded **Safe / Redacted / Blocked** demo scenarios, **QA/QC Testing** view, and an **Evidence Reports** viewer for all generated Markdown reports.

Each CLI or Web UI run refreshes the generated validation and QA reports:

- `reports/json_validation_report.md`
- `reports/qa_report.md`

Pipeline runs write `reports/audit_log.jsonl` when an audit path is configured.
Direct calls to `run_pipeline()` do not regenerate the validation and QA reports.

### Run Step 6/7 Tests
```powershell
pytest -q tests/test_validator_qa.py
```

## 2. Team Ownership & Git Workflow

| Member | Branch | Scope |
|---|---|---|
| **Viên (Lead)** | `feat/vien-security-pipeline` | Steps 0, 1, 2, 8 (`docs/BACKLOG.md`, `src/guard/`, `src/redact/`, `samples/`, `src/audit/`, `src/pipeline.py`, `src/cli.py`, `tests/test_guard_redact.py`) |
| **Đạt** | `feat/dat-prompt-runner` | Steps 3, 4, 5 (`prompts/`, `src/prompt/`, `src/runner/`, `tests/test_prompt_runner.py`, Approaches comparison) |
| **An** | `feat/an-validator-qa-web` | Steps 6, 7 + Web UI (`schemas/`, `src/validator/`, `src/qa/`, `app.py`, `tests/test_validator_qa.py`, Demo scenarios) |

**Peer Review Rule:** Viên reviews Đạt → Đạt reviews An → An reviews Viên.

## 3. Architecture & Design Approaches Comparison

### 3.1 End-to-End Pipeline Flow

```mermaid
flowchart LR
    U[CLI / Streamlit Web UI] --> G[Step 1: Input Guard]
    G -->|Invalid| REJ1[Reject + Audit]
    G -->|Valid| R[Step 2: Classify & Redact]
    R -->|BLOCKED| STOP[Stop Immediately + Audit Reject]
    R -->|SAFE / REDACTED| PB[Steps 3-4: Prompt Builder R/C/T + XML]
    PB --> MR[Step 5: Model Runner openai/gpt-oss-120b / openai/gpt-oss-20b]
    MR --> JV[Step 6: JSON Schema Validator]
    JV -->|Invalid JSON & retries <= 2| RT[Build Retry Prompt] --> MR
    JV -->|Invalid & exhausted| REJ2[Reject + Audit]
    JV -->|Valid JSON| QA[Step 7: QA/QC Gate + Discount Oracle]
    QA --> AUD[Step 8: Audit Log + Accept / Fix / Reject]
```

### 3.2 Design Approaches Comparison (>= 2 Approaches)

| Area | Approach A (Chosen) | Approach B (Alternative) | Pros / Cons & Selection Rationale |
| :--- | :--- | :--- | :--- |
| **Runtime Architecture** | **Core Python Pipeline + 1-command CLI + thin Streamlit Web wrapper** | Pure Web Monolith (logic coupled to UI handlers) | Approach A guarantees reproducible `clone -> run code -> run tests` via CLI/pytest while still delivering a visual Streamlit demo (`app.py`). Pure Web is harder to test in CI. |
| **LLM Inference Backend** | **Cloud Free-Tier APIs (`Groq Cloud`: `openai/gpt-oss-120b` & `openai/gpt-oss-20b`) + `MockModelRunner`** | Local LLM via Ollama / unstable free endpoints | Groq provides ultra-low-latency OpenAI-compatible serverless inference without requiring heavy local GPU/RAM or hitting strict per-call lockouts, while `MockModelRunner` keeps `pytest` 100% deterministic offline without exposing keys. |
| **Prompt Engineering** | **Structured `R/C/T` + XML delimiters (`<role>`, `<context>`, `<task>`) + Embedded JSON Schema** | Unstructured zero-shot plain-text prompt (`v0-before`) | Structured templates prevent markdown fence leaks, enforce enum/length bounds, and cut JSON retry rate compared to naive prompts (evidenced in `reports/prompt_before_after.md`). |
| **Security Redaction** | **Local deterministic Rule/Regex Classifier (`SAFE / REDACTED / BLOCKED`)** | LLM-assisted PII detection | Rule/regex runs locally in `<1ms` with zero secret leakage before external LLM calls (`BLOCKED` stops pipeline with zero outbound API calls). |

### 3.3 Generating Dat's Benchmark Reports
```powershell
# Offline mock benchmark (no API key needed)
python -m src.runner.benchmark --mock

# Live Groq Cloud API benchmark (requires FPT_API_KEY in .env)
python -m src.runner.benchmark --live
```

## 4. Auto-Generated Evidence Reports (`reports/`)
All evidence files under `reports/` are generated directly by pipeline scripts (never hand-written):

| Report File | Contents | Command to Regenerate |
| :--- | :--- | :--- |
| `reports/redaction_report.md` | 10 Session 4 mock samples (`SAFE: 3`, `REDACTED: 4`, `BLOCKED: 3` stopped before LLM) | `python -m src.cli --batch-redaction --mock` |
| `reports/model_comparison.md` | `openai/gpt-oss-120b` vs `openai/gpt-oss-20b` across `generate`, `debug`, `review` | `python -m src.runner.benchmark --live` (or `--mock`) |
| `reports/prompt_before_after.md` | Unstructured `v0-before` vs structured `v1` (`R/C/T` + XML + JSON Schema) | `python -m src.runner.benchmark --live` (or `--mock`) |
| `reports/json_validation_report.md` | Proof of detecting all 4 required errors (`syntax`, `missing_field`, `enum`, `length`) | `python -m src.cli --task generate --input "..." --mock --oracle` |
| `reports/qa_report.md` | 100% runs labeled with `Syntax`/`Logic` status + `ACCEPT`/`FIX`/`REJECT` + Discount Oracle | `python -m src.cli --task generate --input "..." --mock --oracle` |
| `reports/audit_log.jsonl` | Per-run JSONL audit trace including 4-part AI Attribution | Updated automatically on every pipeline run |

## 5. AI Attribution

| Attribution Field | Details |
| :--- | :--- |
| **1. Tool & Models Used** | Coding & review assistants during development (Antigravity / Gemini, Claude, Codex) + runtime inference models on **Groq Cloud** (`openai/gpt-oss-120b` & `openai/gpt-oss-20b`). |
| **2. Purpose** | Accelerate initial project scaffolding, draft regex patterns, versioned R/C/T prompt templates, JSON schema validation helpers, Streamlit UI layout, and automated unit test boilerplate. |
| **3. AI-Generated Scope** | Initial skeletons for `src/models.py`, `schemas/output_schema.json`, module stubs, template structures, CSS/layout drafts for `app.py`, and runtime JSON coding outputs produced by `openai/gpt-oss-120b` / `openai/gpt-oss-20b`. |
| **4. Human Edits, Peer Review & Verification** | Team (**Viên, Đạt, An**) designed the 8-step architecture, negotiated shared contracts, verified OpenAI-compatible Groq API integration (`https://api.groq.com/openai/v1`), caught and fixed a 3-octet bug in the `10.x.y.z` CIDR/IP regex via TDD, added `pytest.ini` for clean `git clone -> pytest` execution, enforced AST sandboxing in `discount_oracle.py`, fixed Streamlit demo/Arrow issues, conducted cross-PR Peer Reviews (PR #1, #2, #3), and verified all **31/31 automated tests** plus live/CLI/Web end-to-end runs. |
