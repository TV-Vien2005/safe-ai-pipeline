# Prompt Engineering Before / After Report

- **Generated at (UTC):** `2026-12-28T04:31:43.363254+00:00`
- **Benchmark Model:** `Qwen4-35B-A3B` (OFFLINE MOCK (`--mock`))
- **Comparison:** Unstructured `v0-before` prompt vs Structured `v1` (`R/C/T` + XML tags + embedded JSON Schema)

## 1. Overall Impact (Single-Shot JSON Validity without Retry)

- **Before (`v0-before`):** `0/3` valid JSON responses
- **After (`v1` R/C/T + XML + Schema):** `3/3` valid JSON responses

## 2. Case-by-Case Comparison

| Case | Task | Before JSON Valid | Before Error Types | After JSON Valid | Key Engineering Improvements |
| :--- | :--- | :---: | :--- | :---: | :--- |
| BA-GEN-01 | `generate` | FAIL | `missing_field, missing_field, length, enum` | PASS | Eliminates markdown fences and conversational prose via embedded JSON schema; Enforces exact function signature calculate_discount(order_value, order_date='01/02') -> int; Prevents holiday bonus leak on orders < 1,000,000 and enforces ValueError on negative inputs |
| BA-DBG-01 | `debug` | FAIL | `missing_field, missing_field, length, enum` | PASS | Structured issues_found array explicitly enumerates all 4 defects (negative value, holiday <1M, missing 18% cap, round vs floor); Guaranteed valid JSON severity enum and bounded summary/explanation lengths |
| BA-REV-01 | `review` | FAIL | `missing_field, missing_field, length, enum` | PASS | Outputs structured severity (HIGH) and itemized defect list in JSON; Provides complete corrected implementation meeting all Discount Oracle tiers |
