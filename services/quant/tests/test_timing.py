import pytest

from quant.timing import timed


def test_a_failed_step_still_records_its_duration_and_reraises(capsys: pytest.CaptureFixture[str]) -> None:
    from quant.logs import configure_logging

    configure_logging("debug", json=True)
    with pytest.raises(RuntimeError), timed("demo.step.succeeded", "did it"):
        raise RuntimeError("boom")
    out = capsys.readouterr().out
    assert "demo.step.failed" in out
    assert "durationMs" in out
    assert "demo.step.succeeded" not in out
