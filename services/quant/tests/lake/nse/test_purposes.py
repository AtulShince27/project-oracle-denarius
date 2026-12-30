"""Reading NSE's free-text purposes. The wordings are NSE's styles; companies and amounts are not tied to anyone."""

import pytest

from quant.lake.nse.purpose_words import Kind
from quant.lake.nse.purposes import Effect, classify


def effects(text: str) -> list[Effect]:
    reading = classify(text)
    assert reading.problem is None, reading.problem
    return reading.effects


def dividend(cash: float) -> Effect:
    return Effect(Kind.DIVIDEND, cash=cash)


@pytest.mark.parametrize(
    ("text", "cash"),
    [
        ("DIV - RS 8 PER SH", 8),
        ("AGM/DIV-RS.1.50 PER SHARE", 1.5),  # one amount, not .1 and .50
        ("AGM/DIV-RE.0.60 PER SHARE", 0.6),
        ("INT DIV-RS.6/- PER SHARE", 6),
        ("INT DIV - RS.50 PER SHARE", 50),
        ("AGM/DIV RS. 3 PER SHARE", 3),
        ("INTDIV-RS 974 PER SH", 974),
        ("2ND INT DIV-RS.4/- PR SHR", 4),  # the 2 is an ordinal
        ("3D INT DIV RS 7 PER SHARE", 7),
        ("AGM/DIVRS 11 PER SHARE", 11),
        ("DIVD RS. 6/- PER SHARE", 6),
        ("FIN RS 18+SPL RS 25", 43),
        ("DIV-FIN RS.13+SPL RS.7.50", 20.5),
        ("AGM/DIV-FIN 0.50+SPL 1.00", 1.5),
        ("INTDIV-RS7SPLDIV-RS2", 9),
        ("INTDVSPDVRS 7.50 & 86.50", 94),  # DV and SPDV, not a DVR share
        ("INT DIV-RS 5, SPL DIV-RS 4", 9),
        ("DIV-FIN 2+INT 3+SPL 4", 9),
        ("DIVIDEND-RE .75 PER SHARE", 0.75),  # a space before the dot makes it a decimal point
        ("AGM/INT DIV-RE 0.50", 0.5),  # the meeting is not a first dividend
    ],
)
def test_dividends_add_up_every_amount_paid_that_day(text: str, cash: float) -> None:
    assert effects(text) == [dividend(cash)]


@pytest.mark.parametrize("text", ["BONUS 1:1", "BONUS 1 : 1", "BONUS - 1:1", "BON 1:1", "BONS1:1", "BONUS ISSUE 1 : 1"])
def test_bonus_is_new_shares_for_held(text: str) -> None:
    assert effects(text) == [Effect(Kind.BONUS, new=1, held=1)]


@pytest.mark.parametrize(
    ("text", "before", "after"),
    [
        ("FV SPLIT RS.10 TO RE.1", 10, 1),
        ("FVSPLT FRM RS 10 TO RS 2", 10, 2),
        ("FV SPLIT RS.5/- TO RS.2/-", 5, 2),
        ("FVSPLTFRM10TO2", 10, 2),
        ("SUB DIV FRM RS 10 TO RS 2", 10, 2),
    ],
)
def test_split_gives_the_face_value_before_and_after(text: str, before: float, after: float) -> None:
    assert effects(text) == [Effect(Kind.SPLIT, face_before=before, face_after=after)]


def test_consolidation_is_the_other_way_round() -> None:
    expected = [Effect(Kind.CONSOLIDATION, face_before=1, face_after=10)]
    assert effects("CONSOLIDATION RE1 TO RS10") == expected
    assert effects("CNSLDATN RE 1 TO RS 10") == expected


@pytest.mark.parametrize(
    ("text", "premium"),
    [
        ("RIGHTS 3:10 @ PRM RS 190/-", 190),
        ("RIGHTS 3:10@PREM RS.91.5", 91.5),
        ("RGHTS 3:10 @PRM RS 5", 5),
        ("RHTS 3:10 @PREMIUM RS.140", 140),
        ("RIGHT3:10 @PRM RS 27.50/-", 27.5),
        ("RIGHTS@3:10 AT PAR", 0),
    ],
)
def test_rights_give_the_ratio_and_the_premium_over_face_value(text: str, premium: float) -> None:
    assert effects(text) == [Effect(Kind.RIGHTS, new=3, held=10, premium=premium)]


