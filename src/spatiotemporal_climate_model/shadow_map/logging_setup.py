"""Configure loguru (+ richuru on TTY) for shadow-map CLIs."""

from __future__ import annotations

import os
import sys

from loguru import logger
from rich.console import Console

_CONFIGURED = False
_CONSOLE: Console | None = None


def get_console() -> Console:
    """Shared Rich console writing to stderr (for TTY progress bars)."""
    global _CONSOLE
    if _CONSOLE is None:
        _CONSOLE = Console(stderr=True)
    return _CONSOLE


def stderr_is_tty() -> bool:
    return bool(getattr(sys.stderr, "isatty", lambda: False)())


def configure_logging(level: str | None = None) -> None:
    """
    Configure loguru once for CLI entrypoints.

    Level resolution: explicit ``level`` > ``SCM_LOG_LEVEL`` > ``INFO``.
    On a TTY stderr, install richuru for styled log lines. On non-TTY
    (e.g. SLURM log files), use a plain sink with no color.
    """
    global _CONFIGURED
    if _CONFIGURED:
        return

    resolved = (level or os.environ.get("SCM_LOG_LEVEL") or "INFO").upper()
    logger.remove()

    if stderr_is_tty():
        import richuru

        richuru.install(rich_console=get_console(), level=resolved)
    else:
        logger.add(
            sys.stderr,
            level=resolved,
            colorize=False,
            format="{time:YYYY-MM-DD HH:mm:ss} | {level:<8} | {message}",
        )

    _CONFIGURED = True


def reset_logging_for_tests() -> None:
    """Clear configuration flag so tests can re-run ``configure_logging``."""
    global _CONFIGURED
    _CONFIGURED = False
    logger.remove()
