"""Linking across handovers: thin trading, split pauses, bond series and listed changes."""

from datetime import date

from quant.lake.nse.constants import NO_ISIN_MAX_GAP_SESSIONS
from quant.lake.nse.instruments import Listing, Rename, ReviewKind, link
from quant.lake.nse.listings import listings_from_prices
from quant.lake.nse.parse import parse_bhavcopy
from quant.lake.nse.urls import bhavcopy_file
from tests.lake.nse.fixtures import CM_2006_HEADER, zipped
from tests.lake.nse.test_instruments import LONG, S, listing

# Proposal A: the handover from no-ISIN rows to the first ISIN tolerates thin trading.


def test_the_first_isin_joins_its_no_isin_years_across_a_short_gap() -> None:
    result = link([listing("THIN", None, 0, 1), listing("THIN", "INE000Z01011", 3, 5)], S, ())
    assert {h.instrument_id for h in result.history} == {"IN-INE000Z01011"}
    assert result.reviews == []


def test_the_first_isin_after_a_long_absence_is_still_kept_apart() -> None:
    far = NO_ISIN_MAX_GAP_SESSIONS + 3  # LONG[2] .. LONG[far - 1]: one session more than the tolerance
    result = link(
        [Listing("THIN", None, LONG[0], LONG[1]), Listing("THIN", "INE000Z01011", LONG[far], LONG[far])], LONG, ()
    )
    assert len(result.instruments) == 2
    assert [r.kind for r in result.reviews] == [ReviewKind.SYMBOL_REUSED_AFTER_GAP]


def test_an_isin_change_to_another_issuer_after_a_gap_still_needs_the_next_session() -> None:
    result = link([listing("SPLIT", "INE000Z01011", 0, 1), listing("SPLIT", "INE999Y01029", 3, 5)], S, ())
    assert len(result.instruments) == 2
    assert [r.kind for r in result.reviews] == [ReviewKind.SYMBOL_REUSED_AFTER_GAP]


# Owner's decision 2026-12-13: a split or consolidation pauses trading for a few sessions and
# issues a new ISIN with the same issuer code (first 9 characters); that is one security.


def test_a_split_pause_with_the_same_issuer_code_is_one_instrument() -> None:
    result = link([listing("SPLIT", "INE483S01020", 0, 1), listing("SPLIT", "INE483S01038", 3, 5)], S, ())
    assert {h.instrument_id for h in result.history} == {"IN-INE483S01020"}
    assert result.reviews == []


def test_a_same_issuer_isin_after_a_long_suspension_is_still_kept_apart() -> None:
    far = NO_ISIN_MAX_GAP_SESSIONS + 3
    result = link(
        [Listing("SUSP", "INE891A01014", LONG[0], LONG[1]), Listing("SUSP", "INE891A01022", LONG[far], LONG[far])],
        LONG,
        (),
    )
    assert len(result.instruments) == 2
    assert [r.kind for r in result.reviews] == [ReviewKind.SYMBOL_REUSED_AFTER_GAP]


def test_a_new_security_type_from_the_same_issuer_is_not_a_split() -> None:
    result = link([listing("PART", "INE483S01020", 0, 1), listing("PART", "INE483S02010", 3, 5)], S, ())
    assert len(result.instruments) == 2


# Proposal B: only share series link by symbol; every other series is its own security.


def test_bonds_sharing_a_company_ticker_are_separate_and_not_flagged() -> None:
    result = link(
        [
            listing("CO", "INE000Z01011", 0, 5),
            Listing("CO", "INE000Z07011", S[1], S[5], series="N1"),
            Listing("CO", "INE000Z07029", S[1], S[5], series="N2"),
        ],
        S,
        (),
    )
    assert len(result.instruments) == 3
    assert result.reviews == []


def test_a_bond_without_an_isin_is_named_after_symbol_series_and_first_day() -> None:
    result = link([Listing("CO", None, S[1], S[2], series="N1"), Listing("CO", None, S[1], S[2], series="N2")], S, ())
    assert [i.instrument_id for i in result.instruments] == ["IN-CO-N1-20100105", "IN-CO-N2-20100105"]


