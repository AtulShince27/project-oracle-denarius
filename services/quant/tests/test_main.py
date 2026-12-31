from pathlib import Path
from typing import Any

import pytest

from quant import main
from quant.config import Settings


def test_run_serves_on_loopback_with_the_copy_from_the_settings_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[Path] = []
    served: dict[str, Any] = {}
    copy = object()

    def open_copy(folder: Path) -> object:
        opened.append(folder)
        return copy

    def serve(app: Any, **options: Any) -> None:
        served.update(options, app=app)

    monkeypatch.setattr(main, "get_settings", lambda: Settings(env="test", port=8123, lake_copy_dir=tmp_path))
    monkeypatch.setattr(main, "open_copy", open_copy)
    monkeypatch.setattr(main.uvicorn, "run", serve)
    main.run()
    assert opened == [tmp_path]
    assert served["app"].state.lake_copy is copy
    assert (served["host"], served["port"]) == ("127.0.0.1", 8123)
