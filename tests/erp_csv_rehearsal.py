"""NR1 (30 November 2026): the rehearsal kit for a one-day pilot with an ERP customer on CSV exports.

Synthetic exports shaped like a Swedish manufacturing ERP's sales exports (customers, articles, order headers, order
rows, deliveries), written to tests/fixtures/erp_csv_rehearsal/connect/<table>/ in the layout the load notebook reads
from a lakehouse's Files/connect/. Every company name, article and figure is invented here; nothing comes from a
customer or a product's schema. Swedish column names, ';' as the delimiter, decimal commas (a thousands space in the
article prices), dates as yyyy-mm-dd, and the encodings as real exports vary:

    kunder/kunder.csv              windows-1252 (å, ä and ö as single bytes), no byte order mark
    artiklar/artiklar.csv          UTF-8 with a byte order mark
    orderhuvud/orderhuvud.csv      UTF-8
    orderrader/orderrader.csv      UTF-8
    leveranser/leveranser.xlsx     an Excel workbook (first sheet), written here with the standard library

The traps planted for the rehearsal to find (TRAPS):

    duplicate_key     the customer DUPLICATE_CUSTOMER is exported twice (two rows, two towns)
    orphan_row        one order row points at ORPHAN_ORDER, an order with no header
    leading_zeros     article numbers are six digits with leading zeros (000120), and two different articles are
                      004711 and 4711: as text they are two keys, read as a number they collide
    header_total      orderhuvud.ordervarde is the order's total; joined to its rows and summed it counts once per row

    python tests/erp_csv_rehearsal.py           print the tables and row counts
    python tests/erp_csv_rehearsal.py --write   write the fixture files and the load notebook

tests/test_nr1_erp_csv_rehearsal.py checks that the committed files are what this module writes, runs the tool
sequence on the rows, and tests/test_b3_connect_files_spark.py runs the load notebook on the files on a local Spark.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import sys
import zipfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXTURES = Path(__file__).parent / "fixtures" / "erp_csv_rehearsal"
CONNECT = FIXTURES / "connect"
NOTEBOOK = FIXTURES / "load_connect_files.ipynb"
SEED = 30112026
DUPLICATE_CUSTOMER = 10017
ORPHAN_ORDER = 59999
TWIN_ARTICLES = ("004711", "4711")

# table -> (columns, Spark type per column): what the notebook generated from the files should load
COLUMNS = {
    "kunder": [("kundnr", "bigint"), ("kundnamn", "string"), ("ort", "string"), ("land", "string"), ("kundkategori", "string")],
    "artiklar": [("artikelnr", "string"), ("benamning", "string"), ("enhet", "string"), ("varugrupp", "string"),
                 ("a_pris", "double")],
    "orderhuvud": [("ordernr", "bigint"), ("kundnr", "bigint"), ("orderdatum", "date"), ("leveransdatum", "date"),
                   ("saljare", "string"), ("valuta", "string"), ("ordervarde", "double")],
    "orderrader": [("ordernr", "bigint"), ("radnr", "bigint"), ("artikelnr", "string"), ("antal", "bigint"),
                   ("a_pris", "double"), ("belopp", "double")],
    "leveranser": [("leveransnr", "bigint"), ("ordernr", "bigint"), ("leveransdatum", "date"), ("kolli", "bigint"),
                   ("transportor", "string")],
}
FILES = {"kunder": "kunder.csv", "artiklar": "artiklar.csv", "orderhuvud": "orderhuvud.csv", "orderrader": "orderrader.csv",
         "leveranser": "leveranser.xlsx"}
ENCODINGS = {"kunder": "cp1252", "artiklar": "utf-8-sig", "orderhuvud": "utf-8", "orderrader": "utf-8"}

_FIRST = ["Ågrens", "Björkviks", "Östby", "Lindås", "Särö", "Hälle", "Norrå", "Kvarn", "Sjövik", "Älvdals", "Bergs", "Forsby",
          "Ekeby", "Råby", "Tallås", "Ängby", "Höglunds", "Mölle", "Vretens", "Strömsby"]
_SECOND = ["Mekaniska AB", "Svets & Smide AB", "Verkstad AB", "Industri AB", "Plåt AB", "Maskin AB"]
_TOWNS = [("Västerås", "SE"), ("Örebro", "SE"), ("Jönköping", "SE"), ("Gävle", "SE"), ("Borås", "SE"), ("Skövde", "SE"),
          ("Drammen", "NO"), ("Tampere", "FI")]
_ITEMS = [("Stålbalk HEA 100", "m", "STÅL"), ("Plåt 2 mm förzinkad", "kg", "PLÅT"), ("Mässingsbussning 12 mm", "st", "BEARB"),
          ("Svetstråd 1,0 mm", "kg", "FÖRBR"), ("Flänslager Ø 25", "st", "KÖP"), ("Hydraulslang ½\"", "m", "KÖP"),
          ("Konsol vänster", "st", "BEARB"), ("Konsol höger", "st", "BEARB"), ("Axel Ø 40 härdad", "st", "BEARB"),
          ("Skruv M8×30 rostfri", "st", "FÖRBR")]
_SELLERS = ["ALI", "BKÄ", "CÖS", "DNY"]
_CARRIERS = ["Egen bil", "Fraktbolaget Öst (påhittat)", "Hämtas av kund"]


class Rng:
    """A small generator of its own (as tests/f2_corpus.py), so the rows are the same on every Python version."""

    def __init__(self, seed: int):
        self.s = (seed * 2654435761 + 1) % 2**32

    def below(self, n: int) -> int:
        self.s = (self.s * 1664525 + 1013904223) % 2**32
        return (self.s >> 8) % n

    def pick(self, seq):
        return seq[self.below(len(seq))]


def rows() -> dict[str, list[tuple]]:
    """The tables as typed rows (int, str, Decimal, date), in the files' order. The trap rows are in them."""
    rng = Rng(SEED)
    kunder = []
    for i in range(40):
        town, country = rng.pick(_TOWNS)
        kunder.append((10001 + i, f"{_FIRST[i % len(_FIRST)]} {_SECOND[(i * 7) % len(_SECOND)]} (påhittat)", town, country,
                       rng.pick(["A", "B", "C"])))
    dup = next(r for r in kunder if r[0] == DUPLICATE_CUSTOMER)
    other_town = next(t for t, _ in _TOWNS if t != dup[2])
    kunder.insert(kunder.index(dup) + 1, (dup[0], dup[1], other_town, dup[3], dup[4]))          # trap: duplicate_key

    artiklar = []
    numbers = [f"{120 + 37 * i:06d}" for i in range(58)] + list(TWIN_ARTICLES)                  # trap: leading_zeros
    for i, nr in enumerate(numbers):
        name, unit, group = _ITEMS[i % len(_ITEMS)]
        variant = f" v{i // len(_ITEMS) + 1}" if i >= len(_ITEMS) else ""
        price = Decimal(rng.below(250000) + 500) / 100                                           # 5,00 .. 2 504,99
        artiklar.append((nr, name + variant, unit, group, price))
    price_of = {a[0]: a[4] for a in artiklar}

    orderhuvud, orderrader = [], []
    start = dt.date(2026, 9, 1)
    customers = [k[0] for k in kunder[:: 1]]
    for i in range(120):
        nr = 50001 + i
        day = start + dt.timedelta(days=rng.below(80))
        lines = []
        for line in range(1, rng.pick([1, 2, 2, 3, 3, 4]) + 1):
            art = rng.pick(numbers)
            qty = rng.pick([1, 2, 4, 5, 10, 25])
            lines.append((nr, line, art, qty, price_of[art], price_of[art] * qty))
        orderrader += lines
        total = sum(r[5] for r in lines)
        orderhuvud.append((nr, rng.pick(customers), day, day + dt.timedelta(days=rng.pick([3, 7, 14])), rng.pick(_SELLERS),
                           "SEK", total))
    orderrader.insert(len(orderrader) // 2, (ORPHAN_ORDER, 1, numbers[3], 2, price_of[numbers[3]],
                                             price_of[numbers[3]] * 2))                         # trap: orphan_row

    leveranser = []
    for i, h in enumerate(orderhuvud):
        if i % 6 == 5:                                                                         # some orders are not delivered yet
            continue
        leveranser.append((70001 + len(leveranser), h[0], h[3], rng.pick([1, 1, 2, 3]), rng.pick(_CARRIERS)))
    return {"kunder": kunder, "artiklar": artiklar, "orderhuvud": orderhuvud, "orderrader": orderrader,
            "leveranser": leveranser}


