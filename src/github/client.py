"""GitHub REST API client for fetching commits and diffs.

Provides a clean interface over the GitHub REST API with:
- Token-based authentication (optional)
- Date-filtered commit fetching with pagination
- Diff retrieval with line-count limits
- Retry logic with exponential backoff
- Rate limit detection and handling
- Input validation for repository format

Example:
    client = GitHubClient(token="ghp_xxx")
    commits = client.fetch_commits("facebook", "react", days=7)
    diff = client.get_commit_diff("facebook", "react", commits[0]["sha"])
"""

from __future__ import annotations

import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from .errors import GitHubError, RateLimitError, RepoNotFoundError

API_BASE = "https://api.github.com"
MAX_DIFF_LINES = 1000
MAX_RETRIES = 3
BASE_DELAY = 1.0  # seconds
PER_PAGE = 100  # max allowed by GitHub API
REPO_PATTERN = re.compile(r"^[a-zA-Z0-9\-_.]+$")


class GitHubClient:
    """Client for the GitHub REST API (public repos, optional token auth).

    Handles authentication, rate limiting, pagination, and retry logic.
    Designed for fetching commit history and diffs for code analysis.

    Args:
        token: GitHub personal access token. If None, falls back to the
            GITHUB_TOKEN environment variable. Unauthenticated requests
            are limited to 60 req/hour; authenticated get 5000 req/hour.

    Raises:
        ValueError: If token is provided but empty string.
    """

    def __init__(self, token: str | None = None) -> None:
        if token is not None and token == "":
            raise ValueError("Token must be a non-empty string or None.")

        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "code-analyzer-cli/1.0",
        })

        resolved_token = token or os.environ.get("GITHUB_TOKEN")
        if resolved_token:
            self._session.headers["Authorization"] = f"token {resolved_token}"

    def fetch_commits(
        self,
        owner: str,
        repo: str,
        days: int = 7,
    ) -> list[dict[str, Any]]:
        """Fetch commits from the last N days with full pagination.

        Retrieves all commits since the specified number of days ago,
        following GitHub's Link header pagination to collect all pages.

        Args:
            owner: Repository owner (user or organization).
            repo: Repository name.
            days: Number of days to look back (default: 7, min: 1, max: 365).

        Returns:
            List of commit dicts with keys:
                - sha (str): Full 40-char commit SHA.
                - short_sha (str): First 7 characters of SHA.
                - message (str): Full commit message.
                - title (str): First line of commit message.
                - author (str): Author name.
                - date (str): ISO 8601 timestamp.
                - url (str): GitHub web URL for the commit.
                - stats (dict): additions, deletions, total counts.

        Raises:
            ValueError: If owner/repo format is invalid or days out of range.
            RepoNotFoundError: If repository doesn't exist or is private.
            RateLimitError: If GitHub API rate limit is exceeded.
            GitHubError: For network or other API errors.

        Example:
            >>> client = GitHubClient()
            >>> commits = client.fetch_commits("torvalds", "linux", days=1)
            >>> len(commits) > 0
            True
        """
        self._validate_repo_parts(owner, repo)
        if days < 1 or days > 365:
            raise ValueError(f"days must be between 1 and 365, got {days}.")

        since = (
            datetime.now(timezone.utc) - timedelta(days=days)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        # Paginate through all results
        all_commits: list[dict[str, Any]] = []
        page = 1

        while True:
            data = self._get_with_retry(
                f"/repos/{owner}/{repo}/commits",
                params={
                    "since": since,
                    "per_page": PER_PAGE,
                    "page": page,
                },
            )

            if not data:
                break

            for item in data:
                all_commits.append(self._parse_commit(item))

            # Check if there are more pages
            if len(data) < PER_PAGE:
                break
            page += 1

        return all_commits

    def get_commit_diff(
        self,
        owner: str,
        repo: str,
        sha: str,
    ) -> str:
        """Fetch the diff for a specific commit, limited to MAX_DIFF_LINES.

        Retrieves the unified diff (patch) for all files changed in the
        commit, concatenated together. Output is truncated to 1000 lines
        to stay within reasonable context window limits for AI analysis.

        Args:
            owner: Repository owner (user or organization).
            repo: Repository name.
            sha: Full or abbreviated commit SHA (minimum 7 characters).

        Returns:
            Unified diff string, truncated to 1000 lines if necessary.
            Returns empty string if commit has no code changes.

        Raises:
            ValueError: If owner/repo format is invalid or SHA is too short.
            RepoNotFoundError: If commit or repository doesn't exist.
            RateLimitError: If GitHub API rate limit is exceeded.
            GitHubError: For network or other API errors.

        Example:
            >>> client = GitHubClient()
            >>> diff = client.get_commit_diff("facebook", "react", "abc1234")
            >>> isinstance(diff, str)
            True
        """
        self._validate_repo_parts(owner, repo)
        if not sha or len(sha) < 7:
            raise ValueError(
                f"SHA must be at least 7 characters, got '{sha}'."
            )

        data = self._get_with_retry(f"/repos/{owner}/{repo}/commits/{sha}")

        # Build unified diff from all file patches
        diff_parts: list[str] = []
        for file_data in data.get("files", []):
            patch = file_data.get("patch", "")
            if patch:
                filename = file_data["filename"]
                status = file_data.get("status", "modified")
                header = f"--- {status}: {filename}"
                diff_parts.append(header)
                diff_parts.append(patch)
                diff_parts.append("")  # blank line separator

        full_diff = "\n".join(diff_parts)

        # Truncate to MAX_DIFF_LINES
        lines = full_diff.split("\n")
        if len(lines) > MAX_DIFF_LINES:
            truncated = lines[:MAX_DIFF_LINES]
            truncated.append(
                f"\n... (truncated: {len(lines) - MAX_DIFF_LINES} lines omitted)"
            )
            return "\n".join(truncated)

        return full_diff

    # ─── Private helpers ────────────────────────────────────────────

    def _get_with_retry(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Make a GET request with exponential backoff retry.

        Retries on transient failures (timeouts, 5xx errors, rate limits
        with short reset times). Non-retryable errors raise immediately.

        Args:
            endpoint: API path (e.g., /repos/owner/name/commits).
            params: Optional query parameters.

        Returns:
            Parsed JSON response (dict or list).

        Raises:
            GitHubError: After exhausting retries or on non-retryable errors.
            RepoNotFoundError: On 404 responses.
            RateLimitError: On 403/429 responses after retry exhaustion.
        """
        last_error: Exception | None = None

        for attempt in range(MAX_RETRIES):
            try:
                return self._request(endpoint, params)
            except RateLimitError:
                # Rate limits: retry with longer delay
                if attempt < MAX_RETRIES - 1:
                    delay = BASE_DELAY * (2 ** attempt) * 2  # longer for rate limits
                    time.sleep(delay)
                    last_error = RateLimitError()
                else:
                    raise
            except GitHubError as e:
                # Retry on server errors (5xx)
                if e.status_code and 500 <= e.status_code < 600:
                    if attempt < MAX_RETRIES - 1:
                        delay = BASE_DELAY * (2 ** attempt)
                        time.sleep(delay)
                        last_error = e
                    else:
                        raise
                else:
                    raise  # Non-retryable (4xx except rate limit)

        raise GitHubError(
            f"Request failed after {MAX_RETRIES} retries: {last_error}"
        )

    def _request(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Execute a single HTTP GET request.

        Args:
            endpoint: API path relative to API_BASE.
            params: Query parameters.

        Returns:
            Parsed JSON response.

        Raises:
            GitHubError: On network errors or unexpected status codes.
            RepoNotFoundError: On 404.
            RateLimitError: On 403/429.
        """
        url = f"{API_BASE}{endpoint}"

        try:
            resp = self._session.get(url, params=params, timeout=15)
        except requests.exceptions.Timeout:
            raise GitHubError(
                "Request timed out. Check your network connection.",
                status_code=408,
            )
        except requests.exceptions.ConnectionError:
            raise GitHubError(
                "Cannot connect to GitHub API. Check your internet connection.",
                status_code=None,
            )

        if resp.status_code == 404:
            resource = (
                endpoint.split("/repos/")[-1]
                if "/repos/" in endpoint
                else endpoint
            )
            raise RepoNotFoundError(resource)

        if resp.status_code in (403, 429):
            reset_time = resp.headers.get("X-RateLimit-Reset")
            raise RateLimitError(reset_time)

        if resp.status_code != 200:
            raise GitHubError(
                f"GitHub API returned {resp.status_code}: {resp.text[:200]}",
                status_code=resp.status_code,
            )

        return resp.json()

    @staticmethod
    def _parse_commit(item: dict[str, Any]) -> dict[str, Any]:
        """Parse a GitHub commit API response into a structured dict.

        Args:
            item: Raw commit object from GitHub API.

        Returns:
            Structured commit dict with normalized fields.
        """
        commit_data = item.get("commit", {})
        author_data = commit_data.get("author") or {}
        message = commit_data.get("message", "")

        return {
            "sha": item["sha"],
            "short_sha": item["sha"][:7],
            "message": message,
            "title": message.split("\n", maxsplit=1)[0],
            "author": author_data.get("name", "Unknown"),
            "date": author_data.get("date", ""),
            "url": item.get("html_url", ""),
            "stats": {
                "additions": item.get("stats", {}).get("additions", 0),
                "deletions": item.get("stats", {}).get("deletions", 0),
                "total": item.get("stats", {}).get("total", 0),
            },
        }

    @staticmethod
    def _validate_repo_parts(owner: str, repo: str) -> None:
        """Validate repository owner and name format.

        GitHub owner/repo names allow alphanumeric characters, hyphens,
        underscores, and dots.

        Args:
            owner: Repository owner string.
            repo: Repository name string.

        Raises:
            ValueError: If owner or repo contains invalid characters
                or is empty.
        """
        if not owner:
            raise ValueError("Repository owner cannot be empty.")
        if not repo:
            raise ValueError("Repository name cannot be empty.")
        if not REPO_PATTERN.match(owner):
            raise ValueError(
                f"Invalid owner '{owner}'. "
                "Only alphanumeric, hyphens, underscores, and dots allowed."
            )
        if not REPO_PATTERN.match(repo):
            raise ValueError(
                f"Invalid repo name '{repo}'. "
                "Only alphanumeric, hyphens, underscores, and dots allowed."
            )
