# QA/QC Gate Report

Generated: 2026-12-28T07:53:41.672866+00:00

Every case records both Syntax and Logic status (Logic is NOT_RUN when no logic oracle applies).

| Case | Syntax | Logic | Error label | Decision | Reason |
| --- | --- | --- | --- | --- | --- |
| Malformed JSON | FAIL | NOT_RUN | SYNTAX | REJECT | Output failed JSON schema validation after bounded retries. |
| Invalid Python syntax | FAIL | NOT_RUN | SYNTAX | FIX | Generated Python has a syntax error at line 1: invalid syntax |
| Discount logic failure | PASS | FAIL | LOGIC | FIX | Discount Test Oracle detected business logic failures. |
| All discount cases pass | PASS | PASS | NONE | ACCEPT | Passed JSON schema and Python syntax validation and Discount Oracle. |
| Valid non-discount output | PASS | NOT_RUN | NONE | ACCEPT | Passed JSON schema and Python syntax validation. |

## Demo scenarios

- **safe**: ordinary coding request; the pipeline should proceed without redaction.
- **redacted**: a request containing a sample email and credential assignment; the redacted text is sent onward.
- **blocked**: a request marked confidential or containing private-key material; the pipeline stops before model execution.

- Runs in this report: 5
- Decisions: ACCEPT=2, FIX=2, REJECT=1
