"""Data models for analysis results."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class CommitAnalysis:
    """Analysis result for a single commit.

    Attributes:
        sha: Short SHA of the commit.
        title: First line of commit message.
        author: Commit author name.
        quality_score: 1-10 quality rating.
        complexity: low, medium, or high.
        summary: 1-2 sentence summary of the commit.
        strengths: List of good practices observed.
        issues: List of problems found.
        suggestions: Actionable improvement suggestions.
    """

    sha: str
    title: str
    author: str
    quality_score: int  # 1-10
    complexity: str  # low, medium, high
    summary: str
    strengths: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


@dataclass(slots=True)
class AnalysisResult:
    """Aggregated analysis of all commits in a repository.

    Attributes:
        repo_name: Full repository name (owner/name).
        total_commits: Number of commits analyzed.
        average_score: Mean quality score across commits.
        commit_analyses: Per-commit analysis details.
        overall_patterns: Recurring patterns across commits.
        overall_recommendations: High-level improvement suggestions.
    """

    repo_name: str
    total_commits: int
    average_score: float
    commit_analyses: list[CommitAnalysis] = field(default_factory=list)
    overall_patterns: list[str] = field(default_factory=list)
    overall_recommendations: list[str] = field(default_factory=list)
