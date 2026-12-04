# Validated Excel-for-the-web survey — reproducible artifact contract v1

**Status:** Accepted reference (operator tested 2026-12-04); deterministic generator
and executable checks owned by `triage/validated_webexcel_survey.py`.
**Authority:** The operator's tested private workbook is the behavioral golden
reference. This public repository stores only general-purpose code, synthetic
tests, and the specification; private records, exports, example service tags,
operator emails, workbook binaries, and source-system links stay with the
approved private artifact owner. Do not treat a later experimental workbook,
older sheet-protection doctrine, or a generated receipt as a new golden source.

## Operator acceptance (hard constraints)

| Layer | Required outcome | Verification |
|---|---|---|
| Protection | **No active sheet protection on any worksheet**, including datasets | Inspect every sheet's OOXML `sheetProtection`, fail on presence |
| Calculated cells | Preserve every formula expression, shared-formula anchor/reference, and formula coordinate; custom `FALSE` + **Stop** direct-entry validation with explanatory prompts on each formula address | Source/candidate formula-map equality and per-cell guarded coverage |
| Schema | Preserve all existing headers; custom `FALSE` + **Stop** direct-entry validation on header cells, including the second operational header row **and intentionally blank reserved header cells** where present | Header-range coverage and row-1 value equality |
| Technician entry | Ordinary data cells remain editable; existing list/custom/date validation preserved; real-world identifier discrepancies use **Warning** rather than falsifying observations | Existing validation signatures survive; no blanket restriction |
| Data | Preserve every existing non-policy cell, especially textual identifiers, leading zeros, real scanned values, historical records, and genuine blanks | Typed cell snapshot diff; fail closed on any non-policy delta |
| Interface | Keep sheet order, frozen panes, merged ranges, existing conditional formatting, navigation labels, examples, overview and readiness presentation | Structural snapshots and golden comparison, exact golden validation signatures, stylesheet/comment/media hashes |
| Transport | OOXML package must remain readable in Excel for the web; no namespace pollution, broken relationships, damaged shared strings or false literal numeric indices | ZIP/XML parser, explicit workbook content-type override, exported-roundtrip comparison |
| Operations | Rule legend is self-describing. No silent misleading claims that data validation is a security/immutability guarantee. | Stable `SEM-*` policy-row key updates; negative canaries |

The accepted reference was **seven worksheets and 1,489 formula cells**. The
source-to-reference derivation added formula/header Stop rules while preserving
**27** preexisting technician validation rules, including **3** discrepancy
Warning rules. A previous export converted **42 genuinely blank shared-string
cells** to the literal index `156`; the generator explicitly repairs empty
shared-string cells before export and the verifier fails on value changes.

### What validation actually does

`custom` validation with `=FALSE`, `errorStyle=stop`, and a visible error
message is the **user-approved interaction control** for direct manual edits
on calculated cells and schema headers. It is **not** a guarantee against all
modifications; paste/fill and some external imports can bypass data-validation
alerts. Do not silently re-enable sheet protection to paper over that limit.
If a future operator requirement needs actual write immutability, treat it as a
new design decision with an explicit mechanism and operator approval, not a
reason to rewrite this accepted profile.

Microsoft documentation:
- https://support.microsoft.com/en-us/excel/more-on-data-validation
- https://learn.microsoft.com/en-us/office/dev/add-ins/excel/excel-add-ins-data-validation

## Entry point and reproducibility

Build requires an available `artifact_tool`-enabled Python runtime. The
package is present in the ChatGPT spreadsheet execution environment but is not
confirmed as a publicly installable host dependency. A machine without it can
run the read-only `verify` command and obtains a typed
`ARTIFACT_TOOL_RUNTIME_UNAVAILABLE` failure for `build`; never substitute an
unvalidated converter. Treat the original workbook and accepted reference
as protected private inputs. Neither is committed to this repository.

```
python -m triage.validated_webexcel_survey build \
  --source /approved/private/prior-template.xlsx \
  --accepted-reference /approved/private/operator-tested-reference.xlsx \
  --output /approved/private/reproduced-survey.xlsx

python -m triage.validated_webexcel_survey verify \
  --source /approved/private/prior-template.xlsx \
  --candidate /approved/private/reproduced-survey.xlsx \
  --accepted-reference /approved/private/operator-tested-reference.xlsx
```

