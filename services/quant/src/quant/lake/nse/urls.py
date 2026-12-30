"""Which NSE file holds a given day's prices, where to download it, and where it lands in the lake."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from quant.lake.nse.constants import (
    CM_NAME_TEMPLATE,
    CM_URL_TEMPLATE,
    MONTH_ABBREVIATIONS,
    PR_NAME_DATE_FORMAT,
    PR_NAME_TEMPLATE,
    PR_RAW_KEY_TEMPLATE,
    PR_URL_TEMPLATE,
    RAW_KEY_TEMPLATE,
    UDIFF_NAME_TEMPLATE,
    UDIFF_START,
    UDIFF_URL_TEMPLATE,
)


class BhavcopyFormat(StrEnum):
    CM = "cm"  # the original CM bhavcopy, up to 2024-07-05
    UDIFF = "udiff"  # NSE's unified format, from 2024-07-08


@dataclass(frozen=True)
class BhavcopyFile:
    day: date
    format: BhavcopyFormat
    name: str
    url: str

    @property
    def raw_key(self) -> str:
        return RAW_KEY_TEMPLATE.format(yyyy=f"{self.day:%Y}", mm=f"{self.day:%m}", name=self.name)


def bhavcopy_file(day: date) -> BhavcopyFile:
    if day >= UDIFF_START:
        name = UDIFF_NAME_TEMPLATE.format(yyyymmdd=f"{day:%Y%m%d}")
        return BhavcopyFile(day, BhavcopyFormat.UDIFF, name, UDIFF_URL_TEMPLATE.format(name=name))
    mon = MONTH_ABBREVIATIONS[day.month - 1]
    name = CM_NAME_TEMPLATE.format(dd=f"{day:%d}", mon=mon, yyyy=f"{day:%Y}")
    return BhavcopyFile(day, BhavcopyFormat.CM, name, CM_URL_TEMPLATE.format(yyyy=f"{day:%Y}", mon=mon, name=name))


@dataclass(frozen=True)
class PrFile:
    """NSE's daily PR zip: the day's corporate actions and other reports."""

    day: date
    name: str
    url: str

    @property
    def raw_key(self) -> str:
        return PR_RAW_KEY_TEMPLATE.format(yyyy=f"{self.day:%Y}", mm=f"{self.day:%m}", name=self.name)


def pr_file(day: date) -> PrFile:
    name = PR_NAME_TEMPLATE.format(ddmmyy=f"{day:%d%m%y}")
    return PrFile(day, name, PR_URL_TEMPLATE.format(name=name))


def pr_day(raw_key: str) -> date:
    """The day a stored PR zip is for, from its key."""
    return datetime.strptime(raw_key.rsplit("/", 1)[-1], PR_NAME_DATE_FORMAT).date()
