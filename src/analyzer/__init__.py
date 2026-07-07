"""Analyzer package — Gemini AI integration and code analysis orchestration.

Exports:
    GeminiClient: API integration layer (rate-limited, retrying Gemini calls).
    CodeAnalyzer: Business logic layer (orchestrates fetch → analyze → aggregate).
    CommitAnalysis, AnalysisResult: Data models (backward compatibility).
"""

from .gemini_client import GeminiClient, LLMClient
from .code_analyzer import CodeAnalyzer
from .models import CommitAnalysis, AnalysisResult

__all__ = [
    "GeminiClient",
    "LLMClient",
    "CodeAnalyzer",
    "CommitAnalysis",
    "AnalysisResult",
]
