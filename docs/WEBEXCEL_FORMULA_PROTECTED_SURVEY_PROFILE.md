# Formula-only protected field-survey profile — Excel for the web

**Profile:** `webexcel-formula-protected-field-survey/v1` · **Status:** implemented static package and protection checker; live Excel for the web verification remains mandatory before declaring repair-free behavior.

This is a **separate** profile from `harness/specs/validated-webexcel-survey.v1.md` and `triage/validated_webexcel_survey.py`. That previously accepted seven-tab **validation-only** profile intentionally has **NO sheet protection**; do not change its contract or reinterpret its test suite. Formula-only protection applies when the operator explicitly requests actual cell locking, not merely edit warnings.

## Generator design / schema

- Build from a pinned accepted template when one exists. If the work is a different job type (e.g. equipment mounting instead of device inventory), preserve the accepted presentation/interaction pattern, but design an appropriate new domain schema; don't force unrelated identifier fields on technicians.
- One dedicated sheet for every **candidate** site; preserve uncertain site assignment as **Unconfirmed**. Pre-creating a candidate tab is not proof that a visit is booked, an installation is assigned, or a count is verified.
- Provide overview/rollups, per-site records, readiness/access checklist, and a rule legend. Put a clearly marked **synthetic example** in the row before live entries; never include it in totals.
- One observed installation point per row. Include location, floor, room, mount/device/adapter identity, quantities, physical assessment, wall construction/load, Facilities approval, power/network readiness, safety/ICRA gate, room access, blocker/note, source evidence and next owner.
- Keep **survey**, **ready to install**, **installed**, and **client accepted** as separate evidence-backed dimensions; original purchase/request totals are not an assumed outstanding balance. Unobserved power/network readiness, unchecked adapters and unavailable Facilities decisions must **never count as ready**. Verified “not applicable” or “not required” states may be accepted only when the relevant gate genuinely does not apply. An already installed mount is not counted again as *ready to install*.
- Use computed readable ID from observed location/position; treat derived QA, unique-point count, ready count, outstanding quantity and acceptance count as **computed**. Use `COUNTIF` against the full bounded row range for duplicates; do not silently deduplicate legitimate evidence.

## Protection and validation

| Cell/range class | Sheet protection | Validation | Color |
| --- | --- | --- | --- |
| Headers and synthetic sample | locked | schema is fixed | dark slate / quiet gray |
| Computed/derived formulas | **locked** | optionally `custom FALSE / Stop` as secondary prompt, **not** as a substitute for protection | muted lavender |
| Technician data entry | **unlocked** | `list` / **Stop** for known statuses, `whole` / **Stop** for quantities, direct observation identifiers retained as text | light blue |
| Genuine identifier anomaly | **unlocked** | `custom` **Warning**, allowing anomalous field truth with notes | amber |
| READY/accepted evidence | formulas prove all prerequisites | only tested and verified outcomes | muted green |
| Duplicate, denial or blocker | computed and visually flagged | action/evidence required | red only for actionable risk |

Protect worksheet with `sheetProtection sheet=1` and allow sorting/filtering; never apply a global locked-input sheet. Freeze header rows and keep table/AutoFilter usable in Excel for the web. When OOXML patching is needed because a library cannot express sheet protection, preserve workbook namespace prefixes, package relationships, cell values, formulas and styles; patch only the exact sheet/style parts and validate afterward. Formula styles must actually be locked; a `sheetProtection` tag by itself does not prove formula-only protection. Test **every represented entry cell** and every formula cell, not only one sample cell. Empty input grid must be materialized/styled so actual editable ranges exist.

For a new operator workbook with two uncertain candidate sites: 120+ entry rows on **each** site tab is preallocated capacity, **not** a claim that 240 installation points exist. Use distinct site IDs in generated IDs and site-specific private evidence in the authorized operator workspace; don't put addresses, contacts, work orders, source tags or client data into this public repository.

## Stop-ship / preservation gates

1. Generate `.xlsx` once from the accepted authoring engine. Preserve user-entered text exactly, including leading zeros. No VBA, external links, stale calc chains, exotic formula namespaces or volatile graph dependencies.
2. Audit complete ZIP CRC; XML and `.rels` parse; `[Content_Types].xml` workbook override and generic XML default; all internal relationship targets resolve; no `ns0:` namespace pollution, error tokens such as `#REF!`, `_xlfn.`, `AGGREGATE(`, duplicate table names, or unsupported inline-string transport.
3. Run existing `triage.web_excel_compatibility_rules.assert_web_excel_compatible` and existing feature-preservation/semantic comparison against the accepted source wherever applicable. Preserve tab order, pane freezes, filters, dropdowns, conditional formatting, calculated formulas, layout and data.
4. Run the separate static profile auditor:

   ```python
   from triage.formula_protected_survey_profile import assert_formula_protected_survey
   assert_formula_protected_survey('candidate.xlsx', ('Site A', 'Site B'))
   ```

5. Run synthetic adversarial tests (no private workbook fixture committed):

   ```bash
   python -m pytest -q tests/test_formula_protected_survey_profile.py
   ```

6. **Live Microsoft Excel for the web proof is a separate required release gate**: open without repair banner, interact with an unlocked technician input, verify the dropdown Stop behavior, test Warning for genuine anomalies, attempt to edit a formula and verify protection, sort/filter, save/reopen, and inspect formula recalculation and leading zeros. A passing ZIP audit or Google Drive upload does **not** establish this gate.
7. Place private operational workbook in the **authorized original Drive folder**; verify `fileId`, MIME type `.xlsx`, readback checksum and URL. Never publish client workbook bytes into the public repository or claim a local file equals Drive persistence.

## Change receipt / regression doctrine

State independently: `BUILT`, `STATIC_VALIDATED`, `DRIVE_UPLOADED`, `DRIVE_READBACK_VERIFIED`, `EXCEL_WEB_OPENED_WITHOUT_REPAIR`, `HOST_AGENT_CERTIFIED`, `COMMITTED`, `MERGED`, and `LIVE_OBSERVED`. Never collapse them into a single `Done` flag. Maintain the accepted validation-only profile intact; a new operator preference needs its own profile and tests. If a workbook is repaired on opening, label it **failed** and reconstruct from clean last-known-good source rather than blessing Excel's repair result. Keep private operator fixture paths outside Git.

Source owners: `docs/WEB_EXCEL_COMPATIBILITY_STOP_SHIP_RULES.md`, `docs/WEB_EXCEL_FEATURE_PRESERVATION_GATE.md`, `docs/XLSX_STRUCTURE_PRESERVATION_CONTRACT.md`, and `harness/specs/validated-webexcel-survey.v1.md`.