# Project Rules

- Deploy command: `rm -rf python_modules .venv-workers && uv run --group workers pywrangler deploy`
- Must clean python_modules and .venv-workers before every deploy to avoid stale cache
