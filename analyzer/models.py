"""Data models for analysis results."""

from dataclasses import dataclass, field


@dataclass
class CommitAnalysis:
    """Analysis result for a single commit."""

    sha: str
    title: str
    author: str
    quality_score: int  # 1-10
    complexity: str  # low, medium, high
    summary: str
    strengths: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


@dataclass
class AnalysisResult:
    """Aggregated analysis of all commits."""

    repo_name: str
    total_commits: int
    average_score: float
    commit_analyses: list[CommitAnalysis] = field(default_factory=list)
    overall_patterns: list[str] = field(default_factory=list)
    overall_recommendations: list[str] = field(default_factory=list)
