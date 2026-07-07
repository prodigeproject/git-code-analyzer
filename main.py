#!/usr/bin/env python3
"""GitHub Code Analyzer - AI-powered commit quality analysis.

Usage:
    python main.py --repo owner/name [--commits 10] [--output report.md] [--verbose]
"""

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from github import GitHubClient, GitHubError, RepoNotFoundError, RateLimitError
from analyzer import GeminiAnalyzer, AnalysisResult
from report import ReportGenerator


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Analyze GitHub repository commits for code quality using AI.",
        epilog="Example: python main.py --repo facebook/react --commits 5",
    )
    parser.add_argument(
        "--repo",
        required=True,
        help="GitHub repository in owner/name format (e.g., facebook/react)",
    )
    parser.add_argument(
        "--commits",
        type=int,
        default=10,
        help="Number of recent commits to analyze (default: 10, max: 50)",
    )
    parser.add_argument(
        "--output",
        default="report.md",
        help="Output file path for the report (default: report.md)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output for debugging",
    )
    return parser.parse_args()


def validate_args(args: argparse.Namespace) -> tuple[str, str]:
    """Validate arguments and return (owner, name)."""
    if "/" not in args.repo or args.repo.count("/") != 1:
        print(f"Error: Invalid repository format '{args.repo}'.")
        print("Expected format: owner/name (e.g., facebook/react)")
        sys.exit(1)

    owner, name = args.repo.split("/")
    if not owner or not name:
        print("Error: Both owner and repository name are required.")
        sys.exit(1)

    if args.commits < 1 or args.commits > 50:
        print("Error: Commit count must be between 1 and 50.")
        sys.exit(1)

    return owner, name


def main() -> None:
    """Main entry point."""
    load_dotenv()
    args = parse_args()
    owner, name = validate_args(args)

    # Check API key
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key or api_key in ("YOUR_KEY_HERE", "your_api_key"):
        print("Error: OPENAI_API_KEY environment variable is not set.")
        print("")
        print("To fix this:")
        print("  1. Copy .env.example to .env")
        print("  2. Add your API key to OPENAI_API_KEY")
        print("  3. Set OPENAI_BASE_URL for your endpoint (default: https://xapi.labpinky.com/v1)")
        sys.exit(1)

    # Initialize clients
    github_client = GitHubClient()
    analyzer = GeminiAnalyzer(api_key)
    report_gen = ReportGenerator()

    try:
        # Fetch repository info
        print(f"\n Fetching repository info for {owner}/{name}...")
        repo_info = github_client.get_repo_info(owner, name)
        if args.verbose:
            print(f"   Language: {repo_info.language} | Stars: {repo_info.stars}")

        # Fetch commits
        print(f" Fetching {args.commits} recent commits...")
        commits = github_client.get_commits(owner, name, args.commits)
        print(f"   Found {len(commits)} commits.")

        # Get detailed diffs for each commit
        print(f" Fetching commit details...")
        detailed_commits = []
        for i, commit in enumerate(commits):
            if args.verbose:
                print(f"   [{i+1}/{len(commits)}] {commit.short_sha}: {commit.title[:50]}")
            detail = github_client.get_commit_detail(owner, name, commit.sha)
            detailed_commits.append(detail)

        # Analyze each commit
        print(f"\n Analyzing commits with AI...")
        analyses = []
        for i, commit in enumerate(detailed_commits):
            print(f"   Analyzing [{i+1}/{len(detailed_commits)}]: {commit.short_sha} - {commit.title[:40]}...")
            analysis = analyzer.analyze_commit(commit, verbose=args.verbose)
            analyses.append(analysis)
            if args.verbose:
                print(f"   Score: {analysis.quality_score}/10 | Complexity: {analysis.complexity}")

        # Generate overall summary
        print(f"\n Generating overall summary...")
        patterns, recommendations = analyzer.generate_summary(
            f"{owner}/{name}", analyses, verbose=args.verbose
        )

        # Build result
        avg_score = sum(a.quality_score for a in analyses) / len(analyses) if analyses else 0
        result = AnalysisResult(
            repo_name=f"{owner}/{name}",
            total_commits=len(analyses),
            average_score=avg_score,
            commit_analyses=analyses,
            overall_patterns=patterns,
            overall_recommendations=recommendations,
        )

        # Generate report
        print(f" Generating report...")
        report_content = report_gen.generate(result, repo_info)

        # Write to file
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report_content, encoding="utf-8")

        print(f"\n Report saved to: {output_path.resolve()}")
        print(f"   Average quality score: {avg_score:.1f}/10")
        print(f"   Commits analyzed: {len(analyses)}")

    except RepoNotFoundError as e:
        print(f"\n {e}")
        sys.exit(1)
    except RateLimitError as e:
        print(f"\n {e}")
        print("   Tip: Wait a minute or provide a GitHub token via GITHUB_TOKEN env var.")
        sys.exit(1)
    except GitHubError as e:
        print(f"\n GitHub error: {e}")
        sys.exit(1)
    except RuntimeError as e:
        print(f"\n Analysis error: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n\n Interrupted by user.")
        sys.exit(130)


if __name__ == "__main__":
    main()
