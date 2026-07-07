"""Entry point for the GitHub Code Analyzer.

Wires together all modules and executes the analysis pipeline:
1. Load environment variables
2. Parse CLI arguments
3. Initialize clients (GitHub, Gemini)
4. Run analysis pipeline
5. Generate markdown report
6. Save report to file

This module handles dependency injection, top-level error handling,
and provides meaningful exit codes for automation.

Exit codes:
    0 - Success
    1 - Configuration error (missing API keys, bad env)
    2 - Input validation error (bad repo, invalid args)
    3 - Network/API error (GitHub, Gemini failures)
    4 - Internal/unexpected error
    130 - Interrupted by user (Ctrl+C)
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from src.analyzer.code_analyzer import CodeAnalyzer
from src.analyzer.gemini_client import GeminiClient
from src.cli import parse_args
from src.github.client import GitHubClient
from src.github.errors import GitHubError, RateLimitError, RepoNotFoundError
from src.report.generator import generate_markdown

# Exit codes
EXIT_SUCCESS = 0
EXIT_CONFIG_ERROR = 1
EXIT_INPUT_ERROR = 2
EXIT_API_ERROR = 3
EXIT_INTERNAL_ERROR = 4
EXIT_INTERRUPTED = 130

logger = logging.getLogger(__name__)


def main() -> int:
    """Application entry point.

    Orchestrates the full pipeline from CLI parsing through report generation.
    All errors are caught at this boundary and translated to user-friendly
    messages with appropriate exit codes.

    Returns:
        Exit code (0 for success, non-zero for failure).
    """
    # Load environment
    load_dotenv()
    _configure_logging()

    # Parse CLI arguments
    try:
        args = parse_args()
    except SystemExit as e:
        # argparse calls sys.exit on error; capture and return code
        return e.code if isinstance(e.code, int) else EXIT_INPUT_ERROR

    logger.info(
        "Starting analysis: %s/%s (last %d days)",
        args.owner,
        args.name,
        args.days,
    )

    # Validate configuration
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        logger.error("GEMINI_API_KEY is not configured.")
        _print_error(
            "GEMINI_API_KEY environment variable is not set.\n"
            "\n"
            "To fix this:\n"
            "  1. Copy .env.example to .env\n"
            "  2. Add your Gemini API key to .env\n"
            "  3. Get a key at https://makersuite.google.com/app/apikey"
        )
        return EXIT_CONFIG_ERROR

    # Initialize clients
    github_token = os.environ.get("GITHUB_TOKEN", "").strip() or None
    github_client = GitHubClient(token=github_token)
    gemini_client = GeminiClient(api_key=api_key)
    analyzer = CodeAnalyzer(client=gemini_client)

    try:
        # Fetch repository info
        _print_status(f"Fetching repository info for {args.owner}/{args.name}...")
        repo_info = github_client.get_repo_info(args.owner, args.name)
        logger.info("Repository language: %s", repo_info.language)

        # Fetch commits within the time window
        _print_status(f"Fetching commits from the last {args.days} days...")
        commits = github_client.get_commits(
            args.owner, args.name, days=args.days
        )

        if not commits:
            _print_warning(
                f"No commits found in the last {args.days} days for "
                f"{args.owner}/{args.name}."
            )
            return EXIT_SUCCESS

        _print_status(f"Found {len(commits)} commits. Fetching diffs...")

        # Fetch detailed diffs
        detailed_commits = []
        for i, commit in enumerate(commits, 1):
            logger.debug("[%d/%d] Fetching %s", i, len(commits), commit.short_sha)
            detail = github_client.get_commit_detail(
                args.owner, args.name, commit.sha
            )
            detailed_commits.append(detail)

        # Analyze with AI
        _print_status(f"Analyzing {len(detailed_commits)} commits with AI...")

        def on_progress(current: int, total: int, sha: str) -> None:
            logger.info("Analyzing [%d/%d]: %s", current, total, sha)

        analyses = analyzer.analyze_commits(
            detailed_commits, on_progress=on_progress
        )

        # Generate summary
        _print_status("Generating overall summary...")
        repo_full = f"{args.owner}/{args.name}"
        patterns, recommendations = analyzer.generate_summary(repo_full, analyses)

        # Build result
        result = analyzer.build_result(
            repo_name=repo_full,
            analyses=analyses,
            patterns=patterns,
            recommendations=recommendations,
        )

        # Generate markdown report
        _print_status("Generating report...")
        report_content = generate_markdown(
            analysis=result,
            owner=args.owner,
            repo=args.name,
            days=args.days,
        )

        # Write to file
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report_content, encoding="utf-8")

        resolved_path = output_path.resolve()
        logger.info("Report written to %s", resolved_path)

        _print_success(
            f"Report saved to: {resolved_path}\n"
            f"   Average quality score: {result.average_score:.1f}/10\n"
            f"   Commits analyzed: {result.total_commits}"
        )

        return EXIT_SUCCESS

    except RepoNotFoundError as e:
        logger.error("Repository not found: %s", e)
        _print_error(str(e))
        return EXIT_INPUT_ERROR

    except RateLimitError as e:
        logger.warning("Rate limit hit: %s", e)
        _print_warning(
            f"{e}\n"
            "   Tip: Wait a minute or set GITHUB_TOKEN for higher limits."
        )
        return EXIT_API_ERROR

    except GitHubError as e:
        logger.error("GitHub API error: %s", e)
        _print_error(f"GitHub error: {e}")
        return EXIT_API_ERROR

    except RuntimeError as e:
        logger.error("Analysis error: %s", e)
        _print_error(f"Analysis error: {e}")
        return EXIT_API_ERROR

    except Exception as e:
        logger.exception("Unexpected error")
        _print_error(f"Unexpected error: {e}")
        return EXIT_INTERNAL_ERROR


# ─── Private Helpers ────────────────────────────────────────────────────────


def _configure_logging() -> None:
    """Configure logging based on environment.

    Set LOG_LEVEL env var to DEBUG, INFO, WARNING, etc.
    Defaults to INFO.
    """
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _print_status(message: str) -> None:
    """Print a progress step to stdout."""
    print(f"  {message}")


def _print_success(message: str) -> None:
    """Print a success message to stdout."""
    print(f"\n  {message}")


def _print_error(message: str) -> None:
    """Print an error message to stderr."""
    print(f"\n  Error: {message}", file=sys.stderr)


def _print_warning(message: str) -> None:
    """Print a warning message to stderr."""
    print(f"\n  Warning: {message}", file=sys.stderr)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n  Interrupted by user.", file=sys.stderr)
        sys.exit(EXIT_INTERRUPTED)
