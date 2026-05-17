# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
uv sync                          # Install dependencies
uv run flask --app src.app run   # Start dev server (http://127.0.0.1:5000/console)
uv run gunicorn src.app:app      # Production server

# CLI (all commands support --project-dir, defaults to cwd)
uv run easydataset init <name>                    # Create a project
uv run easydataset import <file>                  # Import .txt/.md files
uv run easydataset split                           # Split imported files into chunks
uv run easydataset generate-questions --language zh/en
uv run easydataset generate-answers --language zh/en
uv run easydataset generate-evals --language zh/en
uv run easydataset export jsonl|json               # Export training dataset
uv run easydataset config [set|get] endpoint|api_key|model_id
uv run easydataset status                          # Project status summary

# Tests — 必须通过 uv run 执行，确保使用项目虚拟环境中的依赖
uv run python -m pytest test/ -v                   # Run all tests
uv run python -m pytest test/test_app.py -v        # Single test file
uv run python -m pytest test/test_app.py::ClassName::test_name -v  # Single test

# Docker
docker build -t easydataset-py:latest .
./docker-deploy.sh
```

## Architecture

```
src/
├── __init__.py          # Public API surface (all importable from `src`)
├── app.py               # Flask app (create_app factory), ALL routes (console, API, health)
├── cli.py               # Click CLI (easydataset command with subcommand groups)
├── project_store.py     # SQLite persistence — project init, CRUD for all record types, task tracking
├── task_runner.py       # Background task executor (ThreadPoolExecutor, 2 workers)
├── llm_client.py        # OpenAI-compatible /chat/completions client (urllib, no SDK)
├── text_splitter.py     # Recursive + sliding-window text chunking
├── question_generator.py # LLM → training questions from chunks
├── answer_generator.py  # LLM → answers from (question + source chunk)
├── eval_generator.py    # LLM → evaluation questions (5 types: true_false, single_choice, etc.)
├── eval_prompts.py      # Prompt templates for evaluation generation (en/zh)
├── eval_summary.py      # LLM-powered summary of model evaluation results
├── model_evaluator.py   # Run an eval model against eval datasets, score correctness
├── prompts.py           # Prompt templates for training Q&A generation (en/zh)
├── exporter.py          # Export rows → JSON/JSONL files (instruction/input/output format)
├── config.py            # AppConfig via EASYDATASET_* env vars
├── web_password.py      # Web console auth (scrypt password hash + HMAC token, 12h TTL)
├── setup_logger.py      # Logger with size-rotating file handler + file lock
├── static/              # Plain JS/CSS (no framework) — console.js, console.css, auth.js
└── templates/           # Jinja2 server-rendered pages — console_home.html, project_console.html
```

## Key patterns

- **CLI and Web share the same core functions** — both `cli.py` and `app.py` import from `project_store`, `question_generator`, `answer_generator`, etc. The CLI operates synchronously; the Web UI submits background tasks.
- **Project storage**: Each project is a directory under `projects/<name>/` with `easydataset.db` (SQLite) and a `files/` subdirectory for imported content. A `.easydataset` marker file identifies project roots.
- **Background tasks**: `task_runner.py` uses a singleton `ThreadPoolExecutor(max_workers=2)`. Tasks update their status/result in the SQLite `tasks` table. The Web UI polls task status.
- **LLM client**: Uses only stdlib `urllib` (no `requests`, no OpenAI SDK). Retries up to 3 times on HTTP/URL errors. Expects `{choices[0].message.content}` in the response.
- **Question/answer generation**: Each chunk gets `N` questions via a single LLM call. Answers are generated per-question (one LLM call each). Responses are parsed from JSON, with markdown fence stripping.
- **Export format**: `{instruction, input, output}` — instruction is the question, output is the answer. Compatible with standard fine-tuning formats.
- **Config**: All `EASYDATASET_*` env vars (DEBUG, HOST, PORT, DATA_ROOT, APP_NAME, ENV). Debug mode enables Flask debug + reloader.
- **Tests**: `unittest` with Flask test client + Click's `CliRunner`. Tests use `TemporaryDirectory` for isolation. No pytest-specific features used (though pytest can run the unittest tests).