"""OSSIE2 (29 December 2026): fabric_backend/safe_yaml.py, the reader for a document somebody else wrote.

It gives what PyYAML's BaseLoader gives (names stay text) for every YAML file in this repository and for generated
documents in every style PyYAML writes, refuses what can grow or run, and stays inside its limits on hostile input."""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

import pytest
import yaml

from fabric_backend import safe_yaml
from fabric_backend.safe_yaml import SafeYamlError, load

ROOT = Path(__file__).resolve().parents[1]
NONE = {"", "~", "null", "Null", "NULL"}
TEXTS = ["order_id", "a b", "a: b", "a #b", "#c", "- d", "'q'", "say \"hi\"", "null", "~", "", " lead", "trail ", "2026", "2.0", "yes",
         "[x]", "{y}", "a,b", "å ö", "line1\nline2", "line1\nline2\n", "x\n\n\n", "a\n  b\nc\n", "&a", "*s", "!t", "%p", "@r", "`q`", "x:",
         "DATE_TRUNC('m', d)", "long " * 30, "\ttab", "?", "-", "|", ">", "a\\b", "=", "<<x"]


def same(got, want) -> bool:
    """BaseLoader reads null and an empty plain value as text; here they are None, unless they were quoted."""
    if isinstance(want, dict):
        return isinstance(got, dict) and list(got) == list(want) and all(same(got[k], want[k]) for k in want)
    if isinstance(want, list):
        return isinstance(got, list) and len(got) == len(want) and all(same(a, b) for a, b in zip(got, want))
    return got == want or (got is None and want in NONE)


def made(rnd: random.Random, depth: int = 0):
    kind = rnd.random()
    if depth > 3 or kind < .4:
        return rnd.choice(TEXTS)
    if kind < .7:
        return {rnd.choice(["name", "a b", "a: b", "q'1", "from_columns", "é"]) + str(i): made(rnd, depth + 1) for i in range(rnd.randint(0, 4))}
    return [made(rnd, depth + 1) for _ in range(rnd.randint(0, 4))]


@pytest.mark.parametrize("path", sorted({p for d in ("contrib", "data_products", ".github") for p in (ROOT / d).rglob("*.y*ml")}
                                        ), ids=lambda p: p.name)
def test_the_repositorys_yaml_reads_as_pyyaml_reads_it(path):
    text = path.read_text(encoding="utf-8")
    try:
        got = load(text)
    except SafeYamlError as e:                                   # refused is an answer; another reading is not
        assert any(w in str(e) for w in ("an anchor", "an alias", "a tag", "a second document", "at most")), e
        return
    assert same(got, yaml.load(text, Loader=yaml.BaseLoader))


def test_what_pyyaml_writes_reads_back_in_every_style():
    rnd = random.Random(282)
    for _ in range(600):
        value = {"r": made(rnd), "s": made(rnd)}
        text = yaml.safe_dump(value, default_flow_style=rnd.choice([True, False, None]), width=rnd.choice([20, 40, 80, 1000]),
                              indent=rnd.choice([2, 4]), allow_unicode=rnd.choice([True, False]), sort_keys=False,
                              default_style=rnd.choice([None, None, "'", '"']), explicit_start=rnd.choice([True, False]))
        assert same(load(text), yaml.load(text, Loader=yaml.BaseLoader)), text


def test_no_yaml_library_is_imported(monkeypatch):
    monkeypatch.setitem(sys.modules, "yaml", None)
    assert load("version: 0.3.0.dev0\ndatasets:\n- name: orders\n  primary_key: [order_id]\n") == {
        "version": "0.3.0.dev0", "datasets": [{"name": "orders", "primary_key": ["order_id"]}]}


@pytest.mark.parametrize("text, word", [
    ("a: &x [1]\nb: *x\n", "an anchor"), ("a: *x\n", "an alias"), ("a: !!python/object/apply:os.system ['true']\n", "a tag"),
    ("!t\na: b\n", "a tag"), ("%YAML 1.2\n---\na: b\n", "a directive"), ("a: 1\n---\nb: 2\n", "a second document"),
    ("a:\n\tb: 1\n", "tab"), ("a: 1\na: 2\n", "twice"), ("a: b\x07c\n", "a control character"), ("a: b\u2028c\n", "a control character"),
    ("? a\n: b\n", "explicit key"), ("a: 'b\n", "no end"), ('{"a": 1, "a": 2}', "twice"),
])
def test_what_is_refused_says_the_line_and_not_the_text(text, word):
    with pytest.raises(SafeYamlError) as e:
        load(text)
    assert word in str(e.value), e.value
    assert "os.system" not in str(e.value) and ("line " in str(e.value) or text.startswith("{"))


def test_a_merge_key_does_not_merge():
    with pytest.raises(SafeYamlError):
        load("a: {b: 1}\nc:\n  <<: *a\n")


def test_the_limits_hold():
    with pytest.raises(SafeYamlError, match="at most"):
        load("a: " + "x" * safe_yaml.MAX_BYTES)
    with pytest.raises(SafeYamlError, match="more than 50,000 values"):
        load("- a\n" * (safe_yaml.MAX_NODES + 1))
    for deep in ("[" * 40 + "]" * 40, "- " * 40 + "a", '{"a":' * 40 + "1" + "}" * 40, "".join(" " * i + "a:\n" for i in range(40))):
        with pytest.raises(SafeYamlError, match="more than 30 levels"):
            load(deep)


def test_hostile_text_is_answered_without_a_long_wait():
    n = safe_yaml.MAX_BYTES
    texts = ["a: " + "[" * (n - 5), "{" * (n - 1), "a" + ":" * (n - 3), "a: '" + "''" * (n // 2 - 4), "a: " + " " * (n - 8) + "b",
             "a: >\n" + " b\n\n" * (n // 4 - 3), "a:\n" + " b\n" * (n // 3 - 2), "a: b" + "\n" * (n - 10) + " c: d",
             '{"' + '\\"' * (n // 2 - 5), "a: [" + "\n" * (n - 20) + "b]", '{"a":' * (n // 6 - 1)]
    for text in texts:
        began = time.process_time()
        try:
            load(text)
        except SafeYamlError:
            pass
        assert time.process_time() - began < 10, text[:20]
