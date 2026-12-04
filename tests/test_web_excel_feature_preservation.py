"""Minimal synthetic fixtures. No corporate spreadsheets or real ticket data."""
from __future__ import annotations

import zipfile

from triage.web_excel_feature_preservation import compare_features


ROOT = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'
DRAW = 'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing'
ART = 'http://schemas.openxmlformats.org/drawingml/2006/main'


def _fixture(path, *, filters=True, freeze=True, validations=True, picture=True, table=True, conditional=True):
    workbook = f'<workbook xmlns="{ROOT}" xmlns:r="{REL}"><sheets><sheet name="Tickets" sheetId="1" r:id="rId1"/></sheets></workbook>'
    rels = f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Target="worksheets/sheet1.xml" Type="{REL}/worksheet"/></Relationships>'
    autofilter = '<autoFilter ref="A1:B8"/>' if filters else ''
    pane = '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews>' if freeze else ''
    dv = '<dataValidations count="1"><dataValidation type="list" sqref="A2:A100"><formula1>"Open,Done"</formula1></dataValidation></dataValidations>' if validations else ''
    draw = '<drawing r:id="rId2"/>' if picture else ''
    cf = '<conditionalFormatting sqref="A2:A100"><cfRule type="expression" priority="1"><formula>$A2="Open"</formula></cfRule></conditionalFormatting>' if conditional else ''
    table_ref = '<tableParts count="1"><tablePart r:id="rId4"/></tableParts>' if table else ''
    worksheet = f'<worksheet xmlns="{ROOT}" xmlns:r="{REL}">{pane}<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Status</t></is></c></row></sheetData>{autofilter}{dv}{cf}{draw}{table_ref}</worksheet>'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('xl/workbook.xml', workbook)
        z.writestr('xl/_rels/workbook.xml.rels', rels)
        z.writestr('xl/worksheets/sheet1.xml', worksheet)
        if picture:
            if not table:
                z.writestr('xl/worksheets/_rels/sheet1.xml.rels', f'<Relationships xmlns="{PKG}"><Relationship Id="rId2" Type="{REL}/drawing" Target="../drawings/drawing1.xml"/></Relationships>')
            z.writestr('xl/drawings/drawing1.xml', f'<xdr:wsDr xmlns:xdr="{DRAW}" xmlns:a="{ART}" xmlns:r="{REL}"><xdr:oneCellAnchor><xdr:from><xdr:col>9</xdr:col><xdr:row>1</xdr:row></xdr:from><xdr:ext cx="500" cy="400"/><xdr:pic><xdr:blipFill><a:blip r:embed="rId3"/></xdr:blipFill></xdr:pic></xdr:oneCellAnchor></xdr:wsDr>')
            z.writestr('xl/drawings/_rels/drawing1.xml.rels', f'<Relationships xmlns="{PKG}"><Relationship Id="rId3" Type="{REL}/image" Target="../media/image1.png"/></Relationships>')
            z.writestr('xl/media/image1.png', b'fake-png-content-for-synthetic-test')
        if table:
            if picture:
                current = f'<Relationships xmlns="{PKG}"><Relationship Id="rId2" Type="{REL}/drawing" Target="../drawings/drawing1.xml"/><Relationship Id="rId4" Type="{REL}/table" Target="../tables/table1.xml"/></Relationships>'
            else:
                current = f'<Relationships xmlns="{PKG}"><Relationship Id="rId4" Type="{REL}/table" Target="../tables/table1.xml"/></Relationships>'
            z.writestr('xl/worksheets/_rels/sheet1.xml.rels', current)
            z.writestr('xl/tables/table1.xml', f'<table xmlns="{ROOT}" id="1" name="Tickets" displayName="Tickets" ref="A1:B8"><autoFilter ref="A1:B8"/><tableColumns count="2"><tableColumn id="1" name="Status"/><tableColumn id="2" name="Ticket"/></tableColumns></table>')


def test_preserves_all_user_features(tmp_path):
    a, b = tmp_path / 'baseline.xlsx', tmp_path / 'preserved.xlsx'
    _fixture(a)
    _fixture(b)
    assert compare_features(a, b)['pass'] is True


def test_catches_lost_filters_and_frozen_panes(tmp_path):
    a, b = tmp_path / 'baseline.xlsx', tmp_path / 'regressed.xlsx'
    _fixture(a)
    _fixture(b, filters=False, freeze=False)
    result = compare_features(a, b)
    assert result['pass'] is False
    assert {x['code'] for x in result['issues']} == {'filters_changed', 'panes_changed'}


