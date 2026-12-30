"""The words NSE uses for corporate actions, as patterns, from every wording seen in 2010-2026.

Add a new spelling here, with a test in `test_purposes.py`. Patterns run on tidied text: upper case,
single spaces and no dot after Rs or Re.
"""

import re
from enum import StrEnum
from typing import Final


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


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
    (Kind.SCHEME, re.compile(r"\bSCHE?M|\bSCH\b|MERGER|AMALG|AMLG|ARRANG|ARRN?GM?|ARNG")),
    (Kind.BUYBACK, re.compile(r"BUY\s?-?BACK")),
)
DIVIDEND = re.compile(r"DIV|DVD|DV(?!R\b)|\b(?:FIN|INT)[ -]*RS")
DIVIDEND_NAMES: Final = (("interim", re.compile(r"\bIN[IT]|\bI DIV")), ("special", re.compile(r"SPL|\bSP|DIVSP")))
ORDINAL = re.compile(r"\b\d+\s*(?:ST|ND|RD|TH|D)\s*(?=[\W]*(?:INT|DIV))")
SECOND_DIVIDEND = re.compile(
    r"[+&,]\s*(?:SP|FIN|INT|$)|&|DI?V.*/\s*(?:SP\w*|INT)\s?-?\s?DI?V|DIV/SPD|DIVS?SPD|DVS?SPD|SPLDIV.*DIV|DIV.*SPLDI?V"
)
CANCELLED = re.compile(r"CANCEL|WITHDRAWN|POSTPONED")
# Left-over marks that make a number something other than rupees: 1:4, 1,250, 20%, @PRM 9.
NOT_RUPEES = re.compile(r"\d\s*:\s*\d|\d,\d|%|@\s*P")
WORD = re.compile(r"[A-Z]+")

# Every word left over once ratios and face values are taken out, as NSE has spelled them in
# 2010-2026. A word not listed here sends the purpose to review: it could be a misspelt bonus.
# A purpose made only of NOTICE_WORDS is a meeting or notice with no effect on the price.
NOTICE_WORDS: Final = _words(
    """
    ANNUAL ANUUAL ANNAUL ANNUL ANUAL ANNAL ANN GENERAL GENRAL GENREAL GENEREAL GENRL GNRL FGENERAL GEN
    MEETING MEETNG MEETINGS MEEING MEEETING MEETIN EETING MEETIG METING MEETINGQ ME M AGM AFM EGM EOGM
    EXTRA EXTR EXTRAORDINARY EXTRAORDNRY ORDINARY ORDNRY ORD ADJOURNED E VOTING LIMITED
    BOOK BK CLOSURE CLOSING CLSR BC RECORD RD DATE DATES CANCELLED WITHDRAWN POSTPONED
    ELECTION ELECT ELECTN ELCTN DIRECTORS DIRS DIR OF CORPORATE PURPOSE EQTY SHAREHOLDER CHANGE IN RTA DT REV
    EXIT OPTION PRICE DELISTING DELIST
    """
)
EFFECT_WORDS: Final = NOTICE_WORDS | _words(
    """
    DIV DIVIDEND DIVD DIVID DIVIDND DIVDEND DIVINDEND DIVIVEND DIVI IDV DV DIVRS DIVRE AGMDIV FDIV FINDIV
    INT INTERIM INTRM ITM INI INR INTDIV INTDV INDIV NTDIV IINT INTDIVRS SECINT DINTDIV NDINT SPLINTDIV
    SPL SP SL SPCL SPECIAL SPLDIV SPDV SPDIV SPLDV SPLDIVRS SPDIVRS SPECIALDIV SPLRS SPLRE SPRS FIN FINAL FINRS FINRE
    DIVSPDV DIVSPDIV DVSPDV INTDVSPDV INTDVSPDVRS
    ND RD ST TH D I II III SEC THIRD THRD R RS RE RR
    PER PE PR P PS SH SHARE SHARES SHR SHA SHAR SHRE SAHRE SAHR SARE SHAE HS S PERSH PERSHARE PRSH PRSHRE
    EQ UNIT UNI UN UNT AM
    SCHEME SCHM SCH ARRANGEMENT ARRNGMT ARRGMT ARRGMNT ARNGMNT ARRANGMNT AMALGAMATION AMALGATION
    ACQUISITION MERGER DEMERGER DE
    CAPITAL CAP REDUCTION REDTN REDCTN RED BUY BACK BUYBACK TENDER OFFER
    """
)
RE_AMOUNT = re.compile(rf"\bRE\s*{NUMBER}")
