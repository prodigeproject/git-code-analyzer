"""Markdown report generator."""

from datetime import datetime
from analyzer.models import AnalysisResult, CommitAnalysis
from github.models import RepoInfo
from .templates import REPORT_HEADER, SUMMARY_SECTION, COMMIT_SECTION, FOOTER


class ReportGenerator:
    """Generates professional Markdown reports from analysis results."""

    def generate(self, result: AnalysisResult, repo_info: RepoInfo) -> str:
        """Generate the full report as a markdown string."""
        sections: list[str] = []

        # Header
        sections.append(REPORT_HEADER.format(
            repo_name=result.repo_name,
            repo_url=repo_info.url,
            language=repo_info.language,
            commit_count=result.total_commits,
            avg_score=result.average_score,
            date=datetime.now().strftime("%Y-%m-%d %H:%M"),
        ))

        # Summary
        patterns = self._format_list(result.overall_patterns) or "_No patterns identified._"
        recommendations = self._format_list(result.overall_recommendations) or "_No recommendations._"
        sections.append(SUMMARY_SECTION.format(
            patterns=patterns,
            recommendations=recommendations,
        ))

        # Per-commit details
        sections.append("## Commit Details\n\n")
        for analysis in result.commit_analyses:
            sections.append(self._format_commit(analysis))

        # Footer
        sections.append(FOOTER)

        return "".join(sections)

    def _format_commit(self, analysis: CommitAnalysis) -> str:
        """Format a single commit analysis section."""
        score_bar = self._score_bar(analysis.quality_score)

        strengths_section = ""
        if analysis.strengths:
            strengths_section = f"**Strengths:**\n{self._format_list(analysis.strengths)}\n\n"

        issues_section = ""
        if analysis.issues:
            issues_section = f"**Issues:**\n{self._format_list(analysis.issues)}\n\n"

        suggestions_section = ""
        if analysis.suggestions:
            suggestions_section = f"**Suggestions:**\n{self._format_list(analysis.suggestions)}\n\n"

        return COMMIT_SECTION.format(
            sha=analysis.sha,
            title=analysis.title,
            author=analysis.author,
            score_bar=score_bar,
            score=analysis.quality_score,
            complexity=analysis.complexity.capitalize(),
            summary=analysis.summary,
            strengths_section=strengths_section,
            issues_section=issues_section,
            suggestions_section=suggestions_section,
        )

    @staticmethod
    def _score_bar(score: int) -> str:
        """Generate a visual score bar."""
        filled = "█" * score
        empty = "░" * (10 - score)
        return f"`{filled}{empty}`"

    @staticmethod
    def _format_list(items: list[str]) -> str:
        """Format a list of items as markdown bullet points."""
        if not items:
            return ""
        return "\n".join(f"- {item}" for item in items)
