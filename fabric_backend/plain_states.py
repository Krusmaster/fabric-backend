"""Plain words for the three states of a read-back (round WORD2), behind the operator setting KRUSGRAPH_PLAIN_STATES.
On by default since round APPDL1 (28 December 2026).

Off (0, false, no or off), every answer, card and line is byte for byte as before WORD2: the state's name is the word.

On, only the text a person reads differs from that. The state of an item that had no difference from the dry run is said as
"matches the dry run", and the state of a figure that is the same in the model and in the source rows as "agrees
with the rows". The two other states keep their words (differs, not checked). What a program reads stays as it is:
the value of `state`, the keys of `counts` (`counts.verified` included), `checks.words`' keys, the cards' data-state
attributes and every stored value.

The words say what was compared, and with what: an item with the dry run's definition, a figure with the count from
the source rows. They do not say that the data or the plan is right (verify_build.EXPECTED_FROM says what the dry run
is built from).

The setting is read at every call for the answers, and at start for the card's own labels (the card is registered
once).
"""
from __future__ import annotations

import re

from . import switches

STATE = "verified"                       # verify_build.VERIFIED: the one state whose shown word changes
ITEM = ("matches the dry run", "match the dry run")          # one item, several items
FIGURE = ("agrees with the rows", "agree with the rows")     # one figure, several figures
CHECKS_WORD = "match"                    # the pill over a card's rows of items and figures together: "5 match"
HEAD = "All match the dry run"           # the verify card's head when every item matches
LABEL = "Matches"                        # the verify card's short label for the state
ROW = "Matches the dry run"              # the verify card's line for one item
ROW_DIFFERS = "Differs from the dry run"
NUMBERS_AFTER_RUN = "the numbers are counted again after a run that succeeded"
X3 = "X3 counted on the rows"
HELD = "held on the rows"                # the SAP pack's proposal for a relationship that held for every row
# The summary's first sentence in either wording (guided_build.summary_not_on_tiles cuts it from the card)
TILES_SENTENCE = re.compile(r"^(\d+) items?: (\d+) (?:verified|match(?:es)? the dry run), (\d+) differs?, (\d+) not checked\.\s*")


def on(environ=None) -> bool:
    return switches.plain_states(environ)


def word(state: str, what: str = "item", count: int | None = None, environ=None) -> str:
    """The shown word for a state. Off: the state itself. On: "matches the dry run" for an item (or a schema shortcut)
    and "agrees with the rows" for a figure, in the plural after a count other than one ("6 match the dry run")."""
    if state != STATE or not on(environ):
        return state
    one, many = FIGURE if what == "figure" else ITEM
    return one if count is None or count == 1 else many


def checks_words(words: dict, environ=None) -> dict:
    """The words over a card's check rows ({passed, failed, not_checked}): the keys stay, the word for passed changes."""
    return {**words, "passed": CHECKS_WORD} if on(environ) else words


def head(heads: dict, environ=None) -> dict:
    """The verify card's heads by state: the keys stay."""
    return {**heads, STATE: HEAD} if on(environ) else heads


def row(default: str, environ=None) -> str:
    """The verify card's line for an item with no difference. The comparison is made with the dry run, so the plain
    wording says the dry run."""
    return ROW if on(environ) else default


def row_differs(default: str, environ=None) -> str:
    return ROW_DIFFERS if on(environ) else default


def text(default: str, plain: str, environ=None) -> str:
    """One of two fixed sentences: the one as before, or the plain one when the setting is on."""
    return plain if on(environ) else default


def proposal(value: str, environ=None) -> str:
    """The shown word of an SAP pack proposal (the field's value stays "verified")."""
    return HELD if value == STATE and on(environ) else value


_CARD_LABEL = re.compile(r'("verified": )"Verified"')


def card(html: str, environ=None) -> str:
    """The card's own label for the state (a JavaScript table in the card's HTML): "Verified" becomes "Matches". The key,
    the data-state attribute and the style rules stay."""
    return _CARD_LABEL.sub(rf'\1"{LABEL}"', html) if on(environ) else html
