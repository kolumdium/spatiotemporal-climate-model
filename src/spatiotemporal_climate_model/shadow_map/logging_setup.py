"""Configure loguru (+ richuru on TTY) for shadow-map CLIs."""

from __future__ import annotations

import os
import sys

from loguru import logger
from rich.console import Console

_CONFIGURED = False
_CONSOLE: Console | None = None


def get_console() -> Console:
    """Return the shared Rich console writing to stderr.

    Used for TTY progress bars so loguru and Rich share one stderr stream.

    Returns
    -------
    rich.console.Console
        Lazily created singleton Console with ``stderr=True``.
    """
    global _CONSOLE
    if _CONSOLE is None:
        _CONSOLE = Console(stderr=True)
    return _CONSOLE


def stderr_is_tty() -> bool:
    """Return whether ``sys.stderr`` is attached to a terminal.

    Returns
    -------
    bool
        ``True`` if stderr is a TTY; ``False`` for redirected/SLURM logs.
    """
    return bool(getattr(sys.stderr, "isatty", lambda: False)())


def configure_logging(level: str | None = None) -> None:
    """Configure loguru once for CLI entrypoints.

    Level resolution: explicit ``level`` > ``SCM_LOG_LEVEL`` > ``INFO``.
    On a TTY stderr, install richuru for styled log lines. On non-TTY
    (e.g. SLURM log files), use a plain sink with no color.

    Parameters
    ----------
    level :
        Optional log level name (e.g. ``"DEBUG"``). Case-insensitive.

    Returns
    -------
    None
        No-op if already configured; call :func:`reset_logging_for_tests`
        to reconfigure.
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
    """Clear configuration flag so tests can re-run ``configure_logging``.

    Returns
    -------
    None
        Also removes all loguru handlers.
    """
    global _CONFIGURED
    _CONFIGURED = False
    logger.remove()
