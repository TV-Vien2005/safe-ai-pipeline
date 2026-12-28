# Safe AI Coding Assistant Pipeline

Mini Project — AI Internship Program (FPT Software Nha Trang · NTU Internship 12/2026)  
**Team (3 members):** Viên (Lead), Đạt, An  
**LLM Models:** FPT AI Factory — `GLM-5.4` & `Qwen4-35B-A3B` (plus offline `--mock` mode for automated tests)

## 1. Quick Setup (`clone repo -> run code -> run tests`)

```powershell
git clone <REPO_URL>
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
python -m src.cli --task generate --input "Viết hàm calculate_discount theo bảng chiết khấu" --model GLM-5.4 --mock --oracle

# Live mode (requires .env)
python -m src.cli --task generate --input "Viết hàm calculate_discount theo bảng chiết khấu" --model GLM-5.4 --oracle
```

### Run Automated Tests (no API key required)
```powershell
pytest -v
```

### Run Web UI (Phase 2/3)
```powershell
streamlit run app.py
```
The UI calls `src.pipeline.run_pipeline` directly. Select a task and model, load one of the
safe/redacted/blocked demo inputs, then inspect Redact, Structured JSON, QA Gate, and Audit Log.
The current model runner returns its offline mock response.

Each pipeline run also regenerates:

- `reports/json_validation_report.md`
- `reports/qa_report.md`
- `reports/audit_log.jsonl`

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
*(To be completed by Đạt in Phase 3)*

## 4. Auto-Generated Evidence Reports (`reports/`)
All evidence files under `reports/` are generated directly by pipeline scripts (never hand-written).

## 5. AI Attribution
*(To be completed by Viên in Phase 3 — covering Tool/Model, Purpose, AI-generated scope, and Human edits/verification)*
