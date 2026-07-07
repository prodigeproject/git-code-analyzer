"""AI client for code analysis with rate limiting and retry logic.

Uses OpenAI-compatible endpoint for analysis.

Security enhancements:
- Rate limiting: 5 requests/minute with token bucket algorithm
- Exponential backoff on failures
- Safe error messages (no API key leakage)
- Internal logging of detailed errors
"""

import json
import logging
import os
import time
from openai import OpenAI
from .models import CommitAnalysis, AnalysisResult
from .prompts import COMMIT_ANALYSIS_PROMPT, SUMMARY_PROMPT
from github.models import Commit

logger = logging.getLogger("code_analyzer.gemini")

# Rate limit: 5 requests per minute
_RATE_LIMIT_RPM = 5
_RATE_LIMIT_WINDOW = 60.0  # seconds


class RateLimiter:
    """Token bucket rate limiter for API calls.

    Enforces a maximum number of requests per time window
    with automatic backoff when the limit is reached.
    """

    def __init__(self, max_requests: int = _RATE_LIMIT_RPM, window_seconds: float = _RATE_LIMIT_WINDOW):
        self._max_requests = max_requests
        self._window = window_seconds
        self._timestamps: list[float] = []

    def acquire(self) -> None:
        """Wait until a request slot is available.

        Blocks if the rate limit has been reached, sleeping until
        the oldest request falls outside the window.
        """
        now = time.time()

        # Remove timestamps outside the window
        self._timestamps = [
            t for t in self._timestamps if now - t < self._window
        ]

        if len(self._timestamps) >= self._max_requests:
            # Calculate wait time until the oldest request expires
            oldest = self._timestamps[0]
            wait_time = self._window - (now - oldest) + 0.1  # small buffer
            logger.info(f"Rate limit reached ({self._max_requests} req/{self._window}s). Waiting {wait_time:.1f}s...")
            print(f"   Rate limit: waiting {wait_time:.1f}s before next AI request...")
            time.sleep(wait_time)

            # Clean up again after waiting
            now = time.time()
            self._timestamps = [
                t for t in self._timestamps if now - t < self._window
            ]

        self._timestamps.append(time.time())


class GeminiAnalyzer:
    """Analyzes code commits using an OpenAI-compatible AI endpoint.

    Includes rate limiting (5 req/min) and exponential backoff retry.
    """

    def __init__(self, api_key: str, model: str | None = None):
        base_url = os.environ.get("OPENAI_BASE_URL", "https://xapi.labpinky.com/v1")
        self.model = model or os.environ.get("OPENAI_MODEL", "kr/claude-sonnet-4")
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.max_retries = 3
        self.base_delay = 2.0
        self._rate_limiter = RateLimiter(max_requests=_RATE_LIMIT_RPM, window_seconds=_RATE_LIMIT_WINDOW)

    def analyze_commit(self, commit: Commit, verbose: bool = False) -> CommitAnalysis:
        """Analyze a single commit for code quality."""
        files_summary = "\n".join(
            f"- {f.filename} ({f.status}: +{f.additions}/-{f.deletions})"
            for f in commit.files
        )

        diff = "\n".join(f.patch for f in commit.files if f.patch)
        # Truncate diff if too long
        if len(diff) > 4000:
            diff = diff[:4000] + "\n... (truncated)"

        prompt = COMMIT_ANALYSIS_PROMPT.format(
            sha=commit.short_sha,
            author=commit.author,
            message=commit.message,
            files_summary=files_summary or "(no file details available)",
            diff=diff or "(no diff available)",
        )

        response_text = self._call_with_retry(prompt, verbose)

        try:
            data = json.loads(response_text)
        except json.JSONDecodeError:
            # Try to extract JSON from response
            cleaned = response_text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0]
            try:
                data = json.loads(cleaned)
            except json.JSONDecodeError:
                # Fallback
                data = {
                    "quality_score": 5,
                    "complexity": "medium",
                    "summary": "Analysis could not be parsed.",
                    "strengths": [],
                    "issues": ["Response parsing failed"],
                    "suggestions": [],
                }

        return CommitAnalysis(
            sha=commit.short_sha,
            title=commit.title,
            author=commit.author,
            quality_score=min(10, max(1, int(data.get("quality_score", 5)))),
            complexity=data.get("complexity", "medium"),
            summary=data.get("summary", ""),
            strengths=data.get("strengths", []),
            issues=data.get("issues", []),
            suggestions=data.get("suggestions", []),
        )

    def generate_summary(
        self, repo_name: str, analyses: list[CommitAnalysis], verbose: bool = False
    ) -> tuple[list[str], list[str]]:
        """Generate overall patterns and recommendations."""
        commit_summaries = "\n".join(
            f"- [{a.sha}] Score: {a.quality_score}/10 - {a.summary}"
            for a in analyses
        )

        prompt = SUMMARY_PROMPT.format(
            count=len(analyses),
            repo=repo_name,
            commit_summaries=commit_summaries,
        )

        response_text = self._call_with_retry(prompt, verbose)

        try:
            data = json.loads(response_text)
        except json.JSONDecodeError:
            cleaned = response_text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0]
            try:
                data = json.loads(cleaned)
            except json.JSONDecodeError:
                data = {"patterns": [], "recommendations": []}

        return data.get("patterns", []), data.get("recommendations", [])

    def _call_with_retry(self, prompt: str, verbose: bool = False) -> str:
        """Call AI API with rate limiting and exponential backoff retry.

        Rate limit: 5 requests per minute (enforced via token bucket).
        Retry: Up to 3 attempts with exponential backoff (2s, 4s, 8s).
        """
        last_error: Exception | None = None

        for attempt in range(self.max_retries):
            try:
                # Enforce rate limit before each request
                self._rate_limiter.acquire()

                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=2048,
                )
                return response.choices[0].message.content or ""
            except Exception as e:
                last_error = e
                # Log detailed error internally, show safe message
                logger.error(
                    f"AI API attempt {attempt + 1}/{self.max_retries} failed: {type(e).__name__}: {e}"
                )

                if attempt < self.max_retries - 1:
                    delay = self.base_delay * (2 ** attempt)
                    if verbose:
                        print(f"   [retry] Attempt {attempt + 1} failed. Retrying in {delay:.0f}s...")
                    else:
                        print(f"   Retrying in {delay:.0f}s...")
                    time.sleep(delay)

        # Safe error message - no internal details exposed
        logger.error(f"AI API exhausted all retries. Last error: {last_error}")
        raise RuntimeError(
            f"AI analysis failed after {self.max_retries} attempts. "
            "Please check your API key and try again later."
        )
