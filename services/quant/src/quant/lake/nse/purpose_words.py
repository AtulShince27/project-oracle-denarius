"""The words NSE uses for corporate actions, as patterns, from every wording seen in 2010-2026.

Add a new spelling here, with a test in `test_purposes.py`. Patterns run on tidied text: upper case,
single spaces and no dot after Rs or Re.
"""

import re
from enum import StrEnum
from typing import Final


class Kind(StrEnum):
    DIVIDEND = "dividend"
    BONUS = "bonus"
    SPLIT = "split"
    CONSOLIDATION = "consolidation"
    RIGHTS = "rights"
    DEMERGER = "demerger"
    SCHEME = "scheme"  # merger, amalgamation or arrangement
    CAPITAL_REDUCTION = "capital_reduction"
    BUYBACK = "buyback"


PURPOSE_MAX_LENGTH: Final = 25  # NSE's field cuts anything longer
RE_MAX: Final = 2.0  # "Re" is used up to one rupee and something; a larger amount after it is suspect
CUT: Final = "|"  # marks where a part was taken out

NUMBER = r"(\d+(?:\.\d+)?|\.\d+)"
RUPEES = r"(?:RS|RE)?\s*"
BONUS_WORD = re.compile(r"\bBON")
BONUS = re.compile(r"\bBON(?:US|S)?(?: ISSUE)?\s*[-:@]?\s*(\d+)\s*:\s*(\d+)")
RIGHTS_WORD = re.compile(r"\bR(?:IG)?H?G?H?TS?(?![A-Z])|\bRH(?=\d)")
RIGHTS = re.compile(
    r"\bR(?:IG)?H?G?H?(?:TS?)?\s*[-:@]?\s*(\d+)\s*:\s*(\d+)\s*"
    rf"(?:(@?\s*(?:AT )?PAR\b)|@?\s*P[A-Z]*\s*@?\s*{RUPEES}{NUMBER}\s*(?:/-)?)"
)
OTHER_SECURITY = re.compile(r"\bDEB|NCRPS|\bDVR\b|CCD|CCPS|WRNT|WARR|\dW:|NCD|PRTLYPD")
# "SPL RS 2" alone is a special dividend; only "SPL RS 10 TO RS 2" is a split, which FACE_CHANGE reads.
FACE_WORD = re.compile(r"\bF\.?\s?V|SPLI?T|\bSPT|SUB DIV")
FACE_CHANGE = re.compile(
    rf"(?:/|\b)[A-Z .\-]*?(?:\bF\.?\s?V[A-Z]*|SPLI?T|SPT[A-Z]*|SUB DIV|CON[A-Z]*D[A-Z]*|CNS[A-Z]*"
    r"|\bSPL|CAP[A-Z]* RED[A-Z]*)"
    rf"[A-Z .\-]*?{NUMBER}\s*(?:/-)?\s*TO\s*{RUPEES}{NUMBER}\s*(?:/-)?"
)
CONSOLIDATION = re.compile(r"CONS\w*L\w*D|CNSLD")
CAPITAL_REDUCTION = re.compile(r"CAP\w*\.?\s*RED|REDUCTION")
NAMED: Final = (
    (Kind.DEMERGER, re.compile(r"DE-?MERG")),
    (Kind.CAPITAL_REDUCTION, CAPITAL_REDUCTION),
    (Kind.SCHEME, re.compile(r"\bSCHE?M|\bSCH\b|MERGER|AMALG|AMLG")),
    (Kind.BUYBACK, re.compile(r"BUY\s?-?BACK")),
)
DIVIDEND = re.compile(r"DIV|DVD|DV(?!R\b)|\b(?:FIN|INT)[ -]*RS")
DIVIDEND_NAMES: Final = (("interim", re.compile(r"\bIN[IT]|\bI DIV")), ("special", re.compile(r"SPL|\bSP|DIVSP")))
ORDINAL = re.compile(r"\b\d+\s*(?:ST|ND|RD|TH|D)\s*(?=[\W]*(?:INT|DIV))")
SECOND_DIVIDEND = re.compile(
    r"[+&,]\s*(?:SP|FIN|INT|$)|&|DI?V.*/\s*(?:SP\w*|INT)\s?-?\s?DI?V|DIV/SPD|DIVS?SPD|DVS?SPD|SPLDIV.*DIV|DIV.*SPLDI?V"
)
NO_EFFECT = re.compile(
    r"MEE?TI?N?G|\bAGM\b|\bE?O?GM\b|CLOS|CLSR|VOTING|CANCEL|WITHDRAWN|POSTPONED|ELECTION|PURPOSE|GEN\w*RAL"
    r"|DELIST|EXIT|SUSPEN|INDEX SCHEME|\bBC\b"
)
RE_AMOUNT = re.compile(rf"\bRE\s*{NUMBER}")
