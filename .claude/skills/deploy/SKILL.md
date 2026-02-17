---
name: deploy
description: Deploy to Cloudflare Workers and push to GitHub
disable-model-invocation: true
allowed-tools: Bash
---

Deploy to Cloudflare Workers and push changes to GitHub:

1. Run `rm -rf python_modules .venv-workers && uv run --group workers pywrangler deploy`
2. Stage all changed files, commit with a descriptive message, and push to origin/master
