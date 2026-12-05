"""Static contract checker for formula-only protected technician surveys.

No private workbook or hospital data is bundled. This is a separate profile from
``validated_webexcel_survey.py``, whose operator-accepted form has NO sheet
protection. Excel for the web live-open verification remains a separate gate.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from xml.etree import ElementTree as ET
from posixpath import normpath

S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
P = "{http://schemas.openxmlformats.org/package/2006/relationships}"


@dataclass(frozen=True)
class SurveyIssue:
    code: str
    sheet: str = ""
    address: str = ""


def _sheet_parts(z: ZipFile) -> dict[str, str]:
    workbook = ET.fromstring(z.read('xl/workbook.xml'))
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    target_by_id = {e.get('Id'): e.get('Target') for e in rels.findall(P+'Relationship')}
    result = {}
    for e in workbook.findall('.//'+S+'sheet'):
        target = target_by_id[e.get(R+'id')]
        path = target.lstrip('/') if target.startswith('/') else normpath('xl/'+target)
        result[e.get('name')] = path
    return result


def _locked_styles(z: ZipFile) -> list[bool]:
    root = ET.fromstring(z.read('xl/styles.xml'))
    xfs = root.find(S+'cellXfs')
    if xfs is None:
        raise ValueError('no cellXfs')
    values=[]
    for xf in xfs:
        protect = xf.find(S+'protection')
        # OOXML Excel default is locked when sheet protection is active.
        values.append(protect is None or protect.get('locked','1') != '0')
    return values


def audit_formula_protected_survey(path: str | Path, sheet_names: tuple[str,...],
                                   first_input_row: int = 3) -> list[SurveyIssue]:
    """Audit *all represented cells*, not sample addresses, in named survey tabs.

    The generator must materialize styled writable blank input cells across its
    published data area. This scanner checks represented cells; a fixture/golden
    comparison separately confirms that the intended grid is complete.
    """
    issues: list[SurveyIssue] = []
    if first_input_row < 2:
        raise ValueError('first_input_row must be >= 2')
    try:
        with ZipFile(path) as z:
            if z.testzip() is not None:
                return [SurveyIssue('corrupt_zip')]
            parts=_sheet_parts(z)
            locks=_locked_styles(z)
            for sheet in sheet_names:
                if sheet not in parts:
                    issues.append(SurveyIssue('missing_survey_sheet',sheet))
                    continue
                root=ET.fromstring(z.read(parts[sheet]))
                protection=root.find(S+'sheetProtection')
                if protection is None or protection.get('sheet','0')!='1':
                    issues.append(SurveyIssue('sheet_protection_disabled',sheet))
                elif protection.get('autoFilter','1')!='0' or protection.get('sort','1')!='0':
                    issues.append(SurveyIssue('filter_sort_prohibited',sheet))
                pane=root.find('.//'+S+'pane')
                if pane is None or float(pane.get('ySplit','0'))<first_input_row-1:
                    issues.append(SurveyIssue('header_freeze_missing',sheet))
                if root.find(S+'tableParts') is None and root.find(S+'autoFilter') is None:
                    issues.append(SurveyIssue('filter_missing',sheet))
                validations=root.find(S+'dataValidations')
                if validations is None:
                    issues.append(SurveyIssue('data_validation_missing',sheet))
                else:
                    rules=list(validations)
                    if not any(x.get('type')=='list' and x.get('errorStyle')=='stop' for x in rules):
                        issues.append(SurveyIssue('stop_dropdown_missing',sheet))
                    if not any(x.get('errorStyle')=='warning' for x in rules):
                        issues.append(SurveyIssue('real_world_warning_missing',sheet))
                if not root.findall(S+'conditionalFormatting'):
                    issues.append(SurveyIssue('conditional_formatting_missing',sheet))
                formulas=0;inputs=0
                for row in root.findall('.//'+S+'sheetData/'+S+'row'):
                    row_num=int(row.get('r','0'))
                    for cell in row.findall(S+'c'):
                        addr=cell.get('r','')
                        idx=int(cell.get('s','0'))
                        if idx>=len(locks):
                            issues.append(SurveyIssue('unknown_style',sheet,addr))
                            continue
                        is_formula=cell.find(S+'f') is not None
                        if row_num < first_input_row:
                            if not locks[idx]:
                                issues.append(SurveyIssue('header_or_example_unlocked',sheet,addr))
                        elif is_formula:
                            formulas+=1
                            if not locks[idx]:
                                issues.append(SurveyIssue('computed_cell_unlocked',sheet,addr))
                        else:
                            inputs+=1
                            if locks[idx]:
                                issues.append(SurveyIssue('technician_cell_locked',sheet,addr))
                if not formulas:
                    issues.append(SurveyIssue('no_formulas',sheet))
                if not inputs:
                    issues.append(SurveyIssue('no_editable_inputs',sheet))
    except (OSError,KeyError,ET.ParseError,BadZipFile,ValueError) as e:
        issues.append(SurveyIssue('unreadable_ooxml',address=type(e).__name__))
    return issues


def assert_formula_protected_survey(path: str | Path, sheet_names: tuple[str,...],
                                    first_input_row: int = 3) -> None:
    issues=audit_formula_protected_survey(path,sheet_names,first_input_row)
    if issues:
        raise AssertionError('; '.join(f'{i.code}:{i.sheet}:{i.address}' for i in issues[:30]))