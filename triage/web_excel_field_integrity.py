"""Absolute field-integrity certification for Excel / Excel for the web.

This is an outcome gate, not a comparison to a potentially unsafe baseline.
It reads workbooks without saving or exposing any cell values. Named role
profiles are supplied by the caller and are never guessed from columns.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries, get_column_letter

SCHEMA = "web-excel-field-integrity/v1"
MAX_PROFILE_CELLS = 100_000


class FieldProfileError(ValueError):
    """An invalid or ambiguous field-role profile cannot certify a workbook."""


def _expand(ranges: list[str]) -> set[str]:
    if not isinstance(ranges, list) or not ranges or any(not isinstance(x, str) for x in ranges):
        raise FieldProfileError("INVALID_ROLE_RANGES")
    output: set[str] = set()
    for span in ranges:
        try:
            c1, r1, c2, r2 = range_boundaries(span)
        except (TypeError, ValueError) as exc:
            raise FieldProfileError("INVALID_CELL_RANGE") from exc
        if None in (c1, r1, c2, r2) or c1 < 1 or r1 < 1 or c2 < c1 or r2 < r1:
            raise FieldProfileError("INVALID_CELL_RANGE")
        if (c2 - c1 + 1) * (r2 - r1 + 1) + len(output) > MAX_PROFILE_CELLS:
            raise FieldProfileError("PROFILE_TOO_LARGE")
        for row in range(r1, r2 + 1):
            for col in range(c1, c2 + 1):
                output.add(f"{get_column_letter(col)}{row}")
    return output


def _issue(issues: list[dict], code: str, sheet: str, cell: str | None = None) -> None:
    issue = {"code": code, "sheet": sheet}
    if cell is not None:
        issue["cell"] = cell
    issues.append(issue)


def audit_field_integrity(workbook_path: str | Path, profile: dict, *,
                          baseline_path: str | Path | None = None) -> dict:
    """Fail unless formula-field immutability AND input editability are demonstrated.

    The worksheet-level switch is merely a backend capability needed by Excel;
    it is never accepted as the desired outcome or as sufficient proof.
    Formula existence, per-cell locked status, input editability and strict
    validation alerts are separately checked on the declared target cells.
    """
    if not isinstance(profile, dict) or profile.get("schema_version") != SCHEMA:
        raise FieldProfileError("PROFILE_SCHEMA_MISMATCH")
    sheets = profile.get("sheets")
    if not isinstance(sheets, list) or not sheets:
        raise FieldProfileError("EMPTY_PROFILE")
    issues: list[dict] = []
    seen: set[str] = set()
    wb = load_workbook(workbook_path, read_only=False, data_only=False)
    baseline = load_workbook(baseline_path, read_only=False, data_only=False) if baseline_path else None
    try:
        for spec in sheets:
            if not isinstance(spec, dict) or not isinstance(spec.get("name"), str):
                raise FieldProfileError("INVALID_SHEET_SPEC")
            name = spec["name"]
            if not name or name in seen:
                raise FieldProfileError("DUPLICATE_OR_EMPTY_SHEET")
            seen.add(name)
            formula = _expand(spec.get("formula_cells"))
            expected_formulas = spec.get("expected_formulas")
            if (not isinstance(expected_formulas, dict)
                    or set(expected_formulas) != formula
                    or any(not isinstance(value, str) or not value.startswith("=")
                           for value in expected_formulas.values())):
                raise FieldProfileError("FORMULA_EXPECTATIONS_INCOMPLETE")
            inputs = _expand(spec.get("input_cells"))
            if formula & inputs:
                raise FieldProfileError("CONFLICTING_FIELD_ROLES")
            rules = spec.get("validation_rules", [])
            if not isinstance(rules, list):
                raise FieldProfileError("INVALID_VALIDATION_RULES")
            if name not in wb:
                _issue(issues, "SHEET_MISSING", name)
                continue
            ws = wb[name]
            previous = baseline[name] if baseline is not None and name in baseline else None
            if baseline is not None and previous is None:
                _issue(issues, "BASELINE_SHEET_MISSING", name)
            active = ws.protection.sheet is True
            # An abbreviated profile is not a green result: discover formulas
            # outside its declared computed-field set as coverage defects.
            for row in ws.iter_rows():
                for existing in row:
                    if existing.data_type == "f" and existing.coordinate not in formula:
                        _issue(issues, "UNDECLARED_FORMULA_FIELD", name, existing.coordinate)
            # A declared formula is not protected simply because the cell style
            # says Locked, or because another workbook had the same metadata.
            for address in sorted(formula):
                cell = ws[address]
                if cell.data_type != "f":
                    _issue(issues, "REQUIRED_FORMULA_MISSING_OR_REPLACED", name, address)
                elif cell.value != expected_formulas[address]:
                    _issue(issues, "FORMULA_EXPRESSION_CHANGED", name, address)
                if cell.protection.locked is not True:
                    _issue(issues, "FORMULA_CELL_UNLOCKED", name, address)
                if not active:
                    _issue(issues, "FORMULA_OVERWRITEABLE", name, address)
            # A formatted blank input must be editable too: reading even an
            # absent <c> through openpyxl resolves the effective default style.
            for address in sorted(inputs):
                cell = ws[address]
                if cell.data_type == "f":
                    _issue(issues, "INPUT_CONTAINS_FORMULA", name, address)
                if cell.protection.locked is not False and active:
                    _issue(issues, "TECHNICIAN_INPUT_NOT_EDITABLE", name, address)
                if previous is not None:
                    earlier = previous[address].value
                    if earlier is not None and earlier != "" and cell.value != earlier:
                        _issue(issues, "EXISTING_TECHNICIAN_DATA_CHANGED", name, address)
            for rule in rules:
                if not isinstance(rule, dict) or rule.get("type") not in ("list", "custom", "date", "whole", "decimal", "textLength") or rule.get("error_style") not in ("stop", "warning"):
                    raise FieldProfileError("INVALID_VALIDATION_RULE")
                exact_formula = rule.get("formula1")
                if not isinstance(exact_formula, str) or not exact_formula.strip():
                    raise FieldProfileError("EXPECTED_VALIDATION_FORMULA_REQUIRED")
                locations = _expand(rule.get("cells"))
                if not locations <= inputs:
                    raise FieldProfileError("VALIDATION_NOT_ON_INPUT_FIELDS")
                for address in sorted(locations):
                    matching = [dv for dv in ws.data_validations.dataValidation if address in dv.cells]
                    if not matching:
                        _issue(issues, "INPUT_VALIDATION_MISSING", name, address)
                    elif not any(
                        dv.type == rule["type"]
                        and dv.errorStyle == rule["error_style"]
                        and dv.showErrorMessage is True
                        and isinstance(dv.formula1, str)
                        and dv.formula1.strip() == exact_formula.strip()
                        for dv in matching
                    ):
                        _issue(issues, "INPUT_VALIDATION_NOT_ENFORCED", name, address)
        return {
            "schema_version": SCHEMA,
            "state": "PASS" if not issues else "FAIL",
            "issues": issues,
            "sheets_checked": len(seen),
            "proof_ceiling": "XLSX_STRUCTURE_ONLY_NOT_LIVE_EXCEL_WEB_BEHAVIOR",
        }
    finally:
        wb.close()
        if baseline is not None:
            baseline.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Absolute role-based field integrity audit")
    parser.add_argument("workbook")
    parser.add_argument("profile", help="Private JSON profile defining formula and technician input cells")
    parser.add_argument("--baseline", help="Prior workbook: preserve existing technician-entered values")
    args = parser.parse_args(argv)
    try:
        profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
        result = audit_field_integrity(args.workbook, profile, baseline_path=args.baseline)
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"state": "BLOCKED", "reason": str(exc)}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
