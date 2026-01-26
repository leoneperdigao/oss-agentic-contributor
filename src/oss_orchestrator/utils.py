"""
Utility functions for OSS Orchestrator.

Provides logging, formatting, and common helper functions.
"""

from __future__ import annotations

import logging
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NoReturn

# Configure module-level logger
logger = logging.getLogger("oss_orchestrator")


def setup_logging(verbose: bool = False, quiet: bool = False) -> None:
    """
    Configure logging for the application.

    Args:
        verbose: Enable debug-level logging.
        quiet: Suppress all but error messages.
    """
    if quiet:
        level = logging.ERROR
    elif verbose:
        level = logging.DEBUG
    else:
        level = logging.INFO

    # Create formatter that doesn't leak sensitive info
    formatter = logging.Formatter(
        fmt="%(levelname)s: %(message)s"
        if not verbose
        else "%(levelname)s [%(name)s]: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Configure root logger
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(formatter)

    logger.setLevel(level)
    logger.handlers.clear()
    logger.addHandler(handler)


def log_info(msg: str, *args: Any) -> None:
    """Log an info message."""
    logger.info(msg, *args)


def log_debug(msg: str, *args: Any) -> None:
    """Log a debug message."""
    logger.debug(msg, *args)


def log_warning(msg: str, *args: Any) -> None:
    """Log a warning message."""
    logger.warning(msg, *args)


def log_error(msg: str, *args: Any) -> None:
    """Log an error message."""
    logger.error(msg, *args)


def fatal(msg: str, exit_code: int = 1) -> NoReturn:
    """
    Log a fatal error and exit.

    Args:
        msg: Error message to display.
        exit_code: Exit code to use.
    """
    log_error(msg)
    sys.exit(exit_code)


def sanitize_for_log(value: str, sensitive_patterns: list[str] | None = None) -> str:
    """
    Sanitize a string for safe logging by masking sensitive patterns.

    Args:
        value: String to sanitize.
        sensitive_patterns: List of regex patterns to mask.

    Returns:
        Sanitized string with sensitive data masked.
    """
    if sensitive_patterns is None:
        sensitive_patterns = [
            r"ghp_[a-zA-Z0-9]{36}",  # GitHub personal access tokens
            r"gho_[a-zA-Z0-9]{36}",  # GitHub OAuth tokens
            r"github_pat_[a-zA-Z0-9]{22}_[a-zA-Z0-9]{59}",  # Fine-grained PATs
            r"Bearer\s+[a-zA-Z0-9\-_.]+",  # Bearer tokens
            r"token\s*[=:]\s*['\"]?[a-zA-Z0-9\-_.]+['\"]?",  # Generic tokens
        ]

    result = value
    for pattern in sensitive_patterns:
        result = re.sub(pattern, "[REDACTED]", result, flags=re.IGNORECASE)
    return result


def slugify(text: str, max_length: int = 50) -> str:
    """
    Convert text to a URL/branch-safe slug.

    Args:
        text: Text to slugify.
        max_length: Maximum length of the resulting slug.

    Returns:
        Slugified text.
    """
    # Convert to lowercase and replace spaces/special chars with hyphens
    slug = re.sub(r"[^\w\s-]", "", text.lower())
    slug = re.sub(r"[-\s]+", "-", slug).strip("-")

    # Truncate to max length, but don't cut in the middle of a word
    if len(slug) > max_length:
        slug = slug[:max_length].rsplit("-", 1)[0]

    return slug or "work"


def now_iso() -> str:
    """Get current UTC time in ISO format."""
    return datetime.now(timezone.utc).isoformat()


def format_timestamp(ts: str) -> str:
    """
    Format an ISO timestamp for display.

    Args:
        ts: ISO format timestamp string.

    Returns:
        Human-readable timestamp.
    """
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except (ValueError, AttributeError):
        return ts


def ensure_dir(path: Path) -> Path:
    """
    Ensure a directory exists, creating it if necessary.

    Args:
        path: Path to the directory.

    Returns:
        The path (for chaining).
    """
    path.mkdir(parents=True, exist_ok=True)
    return path


def format_table(
    headers: list[str],
    rows: list[list[str]],
    max_width: int | None = None,
) -> str:
    """
    Format data as an ASCII table.

    Args:
        headers: Column headers.
        rows: Table rows.
        max_width: Maximum width for each column.

    Returns:
        Formatted table string.
    """
    if not rows:
        return "(no data)"

    # Calculate column widths
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(col_widths):
                col_widths[i] = max(col_widths[i], len(str(cell)))

    # Apply max width
    if max_width:
        col_widths = [min(w, max_width) for w in col_widths]

    # Build format string
    fmt = " | ".join(f"{{:<{w}}}" for w in col_widths)
    separator = "-+-".join("-" * w for w in col_widths)

    # Build table
    lines = [
        fmt.format(*[h[:w] for h, w in zip(headers, col_widths)]),
        separator,
    ]
    for row in rows:
        cells = [str(cell)[:w] for cell, w in zip(row, col_widths)]
        # Pad row if needed
        while len(cells) < len(col_widths):
            cells.append("")
        lines.append(fmt.format(*cells))

    return "\n".join(lines)


def format_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    """
    Format data as a Markdown table.

    Args:
        headers: Column headers.
        rows: Table rows.

    Returns:
        Markdown table string.
    """
    if not rows:
        return "_No data_"

    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        cells = [str(cell).replace("|", "\\|") for cell in row]
        # Pad row if needed
        while len(cells) < len(headers):
            cells.append("")
        lines.append("| " + " | ".join(cells) + " |")

    return "\n".join(lines)


def confirm(prompt: str, default: bool = False) -> bool:
    """
    Ask for user confirmation.

    Args:
        prompt: The confirmation prompt.
        default: Default value if user just presses Enter.

    Returns:
        True if confirmed, False otherwise.
    """
    suffix = " [Y/n] " if default else " [y/N] "
    try:
        response = input(prompt + suffix).strip().lower()
        if not response:
            return default
        return response in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def print_success(msg: str) -> None:
    """Print a success message with green checkmark."""
    print(f"✓ {msg}")


def print_warning(msg: str) -> None:
    """Print a warning message with yellow indicator."""
    print(f"⚠ {msg}")


def print_error(msg: str) -> None:
    """Print an error message with red indicator."""
    print(f"✗ {msg}", file=sys.stderr)


def print_info(msg: str) -> None:
    """Print an info message with blue indicator."""
    print(f"ℹ {msg}")


def truncate(text: str, max_length: int = 80, suffix: str = "...") -> str:
    """
    Truncate text to a maximum length.

    Args:
        text: Text to truncate.
        max_length: Maximum length including suffix.
        suffix: Suffix to append when truncating.

    Returns:
        Truncated text.
    """
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix


def get_env_safe(name: str, default: str | None = None) -> str | None:
    """
    Get an environment variable without logging its value.

    Args:
        name: Environment variable name.
        default: Default value if not set.

    Returns:
        The environment variable value or default.
    """
    return os.environ.get(name, default)


def mask_token(token: str) -> str:
    """
    Mask a token for display purposes.

    Args:
        token: Token to mask.

    Returns:
        Masked token showing only first/last few characters.
    """
    if len(token) <= 8:
        return "*" * len(token)
    return token[:4] + "*" * (len(token) - 8) + token[-4:]