def test_listings_keep_other_series_apart_and_ignore_share_series_changes() -> None:
    header, d1, d2 = CM_2006_HEADER, date(2006, 1, 2), date(2006, 1, 3)
    rows = "{s},{series},1,1,1,1,1,1,1,1,{d},"
    tables = [
        parse_bhavcopy(
            bhavcopy_file(d),
            zipped(header, *(rows.format(s="CO", series=x, d=f"{d:%d-%b-%Y}".upper()) for x in series)),
        )
        for d, series in ((d1, ["EQ", "N1", "N2"]), (d2, ["BE", "N1"]))
    ]
    listings, _ = listings_from_prices(tables)
    assert sorted((item.symbol, item.series or "", item.first, item.last) for item in listings) == [
        ("CO", "", d1, d2),
        ("CO", "N1", d1, d2),
        ("CO", "N2", d1, d1),
    ]


# Proposal C: a listed change matches within the tolerance, and already-linked pairs need no review.


def test_a_listed_change_matches_when_thin_trading_misses_the_exact_day() -> None:
    result = link(
        [listing("OLDNAME", None, 0, 1), listing("NEWNAME", None, 4, 5)], S, (Rename("OLDNAME", "NEWNAME", S[3]),)
    )
    assert len(result.instruments) == 1
    assert result.reviews == []


def test_a_listed_change_with_two_candidates_on_a_side_is_flagged() -> None:
    result = link(
        [listing("OLD", None, 0, 1), listing("OLD", None, 0, 2), listing("NEW", None, 3, 5)],
        S,
        (Rename("OLD", "NEW", S[3]),),
    )
    assert ReviewKind.RENAME_NOT_MATCHED in {r.kind for r in result.reviews}


def test_a_listed_change_already_linked_by_isin_needs_no_review() -> None:
    result = link(
        [
            listing("ISPAT", "INE000Z01011", 0, 2),
            listing("ISPAT", "INE000Z04011", 0, 2),
            listing("JSW", "INE000Z01011", 3, 5),
            listing("JSW", "INE000Z04011", 3, 5),
        ],
        S,
        (Rename("ISPAT", "JSW", S[3]),),
    )
    assert [r.kind for r in result.reviews].count(ReviewKind.RENAME_NOT_MATCHED) == 0


def test_an_old_ticker_still_trading_on_the_change_day_is_not_the_one_that_changed() -> None:
    result = link([listing("OLD", None, 0, 3), listing("NEW", None, 3, 5)], S, (Rename("OLD", "NEW", S[3]),))
    assert len(result.instruments) == 2
    assert ReviewKind.RENAME_NOT_MATCHED in {r.kind for r in result.reviews}


def test_a_listing_dated_outside_the_calendar_given_is_never_joined_on_a_guess() -> None:
    stray = date(2010, 1, 9)  # a Saturday: not in S
    result = link([Listing("ODD", None, S[0], stray), listing("ODD", "INE000Z01011", 3, 5)], S, ())
    assert len(result.instruments) == 2


def test_one_isin_trading_in_two_series_on_the_same_day_is_not_an_overlap() -> None:
    result = link(
        [listing("HDFC", "INE000Z01011", 0, 5), Listing("HDFC", "INE000Z01011", S[2], S[2], series="BL")],
        S,
        (),
    )
    assert len(result.instruments) == 1
    assert result.reviews == []


def test_different_isins_trading_on_the_same_day_inside_one_instrument_are_still_flagged() -> None:
    result = link([listing("KVB", "IN9000Z01011", 0, 3), listing("KVB", "INE000Z01011", 2, 5)], S, ())
    assert ReviewKind.SYMBOL_OVERLAPS in {r.kind for r in result.reviews}


def test_a_listed_change_counts_candidates_by_company_not_by_listing() -> None:
    # NEWNAME has a no-ISIN listing from the change day and an ISIN listing soon after; rule A
    # already makes them one company, so the change has exactly one candidate on each side.
    result = link(
        [listing("OLDNAME", None, 0, 2), listing("NEWNAME", None, 3, 3), listing("NEWNAME", "INE000Z01011", 4, 5)],
        S,
        (Rename("OLDNAME", "NEWNAME", S[3]),),
    )
    assert len(result.instruments) == 1
    assert result.reviews == []


def test_a_listed_change_the_owner_already_linked_leaves_no_review() -> None:
    from quant.lake.nse.overrides import parse_overrides

    refs = f'[{{ symbol = "OLD", first = "{LONG[10]}" }}, {{ symbol = "NEW", first = "{LONG[101]}" }}]'
    override = parse_overrides(f'[[link]]\nreason = "x"\nlistings = {refs}')
    listings = [Listing("OLD", None, LONG[10], LONG[100]), Listing("NEW", None, LONG[101], LONG[130])]
    result = link(listings, LONG, (Rename("OLD", "NEW", LONG[5]),), override)  # dated far from the handover
    assert len(result.instruments) == 1
    assert result.reviews == []
