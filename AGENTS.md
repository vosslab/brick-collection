# Agent instructions

## Style and rules
- Python: [docs/PYTHON_STYLE.md](docs/PYTHON_STYLE.md). Pytest: [docs/PYTEST_STYLE.md](docs/PYTEST_STYLE.md).
- Markdown: [docs/MARKDOWN_STYLE.md](docs/MARKDOWN_STYLE.md). Repo: [docs/REPO_STYLE.md](docs/REPO_STYLE.md).
- Document every code edit in [docs/CHANGELOG.md](docs/CHANGELOG.md). Humans run `git commit`.

## Environment
- Run Python via `source source_me.sh && python3` (Python 3.12 only).
- On macOS Homebrew, deps live in `/opt/homebrew/lib/python3.12/site-packages/`.

## Workflow
- Run `pytest tests/` after code changes; docs-only changes need no tests.
- When in doubt, implement what the user asked rather than waiting; the user often
  misses follow-up questions.
