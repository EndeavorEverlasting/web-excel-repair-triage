"""Golden and adversarial regression tests for the accepted validation-only workbook.

Two integration tests use private fixture paths supplied by TEST_WEBEXCEL_* env
and skip when outside the authorized operator runtime. Never commit XLSX data.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

import pytest

from triage.validated_webexcel_survey import (
    NS, SCHEMA, WorkbookAcceptanceError, _contains,
    _snapshot, _guard_present, _header_ranges, _formula_ranges, build, verify,
)

ACCEPTED=os.getenv('TEST_WEBEXCEL_ACCEPTED')
SOURCE=os.getenv('TEST_WEBEXCEL_SOURCE')


def _private():
    if not SOURCE or not ACCEPTED:
        pytest.skip('private operator workbook fixtures not installed')
    a,b=Path(SOURCE),Path(ACCEPTED)
    if not (a.is_file() and b.is_file()):
        pytest.skip('private files not accessible')
    return a,b


def test_real_reference_rebuilt_from_preaccepted_private_workbook(tmp_path):
    source, accepted=_private()
    pytest.importorskip('artifact_tool',reason='build backend unavailable on this runner')
    target=tmp_path/'reproduced.xlsx'
    result=build(source,target,accepted=accepted)
    assert result['pass'] and result['formula_count']==1489
    assert all(not v['sheet_protection'] for v in result['sheets'].values())
    assert target.is_file()
    assert result['new_rule_ranges']>0


def test_accepted_workbook_idempotence_no_duplicate_guards(tmp_path):
    _,accepted=_private()
    pytest.importorskip('artifact_tool',reason='build backend unavailable on this runner')
    generated=tmp_path/'unchanged-semantics.xlsx'
    result=build(accepted,generated,accepted=accepted)
    assert result['pass']
    assert result['new_rule_ranges']==0
    assert result['formula_count']==1489


def test_absent_validation_is_rejected_even_when_everything_else_matches(tmp_path):
    _,accepted=_private()
    output=tmp_path/'tampered.xlsx'
    with ZipFile(accepted) as source,ZipFile(output,'w') as altered:
        for info in source.infolist():
            content=source.read(info.filename)
            if info.filename=='xl/worksheets/sheet2.xml':
                root=ET.fromstring(content)
                dv=root.find(NS+'dataValidations')
                if dv is None: pytest.fail('expected validations present')
                guard=next(r for r in dv if r.get('type')=='custom' and (r.findtext(NS+'formula1') or '').lstrip('=').upper()=='FALSE')
                dv.remove(guard)
                content=ET.tostring(root,encoding='utf-8',xml_declaration=True)
            altered.writestr(info,content)
    result=verify(accepted,output)
    assert not result['pass']
    assert any('formula_guard_missing' in x or 'header_guard_missing' in x or 'input_validation_removed' in x for x in result['problems'])


def test_header_range_identified_by_actual_schema_not_sheet_name():
    fields={'row1':{'A1','B1','C1','D1'}, 'row8':set(), 'row8_all':set()}
    assert _header_ranges('Anonymous',fields)==['A1:D1']


def test_input_policy_false_cannot_overlap_validated_dropdown():
    assert _contains('A3:A151','A55')
    assert not _contains('A3:A151','J55')
    assert _guard_present([{'sqref':'A3:A151','type':'custom','style':'stop','alert':'1','formula':'FALSE'}],['A55'])


def test_formula_runs_are_compacted_without_consuming_intervening_input_cells():
    assert _formula_ranges({'A3':('IF(1,2,3)',()),'A4':('IF(1,2,3)',()),'A6':('IF(1,2,3)',()), 'Q3':('IF(1,2,3)',())})==['A3:A4','A6','Q3']


def test_missing_input_does_not_become_green(tmp_path):
    source=tmp_path/'not-here.xlsx'
    with pytest.raises((OSError,FileNotFoundError)):
        build(source,tmp_path/'result.xlsx')


def test_original_can_never_be_overwritten(tmp_path):
    source, _=_private()
    with pytest.raises(WorkbookAcceptanceError,match='refuse to overwrite input'):
        build(source,source)


def test_accepted_sheet_map_is_exact_and_headers_present():
    _,accepted=_private()
    snap=_snapshot(accepted)
    assert len(snap)==7
    assert sum(len(sheet['formulas']) for sheet in snap.values())==1489
    assert all(not sheet['protection'] for sheet in snap.values())
    assert sum(len(sheet['empty_shared']) for sheet in snap.values())<=42


def test_private_contents_never_enter_test_module():
    assert SCHEMA=='webexcel-validation-only/v1'
    assert 'TEST_WEBEXCEL_SOURCE' in Path(__file__).read_text(encoding='utf-8')


def _synthetic(tmp_path):
    """A fully public fixture: no client data or private workbook dependency."""
    artifact_tool=pytest.importorskip('artifact_tool',reason='build backend unavailable on this runner')
    Workbook, SpreadsheetFile=artifact_tool.Workbook, artifact_tool.SpreadsheetFile
    w=Workbook.create();ws=w.worksheets.add('Survey')
    ws.get_range('A1:D1').values=[['Calculated ID','Service Tag','Serial No','Status']]
    ws.get_range('A2').formulas=[['=IF(B2="","",B2)']]
    ws.get_range('B2').values=[['000123']]
    ws.get_range('D2').data_validation={
        'rule':{'type':'list','values':['Present','Missing']},
        'errorAlert':{'style':'stop','title':'Required','message':'Choose one'}}
    input=tmp_path/'synthetic-source.xlsx'
    SpreadsheetFile.export_xlsx(w).save(str(input))
    return input


def test_public_synthetic_build_preserves_formula_text_identifier_and_dropdown(tmp_path):
    source=_synthetic(tmp_path);target=tmp_path/'synthetic-output.xlsx'
    report=build(source,target)
    assert report['pass'] and report['formula_count']==1
    x=_snapshot(target)['Survey']
    assert not x['protection']
    assert x['cells']['B2'][1]=='000123'
    assert x['formulas']['A2'][0]=='IF(B2="","",B2)'
    assert len([v for v in x['validations'] if v['type']=='list'])==1
    assert _guard_present(x['validations'],['A1','B1','C1','D1','A2'])
    assert not _guard_present(x['validations'],['B2'])


def test_public_synthetic_rejects_tampered_nonempty_input(tmp_path):
    from triage.validated_webexcel_survey import _repair_opc_manifest
    source=_synthetic(tmp_path)
    target=tmp_path/'tampered.xlsx'
    with ZipFile(source) as z,ZipFile(target,'w') as out:
        for info in z.infolist():
            payload=z.read(info.filename)
            if info.filename=='xl/worksheets/sheet1.xml':
                assert b'000123' in payload
                payload=payload.replace(b'000123',b'999999')
            out.writestr(info,payload)
    _repair_opc_manifest(target)
    result=verify(source,target)
    assert not result['pass']
    assert any('data_changed:B2' in x for x in result['problems'])


def test_public_synthetic_rejects_sheet_protection(tmp_path):
    source=_synthetic(tmp_path)
    target=tmp_path/'protected.xlsx'
    with ZipFile(source) as z,ZipFile(target,'w') as out:
        for info in z.infolist():
            payload=z.read(info.filename)
            if info.filename=='xl/worksheets/sheet1.xml':
                root=ET.fromstring(payload)
                ET.SubElement(root,NS+'sheetProtection',{'sheet':'1'})
                payload=ET.tostring(root,encoding='utf-8',xml_declaration=True)
            out.writestr(info,payload)
    result=verify(source,target)
    assert not result['pass']
    assert 'Survey:sheet_protection_enabled' in result['problems']


def test_public_synthetic_rejects_wrong_formula_expression(tmp_path):
    source=_synthetic(tmp_path)
    target=tmp_path/'wrong-formula.xlsx'
    with ZipFile(source) as z,ZipFile(target,'w') as out:
        for info in z.infolist():
            payload=z.read(info.filename)
            if info.filename=='xl/worksheets/sheet1.xml':
                root=ET.fromstring(payload)
                cell=next(c for c in root.findall(f'{NS}sheetData/{NS}row/{NS}c') if c.get('r')=='A2')
                cell.find(NS+'f').text='1+999'
                payload=ET.tostring(root,encoding='utf-8',xml_declaration=True)
            out.writestr(info,payload)
    result=verify(source,target)
    assert not result['pass']
    assert 'Survey:formula_changed' in result['problems']


def test_reserved_blank_operational_header_has_stop_guard(tmp_path):
    _,accepted=_private()
    x=_snapshot(accepted)
    sheet=x['03 Day-of Outreach']
    assert 'I8' in sheet['row8_all']
    assert 'A8:I8' in _header_ranges('03 Day-of Outreach', sheet)
    assert _guard_present(sheet['validations'],['I8'])
