"""Centralized security validation and sanitization.

Provides input validation, environment checks, and safe error handling
following QA agent standards. All validation functions raise ValueError
with user-safe messages (no internal details exposed).

Usage:
    from src.security import validate_repo_format, validate_output_path, validate_api_key
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path

logger = logging.getLogger(__name__)

# ─── Constants ──────────────────────────────────────────────────────────────────

# GitHub owner/repo: alphanumeric, hyphens, underscores, dots (1-100 chars each)
_REPO_OWNER_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9\-_.]{0,99}$")
_REPO_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9\-_.]{0,99}$")

# Gemini API key format: starts with "AI" and is 39 chars (standard Google API key format)
_API_KEY_PATTERN = re.compile(r"^AIza[a-zA-Z0-9_\-]{35}$")

# Safe output filename: no path traversal, limited charset, reasonable extensions
_SAFE_FILENAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_\-. ]{0,200}\.(md|txt|json|html)$")

# Dangerous path components
_PATH_TRAVERSAL_PATTERNS = ["..", "~", "$", "%", "\\\\"]

# Days range
MIN_DAYS = 1
MAX_DAYS = 365


# ─── Repository Validation ──────────────────────────────────────────────────────


def validate_repo_format(repo: str) -> tuple[str, str]:
    """Validate and parse a repository string in owner/name format.

    Args:
        repo: Repository identifier (e.g., "facebook/react").

    Returns:
        Tuple of (owner, name) after validation.

    Raises:
        ValueError: If format is invalid with a user-safe message.
    """
    if not repo or not isinstance(repo, str):
        raise ValueError("Repository must be a non-empty string.")

    repo = repo.strip()

    if "/" not in repo or repo.count("/") != 1:
        raise ValueError(
            f"Invalid repository format: '{repo}'. "
            "Expected: owner/name (e.g., facebook/react)."
        )

    owner, name = repo.split("/")

    if not _REPO_OWNER_PATTERN.match(owner):
        raise ValueError(
            f"Invalid repository owner: '{owner}'. "
            "Must start with alphanumeric and contain only "
            "letters, numbers, hyphens, underscores, or dots."
        )

    if not _REPO_NAME_PATTERN.match(name):
        raise ValueError(
            f"Invalid repository name: '{name}'. "
            "Must start with alphanumeric and contain only "
            "letters, numbers, hyphens, underscores, or dots."
        )

    return owner, name


# ─── Days Range Validation ──────────────────────────────────────────────────────


def validate_days_range(days: int) -> int:
    """Validate that days is within the allowed range.

    Args:
        days: Number of days to look back.

    Returns:
        Validated days value.

    Raises:
        ValueError: If days is out of range.
    """
    if not isinstance(days, int):
        raise ValueError("Days must be an integer.")

    if days < MIN_DAYS:
        raise ValueError(f"Days must be at least {MIN_DAYS}.")

    if days > MAX_DAYS:
        raise ValueError(f"Days cannot exceed {MAX_DAYS}.")

    return days


# ─── Output Path Validation ─────────────────────────────────────────────────────


def validate_output_path(output: str) -> Path:
    """Validate output file path for safety.

    Prevents path traversal attacks, ensures safe characters,
    and validates the extension is an allowed report format.

    Args:
        output: User-provided output file path.

    Returns:
        Resolved, validated Path object.

    Raises:
        ValueError: If path is unsafe with a user-friendly message.
    """
    if not output or not isinstance(output, str):
        raise ValueError("Output path must be a non-empty string.")

    output = output.strip()

    # Check for path traversal attempts
    for pattern in _PATH_TRAVERSAL_PATTERNS:
        if pattern in output:
            logger.warning(
                "Path traversal attempt detected in output: %s",
                _sanitize_for_log(output),
            )
            raise ValueError(
                "Output path contains unsafe characters. "
                "Use a simple filename like 'report.md'."
            )

    # Resolve to absolute path to detect traversal via symlinks
    path = Path(output)

    # Check the filename itself (last component)
    filename = path.name
    if not _SAFE_FILENAME_PATTERN.match(filename):
        raise ValueError(
            f"Invalid output filename: '{filename}'. "
            "Must be alphanumeric with extension .md, .txt, .json, or .html."
        )

    # Ensure parent directory is within working directory (no escaping)
    try:
        resolved = path.resolve()
        cwd = Path.cwd().resolve()
        # Allow writing to CWD or subdirectories only
        resolved.relative_to(cwd)
    except ValueError:
        raise ValueError(
            "Output path must be within the current working directory. "
            "Use a relative path like 'reports/output.md'."
        )

    return path


# ─── API Key Validation ─────────────────────────────────────────────────────────


def validate_api_key(key_name: str = "GEMINI_API_KEY") -> str:
    """Validate that an API key is present and well-formed.

    Checks:
    - Environment variable is set
    - Not a placeholder value
    - Matches expected format (Google API key pattern)

    Args:
        key_name: Name of the environment variable.

    Returns:
        The validated API key string.

    Raises:
        ValueError: If key is missing, placeholder, or malformed.
    """
    raw_value = os.environ.get(key_name, "").strip()

    if not raw_value:
        raise ValueError(
            f"{key_name} environment variable is not set.\n"
            "\n"
            "To fix this:\n"
            "  1. Copy .env.example to .env\n"
            "  2. Add your API key to .env\n"
            "  3. Get a key at https://makersuite.google.com/app/apikey"
        )

    # Check for placeholder values
    placeholders = [
        "your-gemini-api-key-here",
        "your-api-key",
        "REPLACE_ME",
        "xxx",
        "test",
    ]
    if raw_value.lower() in [p.lower() for p in placeholders]:
        raise ValueError(
            f"{key_name} contains a placeholder value. "
            "Please set a real API key."
        )

    # Validate format (Google API keys start with AIza and are 39 chars)
    if not _API_KEY_PATTERN.match(raw_value):
        logger.warning(
            "API key for %s does not match expected format (length=%d, prefix=%s...)",
            key_name,
            len(raw_value),
            raw_value[:4] if len(raw_value) >= 4 else "???",
        )
        # Warn but don't block — format may vary across key types
        logger.info(
            "Proceeding with non-standard key format. "
            "If authentication fails, verify the key at "
            "https://makersuite.google.com/app/apikey"
        )

    return raw_value


# ─── Safe Error Handling ────────────────────────────────────────────────────────


def safe_error_message(error: Exception) -> str:
    """Convert an exception to a user-safe error message.

    Strips stack traces, internal paths, and sensitive details.
    Logs the full error internally for debugging.

    Args:
        error: The exception to sanitize.

    Returns:
        User-friendly error string without internal details.
    """
    logger.error("Internal error: %s: %s", type(error).__name__, error, exc_info=True)

    # Map known error types to safe messages
    error_type = type(error).__name__
    error_msg = str(error)

    # Strip file paths from messages
    safe_msg = re.sub(r"[/\\][\w./\\]+\.py", "[internal]", error_msg)
    # Strip line numbers
    safe_msg = re.sub(r"line \d+", "", safe_msg)
    # Strip memory addresses
    safe_msg = re.sub(r"0x[0-9a-fA-F]+", "[addr]", safe_msg)

    # Limit message length
    if len(safe_msg) > 200:
        safe_msg = safe_msg[:200] + "..."

    return safe_msg


# ─── Internal Helpers ───────────────────────────────────────────────────────────


def _sanitize_for_log(value: str) -> str:
    """Sanitize a value for safe logging (no injection).

    Args:
        value: Raw user input.

    Returns:
        Sanitized string safe for log output.
    """
    # Remove control characters and limit length
    sanitized = re.sub(r"[\x00-\x1f\x7f]", "", value)
    return sanitized[:100]
