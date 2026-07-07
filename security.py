"""Security module - Input validation, environment checks, and safe error handling.

Centralizes all security concerns per QA agent standards:
- Input validation (repo name, days range, output filename)
- Environment variable verification
- Safe error messaging (no stack traces to user)
- Internal logging of detailed errors
"""

from __future__ import annotations

import logging
import os
import re
import sys
from pathlib import Path

# Internal logger - details go here, not to stdout
logger = logging.getLogger("code_analyzer.security")

# --- Constants ---

# Valid GitHub username/org: 1-39 chars, alphanumeric or hyphen, no leading/trailing hyphen
_REPO_OWNER_PATTERN = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,37}[a-zA-Z0-9])?$")

# Valid GitHub repo name: 1-100 chars, alphanumeric, hyphen, underscore, dot
_REPO_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9._\-]{1,100}$")

# Days range
DAYS_MIN = 1
DAYS_MAX = 365

# Commits range
COMMITS_MIN = 1
COMMITS_MAX = 50

# API key format: accepts various key formats
_API_KEY_PATTERN = re.compile(r"^[a-zA-Z0-9._\-]{10,}$")

# Dangerous filename characters/patterns
_UNSAFE_FILENAME_CHARS = re.compile(r"[<>:\"|?*\x00-\x1f]")
_PATH_TRAVERSAL_PATTERN = re.compile(r"\.\.[/\\]")


# --- Input Validation ---


class ValidationError(Exception):
    """Raised when input validation fails. Safe message only."""

    def __init__(self, message: str, field: str = ""):
        self.field = field
        super().__init__(message)


def validate_repo_name(repo: str) -> tuple[str, str]:
    """Validate and parse repository name in owner/repo format.

    Args:
        repo: Repository string (e.g., "facebook/react").

    Returns:
        Tuple of (owner, name).

    Raises:
        ValidationError: If format is invalid.
    """
    if not repo or not isinstance(repo, str):
        raise ValidationError(
            "Repository name is required.", field="repo"
        )

    repo = repo.strip()

    if "/" not in repo or repo.count("/") != 1:
        raise ValidationError(
            f"Invalid repository format '{repo}'. Expected: owner/name (e.g., facebook/react)",
            field="repo",
        )

    owner, name = repo.split("/")
    owner = owner.strip()
    name = name.strip()

    if not owner:
        raise ValidationError("Repository owner cannot be empty.", field="repo")
    if not name:
        raise ValidationError("Repository name cannot be empty.", field="repo")

    if not _REPO_OWNER_PATTERN.match(owner):
        raise ValidationError(
            f"Invalid repository owner '{owner}'. "
            "Must be 1-39 alphanumeric characters or hyphens, "
            "cannot start or end with a hyphen.",
            field="repo",
        )

    if not _REPO_NAME_PATTERN.match(name):
        raise ValidationError(
            f"Invalid repository name '{name}'. "
            "Must be 1-100 alphanumeric characters, hyphens, underscores, or dots.",
            field="repo",
        )

    return owner, name


def validate_days(days: int) -> int:
    """Validate days range (1-365).

    Args:
        days: Number of days to look back.

    Returns:
        Validated days value.

    Raises:
        ValidationError: If out of range.
    """
    if not isinstance(days, int):
        raise ValidationError(
            "Days must be an integer.", field="days"
        )

    if days < DAYS_MIN:
        raise ValidationError(
            f"Days must be at least {DAYS_MIN}.", field="days"
        )
    if days > DAYS_MAX:
        raise ValidationError(
            f"Days cannot exceed {DAYS_MAX}.", field="days"
        )

    return days


def validate_commits(commits: int) -> int:
    """Validate commits count range (1-50).

    Args:
        commits: Number of commits to analyze.

    Returns:
        Validated commits value.

    Raises:
        ValidationError: If out of range.
    """
    if not isinstance(commits, int):
        raise ValidationError(
            "Commits must be an integer.", field="commits"
        )

    if commits < COMMITS_MIN:
        raise ValidationError(
            f"Commit count must be at least {COMMITS_MIN}.", field="commits"
        )
    if commits > COMMITS_MAX:
        raise ValidationError(
            f"Commit count cannot exceed {COMMITS_MAX}.", field="commits"
        )

    return commits


