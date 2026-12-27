"""HARDEN1: one pass over the table names of a schema, asked many times.

The name rules of infer.py ask the same questions for every table or column: is this word another table's name, which
tables does this word abbreviate, which tables does the end of this name name. Asked table by table that grows with the
square of the number of tables. Here each table's names are read once and looked up, so planning a schema with many
tables takes time in proportion to its size.

The answers are the ones the rules gave before, in the same order (the order the names were given in). An index is made
inside one plan and never outlives it: the names depend on the schema's shared leading word (infer.shared_prefix).
"""
from __future__ import annotations

from bisect import bisect_left


class NameIndex:
    """`names`: the tables' names, in the order the answers keep."""

    def __init__(self, names):
        from . import infer
        self._infer = infer
        self.position: dict[str, int] = {}
        self._bases: dict[str, set[str]] = {}
        self._all: dict[str, set[str]] = {}
        self._by_base: dict[str, dict[str, None]] = {}          # a literal base -> the tables that answer to it
        self._by_any: dict[str, dict[str, None]] = {}           # the same, the synonym table's forms included
        for name in names:
            if name in self.position:
                continue
            self.position[name] = len(self.position)
            raw = self._bases[name] = infer._bases(name)
            both = self._all[name] = raw | infer._canon_bases(name)
            for b in raw:
                self._by_base.setdefault(b, {})[name] = None
            for b in both:
                self._by_any.setdefault(b, {})[name] = None
        self._firsts: dict[str, list[str]] | None = None

    def bases(self, name: str) -> set[str]:
        return self._bases[name]

    def all_bases(self, name: str) -> set[str]:
        """The literal bases and the synonym table's."""
        return self._all[name]

    def names_another(self, word: str, table: str, synonyms: bool = True) -> bool:
        """Whether `word` is a name of some other table than `table`."""
        hit = (self._by_any if synonyms else self._by_base).get(word)
        return bool(hit) and (len(hit) > 1 or table not in hit)

    def answering(self, words, synonyms: bool = False) -> list[str]:
        """The tables that answer to any of the words, in order."""
        index = self._by_any if synonyms else self._by_base
        found: set[str] = set()
        for w in words:
            found.update(index.get(w, ()))
        return sorted(found, key=self.position.__getitem__)

    def _read_first_words(self) -> None:
        self._firsts, self._by_form = {}, {}
        for name in self.position:
            self._firsts.setdefault(self._infer._first_word(name), []).append(name)
        for first in self._firsts:
            for form in self._infer._singulars(first) | {self._infer._canon([first])}:
                self._by_form.setdefault(form, []).append(first)
        self._sorted = sorted(self._firsts)
        self._abbreviated: dict[str, list[str]] = {}

    def abbreviated(self, stem: str) -> list[str]:
        """The tables infer._abbreviates(stem, table) holds for, in order. The list is shared: do not change it."""
        if self._firsts is None:
            self._read_first_words()
        if stem in self._abbreviated:
            return self._abbreviated[stem]
        firsts: set[str] = set()
        if len(stem) >= self._infer._MIN_ABBREVIATION:
            i = bisect_left(self._sorted, stem)
            while i < len(self._sorted) and self._sorted[i].startswith(stem):
                if len(self._sorted[i]) > len(stem):
                    firsts.add(self._sorted[i])
                i += 1
        canon = self._infer.SYNONYMS.get(stem)
        if canon and canon != stem:
            firsts.update(self._by_form.get(canon, ()))
        out = sorted((n for f in firsts for n in self._firsts[f]), key=self.position.__getitem__)
        self._abbreviated[stem] = out
        return out

    def role_targets(self, stem: list[str]) -> list[str]:
        """`[ship, to, address]` ends with the base `address` on a word boundary, with a role before it -> [Address]. The
        longest end of `stem` (never all of it) that names a table wins; two tables with it are both returned (ambiguous)."""
        for k in range(1, len(stem)):
            hit = self._by_any.get("".join(stem[k:]))
            if hit:
                return list(hit)
        return []
