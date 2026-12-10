import sys

from loguru import logger

from spatiotemporal_climate_model.shadow_map.logging_setup import (
    configure_logging,
    reset_logging_for_tests,
    stderr_is_tty,
)


def test_configure_logging_idempotent(monkeypatch):
    reset_logging_for_tests()
    monkeypatch.setattr(sys.stderr, "isatty", lambda: False)
    configure_logging("WARNING")
    configure_logging("DEBUG")  # second call is a no-op
    logger.warning("ok")
    reset_logging_for_tests()


def test_stderr_is_tty_callable():
    assert isinstance(stderr_is_tty(), bool)
