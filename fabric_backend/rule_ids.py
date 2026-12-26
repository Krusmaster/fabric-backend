"""RULES2: the rule-ID ranges a text may name, read from infer.RULES, so a tool text, the server's instructions or a
generated file cannot list rules the engine does not have (the same idea as glossary.py, which reads its lines there).

Two honest sets, as tools/docs_lint.py names them:
  - every rule: all K and R codes of infer.RULES, the rule a plan's key or link may carry ("K0–K6, R0–R6" today);
  - the name rules: the ones that read names only, not the rows ("K0–K5, R0–R4" today).

Reads nothing but infer.RULES. `dash` is the character between the two ends ("–" in prose, "-" where the text around
it is plain ASCII, " to " or ".." where a text writes it that way)."""
from __future__ import annotations

import re

_CODE = re.compile(r"[KR]\d+")
_ROWS = re.compile(r"(?:in|against) the rows")        # how infer.RULES words a rule that counts rows (docs_lint's test)


def codes(names_only: bool = False) -> list[str]:
    """The K and R codes of infer.RULES, keys first, in number order; with names_only, without the row-counting rules."""
    from .infer import RULES
    out = [c for c, text in RULES.items() if _CODE.fullmatch(c) and not (names_only and _ROWS.search(text))]
    return sorted(out, key=lambda c: (c[0], int(c[1:])))


def span(letter: str, dash: str = "–", names_only: bool = False) -> str:
    """'K0–K6' for letter 'K': the first and the last code of that letter."""
    own = [c for c in codes(names_only) if c[0] == letter]
    return f"{own[0]}{dash}{own[-1]}"


def every(dash: str = "–", sep: str = ", ") -> str:
    """'K0–K6, R0–R6': every rule of infer.RULES."""
    return span("K", dash) + sep + span("R", dash)


def names(dash: str = "–", sep: str = ", ") -> str:
    """'K0–K5, R0–R4': the rules that read names only."""
    return span("K", dash, True) + sep + span("R", dash, True)