`--accepted-reference` is optional for further generations after establishing a
verified lineage. Keep the accepted reference for release testing; no
source-free rebuild from internal code alone is claimed. The generator derives
existing formulas and field layout from the input template instead of cloning
an empty form and guessing the schema. New scanned data stays authoritative.
The command refuses source/output identity collision, builds to a temporary
artifact, verifies the candidate, and publishes it only after passing.

**Deterministic here means** deterministic field/semantic outcomes for a pinned
source, generator revision and accepted contract. The XLSX ZIP bytes and
cached calculation metadata need not be identical; different serializers can
reorder non-semantic XML. A hash alone is neither semantic nor live-web proof.

## Packaging repair (observed export regression)

The artifact export used by the accepted workbook emits a nonstandard
`[Content_Types].xml`: the workbook MIME as the default for all XML parts and
no explicit workbook-main override. The generator corrects **only this ZIP
package manifest** after using `artifact_tool` for all cell/formula/validation
edits: default `.xml` becomes `application/xml` and workbook.xml receives
its explicit spreadsheet MIME override. No worksheet XML is rewritten by
this repair. Static compatibility checks reject malformed XML, namespace
pollution, inline-string transport risks, external links, stale calc chains
and literal broken references. A package-level PASS is not a live Excel Web
pass.

## Independent guards and regression matrix

1. **Golden recreation:** Generate from the preaccepted private source and
   compare all seven tabs and every formula/data cell against the accepted
   artifact. Count 1,489 formulas. No `sheetProtection`.
2. **Idempotence:** Generate from the accepted workbook; confirm zero new
   Stop rule ranges, unchanged formulas, data, existing input validations.
3. **Adversarial removed guard:** Delete an existing formula/header `FALSE`
   rule from a copy; verifier must fail.
4. **Adversarial reserved header:** The accepted outreach header spans A8:I8,
   including deliberately blank I8. Derive bounds from actual header cells,
   not only populated text. Verify the ninth cell receives Stop.
5. **Adversarial formula damage:** Replace/remove a formula or its shared
   reference; verifier must fail rather than trusting the formula count.
6. **Adversarial data damage:** Substitute an empty string or scanned
   identifier with a raw shared-string index; verifier must fail.
7. **Input preservation:** Existing drop-down lists and Warning exceptions
   cannot disappear or silently become Stop.
8. **Schema and styling:** Detect header changes, missing merges, missing
   conditional formatting, frozen-pane drift, or unexpected tab names/order.
9. **Overwrite:** Source may not be the output target; failed results never
   replace the known-good artifact.
10. **Live Excel for the web (separate proof):** Enter a normal technician
   value, observe dependent formulas/recalculation; attempt a direct edit of
   formula/header cell and observe Stop; save/reopen and confirm service-tag
   leading zeros/identifier exactness; perform explicit paste/fill probe and
   record the known limitation rather than declaring unconditional immutability.
11. **Operator-facing semantics:** A future agent must distinguish *validating
    data*, *discouraging formula replacement on direct input*, and *protecting
    cells via worksheet protection* as separate mechanisms. Only the first two
    belong to this accepted profile.

## Regeneration ownership and Sixth Gear/P111 proof

- **P111:** Repository source and specification are repo-authoritative; the
  tested/operational workbook is a **private operator artifact** and is not
  exported to public Git. Google Drive sync occurs only for an unambiguous
  existing mapped authorized artifact; a SharePoint location, a filename,
  or another stale Google Sheet is not evidence of matching identity. Track
  mapping as `UNKNOWN` until inspected. No invented Drive link or duplicate.
- **Sixth Gear:** Recover the parent goal and current sources, scout alternatives,
  prototype, compare with the accepted golden, distinguish local Python proof
  from browser/runtime proof, conduct independent review, and merge only with
  true provider evidence. An invoked skill is not evidence that all stages ran.
- **CI/host:** Local tests are authoritative for deterministic workbook
  semantics. Zero-step hosted CI is an execution-budget condition, not a
  failed product test. Live Excel Web is a separate provider gate.

### Release receipt

`CHANGED` names actual source/spec/test paths; `PROVED` includes exact tests and
input/source identities kept privately; `NEXT` states unresolved Drive mapping,
PR integration, or live Excel Web proof. Never mark a written draft as
merged, a ZIP audit as a Web runtime observation, or a private source as public.
