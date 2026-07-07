"""Markdown report generator.

Transforms analysis results into a professional, GitHub-compatible Markdown report.
Single responsibility: formatting and document assembly.

Public API:
    generate_markdown(analysis, owner, repo, days) -> str
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.analyzer.models import AnalysisResult, CommitAnalysis


def generate_markdown(
    analysis: AnalysisResult,
    owner: str,
    repo: str,
    days: int,
) -> str:
    """Generate a professional markdown report from analysis results.

    Args:
        analysis: Aggregated analysis result with all commit data.
        owner: Repository owner (user or organization).
        repo: Repository name.
        days: Number of days the analysis covers.

    Returns:
        Complete markdown report as a string.
    """
    sections: list[str] = [
        _build_header(analysis, owner, repo, days),
        _build_executive_summary(analysis),
        _build_overall_assessment(analysis),
        _build_commit_details(analysis.commit_analyses),
        _build_footer(),
    ]

    return "\n".join(sections)


# ─── Private Section Builders ───────────────────────────────────────────────


def _build_header(
    analysis: AnalysisResult,
    owner: str,
    repo: str,
    days: int,
) -> str:
    """Build the report header with metadata table."""
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    repo_url = f"https://github.com/{owner}/{repo}"

    return (
        f"# Code Quality Report\n"
        f"\n"
        f"| Field | Value |\n"
        f"|-------|-------|\n"
        f"| **Repository** | [{owner}/{repo}]({repo_url}) |\n"
        f"| **Period** | Last {days} day{'s' if days != 1 else ''} |\n"
        f"| **Commits Analyzed** | {analysis.total_commits} |\n"
        f"| **Average Score** | {analysis.average_score:.1f} / 10 |\n"
        f"| **Generated** | {generated} |\n"
    )


def _build_executive_summary(analysis: AnalysisResult) -> str:
    """Build the executive summary section with patterns and recommendations."""
    lines: list[str] = [
        "---",
        "",
        "## Executive Summary",
        "",
    ]

    # Patterns
    lines.append("### Patterns Observed")
    if analysis.overall_patterns:
        for pattern in analysis.overall_patterns:
            lines.append(f"- {pattern}")
    else:
        lines.append("_No recurring patterns identified._")

    lines.append("")

    # Recommendations
    lines.append("### Recommendations")
    if analysis.overall_recommendations:
        for rec in analysis.overall_recommendations:
            lines.append(f"- {rec}")
    else:
        lines.append("_No recommendations at this time._")

    lines.append("")
    return "\n".join(lines)


def _build_overall_assessment(analysis: AnalysisResult) -> str:
    """Build an overall quality assessment with score distribution."""
    lines: list[str] = [
        "---",
        "",
        "## Overall Assessment",
        "",
    ]

    score = analysis.average_score
    if score >= 8:
        verdict = "Excellent"
        description = "Code quality is consistently high across analyzed commits."
    elif score >= 6:
        verdict = "Good"
        description = "Code quality is solid with room for targeted improvements."
    elif score >= 4:
        verdict = "Fair"
        description = "Several areas need attention to bring quality up to standard."
    else:
        verdict = "Needs Improvement"
        description = "Significant quality issues detected across multiple commits."

    lines.append(f"**Verdict:** {verdict} ({score:.1f}/10)")
    lines.append("")
    lines.append(description)
    lines.append("")

    # Score distribution table
    if analysis.commit_analyses:
        lines.append("### Score Distribution")
        lines.append("")
        lines.append("| Range | Count |")
        lines.append("|-------|-------|")

        ranges = [
            ("9-10 (Excellent)", 9, 10),
            ("7-8 (Good)", 7, 8),
            ("5-6 (Fair)", 5, 6),
            ("1-4 (Poor)", 1, 4),
        ]
        for label, low, high in ranges:
            count = sum(
                1
                for c in analysis.commit_analyses
                if low <= c.quality_score <= high
            )
            lines.append(f"| {label} | {count} |")

        lines.append("")

    return "\n".join(lines)


def _build_commit_details(commits: list[CommitAnalysis]) -> str:
    """Build the per-commit breakdown section."""
    lines: list[str] = [
        "---",
        "",
        "## Commit Details",
        "",
    ]

    if not commits:
        lines.append("_No commits analyzed._")
        lines.append("")
        return "\n".join(lines)

    for commit in commits:
        lines.append(_format_single_commit(commit))

    return "\n".join(lines)


def _format_single_commit(commit: CommitAnalysis) -> str:
    """Format a single commit analysis into markdown."""
    score_bar = _score_bar(commit.quality_score)
    lines: list[str] = [
        f"### `{commit.sha}` — {commit.title}",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Author | {commit.author} |",
        f"| Quality | {score_bar} **{commit.quality_score}/10** |",
        f"| Complexity | {commit.complexity.capitalize()} |",
        "",
        f"> {commit.summary}",
        "",
    ]

    if commit.strengths:
        lines.append("**Strengths:**")
        for s in commit.strengths:
            lines.append(f"- {s}")
        lines.append("")

    if commit.issues:
        lines.append("**Issues:**")
        for issue in commit.issues:
            lines.append(f"- {issue}")
        lines.append("")

    if commit.suggestions:
        lines.append("**Suggestions:**")
        for sug in commit.suggestions:
            lines.append(f"- {sug}")
        lines.append("")

    lines.append("---")
    lines.append("")
    return "\n".join(lines)


def _build_footer() -> str:
    """Build the report footer."""
    return (
        "\n---\n\n"
        "*Report generated by Code Analyzer using AI-powered analysis.*\n"
    )


def _score_bar(score: int) -> str:
    """Generate a visual score bar using Unicode block characters.

    Args:
        score: Quality score (1-10).

    Returns:
        Monospace bar like `████████░░` for score 8.
    """
    filled = "\u2588" * score
    empty = "\u2591" * (10 - score)
    return f"`{filled}{empty}`"
