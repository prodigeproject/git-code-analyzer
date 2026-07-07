"""Code analysis orchestration — business logic layer.

Coordinates between GitHubClient (data fetching) and GeminiClient (AI analysis).
Single responsibility: transform repository data into aggregated analysis results.
"""

from __future__ import annotations

import logging
from typing import Any

from src.github.client import GitHubClient
from .gemini_client import GeminiClient

logger = logging.getLogger(__name__)


class CodeAnalyzer:
    """Business logic layer for repository code analysis.

    Orchestrates the full analysis pipeline:
    1. Fetch commits from GitHub for a given time window
    2. Retrieve diffs for each commit
    3. Analyze each commit via Gemini AI
    4. Aggregate results into a summary report

    Uses dependency injection for both clients, enabling easy testing
    and swapping of implementations.

    Args:
        github_client: GitHubClient instance for fetching repository data.
        gemini_client: GeminiClient instance for AI-powered analysis.
    """

    def __init__(
        self,
        github_client: GitHubClient,
        gemini_client: GeminiClient,
    ) -> None:
        self._github = github_client
        self._gemini = gemini_client

    def analyze_repository(
        self,
        owner: str,
        repo: str,
        days: int = 7,
    ) -> dict[str, Any]:
        """Analyze a repository's recent commits for code quality.

        Full pipeline: fetch commits → get diffs → analyze each → aggregate.

        Args:
            owner: Repository owner (GitHub username or org).
            repo: Repository name.
            days: Number of days to look back (default: 7).

        Returns:
            Dict with keys:
                - repository (str): "owner/repo"
                - period_days (int): Analysis window
                - total_commits (int): Number of commits analyzed
                - average_quality_score (float): Mean score across commits
                - total_estimated_hours (float): Sum of estimated hours
                - commit_analyses (list[dict]): Per-commit analysis details
                - summary (dict): Aggregated observations and patterns

        Raises:
            ValueError: If owner/repo is invalid or days out of range.
            RuntimeError: If no commits found or all analyses fail.
        """
        if not owner or not owner.strip():
            raise ValueError("Repository owner cannot be empty.")
        if not repo or not repo.strip():
            raise ValueError("Repository name cannot be empty.")
        if days < 1 or days > 365:
            raise ValueError(f"days must be between 1 and 365, got {days}.")

        repo_full = f"{owner}/{repo}"
        logger.info(f"Starting analysis of {repo_full} (last {days} days)")

        # Step 1: Fetch commits
        commits = self._fetch_commits(owner, repo, days)
        logger.info(f"Found {len(commits)} commits to analyze")

        if not commits:
            return self._empty_result(repo_full, days)

        # Step 2: Analyze each commit
        analyses = self._analyze_commits(owner, repo, commits)

        if not analyses:
            logger.warning("All commit analyses failed")
            return self._empty_result(repo_full, days)

        # Step 3: Aggregate results
        result = self._aggregate_results(repo_full, days, analyses)
        logger.info(
            f"Analysis complete: {len(analyses)} commits, "
            f"avg score {result['average_quality_score']:.1f}/10"
        )

        return result

    # ─── Private: Pipeline Steps ────────────────────────────────────

    def _fetch_commits(
        self,
        owner: str,
        repo: str,
        days: int,
    ) -> list[dict[str, Any]]:
        """Fetch commits from GitHub.

        Args:
            owner: Repository owner.
            repo: Repository name.
            days: Days to look back.

        Returns:
            List of commit dicts from GitHubClient.
        """
        try:
            return self._github.fetch_commits(owner, repo, days)
        except Exception as e:
            logger.error(f"Failed to fetch commits: {e}")
            raise

    def _analyze_commits(
        self,
        owner: str,
        repo: str,
        commits: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Analyze all commits, handling errors per commit gracefully.

        Fetches the diff for each commit and sends it through Gemini.
        Failures on individual commits are logged and skipped.

        Args:
            owner: Repository owner.
            repo: Repository name.
            commits: List of commit dicts.

        Returns:
            List of analysis result dicts (one per successful analysis).
        """
        analyses: list[dict[str, Any]] = []
        total = len(commits)

        for i, commit in enumerate(commits, start=1):
            sha = commit.get("sha", "unknown")
            short_sha = commit.get("short_sha", sha[:7])
            title = commit.get("title", commit.get("message", "")[:50])

            logger.info(
                f"[{i}/{total}] Analyzing {short_sha}: {title}"
            )

            try:
                analysis = self._analyze_single_commit(owner, repo, commit)
                analysis["sha"] = short_sha
                analysis["title"] = title
                analysis["author"] = commit.get("author", "Unknown")
                analyses.append(analysis)
            except Exception as e:
                logger.error(
                    f"[{i}/{total}] Failed to analyze {short_sha}: {e}"
                )
                # Continue with remaining commits
                continue

        return analyses

    def _analyze_single_commit(
        self,
        owner: str,
        repo: str,
        commit: dict[str, Any],
    ) -> dict[str, Any]:
        """Analyze a single commit: fetch diff, call Gemini.

        Args:
            owner: Repository owner.
            repo: Repository name.
            commit: Commit dict with sha, message, stats.

        Returns:
            Analysis dict from GeminiClient.
        """
        sha = commit["sha"]

        # Fetch diff
        diff = self._github.get_commit_diff(owner, repo, sha)

        # Build commit_data for the Gemini prompt
        stats = commit.get("stats", {})
        # Count files from diff headers (lines starting with "--- ") for accurate count
        files_changed = sum(
            1 for line in diff.split("\n") if line.startswith("--- ") and ":" in line
        )
        commit_data: dict[str, Any] = {
            "message": commit.get("message", ""),
            "files_changed": files_changed or max(1, stats.get("total", 1)),
            "additions": stats.get("additions", 0),
            "deletions": stats.get("deletions", 0),
        }

        # Analyze via Gemini
        return self._gemini.analyze_commit(commit_data, diff)

    # ─── Private: Aggregation ───────────────────────────────────────

    def _aggregate_results(
        self,
        repo_full: str,
        days: int,
        analyses: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Aggregate per-commit analyses into a summary report.

        Computes averages, totals, and collects all observations.

        Args:
            repo_full: "owner/repo" string.
            days: Analysis period in days.
            analyses: List of per-commit analysis dicts.

        Returns:
            Aggregated result dict.
        """
        scores = [a["quality_score"] for a in analyses]
        hours = [a["estimated_hours"] for a in analyses]

        all_observations: list[str] = []
        for a in analyses:
            all_observations.extend(a.get("observations", []))

        all_recommendations: list[str] = [
            a["recommendation"]
            for a in analyses
            if a.get("recommendation")
        ]

        avg_score = sum(scores) / len(scores) if scores else 0.0
        total_hours = sum(hours)

        # Identify score distribution
        high_quality = [a for a in analyses if a["quality_score"] >= 8]
        needs_improvement = [a for a in analyses if a["quality_score"] <= 4]

        return {
            "repository": repo_full,
            "period_days": days,
            "total_commits": len(analyses),
            "average_quality_score": round(avg_score, 2),
            "total_estimated_hours": round(total_hours, 2),
            "commit_analyses": analyses,
            "summary": {
                "score_distribution": {
                    "high_quality": len(high_quality),
                    "needs_improvement": len(needs_improvement),
                    "acceptable": len(analyses) - len(high_quality) - len(needs_improvement),
                },
                "observations": _deduplicate(all_observations)[:10],
                "recommendations": _deduplicate(all_recommendations)[:5],
            },
        }

    @staticmethod
    def _empty_result(repo_full: str, days: int) -> dict[str, Any]:
        """Return a valid but empty result when no commits are found.

        Args:
            repo_full: "owner/repo" string.
            days: Analysis period in days.

        Returns:
            Empty analysis result dict.
        """
        return {
            "repository": repo_full,
            "period_days": days,
            "total_commits": 0,
            "average_quality_score": 0.0,
            "total_estimated_hours": 0.0,
            "commit_analyses": [],
            "summary": {
                "score_distribution": {
                    "high_quality": 0,
                    "needs_improvement": 0,
                    "acceptable": 0,
                },
                "observations": [],
                "recommendations": ["No commits found in the specified period."],
            },
        }


# ─── Module-level Helpers ───────────────────────────────────────────────────────


def _deduplicate(items: list[str]) -> list[str]:
    """Remove duplicate strings while preserving order.

    Args:
        items: List of strings, possibly with duplicates.

    Returns:
        Deduplicated list maintaining original order.
    """
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        normalized = item.strip().lower()
        if normalized not in seen:
            seen.add(normalized)
            result.append(item)
    return result
