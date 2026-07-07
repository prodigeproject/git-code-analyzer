"""GitHub API package - REST client for fetching commits and diffs."""

from .client import GitHubClient
from .models import Commit, CommitFile, RepoInfo
from .errors import GitHubError, RepoNotFoundError, RateLimitError

__all__ = [
    "GitHubClient",
    "Commit",
    "CommitFile",
    "RepoInfo",
    "GitHubError",
    "RepoNotFoundError",
    "RateLimitError",
]
