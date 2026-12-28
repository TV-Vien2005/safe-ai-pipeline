# Prompt Engineering Before / After Report

- **Generated at (UTC):** `2026-12-28T09:34:22.032011+00:00`
- **Benchmark Model:** `openai/gpt-oss-20b` (LIVE Groq OpenAI-Compatible API (`--live`, endpoint `https://api.groq.com/openai/v1`))
- **Comparison:** Unstructured `v0-before` prompt vs Structured `v1` (`R/C/T` + XML tags + embedded JSON Schema)

## 1. Overall Impact (Single-Shot JSON Validity without Retry)

- **Before (`v0-before`):** `0/3` valid JSON responses
- **After (`v1` R/C/T + XML + Schema):** `3/3` valid JSON responses

## 2. Case-by-Case Comparison

| Case | Task | Before JSON Valid | Before Error Types | After JSON Valid | Key Engineering Improvements |
| :--- | :--- | :---: | :--- | :---: | :--- |
| BA-GEN-01 | `generate` | FAIL | `syntax` | PASS | Eliminates markdown fences and conversational prose via embedded JSON schema; Enforces exact function signature calculate_discount(order_value, order_date='01/02') -> int; Prevents holiday bonus leak on orders < 1,000,000 and enforces ValueError on negative inputs |
| BA-DBG-01 | `debug` | FAIL | `syntax` | PASS | Structured issues_found array explicitly enumerates all 4 defects (negative value, holiday <1M, missing 18% cap, round vs floor); Guaranteed valid JSON severity enum and bounded summary/explanation lengths |
| BA-REV-01 | `review` | FAIL | `syntax` | PASS | Outputs structured severity (HIGH) and itemized defect list in JSON; Provides complete corrected implementation meeting all Discount Oracle tiers |
