"""A made-up lake in memory for the local-copy tests: what the nightly job leaves, one step at a time."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from quant.lake.nse.action_table import ACTION_SCHEMA, THROUGH
from quant.lake.nse.constants import ACTIONS_KEY, CLEAN_PRICES_KEY_TEMPLATE
from quant.lake.nse.instrument_table import HISTORY_KEY, HISTORY_SCHEMA
from quant.lake.nse.parse import PRICE_SCHEMA
from quant.lake.storage import LakeFile, R2Storage
from tests.lake.research_lake import parquet

WED, THU, MON = date(2015, 3, 4), date(2015, 3, 5), date(2015, 3, 9)
PRICES = CLEAN_PRICES_KEY_TEMPLATE.format(year=2015)
START = datetime(2015, 3, 4, 14, 30, tzinfo=UTC)


class Lake(R2Storage):
    """Each write is a minute after the last, as in a real run; `gets` lists what was downloaded."""

    def __init__(self, store: R2Storage) -> None:
        super().__init__(store._client, store._bucket)
        self.written: dict[str, datetime] = {}
        self.gets: list[tuple[str, str | None]] = []
        self.writes = 0

    def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None:
        super().put_bytes(key, data, overwrite=overwrite)
        self.writes += 1
        self.written[key] = START + timedelta(minutes=self.writes)

    def get_bytes(self, key: str, *, version: str | None = None) -> bytes:
        self.gets.append((key, version))
        return super().get_bytes(key, version=version)

    def list_files(self, prefix: str = "") -> Iterator[LakeFile]:
        for file in super().list_files(prefix):
            yield replace(file, written=self.written[file.key])

    def prices(self, day: date, close: float = 10.0) -> None:
        row = dict(date=day, symbol="ABC", series="EQ", close=close)
        self.put_bytes(CLEAN_PRICES_KEY_TEMPLATE.format(year=day.year), parquet([row], PRICE_SCHEMA))

    def history(self, day: date, instrument: str = "IN-A") -> None:
        row = dict(instrument_id=instrument, symbol="ABC", valid_from=WED, valid_to=day)
        self.put_bytes(HISTORY_KEY, parquet([row], HISTORY_SCHEMA))

    def actions(self, day: date) -> None:
        self.put_bytes(ACTIONS_KEY, parquet([], ACTION_SCHEMA.with_metadata({THROUGH: day.isoformat()})))

    def publish(self, day: date, close: float = 10.0) -> None:
        """What the nightly job leaves behind once it has finished `day`, in its order."""
        self.prices(day, close)
        self.history(day)
        self.actions(day)
