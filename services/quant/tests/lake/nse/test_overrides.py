from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.instruments import Listing, ReviewKind, link
from quant.lake.nse.overrides import LinkOverride, ListingRef, parse_overrides

S = [date(2010, 1, d) for d in (4, 5, 6, 11, 12, 13)]

ONE_LINK = """
[[link]]
reason = "Same closed-end fund units; thinly traded"
listings = [
  { symbol = "FUND", first = "2010-01-04" },
  { symbol = "FUND", first = "2010-01-12" },
]
"""


def test_reads_each_link_with_its_reason_and_listings() -> None:
    assert parse_overrides(ONE_LINK) == [
        LinkOverride(
            "Same closed-end fund units; thinly traded",
            (ListingRef("FUND", date(2010, 1, 4)), ListingRef("FUND", date(2010, 1, 12))),
        )
    ]


def test_an_empty_file_means_no_overrides() -> None:
    assert parse_overrides("# nothing decided yet\n") == []


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        (
            '[[link]]\nlistings = [{ symbol = "A", first = "2010-01-04" }, { symbol = "B", first = "2010-01-05" }]',
            "reason",
        ),
        ('[[link]]\nreason = "x"\nlistings = [{ symbol = "A", first = "2010-01-04" }]', "at least two"),
        (
            '[[link]]\nreason = "x"\n'
            'listings = [{ symbol = "A", first = "4 Jan" }, { symbol = "B", first = "2010-01-05" }]',
            "first",
        ),
        ('[[merge]]\nreason = "x"', "merge"),
        (
            '[[link]]\nreason = "  "\n'
            'listings = [{ symbol = "A", first = "2010-01-04" }, { symbol = "B", first = "2010-01-05" }]',
            "why",
        ),
        ('[[link]]\nreason = "x"\nlistings = ["A", { symbol = "B", first = "2010-01-05" }]', "needs symbol and first"),
        ("not = toml = at all", "TOML"),
    ],
)
def test_a_file_that_is_not_exactly_right_is_refused(text: str, hint: str) -> None:
    with pytest.raises(AppError) as info:
        parse_overrides(text)
    assert info.value.code is ErrorCode.LAKE_OVERRIDE_INVALID
    assert hint in info.value.detail


def gappy() -> list[Listing]:
    return [Listing("FUND", None, S[0], S[0]), Listing("FUND", None, S[4], S[5])]


def test_an_override_joins_listings_the_rules_kept_apart_and_clears_their_review() -> None:
    # Without the override the long gap (in a long calendar) keeps them apart; here the
    # calendar is short, so mimic the rule outcome by checking the override alone suffices.
    override = parse_overrides(ONE_LINK)
    result = link(gappy(), [S[0], S[1], S[2], S[3], S[4], S[5]], (), override)
    assert len(result.instruments) == 1
    assert all(r.kind is not ReviewKind.SYMBOL_REUSED_AFTER_GAP for r in result.reviews)


def test_an_override_that_matches_no_listing_fails_loudly() -> None:
    override = parse_overrides(ONE_LINK.replace("2010-01-12", "2010-01-13"))
    with pytest.raises(AppError) as info:
        link(gappy(), S, (), override)
    assert info.value.code is ErrorCode.LAKE_OVERRIDE_INVALID
    assert "FUND first traded 2010-01-13" in info.value.detail


def test_an_override_that_matches_two_listings_must_say_which() -> None:
    twins = [
        Listing("FUND", "INE000Z01011", S[0], S[0]),
        Listing("FUND", "INE000Z07011", S[0], S[0], series="N1"),
        Listing("FUND", None, S[4], S[5]),
    ]
    with pytest.raises(AppError) as info:
        link(twins, S, (), parse_overrides(ONE_LINK))
    assert "2 listings" in info.value.detail
    narrowed = ONE_LINK.replace('first = "2010-01-04" }', 'first = "2010-01-04", series = "N1" }')
    assert len(link(twins, S, (), parse_overrides(narrowed)).instruments) == 2


