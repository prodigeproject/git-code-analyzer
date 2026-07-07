"""Gemini AI client for code analysis — API integration layer.

Handles API communication, rate limiting, retry logic, and response parsing.
Single responsibility: send commit data to Gemini and return structured analysis dicts.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Protocol

import google.generativeai as genai

logger = logging.getLogger(__name__)


class LLMClient(Protocol):
    """Protocol for LLM clients (enables dependency injection for testing)."""

    def analyze_commit(self, commit_data: dict[str, Any], diff: str) -> dict[str, Any]: ...


# ─── Rate Limiter ───────────────────────────────────────────────────────────────


class _RateLimiter:
    """Token-bucket style rate limiter.

    Enforces a maximum number of requests within a sliding time window.

    Args:
        max_requests: Maximum allowed requests in the window.
        window_seconds: Duration of the sliding window in seconds.
    """

    def __init__(self, max_requests: int = 5, window_seconds: float = 60.0) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._timestamps: list[float] = []

    def wait_if_needed(self) -> None:
        """Block until a request slot is available."""
        now = time.time()

        # Prune timestamps outside the window
        self._timestamps = [
            t for t in self._timestamps if now - t < self._window_seconds
        ]

        if len(self._timestamps) >= self._max_requests:
            # Wait until the oldest timestamp exits the window
            sleep_time = self._window_seconds - (now - self._timestamps[0])
            if sleep_time > 0:
                logger.debug(f"Rate limit reached, sleeping {sleep_time:.1f}s")
                time.sleep(sleep_time)

        self._timestamps.append(time.time())


# ─── Gemini Client ──────────────────────────────────────────────────────────────


class GeminiClient:
    """API integration layer for Gemini code analysis.

    Responsibilities:
        - Configure Gemini with API key
        - Format optimized prompts for commit analysis
        - Enforce rate limiting (5 requests/minute)
        - Retry with exponential backoff (3 attempts)
        - Parse and validate JSON responses

    Args:
        api_key: Google Gemini API key.
        model: Model identifier (default: gemini-1.5-flash).
        max_retries: Maximum retry attempts on failure.
        base_delay: Initial backoff delay in seconds.
        rate_limit_rpm: Maximum requests per minute.
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-1.5-flash",
        max_retries: int = 3,
        base_delay: float = 1.0,
        rate_limit_rpm: int = 5,
    ) -> None:
        genai.configure(api_key=api_key)
        self._model = genai.GenerativeModel(model)
        self._max_retries = max_retries
        self._base_delay = base_delay
        self._rate_limiter = _RateLimiter(
            max_requests=rate_limit_rpm, window_seconds=60.0
        )

    def analyze_commit(self, commit_data: dict[str, Any], diff: str) -> dict[str, Any]:
        """Analyze a commit using Gemini and return structured results.

        Constructs an optimized prompt from commit metadata and diff,
        sends it to Gemini with rate limiting and retry, and parses the
        JSON response.

        Args:
            commit_data: Dict with keys:
                - message (str): Commit message.
                - files_changed (int): Number of files changed.
                - additions (int): Lines added.
                - deletions (int): Lines deleted.
            diff: Unified diff string (may be truncated).

        Returns:
            Dict with keys:
                - quality_score (int): 1-10 rating.
                - estimated_hours (float): Context-aware time estimate.
                - observations (list[str]): 2-3 key points.
                - recommendation (str): Summary recommendation.

        Raises:
            RuntimeError: If all retry attempts are exhausted.
        """
        prompt = self._build_prompt(commit_data, diff)

        logger.info(
            f"Analyzing commit: {commit_data.get('message', '')[:50]}..."
        )

        response_text = self._call_with_retry(prompt)
        result = self._parse_response(response_text)

        logger.debug(f"Analysis result: score={result.get('quality_score')}")
        return result

    # ─── Private: Prompt Construction ───────────────────────────────

    @staticmethod
    def _build_prompt(commit_data: dict[str, Any], diff: str) -> str:
        """Build the optimized analysis prompt.

        Args:
            commit_data: Commit metadata dict.
            diff: Diff preview string.

        Returns:
            Formatted prompt string for Gemini.
        """
        message = commit_data.get("message", "No message")
        files_count = commit_data.get("files_changed", 0)
        additions = commit_data.get("additions", 0)
        deletions = commit_data.get("deletions", 0)

        # Truncate diff preview for prompt efficiency
        diff_preview = diff[:4000] if len(diff) > 4000 else diff

        return (
            "Analyze as expert engineer.\n"
            f"Commit: {message}, Files: {files_count}, "
            f"Lines: +{additions}/-{deletions}\n"
            f"Diff: {diff_preview}\n\n"
            "Return JSON:\n"
            "{\n"
            '  "quality_score": 1-10 (structure, naming, complexity),\n'
            '  "estimated_hours": float (context-aware, not just LOC),\n'
            '  "observations": [2-3 key points],\n'
            '  "recommendation": string\n'
            "}\n\n"
            "Respond with ONLY valid JSON. No markdown, no explanation."
        )

    # ─── Private: API Call with Retry + Rate Limiting ───────────────

    def _call_with_retry(self, prompt: str) -> str:
        """Call Gemini API with rate limiting and exponential backoff.

        Enforces rate limit before each attempt. Retries on any exception
        with exponential delay: base_delay * 2^attempt.

        Args:
            prompt: The full prompt string.

        Returns:
            Raw text response from Gemini.

        Raises:
            RuntimeError: After exhausting all retries.
        """
        last_error: Exception | None = None

        for attempt in range(self._max_retries):
            try:
                self._rate_limiter.wait_if_needed()
                response = self._model.generate_content(prompt)
                return response.text
            except Exception as e:
                last_error = e
                logger.warning(
                    f"Gemini attempt {attempt + 1}/{self._max_retries} "
                    f"failed: {e}"
                )
                if attempt < self._max_retries - 1:
                    delay = self._base_delay * (2 ** attempt)
                    time.sleep(delay)

        raise RuntimeError(
            f"Gemini API failed after {self._max_retries} attempts: {last_error}"
        )

    # ─── Private: Response Parsing ──────────────────────────────────

    @staticmethod
    def _parse_response(text: str) -> dict[str, Any]:
        """Parse JSON from Gemini response, handling markdown code blocks.

        Validates expected fields and clamps quality_score to [1, 10].

        Args:
            text: Raw response text from Gemini.

        Returns:
            Validated analysis dict with guaranteed keys.
        """
        data = _extract_json(text)

        # Validate and normalize fields
        quality_score = data.get("quality_score", 5)
        quality_score = max(1, min(10, int(quality_score)))

        estimated_hours = data.get("estimated_hours", 0.5)
        try:
            estimated_hours = float(estimated_hours)
        except (TypeError, ValueError):
            estimated_hours = 0.5

        observations = data.get("observations", [])
        if not isinstance(observations, list):
            observations = [str(observations)]

        recommendation = data.get("recommendation", "No recommendation available.")
        if not isinstance(recommendation, str):
            recommendation = str(recommendation)

        return {
            "quality_score": quality_score,
            "estimated_hours": estimated_hours,
            "observations": observations[:5],  # Cap at 5 observations max
            "recommendation": recommendation,
        }


# ─── Module-level Helpers ───────────────────────────────────────────────────────


def _extract_json(text: str) -> dict[str, Any]:
    """Extract JSON from text that may contain markdown code fences.

    Tries direct parse first, then strips ```json ... ``` wrappers.

    Args:
        text: Raw response text.

    Returns:
        Parsed dict. Returns fallback on parse failure.
    """
    # Direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strip markdown code block wrappers
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass

    # Last resort: try to find JSON object in text
    start = text.find("{")
    end = text.rfind("}") + 1
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass

    # Fallback
    logger.warning("Failed to parse Gemini response as JSON, using defaults")
    return {
        "quality_score": 5,
        "estimated_hours": 0.5,
        "observations": ["Analysis response could not be parsed"],
        "recommendation": "Unable to generate recommendation — response parsing failed.",
    }
