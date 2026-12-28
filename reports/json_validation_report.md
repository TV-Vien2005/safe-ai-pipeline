# JSON Validation Report

Generated: 2026-12-28T07:53:41.672866+00:00

The validator checks raw JSON syntax and the Draft 2020-12 schema. Required error classes are syntax, missing_field, enum, and length.

| Case | Detected | Evidence check | Details |
| --- | --- | --- | --- |
| valid output | valid | PASS | No errors |
| invalid JSON syntax | syntax | PASS | $: Invalid JSON: Expecting value: line 1 column 14 (char 13) |
| missing required fields | missing_field | PASS | $.code: Required field 'code' is missing.; $.explanation: Required field 'explanation' is missing.; $.issues_found: Required field 'issues_found' is missing.; $.severity: Required field 'severity' is missing.; $.summary: Required field 'summary' is missing. |
| invalid enum | enum | PASS | $.severity: Expected one of: 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'. |
| invalid length | length | PASS | $.summary: Must satisfy minLength=5; received 4 characters. |

## Totals

- Cases: 5
- Categories observed: enum=1, length=1, missing_field=1, syntax=1, valid=1
- Evidence checks passed: 5/5