def test_the_overrides_shipped_with_the_code_load_cleanly() -> None:
    from quant.lake.nse.overrides import load_overrides

    shipped = load_overrides()
    # Owner's decisions of 2026-12-13: three ETF renames the rules cannot date.
    assert [[ref.symbol for ref in link.listings] for link in shipped] == [
        ["RRSLGETF", "NETFLTGILT"],
        ["RELNV20", "NETFNV20"],
        ["QUALITY", "QUALITY30"],
    ]


def test_an_isin_narrows_an_override_to_one_listing() -> None:
    twins = [Listing("FUND", "INE000Z01011", S[0], S[0]), Listing("FUND", "INE000Z07011", S[0], S[0], series="N1")]
    twins.append(Listing("FUND", None, S[4], S[5]))
    narrowed = ONE_LINK.replace('first = "2010-01-04" }', 'first = "2010-01-04", isin = "INE000Z01011" }')
    assert len(link(twins, S, (), parse_overrides(narrowed)).instruments) == 2


@pytest.mark.parametrize(
    ("entry", "says"),
    [
        ('{ symbol = 123, first = "2010-01-04" }', "symbol must be text"),
        ('{ symbol = "A", first = 20100104 }', "first must be YYYY-MM-DD"),
        ('{ symbol = "A", first = "2010-01-04", isin = 5 }', "isin must be text"),
        ('{ symbol = "A", first = "2010-01-04", series = ["EQ"] }', "series must be text"),
    ],
)
def test_wrong_types_are_refused_by_name(entry: str, says: str) -> None:
    text = f'[[link]]\nreason = "x"\nlistings = [{entry}, {{ symbol = "B", first = "2010-01-04" }}]'
    with pytest.raises(AppError) as info:
        parse_overrides(text)
    assert says in info.value.detail


def test_a_toml_date_is_accepted_for_first() -> None:
    listings = '[{ symbol = "A", first = 2010-01-04 }, { symbol = "B", first = 2010-01-04 }]'
    text = f'[[link]]\nreason = "x"\nlistings = {listings}'
    assert parse_overrides(text)[0].listings[0].first == date(2010, 1, 4)


def test_extra_or_missing_keys_are_named() -> None:
    with pytest.raises(AppError) as info:
        parse_overrides('[[link]]\nreason = "x"\nlistings = []\nnote = "y"')
    assert "unexpected note" in info.value.detail


def test_a_single_link_table_is_told_to_use_the_array_form() -> None:
    with pytest.raises(AppError) as info:
        parse_overrides('[link]\nreason = "x"\nlistings = []')
    assert "use [[link]]" in info.value.detail


def test_an_unreadable_overrides_file_is_an_override_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from quant.lake.nse import overrides

    monkeypatch.setattr(overrides, "OVERRIDES_FILE", "missing.toml")
    with pytest.raises(AppError) as info:
        overrides.load_overrides()
    assert info.value.code is ErrorCode.LAKE_OVERRIDE_INVALID
    assert "cannot read" in info.value.detail


def test_a_link_that_names_no_listing_says_which_link_and_why() -> None:
    from quant.lake.nse.identity import Listing
    from quant.lake.nse.overrides import resolve

    ref = parse_overrides(
        '[[link]]\nreason = "Same fund"\n'
        'listings = [{ symbol = "A", first = "2010-01-04" }, { symbol = "B", first = "2010-01-04" }]'
    )[0].listings[0]
    with pytest.raises(AppError) as info:
        resolve(ref, [Listing("A", None, date(2010, 1, 5), date(2010, 2, 1))], where='link 1 ("Same fund")')
    assert 'link 1 ("Same fund")' in info.value.detail
    assert "A first traded 2010-01-05" in info.value.detail


def test_a_link_that_is_not_a_table_is_refused() -> None:
    with pytest.raises(AppError) as info:
        parse_overrides("link = [1]")
    assert "link 1: needs a reason and listings" in info.value.detail
