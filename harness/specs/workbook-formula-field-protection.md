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
