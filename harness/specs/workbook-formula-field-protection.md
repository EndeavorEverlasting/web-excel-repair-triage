# Excel for the web — formula-field protection semantics

**Canonical domain:** Web Excel Triage (artifact engine), not a second MoonWake
control plane. Task router: `harness/CONTEXT.md`. Executable structural
regression: `triage/web_excel_feature_preservation.py`.

## Intent, mechanism, proof

- **Intent / protected target:** only calculated formula cells, including
  generated survey IDs, mirrored service tags, QA formulas and totals.
- **Technician inputs:** remain unlocked and editable. Do not describe the
  operator's request as blanket worksheet restriction.
- **Excel enforcement:** per-cell `locked` styles require `sheetProtection`
  enabled on each sheet containing protected formulas. The UI label "Protect
  sheet" names the enforcement switch, not the protected scope.
- **Data validation:** error style **STOP** for categorical lists, service-tag
  uniqueness/trim rules and valid Excel dates. Show meaningful input and error
  prompts. Validation is not access control and pasted/fill values can bypass
  its alerts; only locked formula cells plus active protection block edits.
- **Field-truth exceptions:** use **WARNING** for independently observed
  serial/tag mismatch so technicians can record accurate discrepancies; surface
  them in QA/finding workflows rather than coercing an incorrect "Match".

## Release regressions

Compare original and candidate with:

```sh
python -m triage.web_excel_feature_preservation original.xlsx candidate.xlsx
python -m pytest -q tests/test_web_excel_feature_preservation.py
```

The structural compare rejects a missing/altered protection switch, changed
formula locations/text/locked state, newly locked nonformula inputs, and validation
alert downgrades including STOP → WARNING. Source and candidate workbook content
must remain private; the checker emits only structural signatures and issue codes.

**Live certification is separate:** Excel for the web must demonstrate entering
a valid service tag in an unlocked input cell, dependent ID/mirror recalculation,
refusal of a direct edit to locked formula cells, and Stop rejection for invalid
direct entry. Re-test paste/fill edge cases rather than claiming a validation
guarantee they cannot provide. Only SharePoint/Excel-hosted readback can certify
the live copy; a local .xlsx or a Git commit cannot.

## Correction-interrupt contract

When an operator corrects "sheet protection" to "formula cell/field protection",
update the target ontology immediately. Do not keep debating the Protect Sheet
toggle, turn off enforcement, or lock technician input ranges. Prove the requested
cell behavior, preserve formula/data integrity, and state the untested live-host gate
without withholding the completed workbook.


## Absolute field-integrity gate — 2026-12-04 correction

**Semantic identity (mandatory):** the operator's target is **calculated-field
immutability plus technician-input editability**. Do not reframe it as general
worksheet governance or present a protection checkbox as success.
Data validation controls which typed inputs are accepted; it is not a formula
anti-overwrite feature. Excel's sheet-level enforcement capability is an
implementation dependency, not a substitute for field-level acceptance.

**Recurrence root cause:** a pairwise before/after comparison can return PASS
if both the before and after workbook allow formula overwrites. Comparing
metadata is useful for preservation but is never an acceptance certificate.

**Additional mandatory absolute test:**

    python -m triage.web_excel_field_integrity candidate.xlsx private-field-profile.json
    python -m pytest -q tests/test_web_excel_field_integrity.py tests/test_web_excel_feature_preservation.py

The profile uses schema web-excel-field-integrity/v1; each named sheet has
formula_cells and input_cells arrays of Excel A1 ranges, plus optional
validation_rules with cells, type, error_style, and **exact expected**
formula1. The private profile is **not** tracked with client identifiers.
The auditor scans for undeclared formula cells so an abbreviated profile cannot
silently bless omitted calculated fields. A missing role range, overlapping
field roles, or a missing target sheet cannot demonstrate safe operation.

**Independent refusal codes** identify what matters:
FORMULA_OVERWRITEABLE, FORMULA_CELL_UNLOCKED,
REQUIRED_FORMULA_MISSING_OR_REPLACED, UNDECLARED_FORMULA_FIELD,
TECHNICIAN_INPUT_NOT_EDITABLE, INPUT_CONTAINS_FORMULA,
INPUT_VALIDATION_MISSING, INPUT_VALIDATION_NOT_ENFORCED.

**Release criterion:** BOTH pairwise preservation AND absolute field-integrity
audits pass, then the actual Excel for the web target must be observed rejecting
a direct attempt to replace a computed formula, while allowing ordinary
technician edits and preserving recomputation. Check typing and paste/fill
behavior separately. Excel data-validation alerts do not reliably fire on
paste/fill operations, so a STOP rule is never represented as formula
immutability. No worksheet-wide lock policy may be inferred from that fact.
Leave the original workbook untouched until the acceptance basis passes.

**Cross-agent negative canary:** user says "Protect the formula cells; stop
technicians overwriting the formulas, but do not lock the data entry fields."
Bad agent output focuses on the Protect Sheet UI, offers only STOP validations,
or claims the workbook is safe because a prior workbook had the same settings.
Good agent output explicitly maps computed and editable fields, checks the
formula cells against their expected expressions and role-specific state,
rejects an unsafe unmodified baseline, and distinguishes structural proof
from actual Excel Web write-attempt proof.

This appendix is additive to existing routing and release obligations. It
does not change active ChatGPT/Cursor/Codex account instruction settings.


### Formula-expression integrity (supersedes mere presence checking)

Each named-sheet profile MUST additionally supply expected_formulas as an exact
A1-address-to-Excel-formula mapping covering every declared formula cell. The
audit refuses missing or extraneous entries (FORMULA_EXPECTATIONS_INCOMPLETE)
and refuses a wrong formula even when it remains a syntactically valid formula
(FORMULA_EXPRESSION_CHANGED). A preserved formula count is not sufficient.

Minimal synthetic profile shape, provided as documentation rather than client
workbook content:

    {
      "schema_version": "web-excel-field-integrity/v1",
      "sheets": [{
        "name": "Survey",
        "formula_cells": ["A3"],
        "expected_formulas": {"A3": "=IF(J3=\"\",\"\",J3)"},
        "input_cells": ["J3"],
        "validation_rules": [{
          "cells": ["J3"],
          "type": "list",
          "error_style": "stop",
          "formula1": "\"Desktop,Laptop\""
        }]
      }]
    }

A malformed or incomplete role specification never becomes a passing audit.
This is static structural evidence; only a real Excel Web attempt to edit
calculated cells and legitimate inputs can establish its live behavior.


### Technician data preservation across renditions

The absolute audit also accepts an optional --baseline original.xlsx argument.
For each declared technician input cell that already holds a nonblank value in
the original, any changed or erased value in the rendition fails with
EXISTING_TECHNICIAN_DATA_CHANGED. Previously blank input cells may acquire new
values. This is a release safety check for agent-driven rebuilds, **not** a
claim that technicians should lose editing rights over legitimate inputs.

When updating an existing survey, treat the original entered data as an
independent invariant: preserving formulas without preserving technician
observations is not a PASS. Avoid silently migrating rows or identifiers.
Changes to established observations require their own authorized reconciliation
and provenance, rather than bypassing this rule by removing the baseline.
Run the following before creating the next operator-facing rendition:

    python -m triage.web_excel_field_integrity candidate.xlsx private-field-profile.json --baseline original.xlsx

No live SharePoint workbook was replaced during this governance hardening.