def test_catches_missing_dropdowns_and_guidance_picture(tmp_path):
    a, b = tmp_path / 'baseline.xlsx', tmp_path / 'regressed.xlsx'
    _fixture(a)
    _fixture(b, validations=False, picture=False)
    codes = {x['code'] for x in compare_features(a, b)['issues']}
    assert codes == {'validations_changed', 'images_changed'}


def test_catches_lost_table_and_conditional_formatting(tmp_path):
    a, b = tmp_path / 'baseline.xlsx', tmp_path / 'regressed.xlsx'
    _fixture(a)
    _fixture(b, table=False, conditional=False)
    codes = {x['code'] for x in compare_features(a, b)['issues']}
    assert codes == {'tables_changed', 'conditional_formats_changed'}


def _formula_field_fixture(path, *, protection=True, formula_locked=True,
                           input_locked=False, stop=True):
    """Synthetic test cells only: no operator/client workbook contents."""
    workbook = f'<workbook xmlns="{ROOT}" xmlns:r="{REL}"><sheets><sheet name="Survey" sheetId="1" r:id="rId1"/></sheets></workbook>'
    rels = f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Target="worksheets/sheet1.xml" Type="{REL}/worksheet"/></Relationships>'
    styles = f'<styleSheet xmlns="{ROOT}"><cellXfs count="3"><xf/><xf applyProtection="1"><protection locked="0"/></xf><xf applyProtection="1"><protection locked="1"/></xf></cellXfs></styleSheet>'
    source_style = 2 if formula_locked else 1
    entry_style = 2 if input_locked else 1
    sheet_protection = '<sheetProtection sheet="1" selectLockedCells="0" selectUnlockedCells="0"/>' if protection else ''
    error_style = 'stop' if stop else 'warning'
    validation = f'<dataValidations count="1"><dataValidation type="list" errorStyle="{error_style}" showErrorMessage="1" sqref="J2:J80"><formula1>"Desktop,Laptop"</formula1></dataValidation></dataValidations>'
    sheet = (
        f'<worksheet xmlns="{ROOT}"><sheetData><row r="2">'
        f'<c r="A2" s="{source_style}"><f>IF(J2="","","HRL-"&amp;J2)</f></c>'
        f'<c r="J2" s="{entry_style}" t="s"><v>0</v></c>'
        '</row></sheetData>' + sheet_protection + validation + '</worksheet>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/styles.xml", styles)
        z.writestr("xl/worksheets/sheet1.xml", sheet)


def test_formula_only_guard_accepts_locked_formula_unlocked_entry(tmp_path):
    baseline, same = tmp_path / "baseline.xlsx", tmp_path / "same.xlsx"
    _formula_field_fixture(baseline)
    _formula_field_fixture(same)
    assert compare_features(baseline, same)["pass"] is True


def test_formula_only_guard_rejects_missing_protection(tmp_path):
    baseline, changed = tmp_path / "baseline.xlsx", tmp_path / "changed.xlsx"
    _formula_field_fixture(baseline)
    _formula_field_fixture(changed, protection=False)
    codes = {i["code"] for i in compare_features(baseline, changed)["issues"]}
    assert "sheet_protection_changed" in codes


def test_formula_only_guard_rejects_unlocked_formula(tmp_path):
    baseline, changed = tmp_path / "baseline.xlsx", tmp_path / "changed.xlsx"
    _formula_field_fixture(baseline)
    _formula_field_fixture(changed, formula_locked=False)
    codes = {i["code"] for i in compare_features(baseline, changed)["issues"]}
    assert "formula_cells_changed" in codes


def test_formula_only_guard_rejects_locked_input(tmp_path):
    baseline, changed = tmp_path / "baseline.xlsx", tmp_path / "changed.xlsx"
    _formula_field_fixture(baseline)
    _formula_field_fixture(changed, input_locked=True)
    codes = {i["code"] for i in compare_features(baseline, changed)["issues"]}
    assert "locked_nonformula_cells_changed" in codes


def test_formula_only_guard_rejects_stop_downgrade_to_warning(tmp_path):
    baseline, changed = tmp_path / "baseline.xlsx", tmp_path / "changed.xlsx"
    _formula_field_fixture(baseline)
    _formula_field_fixture(changed, stop=False)
    codes = {i["code"] for i in compare_features(baseline, changed)["issues"]}
    assert "validations_changed" in codes
