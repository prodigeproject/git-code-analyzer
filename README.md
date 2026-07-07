# GitHub Code Analyzer

AI-powered CLI tool that analyzes GitHub repository commits for code quality, patterns, and best practices. Generates detailed Markdown reports with scores, complexity ratings, and actionable recommendations.

## Features

- Analyze recent commits of any public GitHub repository
- Per-commit quality scoring (1-10) with complexity ratings
- Pattern detection across commit history
- Actionable recommendations for code improvement
- Detailed Markdown report generation
- Rate limiting and retry logic built-in
- Works with any OpenAI-compatible API endpoint

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                         CLI INPUT                             │
│  python main.py --repo owner/name --commits 10 --output .md  │
└───────────────────────────┬──────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────┐
│                     ORCHESTRATOR (main.py)                     │
│  Argument parsing → Validation → Pipeline coordination        │
└───────┬───────────────────────────────────────────────────────┘
        │                                   │
        ▼                                   ▼
┌────────────────────┐          ┌───────────────────────────┐
│   GITHUB CLIENT    │          │      AI ANALYZER          │
│                    │          │                           │
│ • Repo metadata    │          │ • Commit quality scoring  │
│ • Commit history   │          │ • Complexity analysis     │
│ • Diff fetching    │          │ • Pattern detection       │
│ • Rate limit aware │          │ • Recommendations         │
└────────┬───────────┘          └─────────────┬─────────────┘
         │                                    │
         ▼                                    ▼
┌────────────────────┐          ┌───────────────────────────┐
│   GitHub REST API  │          │  OpenAI-compatible API     │
│   (public/token)   │          │  (configurable endpoint)  │
└────────────────────┘          └───────────────────────────┘
         │                                    │
         └──────────────┬─────────────────────┘
                        ▼
┌──────────────────────────────────────────────────────────────┐
│                   REPORT GENERATOR                             │
│  • Markdown formatting        • Per-commit analysis tables    │
│  • Overall summary            • Score visualizations          │
│  • Pattern insights           • Actionable recommendations    │
└───────────────────────────────┬──────────────────────────────┘
                                ▼
                         OUTPUT: report.md
```

## Installation

### Prerequisites

- Python 3.10+
- An OpenAI-compatible API key
- (Optional) GitHub personal access token for higher rate limits

### Setup

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/git-code-analyzer.git
cd git-code-analyzer

# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (macOS/Linux)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and add your API key
```

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OPENAI_API_KEY` | Yes | — | API key for the AI endpoint |
| `OPENAI_BASE_URL` | No | `https://xapi.labpinky.com/v1` | OpenAI-compatible API base URL |
| `OPENAI_MODEL` | No | `kr/claude-sonnet-4` | Model to use for analysis |
| `GITHUB_TOKEN` | No | — | GitHub PAT (increases rate limit from 60 to 5000 req/hr) |

## Usage

### Basic Usage

```bash
python main.py --repo facebook/react --commits 10
```

### CLI Options

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--repo` | — | Required | GitHub repository (`owner/name` format) |
| `--commits` | — | `10` | Number of recent commits to analyze (1-50) |
| `--output` | — | `report.md` | Output file path for the generated report |
| `--verbose` | `-v` | `false` | Enable detailed progress output |

### Examples

```bash
# Analyze last 5 commits of a repo
python main.py --repo vercel/next.js --commits 5

# Full analysis with verbose output, custom report path
python main.py --repo django/django --commits 20 --output django-report.md -v

# Quick single-commit analysis
python main.py --repo your-org/your-repo --commits 1
```

## Sample Output

The tool generates a Markdown report containing:

- Repository summary with metadata
- Per-commit analysis with quality scores
- Complexity ratings (low/medium/high)
- Strengths and issues identified
- Overall patterns detected across commits
- Actionable recommendations

## Project Structure

```
git-code-analyzer/
├── main.py                 # CLI entry point + orchestration
├── analyzer/               # AI analysis engine
│   ├── __init__.py
│   ├── gemini_client.py    # OpenAI-compatible API client
│   ├── models.py           # Data models (CommitAnalysis, AnalysisResult)
│   └── prompts.py          # AI prompt templates
├── github/                 # GitHub API client
│   ├── __init__.py
│   ├── client.py           # GitHubClient with rate limiting
│   └── models.py           # GitHub data models
├── report/                 # Report generation
│   ├── __init__.py
│   └── generator.py        # Markdown report builder
├── security.py             # Input validation & env checks
├── .env.example            # Environment variable template
├── requirements.txt        # Python dependencies
├── pyproject.toml          # Project metadata + tool config
└── LICENSE                 # MIT License
```

## Security Features

| Feature | Implementation |
|---------|---------------|
| API key isolation | Keys stored in `.env`, never committed (`.gitignore`) |
| No secrets in output | Reports contain only analysis, never tokens or credentials |
| GitHub token optional | Works with public API; token extends rate limits |
| Input validation | Repo format validated, commit count bounded (1-50) |
| Error containment | API errors caught and reported without exposing internals |
| Rate limit handling | Token bucket (5 req/min) + GitHub 429 detection |

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run linter
ruff check .

# Run type checker
mypy src/

# Run tests
pytest

# Run with coverage
pytest --cov=src
```

## Error Handling

| Scenario | Behavior |
|----------|----------|
| Invalid repo format | Clear error message with expected format |
| Repository not found | Specific 404 error with repo name |
| GitHub rate limited | Warning + suggestion to use `GITHUB_TOKEN` |
| Invalid API key | Error with setup instructions |
| Network timeout | Retry with exponential backoff (3 attempts) |
| Keyboard interrupt | Clean exit with status code 130 |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
