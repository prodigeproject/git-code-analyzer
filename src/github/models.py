"""Data models for GitHub API responses."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class CommitFile:
    """Represents a file changed in a commit."""

    filename: str
    status: str  # added, removed, modified, renamed
    additions: int
    deletions: int
    patch: str = ""  # diff content (truncated to 4000 chars)


@dataclass(slots=True)
class Commit:
    """Represents a GitHub commit with metadata and file changes."""

    sha: str
    message: str
    author: str
    date: str
    url: str
    files: list[CommitFile] = field(default_factory=list)

    @property
    def short_sha(self) -> str:
        """First 7 characters of the SHA hash."""
        return self.sha[:7]

    @property
    def title(self) -> str:
        """First line of the commit message."""
        return self.message.split("\n", maxsplit=1)[0]


@dataclass(frozen=True, slots=True)
class RepoInfo:
    """Basic repository metadata."""

    owner: str
    name: str
    full_name: str
    description: str
    language: str
    stars: int
    url: str
