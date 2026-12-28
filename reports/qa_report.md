# QA/QC Gate Report

Generated: 2026-12-28T10:00:33.697598+00:00

Every case records both Syntax and Logic status (Logic is NOT_RUN when no logic oracle applies).

| Case | Syntax | Logic | Error label | Decision | Reason |
| --- | --- | --- | --- | --- | --- |
| Malformed JSON | FAIL | NOT_RUN | SYNTAX | REJECT | Output failed JSON schema validation after bounded retries. |
| Invalid Python syntax | FAIL | NOT_RUN | SYNTAX | FIX | Generated Python has a syntax error at line 1: invalid syntax |
| Discount logic failure | PASS | FAIL | LOGIC | FIX | Discount Test Oracle detected business logic failures. |
| All discount cases pass | PASS | PASS | NONE | ACCEPT | Passed JSON schema and Python syntax validation and Discount Oracle. |
| Valid non-discount output | PASS | NOT_RUN | NONE | ACCEPT | Passed JSON schema and Python syntax validation. |

## Demo scenarios

- **safe**: ordinary coding request (Discount Use Case); the pipeline proceeds without redaction.
- **redacted**: a request containing PII or internal infrastructure (e.g., email, phone, private IP); sensitive tokens are replaced with `<PLACEHOLDER>` before calling the LLM.
- **blocked**: a request containing prohibited secrets/credentials (e.g., API key, password, session token, private key); the pipeline stops immediately before model execution.

- Runs in this report: 5
- Decisions: ACCEPT=2, FIX=2, REJECT=1
