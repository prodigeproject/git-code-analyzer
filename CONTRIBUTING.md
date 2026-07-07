# Contributing to GitHub Code Analyzer

Thanks for your interest in contributing! This document provides guidelines to make the process smooth for everyone.

## Getting Started

1. Fork the repository
2. Clone your fork: `git clone https://github.com/YOUR_USERNAME/git-code-analyzer.git`
3. Create a virtual environment: `python -m venv venv`
4. Activate it and install dev dependencies: `pip install -e ".[dev]"`
5. Create a branch: `git checkout -b feature/your-feature-name`

## Development Workflow

1. Make your changes
2. Run the linter: `ruff check .`
3. Run type checks: `mypy src/`
4. Run tests: `pytest`
5. Commit with a clear message
6. Push and open a Pull Request

## Code Style

- Follow PEP 8 conventions
- Use type hints for all function signatures
- Keep functions focused and under 50 lines where possible
- Add docstrings to public classes and functions
- Use `ruff` for linting (config in `pyproject.toml`)

## Commit Messages

Use clear, descriptive commit messages:

```
feat: add support for custom analysis prompts
fix: handle empty diff gracefully
docs: update environment variable documentation
refactor: extract rate limiter into separate class
```

## Pull Request Guidelines

- Keep PRs focused on a single concern
- Include a description of what changes and why
- Update documentation if behavior changes
- Add tests for new functionality
- Ensure all checks pass before requesting review

## Reporting Issues

When filing an issue, include:

- Python version (`python --version`)
- OS and version
- Steps to reproduce
- Expected vs actual behavior
- Error output (redact any API keys)

## Security

If you discover a security vulnerability, please do NOT open a public issue. Instead, contact the maintainer directly.

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
