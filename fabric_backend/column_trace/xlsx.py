"""An .xlsx file from rows of text and whole numbers, with the standard library only.

Every text is an inline string: a spreadsheet shows it and never works it out, whatever it begins with. Text that begins
with = + - @ also carries the "quote prefix" format, as if it had been typed after an apostrophe, so it stays text when
somebody edits the cell. An .xlsx has no separator and no decimal sign of its own, so it opens the same in a Swedish and an
English Excel; a CSV file does not."""
from __future__ import annotations

import io
import re
import zipfile

MAX_CELL = 32_000                        # Excel takes 32,767 characters in a cell
MAX_ROWS = 100_000
_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>\
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFE8E4F5"/></patternFill></fill></fills>\
<borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>\
<cellXfs count="4"><xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>\
<xf numFmtId="49" fontId="1" fillId="2" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>\
<xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" quotePrefix="1" applyNumberFormat="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>\
<xf numFmtId="1" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment vertical="top"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>"""


def _esc(s: str) -> str:
    s = _BAD.sub("\ufffd", s)
    s = re.sub(r"_(?=x[0-9A-Fa-f]{4}_)", "_x005F_", s)       # Excel reads _x0041_ in a string as a character
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def letter(i: int) -> str:
    out = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        out = chr(65 + r) + out
    return out


def _cell(ref: str, v, style: int | None = None) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, int) and not isinstance(v, bool):
        return f'<c r="{ref}" s="3"><v>{v}</v></c>'
    s = str(v)
    s = s if len(s) <= MAX_CELL else s[:MAX_CELL] + " (cut)"
    style = style if style is not None else 2 if s.lstrip()[:1] in ("=", "+", "-", "@") else 0
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{_esc(s)}</t></is></c>'


def workbook(sheets: list[tuple[str, list[str], list[list], list[int]]]) -> bytes:
    """[(name, header, rows, column widths)] -> the file's bytes. The same rows give the same bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def put(name: str, text: str) -> None:
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), text.encode("utf-8"), zipfile.ZIP_DEFLATED)
        head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        n = range(1, len(sheets) + 1)
        put("[Content_Types].xml", head + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in n) + "</Types>")
        put("_rels/.rels", head + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        names = "".join(f"<definedName name=\"_xlnm._FilterDatabase\" localSheetId=\"{i}\" hidden=\"1\">'{_esc(s[0])}'!$A$1:${letter(len(s[1]) - 1)}${min(len(s[2]), MAX_ROWS) + 1}</definedName>" for i, s in enumerate(sheets))
        put("xl/workbook.xml", head + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
            + "".join(f'<sheet name="{_esc(s[0])}" sheetId="{i}" r:id="rId{i}"/>' for i, s in zip(n, sheets)) + f"</sheets><definedNames>{names}</definedNames></workbook>")
        put("xl/_rels/workbook.xml.rels", head + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in n)
            + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        put("xl/styles.xml", _STYLES)
        for i, (_name, header, rows, widths) in zip(n, sheets):
            rows = rows[:MAX_ROWS]
            last = f"{letter(len(header) - 1)}{len(rows) + 1}"
            out = [head, '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">', f'<dimension ref="A1:{last}"/>',
                   '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>',
                   *(f'<col min="{k}" max="{k}" width="{w}" customWidth="1"/>' for k, w in enumerate(widths, 1)), "</cols><sheetData>",
                   '<row r="1">', *(_cell(f"{letter(k)}1", h, 1) for k, h in enumerate(header)), "</row>"]
            for r, row in enumerate(rows, 2):
                out += [f'<row r="{r}">', *(_cell(f"{letter(k)}{r}", v) for k, v in enumerate(row)), "</row>"]
            out.append(f'</sheetData><autoFilter ref="A1:{last}"/></worksheet>')
            put(f"xl/worksheets/sheet{i}.xml", "".join(out))
    return buf.getvalue()
