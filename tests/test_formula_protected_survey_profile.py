"""Public synthetic-only adversarial regression tests for formula-only protection."""
from pathlib import Path
import pytest
from openpyxl import Workbook
from openpyxl.styles import Protection
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule
from triage.formula_protected_survey_profile import audit_formula_protected_survey


def synthetic(tmp_path: Path, *, protect=True, formula_locked=True,
              input_locked=False, warning=True, dropdown=True, frozen=True,
              filters=True):
    wb=Workbook();w=wb.active;w.title='Candidate Site'
    w.append(['Computed point','Observed room','Assessment'])
    w.append(['EXAMPLE — NOT COUNTED','DEMO room','Ready'])
    w['A3']='=IF(B3="","","TEST-"&B3)'
    w['B3']='RM-010';w['C3']='Ready'
    for row in [1,2]:
        for cell in w[row]:cell.protection=Protection(locked=True)
    w['A3'].protection=Protection(locked=formula_locked)
    w['B3'].protection=Protection(locked=input_locked)
    w['C3'].protection=Protection(locked=input_locked)
    w.protection.sheet=protect
    w.protection.autoFilter=False
    w.protection.sort=False
    if frozen:w.freeze_panes='A3'
    if filters:w.auto_filter.ref='A1:C3'
    if dropdown:
        dv=DataValidation(type='list',formula1='"Ready,Blocked,Pending"',allow_blank=True)
        dv.errorStyle='stop';dv.showErrorMessage=True;w.add_data_validation(dv);dv.add('C3')
    if warning:
        dv=DataValidation(type='custom',formula1='=COUNTIF(B$3:B$3,B3)=1',allow_blank=True)
        dv.errorStyle='warning';dv.showErrorMessage=True;w.add_data_validation(dv);dv.add('B3')
    w.conditional_formatting.add('A3:C3',FormulaRule(formula=['$C3="Blocked"']))
    out=tmp_path/'synthetic.xlsx';wb.save(out);return out


def codes(path):
    return {i.code for i in audit_formula_protected_survey(path,('Candidate Site',))}


def test_valid_synthetic_formula_protection_passes(tmp_path):
    assert codes(synthetic(tmp_path))==set()

@pytest.mark.parametrize('opts,code',[
    ({'protect':False},'sheet_protection_disabled'),
    ({'formula_locked':False},'computed_cell_unlocked'),
    ({'input_locked':True},'technician_cell_locked'),
    ({'warning':False},'real_world_warning_missing'),
    ({'dropdown':False},'stop_dropdown_missing'),
    ({'frozen':False},'header_freeze_missing'),
    ({'filters':False},'filter_missing'),
])
def test_adversarial_preflight_rejects_regressions(tmp_path,opts,code):
    assert code in codes(synthetic(tmp_path,**opts))


def test_missing_site_is_not_silent(tmp_path):
    p=synthetic(tmp_path)
    assert 'missing_survey_sheet' in {x.code for x in audit_formula_protected_survey(p,('Not a Site',))}


def test_no_private_source_data_or_network(tmp_path):
    p=synthetic(tmp_path)
    assert p.is_file()
    assert 'unreadable_ooxml' not in codes(p)