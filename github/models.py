"""Data models for GitHub API responses."""

from dataclasses import dataclass, field


@dataclass
class CommitFile:
    """Represents a file changed in a commit."""

    filename: str
    status: str  # added, removed, modified, renamed
    additions: int
    deletions: int
    patch: str = ""  # diff content


@dataclass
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
        return self.sha[:7]

    @property
    def title(self) -> str:
        """First line of commit message."""
        return self.message.split("\n")[0]


@dataclass
class RepoInfo:
    """Basic repository metadata."""

    owner: str
    name: str
    full_name: str
    description: str
    language: str
    stars: int
    url: str