def validate_output_filename(filename: str) -> Path:
    """Validate output filename for safety.

    Prevents path traversal, unsafe characters, and writing outside
    expected directories.

    Args:
        filename: Output file path string.

    Returns:
        Sanitized Path object.

    Raises:
        ValidationError: If filename is unsafe.
    """
    if not filename or not isinstance(filename, str):
        raise ValidationError(
            "Output filename is required.", field="output"
        )

    filename = filename.strip()

    # Check for path traversal
    if _PATH_TRAVERSAL_PATTERN.search(filename):
        raise ValidationError(
            "Output filename cannot contain path traversal sequences (..).",
            field="output",
        )

    # Check for unsafe characters
    if _UNSAFE_FILENAME_CHARS.search(filename):
        raise ValidationError(
            "Output filename contains unsafe characters.", field="output"
        )

    # Check for absolute paths (restrict to relative)
    path = Path(filename)
    if path.is_absolute():
        raise ValidationError(
            "Output filename must be a relative path.", field="output"
        )

    # Ensure it ends with a safe extension
    allowed_extensions = {".md", ".txt", ".html", ".json"}
    if path.suffix.lower() not in allowed_extensions:
        raise ValidationError(
            f"Output file must have one of these extensions: {', '.join(sorted(allowed_extensions))}",
            field="output",
        )

    # Ensure filename isn't too long
    if len(filename) > 255:
        raise ValidationError(
            "Output filename is too long (max 255 characters).", field="output"
        )

    return path


# --- Environment Checks ---


def verify_gemini_api_key() -> str:
    """Verify OPENAI_API_KEY is present and has valid format.

    Returns:
        The API key string.

    Raises:
        ValidationError: If key is missing or invalid format.
    """
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()

    if not api_key:
        raise ValidationError(
            "OPENAI_API_KEY environment variable is not set. "
            "Copy .env.example to .env and add your API key.",
            field="OPENAI_API_KEY",
        )

    # Check for placeholder values
    placeholders = {"your-api-key-here", "your_api_key", "CHANGE_ME", "YOUR_KEY_HERE", ""}
    if api_key.lower() in {p.lower() for p in placeholders}:
        raise ValidationError(
            "OPENAI_API_KEY contains a placeholder value. "
            "Please set a real API key.",
            field="OPENAI_API_KEY",
        )

    # Validate format (basic length check)
    if not _API_KEY_PATTERN.match(api_key):
        logger.warning(
            "OPENAI_API_KEY format doesn't match expected pattern. "
            "Proceeding anyway - the API will reject invalid keys."
        )

    return api_key


def verify_github_token() -> str | None:
    """Verify GITHUB_TOKEN if present, validate format.

    Returns:
        The token string or None if not set.
    """
    token = os.environ.get("GITHUB_TOKEN", "").strip()

    if not token:
        return None

    # GitHub tokens are typically 40 chars (classic) or start with ghp_/gho_/ghs_/ghr_
    valid_prefixes = ("ghp_", "gho_", "ghs_", "ghr_", "github_pat_")
    is_classic = len(token) == 40 and token.isalnum()
    is_fine_grained = any(token.startswith(p) for p in valid_prefixes)

    if not is_classic and not is_fine_grained:
        logger.warning(
            "GITHUB_TOKEN format doesn't match known patterns. "
            "Proceeding anyway - GitHub will reject invalid tokens."
        )

    return token


# --- Safe Error Handling ---


def safe_error_exit(message: str, detail: str | None = None, exit_code: int = 1) -> None:
    """Print a safe error message and exit.

    Shows user-friendly message to stdout.
    Logs detailed info internally.

    Args:
        message: Safe message for the user.
        detail: Internal detail to log (not shown to user).
        exit_code: Process exit code.
    """
    if detail:
        logger.error(f"{message} | Detail: {detail}")

    print(f"\nError: {message}", file=sys.stderr)
    sys.exit(exit_code)


def setup_security_logging(verbose: bool = False) -> None:
    """Configure logging for security module.

    In non-verbose mode, only WARNING+ goes to a log file.
    In verbose mode, DEBUG+ goes to stderr.

    Args:
        verbose: Whether to show debug output.
    """
    log_level = logging.DEBUG if verbose else logging.WARNING
    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(log_level)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    handler.setFormatter(formatter)

    root_logger = logging.getLogger("code_analyzer")
    root_logger.setLevel(log_level)
    root_logger.addHandler(handler)
