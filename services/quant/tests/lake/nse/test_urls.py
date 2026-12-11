from datetime import date

from quant.lake.nse.urls import BhavcopyFormat, bhavcopy_file


def test_days_before_the_switch_use_the_old_cm_file() -> None:
    f = bhavcopy_file(date(2024, 7, 5))
    assert f.format is BhavcopyFormat.CM
    assert f.name == "cm05JUL2024bhav.csv.zip"
    assert f.url == "https://nsearchives.nseindia.com/content/historical/EQUITIES/2024/JUL/cm05JUL2024bhav.csv.zip"


def test_the_switch_day_and_after_use_the_udiff_file() -> None:
    f = bhavcopy_file(date(2024, 7, 8))
    assert f.format is BhavcopyFormat.UDIFF
    assert f.name == "BhavCopy_NSE_CM_0_0_0_20240708_F_0000.csv.zip"
    assert f.url == "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20240708_F_0000.csv.zip"


def test_the_first_day_of_history_pads_day_and_uses_upper_case_month() -> None:
    assert bhavcopy_file(date(2006, 1, 2)).name == "cm02JAN2006bhav.csv.zip"


def test_raw_key_files_by_year_and_month_keeping_the_original_name() -> None:
    assert bhavcopy_file(date(2015, 3, 9)).raw_key == "raw/nse/bhavcopy/2015/03/cm09MAR2015bhav.csv.zip"
    assert (
        bhavcopy_file(date(2026, 12, 10)).raw_key
        == "raw/nse/bhavcopy/2026/12/BhavCopy_NSE_CM_0_0_0_20261210_F_0000.csv.zip"
    )
