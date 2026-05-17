# EasyDataset-py

English | [简体中文](./README-zh.md)

EasyDataset-py is a lightweight tool for creating LLM fine-tuning datasets and evaluation datasets. It is inspired by [ConardLi/easy-dataset](https://github.com/ConardLi/easy-dataset), and this project intentionally follows and reimplements its core workflow in Python and Flask.

## Why We Built This

[ConardLi/easy-dataset](https://github.com/ConardLi/easy-dataset) is a more complete and modern dataset synthesis tool for newer browsers and desktop environments.

We built EasyDataset-py for one specific reason: to support desktop browsers starting from Chrome 60+. To make that practical, this project avoids relying on modern frontend framework runtime features. It uses server-rendered pages, plain JavaScript, and traditional form/API interactions so it can be deployed more easily in intranet, legacy system, and older browser environments.

## Implemented Features

- Project management: create projects, scan project lists, and view project status. Project names are limited to 10 characters and may contain only letters, digits, and underscores.
- File import: import `.txt` and `.md` files; the Web UI supports multi-file upload.
- Text splitting: supports `recursive` and `text` strategies with configurable chunk size and overlap.
- LLM configuration: supports one default OpenAI-compatible provider with endpoint, API key, and model ID.
- Question generation: generates training questions from text chunks with Chinese and English prompts.
- Answer generation: generates answers from questions and source chunks to form training dataset records.
- Evaluation dataset generation: supports true/false, single-choice, multiple-choice, short-answer, and open-ended questions.
- Evaluation dataset import: imports JSON test questions from the Web UI. Imported questions ignore `chunk_id` and `question_index`; the database assigns question indexes automatically.
- Import help document: the evaluation dataset import dialog includes Markdown help with field descriptions and JSON examples for each question type.
- Model evaluation: configure evaluation models, create objective question banks, run model evaluation tasks, view per-question results, and generate/download Markdown evaluation summaries.
- Question bank detail view: inspect each question bank by question type with pagination.
- Data export: training datasets can be exported as JSON or JSONL; evaluation datasets can be exported as JSON or JSONL and filtered by question type.
- Web console: provides project home, project console, files, tasks, chunks, training dataset, evaluation dataset, and model evaluation pages. Visiting `/` redirects to `/console`.
- Web access password: supports setting, clearing, and checking the Web console password through the CLI.
- Background tasks: records status, progress, result, error, and cancellation markers for import, split, question generation, answer generation, evaluation generation, model evaluation, evaluation summary, and export tasks.
- Logging: writes rotating application logs under `log/`, including LLM request retry diagnostics.
- CLI: provides commands for project initialization, import, split, question generation, answer generation, evaluation dataset generation, export, status, configuration, and password management.

## Not Yet Implemented

The upstream [ConardLi/easy-dataset](https://github.com/ConardLi/easy-dataset) project includes many more complete capabilities. EasyDataset-py does not implement all of them yet. Please refer to the upstream feature list for the full scope. Major missing areas include:

- Intelligent parsing and import for PDF, DOCX, EPUB, images, ZIP archives, and more file formats.
- More complete splitting strategies, including Markdown-aware splitting, code-aware splitting, token splitting, custom separators, and visual split tuning.
- Advanced dataset generation features such as domain tag trees, automatic tagging, GA Pair, multi-turn conversation datasets, and data distillation.
- Full evaluation workflows such as AI data quality assessment and model Arena blind testing.
- Multi-provider management, vision model support, model testing playground, resource monitoring, and token/API usage statistics.
- Richer export formats such as Alpaca, ShareGPT, and Multilingual-Thinking, plus balanced export, LLaMA Factory config generation, and Hugging Face upload.
- Product-level experiences such as multilingual UI, desktop clients, and Dataset Square.

In short, EasyDataset-py is currently a lightweight version focused on old-browser compatibility. It is not a full replacement for the upstream easy-dataset project.

## Tech Stack

- Python 3.12
- Flask 3: Web API and server-rendered pages.
- Click: command-line interface.
- SQLite: local persistence for projects, chunks, questions, answers, evaluation datasets, and tasks.
- Plain HTML/CSS/JavaScript: Web console without React, Vue, Next.js, or other modern frontend frameworks.
- OpenAI Compatible Chat Completions API: LLM integration.
- Gunicorn: production WSGI server.
- uv: dependency management and runtime.
- Docker: containerized deployment.

## Quick Start

Install dependencies:

```bash
uv sync
```

Create a project:

```bash
uv run easydataset init demo
```

Import a text or Markdown file:

```bash
uv run easydataset import ./example.md --project-dir ./projects/demo
```

Configure an OpenAI-compatible model:

```bash
uv run easydataset config set endpoint https://example.com/v1 --project-dir ./projects/demo
uv run easydataset config set api_key your-api-key --project-dir ./projects/demo
uv run easydataset config set model_id your-model --project-dir ./projects/demo
```

Generate a training dataset:

```bash
uv run easydataset split --project-dir ./projects/demo
uv run easydataset generate-questions --project-dir ./projects/demo --language zh
uv run easydataset generate-answers --project-dir ./projects/demo --language zh
uv run easydataset export jsonl --project-dir ./projects/demo
```

Start the Web service:

```bash
uv run flask --app src.app run --host 127.0.0.1 --port 5000
```

Then visit:

```text
http://127.0.0.1:5000/
```

The root path redirects to `/console`.

## Evaluation Datasets and Model Evaluation

Evaluation datasets can be generated from chunks or imported from JSON in the Web console. The import format supports the following `question_type` values:

- `true_false`
- `single_choice`
- `multiple_choice`
- `short_answer`
- `open_ended`

For imported questions, `tags` is optional, `chunk_id` is ignored, and `question_index` is assigned by SQLite after insertion. The import dialog includes a help button with Markdown examples for all supported question types.

The model evaluation page currently supports objective question banks made from single-choice, multiple-choice, and true/false questions. After configuring an OpenAI-compatible evaluation model, you can create a question bank, run an evaluation task, inspect per-question answers, and generate a Markdown summary.

## Docker Deployment

Build the image:

```bash
docker build -t easydataset-py:latest .
```

Start or restart the container:

```bash
chmod +x ./docker-deploy.sh
./docker-deploy.sh
```

The deployment script starts a container named `easydataset`, mounts local `src/`, `projects/`, and `log/` into the container, and exposes the Web console at:

```text
http://127.0.0.1:5000/
```

If you are upgrading an existing container created before the `log/` mount was added, remove and recreate the container instead of only restarting it:

```bash
docker rm -f easydataset
./docker-deploy.sh
```

Existing project databases are migrated lazily when a project is opened. Back up the `projects/` directory before upgrading production deployments.

## Acknowledgements

Thanks to [ConardLi/easy-dataset](https://github.com/ConardLi/easy-dataset) for the product direction, feature design, and reference implementation. EasyDataset-py aims to reproduce its core dataset creation workflow for older desktop browser environments.
