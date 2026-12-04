"""Adversarial role-based certification; never use private technician data."""
from __future__ import annotations

import pytest
from openpyxl import Workbook
from openpyxl.styles import Protection
from openpyxl.worksheet.datavalidation import DataValidation

from triage.web_excel_field_integrity import FieldProfileError, SCHEMA, audit_field_integrity


PROFILE = {
    "schema_version": SCHEMA,
    "sheets": [{
        "name": "Survey",
        "formula_cells": ["A3:A4", "Q3:Q4"],
        "expected_formulas": {f"{col}{row}": f'=IF(J{row}="","",J{row})'
                              for row in (3, 4) for col in ("A", "Q")},
        "input_cells": ["J3:J4", "K3:K4"],
        "validation_rules": [{"cells": ["J3:J4"], "type": "list", "error_style": "stop", "formula1": '"Desktop,Laptop"'}],
    }],
}


def workbook(tmp_path, *, protected=True, unlocked_formula=False, locked_input=False,
             formula_replaced=False, data_validation="stop", wrong_validation_formula=False,
             extra_formula=False, wrong_formula=False):
    path = tmp_path / "sample.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Survey"
    ws.protection.sheet = protected
    for row in [3, 4]:
        for col in ("A", "Q"):
            cell = ws[f"{col}{row}"]
            cell.value = "replaced" if formula_replaced and row == 3 and col == "A" else (
                "=SUM(7,8)" if wrong_formula and row == 3 and col == "A"
                else f'=IF(J{row}="","",J{row})')
            cell.protection = Protection(locked=not unlocked_formula)
        for col in ("J", "K"):
            ws[f"{col}{row}"].protection = Protection(locked=locked_input)
    if extra_formula:
        ws["B3"] = "=J3"
    if data_validation:
        formula = '"Invalid,Values"' if wrong_validation_formula else '"Desktop,Laptop"'
        dv = DataValidation(type="list", formula1=formula, errorStyle=data_validation, showErrorMessage=True)
        ws.add_data_validation(dv)
        dv.add("J3:J4")
    wb.save(path)
    return path


def codes(path):
    return {item["code"] for item in audit_field_integrity(path, PROFILE)["issues"]}


def test_explicit_immutable_formula_editable_input_and_strict_validation_pass(tmp_path):
    assert audit_field_integrity(workbook(tmp_path), PROFILE)["state"] == "PASS"


def test_two_equally_unprotected_workbooks_cannot_receive_a_green_result(tmp_path):
    path = workbook(tmp_path, protected=False)
    assert "FORMULA_OVERWRITEABLE" in codes(path)
    assert audit_field_integrity(path, PROFILE)["state"] == "FAIL"


def test_formula_replaced_with_literal_must_fail_even_if_cell_locked(tmp_path):
    assert "REQUIRED_FORMULA_MISSING_OR_REPLACED" in codes(workbook(tmp_path, formula_replaced=True))


def test_formula_style_unlocked_must_fail(tmp_path):
    assert "FORMULA_CELL_UNLOCKED" in codes(workbook(tmp_path, unlocked_formula=True))


def test_blank_technician_input_locked_must_fail(tmp_path):
    assert "TECHNICIAN_INPUT_NOT_EDITABLE" in codes(workbook(tmp_path, locked_input=True))


def test_warning_in_place_of_stop_fails(tmp_path):
    assert "INPUT_VALIDATION_NOT_ENFORCED" in codes(workbook(tmp_path, data_validation="warning"))


def test_validation_missing_fails(tmp_path):
    assert "INPUT_VALIDATION_MISSING" in codes(workbook(tmp_path, data_validation=None))


def test_ambiguous_overlap_refused(tmp_path):
    bad = {**PROFILE, "sheets": [{**PROFILE["sheets"][0], "input_cells": ["A3:A4"]}]}
    with pytest.raises(FieldProfileError, match="CONFLICTING_FIELD_ROLES"):
        audit_field_integrity(workbook(tmp_path), bad)


def test_validation_formula_semantics_cannot_drift(tmp_path):
    assert "INPUT_VALIDATION_NOT_ENFORCED" in codes(workbook(tmp_path, wrong_validation_formula=True))


def test_profile_cannot_omit_unprotected_formula_field(tmp_path):
    assert "UNDECLARED_FORMULA_FIELD" in codes(workbook(tmp_path, extra_formula=True))


def test_wrong_formula_still_a_formula_cannot_pass(tmp_path):
    assert "FORMULA_EXPRESSION_CHANGED" in codes(workbook(tmp_path, wrong_formula=True))


def test_formula_expectation_map_cannot_be_omitted(tmp_path):
    bad = {**PROFILE, "sheets": [{**PROFILE["sheets"][0], "expected_formulas": {}}]}
    with pytest.raises(FieldProfileError, match="FORMULA_EXPECTATIONS_INCOMPLETE"):
        audit_field_integrity(workbook(tmp_path), bad)


def test_agent_rendition_cannot_erase_previously_entered_data(tmp_path):
    before = workbook(tmp_path)
    from openpyxl import load_workbook
    initial = load_workbook(before)
    initial["Survey"]["J3"] = "Desktop"
    initial.save(before)
    after = tmp_path / "after.xlsx"
    regenerated = load_workbook(before)
    regenerated["Survey"]["J3"] = None
    regenerated.save(after)
    result = audit_field_integrity(after, PROFILE, baseline_path=before)
    assert "EXISTING_TECHNICIAN_DATA_CHANGED" in {i["code"] for i in result["issues"]}


def test_new_data_in_previously_blank_input_is_allowed(tmp_path):
    before = workbook(tmp_path)
    from openpyxl import load_workbook
    after = tmp_path / "after.xlsx"
    regenerated = load_workbook(before)
    regenerated["Survey"]["J3"] = "Desktop"
    regenerated.save(after)
    assert audit_field_integrity(after, PROFILE, baseline_path=before)["state"] == "PASS"
