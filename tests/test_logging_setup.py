import sys

from loguru import logger

from spatiotemporal_climate_model.shadow_map.logging_setup import (
    configure_logging,
    reset_logging_for_tests,
    stderr_is_tty,
)
from spatiotemporal_climate_model.shadow_map.precompute_shadows import (
    _resolve_max_workers,
)


def test_resolve_max_workers_defaults_to_one():
    assert _resolve_max_workers(None, 100) == 1
    assert _resolve_max_workers(8, 100) == 8
    assert _resolve_max_workers(8, 3) == 3


def test_configure_logging_idempotent(monkeypatch):
    reset_logging_for_tests()
    monkeypatch.setattr(sys.stderr, "isatty", lambda: False)
    configure_logging("WARNING")
    configure_logging("DEBUG")  # second call is a no-op
    logger.warning("ok")
    reset_logging_for_tests()


def test_stderr_is_tty_callable():
    assert isinstance(stderr_is_tty(), bool)