TRAPS = {
    "duplicate_key": "kunder.kundnr: one value (10017) on 2 rows",
    "orphan_row": "orderrader.ordernr -> orderhuvud: 1 row whose order has no header (59999)",
    "leading_zeros": "artiklar.artikelnr is text with leading zeros; 004711 and 4711 are two articles",
    "header_total": "orderhuvud.ordervarde is repeated on every order row in a join and summed once per row",
}


def text(v) -> str:
    """A value as the export writes it: a decimal comma, a thousands space from 1 000, dates as yyyy-mm-dd."""
    if v is None:
        return ""
    if isinstance(v, Decimal):
        whole, frac = f"{v:.2f}".split(".")
        sign, whole = ("-", whole[1:]) if whole.startswith("-") else ("", whole)
        groups = []
        while len(whole) > 3:
            groups.insert(0, whole[-3:])
            whole = whole[:-3]
        return sign + " ".join([whole] + groups) + "," + frac
    if isinstance(v, dt.date):
        return v.isoformat()
    return str(v)


def csv_bytes(table: str, data: list[tuple]) -> bytes:
    lines = [";".join(c for c, _ in COLUMNS[table])] + [";".join(_field(text(v)) for v in r) for r in data]
    body = "\r\n".join(lines) + "\r\n"                                                         # Windows line ends, as exports have
    return body.encode(ENCODINGS[table])


