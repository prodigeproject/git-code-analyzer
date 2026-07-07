"""Prompt templates for Gemini code analysis.

Each prompt is designed to elicit structured JSON responses from Gemini,
with clear instructions about response format and evaluation criteria.
"""

COMMIT_ANALYSIS_PROMPT = """You are a senior software engineer conducting a code review.

Analyze this commit and provide a quality assessment.

**Commit:** {sha}
**Author:** {author}
**Message:** {message}

**Files Changed:**
{files_summary}

**Diff:**
```
{diff}
```

Respond with ONLY valid JSON (no markdown, no extra text):
{{
  "quality_score": <1-10 integer, 10 being excellent>,
  "complexity": "<low|medium|high>",
  "summary": "<1-2 sentence summary of what this commit does>",
  "strengths": ["<good practice 1>", "<good practice 2>"],
  "issues": ["<issue 1>", "<issue 2>"],
  "suggestions": ["<actionable suggestion 1>", "<suggestion 2>"]
}}

Evaluate based on:
- Code clarity and readability
- Commit message quality
- Error handling
- Naming conventions
- Single responsibility principle
- Potential bugs or edge cases
"""

SUMMARY_PROMPT = """You are a senior engineering lead reviewing a batch of commits.

Here are the quality scores and summaries for {count} recent commits in {repo}:

{commit_summaries}

Provide an overall assessment. Respond with ONLY valid JSON:
{{
  "patterns": ["<recurring pattern 1>", "<pattern 2>", "<pattern 3>"],
  "recommendations": ["<recommendation 1>", "<recommendation 2>", "<recommendation 3>"]
}}

Focus on:
- Common coding patterns (good and bad)
- Team-level improvement opportunities
- Specific, actionable recommendations
"""
