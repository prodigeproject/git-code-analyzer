"""Command-line interface for the GitHub Code Analyzer.

Handles argument parsing and validation. No business logic here.
Single responsibility: CLI concerns only.

Usage:
    python -m src.main --repo owner/name [--days 7] [--output analysis_report.md]
"""

from __future__ import annotations

import argparse
import sys


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse and validate command-line arguments.

    Args:
        argv: Argument list (defaults to sys.argv[1:] if None).

    Returns:
        argparse.Namespace with validated fields:
            - owner (str): Repository owner.
            - name (str): Repository name.
            - days (int): Analysis window in days.
            - output (str): Output file path.

    Raises:
        SystemExit: On invalid arguments (exit code 2).
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    # Validate and split repo format
    owner, name = _validate_repo(parser, args.repo)
    args.owner = owner
    args.name = name

    # Validate days range
    _validate_days(parser, args.days)

    return args


# ─── Private Helpers ────────────────────────────────────────────────────────


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with all options and help text."""
    parser = argparse.ArgumentParser(
        prog="code-analyzer",
        description=(
            "Analyze recent GitHub repository commits for code quality "
            "using AI-powered analysis. Generates a professional Markdown report."
        ),
        epilog=(
            "Examples:\n"
            "  python -m src.main --repo facebook/react\n"
            "  python -m src.main --repo torvalds/linux --days 14\n"
            "  python -m src.main --repo owner/repo --days 30 --output my_report.md\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--repo",
        required=True,
        metavar="OWNER/NAME",
        help="GitHub repository in owner/name format (e.g., facebook/react)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        metavar="N",
        help="Number of days to look back for commits (default: 7, range: 1-90)",
    )
    parser.add_argument(
        "--output",
        default="analysis_report.md",
        metavar="FILE",
        help="Output file path for the generated report (default: analysis_report.md)",
    )

    return parser


def _validate_repo(
    parser: argparse.ArgumentParser, repo: str
) -> tuple[str, str]:
    """Validate repository format and extract owner/name.

    Args:
        parser: The argument parser (for error reporting).
        repo: Repository string in owner/name format.

    Returns:
        Tuple of (owner, name).
    """
    if "/" not in repo or repo.count("/") != 1:
        parser.error(
            f"Invalid repository format '{repo}'. "
            f"Expected: owner/name (e.g., facebook/react)"
        )

    owner, name = repo.split("/")

    if not owner.strip():
        parser.error("Repository owner cannot be empty.")
    if not name.strip():
        parser.error("Repository name cannot be empty.")

    return owner.strip(), name.strip()


def _validate_days(parser: argparse.ArgumentParser, days: int) -> None:
    """Validate that days is within the allowed range.

    Args:
        parser: The argument parser (for error reporting).
        days: Number of days requested.
    """
    if days < 1:
        parser.error("--days must be at least 1.")
    if days > 90:
        parser.error("--days cannot exceed 90.")
