"""The data product files read without a YAML library (round DPROD1, 28 December 2026).

The server image installs `.[server]`, which has no PyYAML (tests/test_src3_no_yaml.py), so the catalog of data products
could not be opened there. This reads the layout those files are written in and nothing more: block maps and block
lists, flow maps and lists on one line, plain and double-quoted scalars, and comment lines. Anything else raises
ValueError; tests/test_dprod1_product_suggestions.py checks that every file reads as yaml.safe_load reads it."""
from __future__ import annotations

import json
import re

_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_ /.\-]*):(?: +(.*))?$")
_WORDS = {"true": True, "false": False, "null": None, "~": None}


def _plain(text: str):
    text = text.strip()
    if text.startswith('"'):
        return json.loads(text)
    if text in _WORDS:
        return _WORDS[text]
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    if not text or text[0] in "'|>&*!%@`?" or ": " in text or " #" in text or text.lower() in ("yes", "no", "on", "off"):
        raise ValueError(f"not in the layout of the data product files: {text!r}")
    return text


def _flow(text: str, i: int):
    """The flow value that starts at text[i], and the index after it."""
    while text[i] == " ":
        i += 1
    if text[i] == '"':
        value, end = json.JSONDecoder().raw_decode(text, i)
        return value, end
    if text[i] in "[{":
        close, out = ("]", []) if text[i] == "[" else ("}", {})
        i += 1
        while True:
            while text[i] in " ,":
                i += 1
            if text[i] == close:
                return out, i + 1
            if close == "]":
                v, i = _flow(text, i)
                out.append(v)
            else:
                k, sep, _ = text[i:].partition(":")
                if not sep:
                    raise ValueError(f"no key in {text!r}")
                v, i = _flow(text, i + len(k) + 1)
                out[k.strip()] = v
    end = i
    while end < len(text) and text[end] not in ",]}":
        end += 1
    return _plain(text[i:end]), end


def _value(text: str):
    text = text.strip()
    if text[0] not in "[{":
        return _plain(text)
    try:
        value, end = _flow(text, 0)
    except IndexError:
        raise ValueError(f"a flow value that does not end on its line: {text!r}") from None
    if text[end:].strip():
        raise ValueError(f"text after a flow value: {text!r}")
    return value


def _block(rows: list[tuple[int, str]], i: int):
    """The block that starts at rows[i] (its indentation is the first row's), and the index after it."""
    indent, first = rows[i]
    if first.startswith("- "):
        out: list = []
        while i < len(rows) and rows[i][0] == indent and rows[i][1].startswith("- "):
            rest = rows[i][1][2:]
            if _KEY.match(rest) and rest[0] not in '"[{':          # "- id: customer": a map that starts on the dash's line
                rows[i] = (indent + 2, rest)
                v, i = _block(rows, i)
            else:
                v, i = _value(rest), i + 1
            out.append(v)
        return out, i
    found: dict = {}
    while i < len(rows) and rows[i][0] == indent and not rows[i][1].startswith("- "):
        m = _KEY.match(rows[i][1])
        if not m:
            raise ValueError(f"not a key: {rows[i][1]!r}")
        if m.group(1) in found:
            raise ValueError(f"the key {m.group(1)!r} twice")
        i += 1
        if m.group(2):
            found[m.group(1)] = _value(m.group(2))
        elif i < len(rows) and (rows[i][0] > indent or (rows[i][0] == indent and rows[i][1].startswith("- "))):
            found[m.group(1)], i = _block(rows, i)
        else:
            found[m.group(1)] = None
    if i < len(rows) and rows[i][0] > indent:
        raise ValueError(f"unexpected indentation: {rows[i][1]!r}")
    return found, i


def load(text: str):
    rows = [(len(x) - len(x.lstrip(" ")), x.strip()) for x in text.splitlines()
            if x.strip() and not x.lstrip().startswith("#")]
    if not rows:
        return None
    value, end = _block(rows, 0)
    if end != len(rows):
        raise ValueError(f"not read to the end: {rows[end][1]!r}")
    return value
