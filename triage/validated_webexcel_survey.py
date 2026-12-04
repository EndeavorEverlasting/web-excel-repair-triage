"""Rebuild the operator-approved Excel-for-Web survey from a private input XLSX.

Validated against the 2026-12-04 seven-tab, validation-only user-accepted
two-site survey artifact. The private XLSX is a *runtime input*, never a repo
fixture. Uses artifact_tool for all spreadsheet edits and OOXML for audits.
No worksheet protection; direct-entry Stop data validation protects formulas and
headers within Excel's documented limitations. Copy/paste is not prevented.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RE_ADR = re.compile(r'^([A-Z]+)(\d+)$')
SCHEMA = 'webexcel-validation-only/v1'
FORMULA_ERROR = {
    'style': 'stop', 'title': '⛔ Calculated field — do not edit',
    'message': 'This cell is calculated automatically. Enter or correct the source data instead.',
}
HEADER_ERROR = {
    'style': 'stop', 'title': '⛔ Survey header — do not edit',
    'message': 'This column header is part of the survey schema. Enter data in the rows below.',
}
POLICY_UPDATES = {
    'SEM-P01': ('Data validation (custom FALSE / STOP)',
                'Formula cells receive STOP validation against direct manual replacement; no sheet protection enabled.'),
    'SEM-P02': ('Technician input cells stay editable',
                'No sheet protection. Technician entry cells retain their applicable validation, including STOP lists.'),
    'SEM-V03': ('Paste/fill can bypass data validation',
                'Excel validation does not guarantee immutability: paste/fill can overwrite formulas or validation rules.'),
    'SEM-C01': ('PENDING Excel Web direct-entry test',
                'Test manual edits to formula/header cells, valid technician entry, recalculation, and paste/fill behavior.'),
    'SEM-G01': ('Formula/header STOP validation; no sheet restriction',
                'Do not claim formula cells are truly locked. Data validation discourages direct changes, not all overwrites.'),
}


class WorkbookAcceptanceError(ValueError):
    pass


def _strings(z: ZipFile) -> list[str]:
    if 'xl/sharedStrings.xml' not in z.namelist():
        return []
    return [ ''.join(t.text or '' for t in si.iter(NS + 't'))
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall(NS + 'si') ]


def _sheet_paths(z: ZipFile):
    """Read actual worksheet relationships; never guess sheet index/path identity."""
    package = 'http://schemas.openxmlformats.org/package/2006/relationships'
    office = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    book = ET.fromstring(z.read('xl/workbook.xml'))
    relroot = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    rels = {item.attrib['Id']: item.attrib['Target'] for item in relroot.findall(f'{{{package}}}Relationship')}
    for item in book.find(NS+'sheets'):
        name = item.get('name')
        target = rels[item.get(f'{{{office}}}id')]
        path = target.lstrip('/') if target.startswith('/') else 'xl/' + target.removeprefix('./')
        if path not in z.namelist():
            raise WorkbookAcceptanceError(f'broken worksheet relationship: {name}')
        yield name, path


def _normalize_split(value: str | None) -> str | None:
    return format(float(value), 'g') if value is not None else None


def _repair_opc_manifest(path: Path) -> None:
    """Repair the packaging MIME table only; never mutate worksheet XML.

    artifact_tool currently writes the workbook-main MIME as the default for
    every XML file. Excel for the web may tolerate it, but stricter validators
    expect generic XML default plus an explicit workbook override. This ZIP
    operation changes only [Content_Types].xml, not cells, formulas or styles.
    """
    content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml'
    with ZipFile(path) as z:
        raw=z.read('[Content_Types].xml')
        if b'Extension="xml"' not in raw:
            raise WorkbookAcceptanceError('missing xml Content_Type default')
        root=ET.fromstring(raw)
        ns='{http://schemas.openxmlformats.org/package/2006/content-types}'
        defaults=root.findall(ns+'Default')
        xml_defaults=[d for d in defaults if d.get('Extension')=='xml']
        if len(xml_defaults)!=1:
            raise WorkbookAcceptanceError('ambiguous xml Content_Type defaults')
        xml_defaults[0].set('ContentType','application/xml')
        overrides=[x for x in root.findall(ns+'Override') if x.get('PartName')=='/xl/workbook.xml']
        if len(overrides)>1:
            raise WorkbookAcceptanceError('ambiguous workbook override')
        if overrides:
            overrides[0].set('ContentType',content_type)
        else:
            ET.SubElement(root,ns+'Override',PartName='/xl/workbook.xml',ContentType=content_type)
        ET.register_namespace('','http://schemas.openxmlformats.org/package/2006/content-types')
        patched=ET.tostring(root,encoding='utf-8',xml_declaration=True)
        if patched==raw:return
        replacement=path.with_name(path.name+'.repack')
        with ZipFile(replacement,'w') as out:
            for info in z.infolist():
                out.writestr(info,patched if info.filename=='[Content_Types].xml' else z.read(info.filename))
    replacement.replace(path)


def _package_issues(path: Path) -> list[str]:
    """Reject common Excel Web OOXML transport failures before publication."""
    problems=[]
    with ZipFile(path) as z:
        parts=set(z.namelist())
        if "[Content_Types].xml" not in parts:
            problems.append("missing_content_types")
        else:
            ct=z.read("[Content_Types].xml").decode("utf-8",errors="replace")
            if "/xl/workbook.xml" not in ct or "spreadsheetml.sheet.main+xml" not in ct:
                problems.append("invalid_workbook_content_type")
        if "xl/workbook.xml" not in parts or "xl/_rels/workbook.xml.rels" not in parts:
            problems.append("missing_workbook_or_relationships")
        for filename in parts:
            if filename.startswith("xl/externalLinks/") or "calcChain" in filename:
                problems.append("unsafe_external_link_or_calc_chain")
            if filename.endswith(".xml") or filename.endswith(".rels"):
                content=z.read(filename)
                try:
                    ET.fromstring(content)
                except ET.ParseError:
                    problems.append("malformed_xml:"+filename)
                text=content.decode("utf-8",errors="replace")
                if "ns0:" in text or "xmlns:ns0" in text:
                    problems.append("namespace_pollution:"+filename)
                if 't="inlineStr"' in text:
                    problems.append("inline_string_transport_risk:"+filename)
                if "#REF!" in text:
                    problems.append("literal_broken_reference:"+filename)
    return problems


def _snapshot(path: Path) -> dict:
    """Private in-memory semantic snapshot. Only counts and issue codes print."""
    result = {}
    with ZipFile(path) as z:
        strings = _strings(z)
        for name, part in _sheet_paths(z):
            root = ET.fromstring(z.read(part))
            cells, formulas, populated_row1, header_row8, row8_all = {}, {}, set(), set(), set()
            empty_shared = []
            for c in root.findall(f'{NS}sheetData/{NS}row/{NS}c'):
                address = c.get('r', '')
                if re.fullmatch('[A-Z]+8',address): row8_all.add(address)
                fm = c.find(NS+'f')
                v = c.find(NS+'v')
                inline = c.find(NS+'is')
                if fm is not None:
                    formulas[address] = (fm.text or '', tuple(sorted(fm.attrib.items())))
                else:
                    kind = c.get('t', '')
                    if kind == 's' and v is not None:
                        index = int(v.text or '0')
                        if index >= len(strings):
                            raise WorkbookAcceptanceError(f'invalid shared string index in {name}')
                        value = ('str', strings[index])
                        if not strings[index]: empty_shared.append(address)
                    elif kind == 'inlineStr':
                        value = ('str', ''.join(t.text or '' for t in inline.iter(NS+'t')) if inline is not None else '')
                    elif kind == 'b':
                        value = ('bool', v.text if v is not None else '0')
                    elif v is not None and v.text is not None:
                        # Decimal canonicalization is intentionally left to the
                        # acceptance comparison; do not coerce identifiers.
                        value = (kind or 'num', v.text)
                    else:
                        value = ('empty', '')
                    cells[address] = value
                    if re.fullmatch('[A-Z]+1', address) and value[1]: populated_row1.add(address)
                    if re.fullmatch('[A-Z]+8', address) and value[1]: header_row8.add(address)
            dvs = []
            dvnode = root.find(NS+'dataValidations')
            if dvnode is not None:
                for dv in dvnode.findall(NS+'dataValidation'):
                    dvs.append({
                        'sqref':dv.get('sqref',''), 'type':dv.get('type',''),
                        'style':dv.get('errorStyle',''),
                        'alert': dv.get('showErrorMessage',''),
                        'formula':(dv.findtext(NS+'formula1') or ''),
                    })
            merges = sorted(c.get('ref') for c in root.findall(f'{NS}mergeCells/{NS}mergeCell'))
            cfs = [(n.get('sqref'),len(n.findall(NS+'cfRule'))) for n in root.findall(NS+'conditionalFormatting')]
            result[name] = {
                'cells':cells, 'formulas':formulas, 'row1':populated_row1,
                'row8':header_row8, 'row8_all':row8_all, 'empty_shared':empty_shared, 'validations':dvs,
                'merges':merges, 'conditional':cfs,
                'protection':root.find(NS+'sheetProtection') is not None,
                'panes':tuple((n.get('state'),_normalize_split(n.get('xSplit')),_normalize_split(n.get('ySplit'))) for n in root.findall(f'{NS}sheetViews/{NS}sheetView/{NS}pane')),
            }
    return result


def _colnum(letters: str) -> int:
    n=0
    for char in letters: n=n*26+ord(char)-64
    return n


def _column(index: int) -> str:
    s=''
    while index:
        index,rem=divmod(index-1,26)
        s=chr(65+rem)+s
    return s


def _contains(sqref: str, addr: str) -> bool:
    match=RE_ADR.fullmatch(addr)
    if not match:return False
    col,row=_colnum(match.group(1)),int(match.group(2))
    for part in sqref.split():
        lo,hi = (part.split(':')+[part])[:2] if ':' in part else (part,part)
        a,b=RE_ADR.fullmatch(lo.replace('$','')),RE_ADR.fullmatch(hi.replace('$',''))
        if a and b and _colnum(a.group(1))<=col<=_colnum(b.group(1)) and int(a.group(2))<=row<=int(b.group(2)):
            return True
    return False


def _formula_ranges(formulas: dict) -> list[str]:
    columns=defaultdict(set)
    for address in formulas:
        m=RE_ADR.fullmatch(address)
        if not m:raise WorkbookAcceptanceError('invalid formula cell coordinate')
        columns[m.group(1)].add(int(m.group(2)))
    ranges=[]
    for col,rs in columns.items():
        rs=sorted(rs)
        start=end=rs[0]
        for r in rs[1:]+[None]:
            if r is not None and r==end+1:
                end=r
                continue
            ranges.append(f'{col}{start}' if start==end else f'{col}{start}:{col}{end}')
            if r is not None:start=end=r
    return ranges


def _header_ranges(name: str, snap: dict) -> list[str]:
    row1=snap['row1']
    # Header schema identified by actual content, never by worksheet name.
    is_table = len(row1)>=4
    guarded=['A1:'+_column(max(_colnum(RE_ADR.fullmatch(a).group(1)) for a in row1))+'1'] if is_table else (['A1'] if 'A1' in row1 else [])
    if not is_table and len(snap['row8'])>=7 and 'A8' in snap['row8']:
        # Preserve deliberately blank reserved header cells inside the styled
        # operational header run; accepted reference includes one such column.
        points=snap.get('row8_all', snap['row8'])
        guarded.append('A8:'+_column(max(_colnum(RE_ADR.fullmatch(a).group(1)) for a in points))+'8')
    return guarded


def _is_guard(rule: dict) -> bool:
    return rule['type']=='custom' and rule['style']=='stop' and rule['alert'] in ('1','true','True') and rule['formula'].upper().lstrip('=')=='FALSE'


def _guard_present(rules: list[dict], cells: list[str]) -> bool:
    guards=[d for d in rules if _is_guard(d)]
    return all(any(_contains(d['sqref'],a) for d in guards) for a in cells)


def _area_cells(area: str) -> list[str]:
    start,end=(area.split(':')+[area])[:2] if ':' in area else (area,area)
    a,b=RE_ADR.fullmatch(start),RE_ADR.fullmatch(end)
    if not a or not b:raise WorkbookAcceptanceError('invalid header/formula area')
    return [f'{_column(c)}{r}' for c in range(_colnum(a.group(1)),_colnum(b.group(1))+1) for r in range(int(a.group(2)),int(b.group(2))+1)]


def verify(source: Path, output: Path, *, expected: Path | None = None) -> dict:
    src=_snapshot(source);out=_snapshot(output)
    golden=_snapshot(expected) if expected else None
    problems=_package_issues(output); details={}
    if list(src)!=list(out):problems.append('worksheet_names_or_order_changed')
    for name,baseline in src.items():
        if name not in out:continue
        x=out[name]
        if x['protection']:problems.append(f'{name}:sheet_protection_enabled')
        if x['formulas']!=baseline['formulas']:problems.append(f'{name}:formula_changed')
        if x['merges']!=baseline['merges']:problems.append(f'{name}:merged_ranges_changed')
        if x['conditional']!=baseline['conditional']:problems.append(f'{name}:conditional_formatting_changed')
        if x['panes']!=baseline['panes']:problems.append(f'{name}:frozen_pane_changed')
        # Notes may change only in G/H fields selected by stable SEM IDs.
        exceptions=set()
        if any(c[1]=='SEM-P01' for c in baseline['cells'].values()):
            for a,v in baseline['cells'].items():
                if a.startswith('A') and v[1] in POLICY_UPDATES:
                    m=RE_ADR.fullmatch(a)
                    if m:exceptions.update((f'G{m.group(2)}',f'H{m.group(2)}'))
        for address in set(x['cells'])|set(baseline['cells']):
            one=baseline['cells'].get(address,('empty',''))
            two=x['cells'].get(address,('empty',''))
            # Blank shared strings can switch encoding from str to empty without
            # changing meaning; nonempty and leading-zero values must not.
            if address not in exceptions and one!=two and not (one[1]==two[1]==''):
                problems.append(f'{name}:data_changed:{address}')
        guards=[v for v in x['validations'] if _is_guard(v)]
        for cell in x['formulas']:
            if not any(_contains(v['sqref'],cell) for v in guards):problems.append(f'{name}:formula_guard_missing:{cell}')
        for area in _header_ranges(name,baseline):
            for cell in _area_cells(area):
                if not any(_contains(v['sqref'],cell) for v in guards):problems.append(f'{name}:header_guard_missing:{cell}')
        # Every original input validation must survive unchanged; special
        # rules for genuine identifier mismatches remain warnings.
        for prior in baseline['validations']:
            if not any(all(other[k]==prior[k] for k in ('sqref','type','style','formula')) for other in x['validations']):
                problems.append(f'{name}:input_validation_removed:{prior["sqref"]}')
        details[name]={'formulas':len(x['formulas']),'guards':len(guards),
            'input_rules_preserved':sum(not _is_guard(v) for v in baseline['validations']),
            'sheet_protection':x['protection']}
    if golden:
        if list(golden)!=list(out):problems.append('golden_sheet_order_mismatch')
        for name,reference in golden.items():
            if name not in out:continue
            x=out[name]
            for prop in ('formulas','merges','conditional','panes'):
                if x[prop]!=reference[prop]:problems.append(f'{name}:golden_{prop}_mismatch')
            accepted_guards=sorted((v['sqref'],v['type'],v['style'],v['formula'],v['alert']) for v in reference['validations'])
            actual_guards=sorted((v['sqref'],v['type'],v['style'],v['formula'],v['alert']) for v in x['validations'])
            if accepted_guards!=actual_guards:problems.append(f'{name}:golden_validation_signature_mismatch')
            # Avoid depending on volatile serialization of metadata: compare
            # the actual values and presence of Stop formula/header coverage.
            for address in set(reference['cells'])|set(x['cells']):
                a=reference['cells'].get(address,('empty',''))
                b=x['cells'].get(address,('empty',''))
                if a!=b and not(a[1]==b[1]==''):
                    problems.append(f'{name}:golden_value_mismatch:{address}')
    if expected:
        def support_parts(path):
            with ZipFile(path) as z:
                return {n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()
                        if n=='xl/styles.xml' or n.startswith(('xl/theme/','xl/comments','xl/drawings/','xl/media/','xl/tables/'))}
        if support_parts(expected)!=support_parts(output):
            problems.append('golden_styles_comments_media_or_tables_mismatch')
    return {'schema':SCHEMA, 'pass':not problems, 'problems':problems[:30],
            'failure_count':len(problems),'sheets':details,'formula_count':sum(t['formulas'] for t in details.values()),
            'golden_comparison':expected is not None,
            'proof_ceiling':'XLSX_SEMANTICS_NOT_EXCEL_WEB_UI'}


def build(source: Path, output: Path, *, accepted: Path | None = None) -> dict:
    if source.resolve()==output.resolve():raise WorkbookAcceptanceError('refuse to overwrite input')
    source_info=_snapshot(source)
    try:
        from artifact_tool import Blob, SpreadsheetFile
    except ImportError as exc:
        raise WorkbookAcceptanceError('ARTIFACT_TOOL_RUNTIME_UNAVAILABLE: build requires the vetted artifact_tool runtime; verify remains portable') from exc
    wb=SpreadsheetFile.import_xlsx(Blob.load(str(source)))
    applied=[]
    def apply(name: str, area: str, kind: str) -> None:
        ws=wb.worksheets.get_item(name)
        ws.get_range(area).data_validation={
            'rule':{'type':'custom','formula1':'=FALSE'}, 'ignoreBlanks':False,
            'errorAlert':HEADER_ERROR if kind=='header' else FORMULA_ERROR,
            'prompt':{'showPrompt':True,
                'title':'Header — fixed schema' if kind=='header' else 'Automatic formula',
                'message':'Leave this heading unchanged.' if kind=='header' else 'Use the technician entry fields; this result recalculates.'}}
        applied.append((name,area,kind))
    for name,info in source_info.items():
        guards=[v for v in info['validations'] if _is_guard(v)]
        for area in _formula_ranges(info['formulas']):
            if not _guard_present(guards,_area_cells(area)):
                apply(name,area,'formula')
        for area in _header_ranges(name,info):
            if not _guard_present(guards,_area_cells(area)):
                apply(name,area,'header')
    for name,info in source_info.items():
        if any(value[1]=='SEM-P01' for value in info['cells'].values()):
            ws=wb.worksheets.get_item(name)
            for address,value in info['cells'].items():
                m=RE_ADR.fullmatch(address)
                if m and m.group(1)=='A' and value[1] in POLICY_UPDATES:
                    row=m.group(2)
                    ws.get_range(f'G{row}:H{row}').values=[list(POLICY_UPDATES[value[1]])]
    for name,info in source_info.items():
        ws=wb.worksheets.get_item(name)
        for address in info['empty_shared']:
            ws.get_range(address).values=[['']]
    # Export to a distinct temporary path; NEVER publish a failed candidate.
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='webexcel-survey-') as temp:
        stage=Path(temp)/'candidate.xlsx'
        SpreadsheetFile.export_xlsx(wb).save(str(stage))
        _repair_opc_manifest(stage)
        result=verify(source,stage,expected=accepted)
        if not result['pass']:
            raise WorkbookAcceptanceError('candidate failed: '+json.dumps(result['problems']))
        stage.replace(output)
    result['output_sha256']=hashlib.sha256(output.read_bytes()).hexdigest()
    result['new_rule_ranges']=len(applied)
    return result


def main(argv: list[str] | None=None) -> int:
    parser=argparse.ArgumentParser(description='Rebuild accepted Excel-for-Web validation-only survey from private original')
    sub=parser.add_subparsers(dest='operation',required=True)
    create=sub.add_parser('build')
    create.add_argument('--source',type=Path,required=True)
    create.add_argument('--output',type=Path,required=True)
    create.add_argument('--accepted-reference',type=Path)
    audit=sub.add_parser('verify')
    audit.add_argument('--source',type=Path,required=True)
    audit.add_argument('--candidate',type=Path,required=True)
    audit.add_argument('--accepted-reference',type=Path)
    args=parser.parse_args(argv)
    try:
        result=build(args.source,args.output,accepted=args.accepted_reference) if args.operation=='build' else verify(args.source,args.candidate,expected=args.accepted_reference)
    except (WorkbookAcceptanceError, OSError, KeyError,ValueError) as exc:
        print(json.dumps({'schema':SCHEMA,'pass':False,'error':str(exc)}))
        return 2
    print(json.dumps(result,sort_keys=True,indent=2))
    return 0 if result['pass'] else 1


if __name__=='__main__':
    raise SystemExit(main())
