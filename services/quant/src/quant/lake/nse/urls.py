"""Which NSE file holds a given day's prices, where to download it, and where it lands in the lake."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from quant.lake.nse.constants import (
    CM_NAME_TEMPLATE,
    CM_URL_TEMPLATE,
    MONTH_ABBREVIATIONS,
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