def _field(s: str) -> str:
    return '"' + s.replace('"', '""') + '"' if any(ch in s for ch in ';"\r\n') else s


def _xml(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def xlsx_bytes(table: str, data: list[tuple]) -> bytes:
    """A minimal workbook: one sheet, inline strings, numbers, and dates as serial numbers with the date format 14.
    Fixed zip times, so the bytes are the same on every run."""
    def cell(ref: str, v) -> str:
        if isinstance(v, dt.date):
            return f'<c r="{ref}" s="1"><v>{(v - dt.date(1899, 12, 30)).days}</v></c>'
        if isinstance(v, (int, Decimal)):
            return f'<c r="{ref}"><v>{v}</v></c>'
        return f'<c r="{ref}" t="inlineStr"><is><t>{_xml(str(v))}</t></is></c>'
    letters = "ABCDEFGHIJ"
    sheet_rows = []
    for i, r in enumerate([tuple(c for c, _ in COLUMNS[table])] + list(data), start=1):
        sheet_rows.append(f'<row r="{i}">' + "".join(cell(f"{letters[j]}{i}", v) for j, v in enumerate(r)) + "</row>")
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '</Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="{main}" xmlns:r="{rel}">'
        f'<sheets><sheet name="{table}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>'
        f'<Relationship Id="rId2" Type="{rel}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="{main}">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="14" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{main}">'
        "<sheetData>" + "".join(sheet_rows) + "</sheetData></worksheet>",
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in parts.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 11, 30, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, body.encode("utf-8"))
    return buf.getvalue()


def files() -> dict[str, bytes]:
    """connect/<table>/<file> -> its bytes."""
    data = rows()
    return {f"{t}/{FILES[t]}": (xlsx_bytes(t, data[t]) if FILES[t].endswith(".xlsx") else csv_bytes(t, data[t])) for t in COLUMNS}


def notebook_text(folder: Path = CONNECT) -> str:
    """The load notebook as `python -m fabric_backend.connect_files` writes it for the fixture folder."""
    from fabric_backend import connect_files as cf
    from fabric_backend.sap_demo36 import ipynb
    schema, settings, _ = cf.schema_from_files(folder)
    s = cf.spec(schema, csv=settings, owner="connect-files/bronze")
    return json.dumps(ipynb(cf.cells(s)), indent=1, ensure_ascii=False) + "\n"


def write() -> None:
    for name, data in files().items():
        path = CONNECT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    NOTEBOOK.write_text(notebook_text(), encoding="utf-8")


if __name__ == "__main__":
    if "--write" in sys.argv:
        write()
    for t, r in rows().items():
        print(f"{t}: {len(r)} rows")
