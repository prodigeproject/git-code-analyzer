"""Custom exceptions for GitHub API interactions."""


class GitHubError(Exception):
    """Base exception for GitHub API errors."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class RepoNotFoundError(GitHubError):
    """Raised when a repository is not found (404)."""

    def __init__(self, repo: str):
        super().__init__(f"Repository '{repo}' not found. Check the owner/name format.", 404)


class RateLimitError(GitHubError):
    """Raised when GitHub rate limit is exceeded (403/429)."""

    def __init__(self, reset_time: str | None = None):
        msg = "GitHub API rate limit exceeded."
        if reset_time:
            msg += f" Resets at {reset_time}."
        super().__init__(msg, 429)