def test_several_actions_in_one_purpose_are_all_read() -> None:
    assert effects("BON 1:2/FV SPL RS.10TORE.1") == [
        Effect(Kind.BONUS, new=1, held=2),
        Effect(Kind.SPLIT, face_before=10, face_after=1),
    ]
    assert effects("DIV-1.50/FV SPL RS10TORS2") == [Effect(Kind.SPLIT, face_before=10, face_after=2), dividend(1.5)]
    assert effects("DIV-RS.6 PR SH/BON-1:3") == [Effect(Kind.BONUS, new=1, held=3), dividend(6)]
    assert effects("INT DIV-RS3/SPLT-RS5TORS2") == [Effect(Kind.SPLIT, face_before=5, face_after=2), dividend(3)]
    assert effects("AGM/DIVRS10/STK SPT10 TO1") == [Effect(Kind.SPLIT, face_before=10, face_after=1), dividend(10)]
    assert effects("BUYBACK/INT DIV RS 6 PER") == [Effect(Kind.BUYBACK), dividend(6)]
    assert effects("AGM/DIV-RS.2/RH2:9@PRM215") == [Effect(Kind.RIGHTS, new=2, held=9, premium=215), dividend(2)]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("DEMERGER", Kind.DEMERGER),
        ("SCHEME OF DEMERGER", Kind.DEMERGER),
        ("MERGER/DEMERGER", Kind.DEMERGER),
        ("SCHEME OF ARRANGEMENT", Kind.SCHEME),
        ("SCHEME OF AMALGAMATION", Kind.SCHEME),
        ("MERGER", Kind.SCHEME),
        ("AGM/ARRANGEMENT", Kind.SCHEME),
        ("CAPITAL REDUCTION", Kind.CAPITAL_REDUCTION),
        ("CAP RED", Kind.CAPITAL_REDUCTION),
        ("BUY BACK", Kind.BUYBACK),
        ("BUYBACK- TENDER OFFER", Kind.BUYBACK),
    ],
)
def test_events_without_terms_are_named(text: str, kind: Kind) -> None:
    assert effects(text) == [Effect(kind)]


@pytest.mark.parametrize(
    "text",
    ["ANNUAL GENERAL MEETING", "ANUUAL GENERAL MEETING", "EGM", "EOGM", "AGM", "ANNUAL BOOK CLOSURE", "E-VOTING",
     "BOOK CLOSURE CANCELLED", "RECORD DATE CANCELLED", "ELECTION OF DIRECTORS", "GENERAL PURPOSE", "DELISTING"],
)  # fmt: skip
def test_notices_with_no_money_or_shares_attached_have_no_effect(text: str) -> None:
    assert effects(text) == []


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        ("INTERIM DIVIDEND", "amount"),
        ("AGM/DIV/SPLDIV", "amount"),
        ("INT DIV-RS 2 / SPL DIV-RS", "second"),
        ("AGM/DIV/SPDV - RS 2.50 &", "second"),
        ("AGM/DIV-RS.2/INT DIV", "second"),
        ("DIV-INT RE 2.5", "Re"),  # "Re" means one rupee or less
        ("FV SPLIT FROM RS10 TO RS", "face value"),
        ("FV SPLIT RS.1 TO RS.10", "face value"),
        ("CAP RED RS 10 TO RS 1", "face value"),
        ("RIGHTS 1:4", "rights"),
        ("RIGHTS 4FULLY/2PARTLY", "rights"),
        ("BONUS 1.5:1", "bonus"),
        ("BONUS 1 DVR : 10 EQ SHARE", "another security"),
        ("SCH AGMT-BONUS NCRPS 4:1", "another security"),
        ("RIGHTS-EQ3:11 & 1WRNT:1EQ", "another security"),
        ("CHANGE IN ATTRIBUTE", "not recognised"),
        ("AGM/DI-RS 5 PER SHARE", "number"),  # a misspelt dividend must not pass as a plain meeting
        ("BON 1:1/DI-RS 5", "number"),
        ("DIV RS 1,250 PER SHARE", "number"),
        ("DIVIDEND - 20%", "number"),
        ("DIV RS 5/RIGTHS 1:4@PRM 9", "number"),
        ("BOUNS 1:1/DIV RS 5", "number"),
        ("BOUNS/DIV RS 5", "BOUNS"),  # a word it does not know could be anything
        ("AGM/BOUNS ISSUE", "BOUNS"),
        ("AGM/TENDER OFFER", "TENDER"),
        ("INT DIV-RS 5 CANCELLED", "cancelled"),
        ("BONUS 1:1 WITHDRAWN", "cancelled"),
        ("", "not recognised"),
    ],
)
def test_anything_unclear_is_for_review_never_guessed(text: str, hint: str) -> None:
    reading = classify(text)
    assert reading.effects == []
    assert reading.problem is not None and hint in reading.problem


def test_a_purpose_at_the_field_s_limit_ending_in_a_number_may_have_been_cut_off() -> None:
    assert classify("AGM/DIV/SPDV-RS 12.50 & 1").possibly_cut  # 25 characters: could have been 1.50
    assert not classify("DIV - RS 8 PER SH").possibly_cut
    assert not classify("AGM/DIV-RS.1.50 PER SHARE").possibly_cut  # 25 characters, but the number is complete
    assert not classify("ANNUAL GENERAL MEETING").possibly_cut


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("AGM/DIV - RS 5 PER SH", {"final"}),
        ("INTDIV - RS 5 PER SH", {"interim"}),
        ("SPL DIV - RS 5 PER SH", {"special"}),
        ("SPL INT DIV-RS.13.5 PR SH", {"special", "interim"}),
        ("DIV-FIN RS 2+SPL RS 3", {"final", "special"}),
        ("AGM/DIV 4+INT DIV 4.50", {"final", "interim"}),
        ("DIV-RS 2/BONUS 1:1", {"final"}),
        ("INTERIM DIVIDEND", {"interim"}),  # named even when the amount is missing
    ],
)
def test_a_reading_names_the_dividends_it_covers(text: str, names: set[str]) -> None:
    assert classify(text).dividends == names
