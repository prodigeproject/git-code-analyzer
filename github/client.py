"""GitHub REST API client for fetching commits and repository info.

Security enhancements:
- Respects X-RateLimit-* headers from GitHub API
- Automatically waits when approaching rate limit
- Safe error messages (no token leakage in errors)
- Internal logging of detailed API errors
"""

import logging
import time

import requests
from .models import Commit, CommitFile, RepoInfo
from .errors import GitHubError, RepoNotFoundError, RateLimitError

logger = logging.getLogger("code_analyzer.github")

API_BASE = "https://api.github.com"

# Minimum remaining requests before proactive throttling
_RATE_LIMIT_BUFFER = 5


class GitHubClient:
    """Client for GitHub REST API with rate limit awareness.

    Monitors X-RateLimit-Remaining and X-RateLimit-Reset headers
    to avoid hitting hard rate limits. Automatically pauses when
    approaching the limit.
    """

    def __init__(self, token: str | None = None):
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "code-analyzer-cli/1.0",
        })
        if token:
            self.session.headers["Authorization"] = f"token {token}"

        # Track rate limit state
        self._rate_limit_remaining: int | None = None
        self._rate_limit_reset: float | None = None

    def get_repo_info(self, owner: str, name: str) -> RepoInfo:
        """Fetch basic repository metadata."""
        resp = self._get(f"/repos/{owner}/{name}")
        return RepoInfo(
            owner=resp["owner"]["login"],
            name=resp["name"],
            full_name=resp["full_name"],
            description=resp.get("description") or "",
            language=resp.get("language") or "Unknown",
            stars=resp.get("stargazers_count", 0),
            url=resp["html_url"],
        )

    def get_commits(self, owner: str, name: str, count: int = 10) -> list[Commit]:
        """Fetch recent commits with diffs."""
        # First get commit list
        resp = self._get(f"/repos/{owner}/{name}/commits", params={"per_page": count})

        commits: list[Commit] = []
        for item in resp:
            commit_data = item["commit"]
            author = commit_data["author"]["name"] if commit_data.get("author") else "Unknown"
            date = commit_data["author"]["date"] if commit_data.get("author") else ""

            commit = Commit(
                sha=item["sha"],
                message=commit_data.get("message", ""),
                author=author,
                date=date,
                url=item["html_url"],
            )
            commits.append(commit)

        return commits

    def get_commit_detail(self, owner: str, name: str, sha: str) -> Commit:
        """Fetch a single commit with full diff information."""
        resp = self._get(f"/repos/{owner}/{name}/commits/{sha}")

        commit_data = resp["commit"]
        author = commit_data["author"]["name"] if commit_data.get("author") else "Unknown"
        date = commit_data["author"]["date"] if commit_data.get("author") else ""

        files: list[CommitFile] = []
        for f in resp.get("files", []):
            files.append(CommitFile(
                filename=f["filename"],
                status=f.get("status", "modified"),
                additions=f.get("additions", 0),
                deletions=f.get("deletions", 0),
                patch=f.get("patch", "")[:4000],  # Truncate large diffs
            ))

        return Commit(
            sha=resp["sha"],
            message=commit_data.get("message", ""),
            author=author,
            date=date,
            url=resp["html_url"],
            files=files,
        )

    def _get(self, endpoint: str, params: dict | None = None) -> dict | list:
        """Make a GET request to the GitHub API with rate limit awareness.

        Checks remaining rate limit before each request and waits
        if approaching the limit. Updates rate limit state from
        response headers.
        """
        # Proactive rate limit check before making the request
        self._check_rate_limit()

        url = f"{API_BASE}{endpoint}"
        try:
            resp = self.session.get(url, params=params, timeout=15)
        except requests.exceptions.Timeout:
            raise GitHubError("Request timed out. Please check your connection.")
        except requests.exceptions.ConnectionError:
            raise GitHubError("Cannot connect to GitHub. Please check your internet.")

        # Update rate limit state from response headers
        self._update_rate_limit(resp)

        if resp.status_code == 404:
            raise RepoNotFoundError(endpoint.split("/repos/")[-1] if "/repos/" in endpoint else endpoint)
        if resp.status_code in (403, 429):
            reset = resp.headers.get("X-RateLimit-Reset")
            remaining = resp.headers.get("X-RateLimit-Remaining", "0")
            logger.warning(
                f"GitHub rate limit hit: remaining={remaining}, reset={reset}, endpoint={endpoint}"
            )
            raise RateLimitError(reset)
        if resp.status_code != 200:
            logger.error(f"GitHub API error: status={resp.status_code}, endpoint={endpoint}")
            raise GitHubError(
                f"GitHub API returned an error (status {resp.status_code}). Please try again.",
                resp.status_code,
            )

        return resp.json()

    def _update_rate_limit(self, resp: requests.Response) -> None:
        """Extract and store rate limit info from response headers."""
        remaining = resp.headers.get("X-RateLimit-Remaining")
        reset = resp.headers.get("X-RateLimit-Reset")

        if remaining is not None:
            try:
                self._rate_limit_remaining = int(remaining)
            except ValueError:
                pass

        if reset is not None:
            try:
                self._rate_limit_reset = float(reset)
            except ValueError:
                pass

        if self._rate_limit_remaining is not None:
            logger.debug(
                f"GitHub rate limit: {self._rate_limit_remaining} remaining, "
                f"resets at {self._rate_limit_reset}"
            )

    def _check_rate_limit(self) -> None:
        """Proactively wait if approaching rate limit.

        If remaining requests are below the buffer threshold,
        sleep until the reset time to avoid hitting the hard limit.
        """
        if self._rate_limit_remaining is None:
            return  # No rate limit info yet

        if self._rate_limit_remaining <= _RATE_LIMIT_BUFFER and self._rate_limit_reset:
            wait_time = self._rate_limit_reset - time.time()
            if wait_time > 0:
                # Cap wait to 60s to avoid hanging forever on clock skew
                wait_time = min(wait_time, 60.0)
                logger.info(
                    f"GitHub rate limit low ({self._rate_limit_remaining} remaining). "
                    f"Waiting {wait_time:.0f}s until reset..."
                )
                print(f"   ⏳ GitHub rate limit low. Waiting {wait_time:.0f}s...")
                time.sleep(wait_time)
