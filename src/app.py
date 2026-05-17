"""Flask application entrypoint."""

from __future__ import annotations

import io
import json
import re
import tempfile
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file

from .answer_generator import generate_answer_for_question
from .config import get_config
from .exporter import build_export_rows, export_json, export_jsonl
from .llm_client import LlmClientError
from .project_store import (
    append_questions_for_chunk,
    cancel_task,
    create_eval_model,
    create_eval_question_bank,
    delete_chunks,
    delete_eval_model,
    delete_eval_question_bank,
    delete_eval_datasets,
    delete_imported_files,
    delete_questions,
    find_project_root,
    get_eval_model,
    get_eval_question_bank,
    get_model_config,
    import_eval_datasets,
    import_file_into_project,
    init_project,
    list_chunks,
    list_datasets,
    list_eval_datasets,
    list_eval_datasets_for_bank,
    list_eval_models,
    list_eval_question_banks,
    list_model_eval_results,
    list_imported_files,
    list_questions,
    load_project,
    replace_answer_for_question,
    replace_chunks,
    summarize_eval_question_bank,
    set_model_config,
)
from .project_store import get_task, list_tasks
from .question_generator import generate_questions_for_chunk
from .setup_logger import setup_logger
from .task_runner import submit_task
from .text_splitter import split_imported_file
from .web_password import (
    get_web_password_record,
    issue_web_token,
    verify_web_password,
    verify_web_token,
)


def _get_projects_root(app: Flask) -> Path:
    data_root = Path(app.config["data_root"]).expanduser().resolve()
    if data_root.name == "projects":
        return data_root
    return data_root / "projects"


def _list_available_projects(app: Flask) -> list:
    projects_root = _get_projects_root(app)
    if not projects_root.exists():
        return []

    projects = []
    for candidate in sorted(projects_root.iterdir()):
        if not candidate.is_dir():
            continue
        try:
            projects.append(load_project(candidate))
        except FileNotFoundError:
            continue
    return projects


def _build_project_payload(project_info):
    return {
        "status": "ok",
        "name": project_info.name,
        "project_dir": str(project_info.project_dir),
        "database_path": str(project_info.database_path),
        "files_dir": str(project_info.files_dir),
        "created_at": project_info.created_at,
        "imported_files": len(list_imported_files(project_info)),
        "chunks": len(list_chunks(project_info)),
        "questions": len(list_questions(project_info)),
        "datasets": len(list_datasets(project_info)),
        "eval_datasets": len(list_eval_datasets(project_info)),
        "llm_configured": bool(
            (model_config := get_model_config(project_info)) and model_config.is_complete
        ),
    }


def _get_project_from_request(app: Flask):
    project_name = request.args.get("project")
    if not project_name:
        return _get_project_from_app(app)

    candidate = _get_projects_root(app) / project_name
    try:
        return load_project(candidate)
    except FileNotFoundError:
        return None


def _get_project_from_app(app: Flask):
    project_root = find_project_root(Path(app.config["data_root"]))
    if project_root is None:
        return None
    return load_project(project_root)


def _require_project(app: Flask):
    project_info = _get_project_from_request(app)
    if project_info is None:
        return None, (jsonify({"status": "missing"}), 404)
    return project_info, None


def _require_complete_config(project_info):
    model_config = get_model_config(project_info)
    if model_config is None or not model_config.is_complete:
        return None, (jsonify({"error": "LLM 配置缺失。"}), 400)
    return model_config, None


def _get_auth_root(app: Flask) -> Path:
    return Path(app.config["data_root"]).expanduser().resolve()


def _get_eval_import_help() -> str:
    return (Path(__file__).resolve().parent / "eval_import_help.md").read_text(encoding="utf-8")


def _is_api_auth_exempt(path: str) -> bool:
    return path in {"/api/auth/status", "/api/auth/login"}


def _is_request_authenticated(app: Flask) -> bool:
    auth_root = _get_auth_root(app)
    if get_web_password_record(auth_root) is None:
        return True
    token = request.headers.get("X-EasyDataset-Auth", "")
    return verify_web_token(auth_root, token)


CONSOLE_SECTIONS = {
    "overview": "项目总览",
    "files": "文件管理",
    "tasks": "后台任务",
    "chunks": "文本分块",
    "qa": "训练集",
    "evals": "测试集",
    "model-eval": "模型评测",
}

VALID_EVAL_QUESTION_TYPES = {
    "true_false",
    "single_choice",
    "multiple_choice",
    "short_answer",
    "open_ended",
}


def _decode_eval_dataset(dataset):
    try:
        options = json.loads(dataset.options) if dataset.options else []
    except json.JSONDecodeError:
        options = []
    try:
        correct_answer = json.loads(dataset.correct_answer)
    except json.JSONDecodeError:
        correct_answer = dataset.correct_answer
    return {
        "id": dataset.id,
        "chunk_id": dataset.chunk_id,
        "question_index": dataset.question_index,
        "question_type": dataset.question_type,
        "question": dataset.question,
        "options": options,
        "correct_answer": correct_answer,
        "tags": dataset.tags,
        "note": dataset.note,
        "created_at": dataset.created_at,
    }


def _coerce_json_list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return value
        return parsed if isinstance(parsed, list) else value
    return value


def _normalize_imported_eval_item(item, index: int, fallback_question_type: str, fallback_tags: str):
    if not isinstance(item, dict):
        raise ValueError(f"第 {index} 项必须是对象。")

    question = str(item.get("question", "")).strip()
    question_type = str(
        item.get("question_type") or item.get("questionType") or fallback_question_type
    ).strip()
    correct_answer = item.get("correct_answer", item.get("correctAnswer", ""))
    options = item.get("options", [])
    tags = item.get("tags", fallback_tags)
    note = item.get("note", "")

    if not question:
        raise ValueError(f"第 {index} 项缺少 question。")
    if question_type not in VALID_EVAL_QUESTION_TYPES:
        raise ValueError(f"第 {index} 项的题型不支持：{question_type or '空'}。")

    options = _coerce_json_list(options)
    correct_answer = _coerce_json_list(correct_answer)
    if question_type in {"single_choice", "multiple_choice"}:
        if not isinstance(options, list) or len(options) < 2:
            raise ValueError(f"第 {index} 项的 options 必须至少包含 2 个选项。")
        options = [str(option).strip() for option in options]
    else:
        options = []

    if question_type == "multiple_choice":
        if isinstance(correct_answer, str):
            correct_answer = [letter for letter in re.split(r"[\s,，]+", correct_answer.strip()) if letter]
        if not isinstance(correct_answer, list) or not correct_answer:
            raise ValueError(f"第 {index} 项的 correct_answer 必须是非空数组。")
        correct_answer = [str(answer).strip().upper() for answer in correct_answer]
    else:
        correct_answer = str(correct_answer).strip()
        if not correct_answer:
            raise ValueError(f"第 {index} 项缺少 correct_answer。")

    if isinstance(tags, list):
        tags = ",".join(str(tag).strip() for tag in tags if str(tag).strip())

    return {
        "question_type": question_type,
        "question": question,
        "options": options,
        "correct_answer": correct_answer,
        "tags": str(tags or "").strip(),
        "note": str(note or "").strip(),
    }


def _task_payload(task):
    try:
        return json.loads(task.payload) if task.payload else {}
    except json.JSONDecodeError:
        return {}


def _task_result(task):
    try:
        return json.loads(task.result) if task.result else {}
    except json.JSONDecodeError:
        return {}


def create_app() -> Flask:
    setup_logger()
    config = get_config()
    app = Flask(__name__)
    app.config.update(config.to_mapping())

    @app.before_request
    def require_web_password():
        if not request.path.startswith("/api/"):
            return None
        if _is_api_auth_exempt(request.path):
            return None
        if _is_request_authenticated(app):
            return None
        return jsonify({"error": "网页密码校验失败。", "code": "auth_required"}), 401

    @app.get("/")
    def index():
        return jsonify(
            {
                "app": app.config["app_name"],
                "env": app.config["env"],
                "status": "ok",
            }
        )

    @app.get("/console")
    def console():
        return render_template("console_home.html")

    @app.get("/console/project")
    @app.get("/console/project/<project_name>")
    @app.get("/console/project/<project_name>/<section>")
    def console_project(project_name: str = "", section: str = "overview"):
        if section not in CONSOLE_SECTIONS:
            return jsonify({"error": "控制台分区不存在。"}), 404
        project_info = None
        if project_name:
            try:
                project_info = load_project(_get_projects_root(app) / project_name)
            except FileNotFoundError:
                return jsonify({"error": "项目不存在。"}), 404
        return render_template(
            "project_console.html",
            project_name=project_name,
            project_info=project_info,
            current_section=section,
            sections=CONSOLE_SECTIONS,
            section_title=CONSOLE_SECTIONS[section],
        )

    @app.get("/healthz")
    def healthz():
        return jsonify({"status": "ok"})

    @app.get("/api/auth/status")
    def api_auth_status():
        password_required = get_web_password_record(_get_auth_root(app)) is not None
        return jsonify(
            {
                "data": {
                    "password_required": password_required,
                    "authenticated": _is_request_authenticated(app) if password_required else True,
                }
            }
        )

    @app.post("/api/auth/login")
    def api_auth_login():
        payload = request.get_json(silent=True) or {}
        password = str(payload.get("password", ""))
        auth_root = _get_auth_root(app)
        if get_web_password_record(auth_root) is None:
            return jsonify({"data": {"token": None, "password_required": False}})
        if not verify_web_password(auth_root, password):
            return jsonify({"error": "密码错误。"}), 401
        return jsonify({"data": {"token": issue_web_token(auth_root), "password_required": True}})

    @app.get("/project")
    def project():
        project_info = _get_project_from_request(app)
        if project_info is None:
            return jsonify({"status": "missing"}), 404

        return jsonify(_build_project_payload(project_info))

    @app.get("/api/project")
    def api_project():
        return project()

    @app.get("/api/projects")
    def api_projects():
        return jsonify({"data": [_build_project_payload(project) for project in _list_available_projects(app)]})

    @app.post("/api/projects")
    def api_create_project():
        payload = request.get_json(silent=True) or {}
        name = payload.get("name", "")
        if not name:
            return jsonify({"error": "项目名称不能为空。"}), 400
        if len(name) > 10:
            return jsonify({"error": "项目名称不能超过 10 个字符。"}), 400
        if not re.match(r"^[a-zA-Z0-9_]+$", name):
            return jsonify({"error": "项目名称只能包含英文、数字和下划线。"}), 400

        projects_root = _get_projects_root(app)
        candidate = projects_root / name
        if candidate.exists():
            return jsonify({"error": "项目已存在。"}), 409

        try:
            project_info = init_project(candidate)
        except Exception as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify({"data": _build_project_payload(project_info)}), 201

    @app.post("/api/import")
    def api_import():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        source_path = payload.get("source_path")
        if not source_path:
            return jsonify({"error": "必须提供 source_path。"}), 400

        try:
            imported_file = import_file_into_project(project_info, Path(source_path))
        except (FileNotFoundError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify(
            {
                "data": {
                    "id": imported_file.id,
                    "original_name": imported_file.original_name,
                    "format": imported_file.format,
                    "stored_path": str(imported_file.stored_path),
                }
            }
        )

    @app.post("/api/upload")
    def api_upload():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        uploaded_files = [item for item in request.files.getlist("file") if item and item.filename]
        if not uploaded_files:
            return jsonify({"error": "至少需要上传一个文件。"}), 400

        imported_items = []
        with tempfile.TemporaryDirectory() as tmp_dir:
            for uploaded_file in uploaded_files:
                safe_name = Path(uploaded_file.filename).name
                temp_path = Path(tmp_dir) / safe_name
                uploaded_file.save(temp_path)
                try:
                    imported_file = import_file_into_project(project_info, temp_path)
                except (FileNotFoundError, ValueError) as exc:
                    return jsonify({"error": str(exc)}), 400
                imported_items.append(
                    {
                        "id": imported_file.id,
                        "original_name": imported_file.original_name,
                        "format": imported_file.format,
                        "stored_path": str(imported_file.stored_path),
                    }
                )

        return jsonify({"data": imported_items})

    @app.get("/api/files")
    def api_files():
        project_info = _get_project_from_request(app)
        if project_info is None:
            return jsonify({"status": "missing"}), 404

        return jsonify(
            {
                "data": [
                    {
                        "id": imported_file.id,
                        "original_name": imported_file.original_name,
                        "stored_name": imported_file.stored_name,
                        "format": imported_file.format,
                        "stored_path": str(imported_file.stored_path),
                        "imported_at": imported_file.imported_at,
                    }
                    for imported_file in list_imported_files(project_info)
                ]
            }
        )

    @app.post("/api/files/delete")
    def api_files_delete():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        file_ids = payload.get("file_ids", [])
        if not isinstance(file_ids, list) or not file_ids:
            return jsonify({"error": "file_ids 必须是非空列表。"}), 400

        deleted = delete_imported_files(project_info, [int(file_id) for file_id in file_ids])
        return jsonify({"data": {"deleted": deleted}})

    @app.get("/api/chunks")
    def api_chunks():
        project_info = _get_project_from_request(app)
        if project_info is None:
            return jsonify({"status": "missing"}), 404

        return jsonify(
            {
                "data": [
                    {
                        "id": chunk.id,
                        "file_id": chunk.file_id,
                        "chunk_index": chunk.chunk_index,
                        "strategy": chunk.strategy,
                        "content": chunk.content,
                    }
                    for chunk in list_chunks(project_info)
                ]
            }
        )

    @app.post("/api/chunks/delete")
    def api_chunks_delete():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        chunk_ids = payload.get("chunk_ids", [])
        if not isinstance(chunk_ids, list) or not chunk_ids:
            return jsonify({"error": "chunk_ids 必须是非空列表。"}), 400

        deleted = delete_chunks(project_info, [int(chunk_id) for chunk_id in chunk_ids])
        return jsonify({"data": {"deleted": deleted}})

    @app.post("/api/split")
    def api_split():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        strategy = payload.get("strategy", "recursive")
        chunk_size = int(payload.get("chunk_size", 1500))
        chunk_overlap = int(payload.get("chunk_overlap", 200))
        if strategy not in {"recursive", "text"}:
            return jsonify({"error": f"不支持的分块策略：{strategy}"}), 400

        imported_files = list_imported_files(project_info)
        if not imported_files:
            return jsonify({"error": "未找到已导入的文件。"}), 400

        total_chunks = 0
        try:
            for imported_file in imported_files:
                chunks = split_imported_file(
                    imported_file,
                    strategy=strategy,
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                )
                total_chunks += replace_chunks(project_info, imported_file.id, strategy, chunks)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify({"data": {"files": len(imported_files), "chunks": total_chunks, "strategy": strategy}})

    @app.get("/api/questions")
    def api_questions():
        project_info = _get_project_from_request(app)
        if project_info is None:
            return jsonify({"status": "missing"}), 404

        return jsonify(
            {
                "data": [
                    {
                        "id": question.id,
                        "chunk_id": question.chunk_id,
                        "question_index": question.question_index,
                        "content": question.content,
                        "created_at": question.created_at,
                    }
                    for question in list_questions(project_info)
                ]
            }
        )

    @app.post("/api/questions/delete")
    def api_questions_delete():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        question_ids = payload.get("question_ids", [])
        if not isinstance(question_ids, list) or not question_ids:
            return jsonify({"error": "question_ids 必须是非空列表。"}), 400

        deleted = delete_questions(project_info, [int(question_id) for question_id in question_ids])
        return jsonify({"data": {"deleted": deleted}})

    @app.post("/api/generate-questions")
    def api_generate_questions():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        model_config, config_error = _require_complete_config(project_info)
        if config_error is not None:
            return config_error

        payload = request.get_json(silent=True) or {}
        count = int(payload.get("count", 3))
        language = str(payload.get("language", "zh"))
        chunks = list_chunks(project_info)
        if not chunks:
            return jsonify({"error": "未找到文本分块。"}), 400

        total_questions = 0
        try:
            for chunk in chunks:
                result = generate_questions_for_chunk(
                    chunk,
                    model_config,
                    question_count=count,
                    language=language,
                )
                total_questions += append_questions_for_chunk(project_info, chunk.id, result.questions)
        except LlmClientError as exc:
            return jsonify({"error": str(exc)}), 400
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify({"data": {"chunks": len(chunks), "questions": total_questions}})

    @app.post("/api/tasks/generate-questions")
    def api_task_generate_questions():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        model_config, config_error = _require_complete_config(project_info)
        if config_error is not None:
            return config_error

        payload = request.get_json(silent=True) or {}
        chunk_ids = payload.get("chunk_ids", [])
        if not isinstance(chunk_ids, list):
            return jsonify({"error": "chunk_ids 必须是列表。"}), 400
        task_id = submit_task(
            project_info,
            "generate-questions",
            {
                "count": int(payload.get("count", 3)),
                "chunk_ids": chunk_ids,
                "language": str(payload.get("language", "zh")),
            },
        )
        return jsonify({"data": {"task_id": task_id}}), 202

    @app.post("/api/tasks/import")
    def api_task_import():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        source_path = payload.get("source_path")
        if not source_path:
            return jsonify({"error": "必须提供 source_path。"}), 400

        task_id = submit_task(project_info, "import", {"source_path": source_path})
        return jsonify({"data": {"task_id": task_id}}), 202

    @app.post("/api/tasks/split")
    def api_task_split():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        strategy = payload.get("strategy", "recursive")
        chunk_size = int(payload.get("chunk_size", 1500))
        chunk_overlap = int(payload.get("chunk_overlap", 200))
        file_ids = payload.get("file_ids", [])
        if strategy not in {"recursive", "text"}:
            return jsonify({"error": f"不支持的分块策略：{strategy}"}), 400
        if not isinstance(file_ids, list):
            return jsonify({"error": "file_ids 必须是列表。"}), 400

        task_id = submit_task(
            project_info,
            "split",
            {
                "strategy": strategy,
                "chunk_size": chunk_size,
                "chunk_overlap": chunk_overlap,
                "file_ids": file_ids,
            },
        )
        return jsonify({"data": {"task_id": task_id}}), 202

    @app.get("/api/datasets")
    def api_datasets():
        project_info = _get_project_from_request(app)
        if project_info is None:
            return jsonify({"status": "missing"}), 404

        questions_by_id = {question.id: question for question in list_questions(project_info)}
        return jsonify(
            {
                "data": [
                    {
                        "id": dataset.id,
                        "question_id": dataset.question_id,
                        "question": questions_by_id.get(dataset.question_id).content
                        if questions_by_id.get(dataset.question_id) is not None
                        else None,
                        "answer": dataset.answer,
                        "created_at": dataset.created_at,
                    }
                    for dataset in list_datasets(project_info)
                ]
            }
        )

    @app.get("/api/eval-datasets")
    def api_eval_datasets():
        project_info = _get_project_from_request(app)
        if project_info is None:
            return jsonify({"status": "missing"}), 404

        items = []
        for dataset in list_eval_datasets(project_info):
            try:
                options = json.loads(dataset.options) if dataset.options else []
            except json.JSONDecodeError:
                options = []
            try:
                correct_answer = json.loads(dataset.correct_answer)
            except json.JSONDecodeError:
                correct_answer = dataset.correct_answer
            items.append(
                {
                    "id": dataset.id,
                    "chunk_id": dataset.chunk_id,
                    "question_index": dataset.question_index,
                    "question_type": dataset.question_type,
                    "question": dataset.question,
                    "options": options,
                    "correct_answer": correct_answer,
                    "tags": dataset.tags,
                    "note": dataset.note,
                    "created_at": dataset.created_at,
                }
            )

        return jsonify({"data": items})

    @app.get("/api/eval-datasets/import/help")
    def api_eval_datasets_import_help():
        return jsonify({"data": {"markdown": _get_eval_import_help()}})

    @app.post("/api/eval-datasets/import")
    def api_eval_datasets_import():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        upload = request.files.get("file")
        if upload is None or not upload.filename:
            return jsonify({"error": "请上传 JSON 文件。"}), 400
        if not upload.filename.lower().endswith(".json"):
            return jsonify({"error": "当前仅支持导入 JSON 文件。"}), 400

        fallback_question_type = request.form.get("question_type", "").strip()
        if fallback_question_type and fallback_question_type not in VALID_EVAL_QUESTION_TYPES:
            return jsonify({"error": f"题型不支持：{fallback_question_type}。"}), 400
        fallback_tags = request.form.get("tags", "").strip()

        try:
            payload = json.loads(upload.read().decode("utf-8-sig"))
        except UnicodeDecodeError:
            return jsonify({"error": "JSON 文件必须使用 UTF-8 编码。"}), 400
        except json.JSONDecodeError as exc:
            return jsonify({"error": f"JSON 解析失败：{exc.msg}。"}), 400

        if isinstance(payload, dict):
            for key in ("data", "items", "questions"):
                if isinstance(payload.get(key), list):
                    payload = payload[key]
                    break
        if not isinstance(payload, list) or not payload:
            return jsonify({"error": "JSON 内容必须是非空数组，或包含 data/items/questions 数组。"}), 400

        normalized_items = []
        errors = []
        for index, item in enumerate(payload, start=1):
            try:
                normalized_items.append(
                    _normalize_imported_eval_item(item, index, fallback_question_type, fallback_tags)
                )
            except ValueError as exc:
                errors.append(str(exc))

        if errors:
            return jsonify({"error": "导入数据校验失败。", "details": errors[:10], "total_errors": len(errors)}), 400

        imported = import_eval_datasets(project_info, normalized_items)
        return jsonify({"data": {"imported": imported}})

    @app.post("/api/eval-datasets/delete")
    def api_eval_datasets_delete():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        eval_dataset_ids = payload.get("eval_dataset_ids", [])
        if not isinstance(eval_dataset_ids, list) or not eval_dataset_ids:
            return jsonify({"error": "eval_dataset_ids 必须是非空列表。"}), 400

        deleted = delete_eval_datasets(project_info, [int(item_id) for item_id in eval_dataset_ids])
        return jsonify({"data": {"deleted": deleted}})

    @app.get("/api/model-eval/models")
    def api_model_eval_models():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        return jsonify(
            {
                "data": [
                    {
                        "id": item.id,
                        "name": item.name,
                        "endpoint": item.endpoint,
                        "model_id": item.model_id,
                        "api_key_set": bool(item.api_key),
                        "created_at": item.created_at,
                    }
                    for item in list_eval_models(project_info)
                ]
            }
        )

    @app.post("/api/model-eval/models")
    def api_model_eval_create_model():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        try:
            model = create_eval_model(
                project_info,
                name=str(payload.get("name", "")),
                endpoint=str(payload.get("endpoint", "")),
                model_id=str(payload.get("model_id", "")),
                api_key=str(payload.get("api_key", "")),
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify(
            {
                "data": {
                    "id": model.id,
                    "name": model.name,
                    "endpoint": model.endpoint,
                    "model_id": model.model_id,
                    "api_key_set": bool(model.api_key),
                    "created_at": model.created_at,
                }
            }
        ), 201

    @app.post("/api/model-eval/models/<int:model_id>/delete")
    def api_model_eval_delete_model(model_id: int):
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        deleted = delete_eval_model(project_info, model_id)
        if not deleted:
            return jsonify({"error": "模型不存在。"}), 404
        return jsonify({"data": {"deleted": True}})

    @app.get("/api/model-eval/question-banks")
    def api_model_eval_question_banks():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        data = []
        for bank in list_eval_question_banks(project_info):
            summary = summarize_eval_question_bank(project_info, bank.id)
            data.append(
                {
                    "id": bank.id,
                    "name": bank.name,
                    "created_at": bank.created_at,
                    "summary": summary,
                }
            )
        return jsonify({"data": data})

    @app.post("/api/model-eval/question-banks")
    def api_model_eval_create_question_bank():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        eval_dataset_ids = payload.get("eval_dataset_ids", [])
        if not isinstance(eval_dataset_ids, list):
            return jsonify({"error": "eval_dataset_ids 必须是列表。"}), 400
        try:
            bank = create_eval_question_bank(
                project_info,
                name=str(payload.get("name", "")),
                eval_dataset_ids=[int(item_id) for item_id in eval_dataset_ids],
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify(
            {
                "data": {
                    "id": bank.id,
                    "name": bank.name,
                    "created_at": bank.created_at,
                    "summary": summarize_eval_question_bank(project_info, bank.id),
                }
            }
        ), 201

    @app.post("/api/model-eval/question-banks/<int:bank_id>/delete")
    def api_model_eval_delete_question_bank(bank_id: int):
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        deleted = delete_eval_question_bank(project_info, bank_id)
        if not deleted:
            return jsonify({"error": "题库不存在。"}), 404
        return jsonify({"data": {"deleted": True}})

    @app.get("/api/model-eval/question-banks/<int:bank_id>")
    def api_model_eval_question_bank_detail(bank_id: int):
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        bank = get_eval_question_bank(project_info, bank_id)
        if bank is None:
            return jsonify({"error": "题库不存在。"}), 404
        questions = [_decode_eval_dataset(dataset) for dataset in list_eval_datasets_for_bank(project_info, bank_id)]
        return jsonify(
            {
                "data": {
                    "id": bank.id,
                    "name": bank.name,
                    "created_at": bank.created_at,
                    "summary": summarize_eval_question_bank(project_info, bank.id),
                    "questions": questions,
                }
            }
        )

    @app.get("/api/model-eval/tasks")
    def api_model_eval_tasks():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        data = []
        for task in list_tasks(project_info):
            if task.task_type != "model-evaluation":
                continue
            payload = _task_payload(task)
            result = _task_result(task)
            model = get_eval_model(project_info, int(payload.get("model_id", 0))) if payload.get("model_id") else None
            bank = get_eval_question_bank(project_info, int(payload.get("bank_id", 0))) if payload.get("bank_id") else None
            data.append(
                {
                    "id": task.id,
                    "status": task.status,
                    "progress_current": task.progress_current,
                    "progress_total": task.progress_total,
                    "progress_message": task.progress_message,
                    "created_at": task.created_at,
                    "started_at": task.started_at,
                    "finished_at": task.finished_at,
                    "error": task.error,
                    "model_id": payload.get("model_id"),
                    "model_name": result.get("model_name") or (model.name if model else ""),
                    "bank_id": payload.get("bank_id"),
                    "bank_name": result.get("bank_name") or (bank.name if bank else ""),
                    "score": result.get("score"),
                    "total_questions": result.get("total_questions"),
                    "correct_questions": result.get("correct_questions"),
                }
            )
        return jsonify({"data": data})

    @app.post("/api/model-eval/tasks")
    def api_model_eval_create_task():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        model_id = int(payload.get("model_id", 0))
        bank_id = int(payload.get("bank_id", 0))
        if get_eval_model(project_info, model_id) is None:
            return jsonify({"error": "请选择有效的评测模型。"}), 400
        if get_eval_question_bank(project_info, bank_id) is None:
            return jsonify({"error": "请选择有效的题库。"}), 400

        task_id = submit_task(project_info, "model-evaluation", {"model_id": model_id, "bank_id": bank_id})
        return jsonify({"data": {"task_id": task_id}}), 202

    @app.post("/api/model-eval/tasks/<int:task_id>/summary")
    def api_model_eval_create_summary(task_id: int):
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        model_config, config_error = _require_complete_config(project_info)
        if config_error is not None:
            return config_error

        task = get_task(project_info, task_id)
        if task is None or task.task_type != "model-evaluation":
            return jsonify({"error": "模型评测任务不存在。"}), 404
        if task.status != "completed":
            return jsonify({"error": "只能为已完成的模型评测任务生成总结。"}), 400

        for existing_task in list_tasks(project_info):
            existing_payload = _task_payload(existing_task)
            if (
                existing_task.task_type == "model-evaluation-summary"
                and int(existing_payload.get("target_task_id", 0)) == task_id
                and existing_task.status in {"pending", "running"}
            ):
                return jsonify({"data": {"task_id": existing_task.id, "status": existing_task.status}}), 202

        summary_task_id = submit_task(project_info, "model-evaluation-summary", {"target_task_id": task_id})
        return jsonify({"data": {"task_id": summary_task_id}}), 202

    @app.get("/api/model-eval/tasks/<int:task_id>/summary/download")
    def api_model_eval_download_summary(task_id: int):
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        task = get_task(project_info, task_id)
        if task is None or task.task_type != "model-evaluation":
            return jsonify({"error": "模型评测任务不存在。"}), 404

        result = _task_result(task)
        summary = str(result.get("summary", "")).strip()
        if not summary:
            return jsonify({"error": "当前评测任务还没有可导出的总结。"}), 400

        buffer = io.BytesIO((summary + "\n").encode("utf-8"))
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"model-eval-task-{task.id}-summary.md",
            mimetype="text/markdown; charset=utf-8",
        )

    @app.get("/api/model-eval/tasks/<int:task_id>")
    def api_model_eval_task_detail(task_id: int):
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        task = get_task(project_info, task_id)
        if task is None or task.task_type != "model-evaluation":
            return jsonify({"error": "模型评测任务不存在。"}), 404

        payload = _task_payload(task)
        result = _task_result(task)
        bank_id = int(payload.get("bank_id", 0))
        question_rows = {}
        for eval_dataset in list_eval_datasets_for_bank(project_info, bank_id):
            decoded = _decode_eval_dataset(eval_dataset)
            question_rows[decoded["id"]] = decoded
        result_rows = {item.eval_dataset_id: item for item in list_model_eval_results(project_info, task_id)}
        items = []
        by_type = {
            "single_choice": {"total": 0, "correct": 0},
            "multiple_choice": {"total": 0, "correct": 0},
            "true_false": {"total": 0, "correct": 0},
        }
        correct_questions = 0
        for question_id, question in question_rows.items():
            row = result_rows.get(question_id)
            is_correct = bool(row and row.is_correct)
            if row and is_correct:
                correct_questions += 1
            type_summary = by_type.setdefault(question["question_type"], {"total": 0, "correct": 0})
            type_summary["total"] += 1
            if is_correct:
                type_summary["correct"] += 1
            items.append(
                {
                    "question": question,
                    "model_answer": row.model_answer if row else "",
                    "score": row.score if row else 0,
                    "is_correct": is_correct,
                    "status": row.status if row else "pending",
                    "error_message": row.error_message if row else "",
                    "duration_ms": row.duration_ms if row else 0,
                }
            )

        total_questions = len(question_rows)
        score = result.get("score")
        if score is None:
            score = round((correct_questions / total_questions) * 100, 2) if total_questions else 0
        model = get_eval_model(project_info, int(payload.get("model_id", 0))) if payload.get("model_id") else None
        bank = get_eval_question_bank(project_info, bank_id) if bank_id else None
        summary_task = None
        for candidate in list_tasks(project_info):
            candidate_payload = _task_payload(candidate)
            if (
                candidate.task_type == "model-evaluation-summary"
                and int(candidate_payload.get("target_task_id", 0)) == task_id
            ):
                summary_task = candidate
                break
        return jsonify(
            {
                "data": {
                    "id": task.id,
                    "status": task.status,
                    "score": score,
                    "total_questions": result.get("total_questions", total_questions),
                    "correct_questions": result.get("correct_questions", correct_questions),
                    "by_type": result.get("by_type") or by_type,
                    "model_name": result.get("model_name") or (model.name if model else ""),
                    "bank_name": result.get("bank_name") or (bank.name if bank else ""),
                    "progress_current": task.progress_current,
                    "progress_total": task.progress_total,
                    "progress_message": task.progress_message,
                    "error": task.error,
                    "items": items,
                    "created_at": task.created_at,
                    "started_at": task.started_at,
                    "finished_at": task.finished_at,
                    "summary": result.get("summary", ""),
                    "summary_generated_at": result.get("summary_generated_at", ""),
                    "summary_task": (
                        {
                            "id": summary_task.id,
                            "status": summary_task.status,
                            "progress_current": summary_task.progress_current,
                            "progress_total": summary_task.progress_total,
                            "progress_message": summary_task.progress_message,
                            "error": summary_task.error,
                        }
                        if summary_task
                        else None
                    ),
                }
            }
        )

    @app.post("/api/generate-answers")
    def api_generate_answers():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        model_config, config_error = _require_complete_config(project_info)
        if config_error is not None:
            return config_error

        chunks_by_id = {chunk.id: chunk for chunk in list_chunks(project_info)}
        question_rows = list_questions(project_info)
        language = str(payload.get("language", "zh")) if (payload := request.get_json(silent=True) or {}) else "zh"
        if not question_rows:
            return jsonify({"error": "未找到问题数据。"}), 400

        total_answers = 0
        try:
            for question in question_rows:
                chunk = chunks_by_id.get(question.chunk_id)
                if chunk is None:
                    return jsonify({"error": f"问题 {question.id} 对应的文本分块不存在。"}), 400
                result = generate_answer_for_question(question, chunk, model_config, language=language)
                replace_answer_for_question(project_info, question.id, result.answer)
                total_answers += 1
        except LlmClientError as exc:
            return jsonify({"error": str(exc)}), 400
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify({"data": {"questions": len(question_rows), "answers": total_answers}})

    @app.post("/api/tasks/generate-answers")
    def api_task_generate_answers():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        model_config, config_error = _require_complete_config(project_info)
        if config_error is not None:
            return config_error

        payload = request.get_json(silent=True) or {}
        question_ids = payload.get("question_ids", [])
        if not isinstance(question_ids, list):
            return jsonify({"error": "question_ids 必须是列表。"}), 400

        task_id = submit_task(
            project_info,
            "generate-answers",
            {"question_ids": question_ids, "language": str(payload.get("language", "zh"))},
        )
        return jsonify({"data": {"task_id": task_id}}), 202

    @app.post("/api/tasks/generate-eval-datasets")
    def api_task_generate_eval_datasets():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        model_config, config_error = _require_complete_config(project_info)
        if config_error is not None:
            return config_error

        payload = request.get_json(silent=True) or {}
        chunk_ids = payload.get("chunk_ids", [])
        if not isinstance(chunk_ids, list):
            return jsonify({"error": "chunk_ids 必须是列表。"}), 400

        task_id = submit_task(
            project_info,
            "generate-eval-datasets",
            {
                "chunk_ids": chunk_ids,
                "language": str(payload.get("language", "zh")),
                "question_type": str(payload.get("question_type", "single_choice")),
                "count": int(payload.get("count", 3)),
            },
        )
        return jsonify({"data": {"task_id": task_id}}), 202

    @app.get("/api/eval-datasets/export")
    def api_export_eval_datasets():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        export_format = request.args.get("format", "json")
        if export_format not in {"json", "jsonl"}:
            return jsonify({"error": "format 只能是 json 或 jsonl。"}), 400

        question_type = request.args.get("question_type", "").strip()
        eval_rows = list_eval_datasets(project_info)
        if question_type:
            eval_rows = [item for item in eval_rows if item.question_type == question_type]
        if not eval_rows:
            return jsonify({"error": "未找到测试集数据。"}), 400

        rows = []
        for item in eval_rows:
            try:
                options = json.loads(item.options) if item.options else []
            except json.JSONDecodeError:
                options = []
            try:
                correct_answer = json.loads(item.correct_answer)
            except json.JSONDecodeError:
                correct_answer = item.correct_answer
            rows.append(
                {
                    "question": item.question,
                    "question_type": item.question_type,
                    "options": options,
                    "correct_answer": correct_answer,
                    "chunk_id": item.chunk_id,
                    "question_index": item.question_index,
                }
            )

        if export_format == "json":
            payload = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
            mimetype = "application/json"
        else:
            payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
            mimetype = "application/x-ndjson"

        suffix = f".{question_type}" if question_type else ""
        buffer = io.BytesIO(payload.encode("utf-8"))
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"{project_info.name}.eval{suffix}.{export_format}",
            mimetype=mimetype,
        )

    @app.post("/api/tasks/export")
    def api_task_export():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        export_format = payload.get("format", "json")
        if export_format not in {"json", "jsonl"}:
            return jsonify({"error": "format 只能是 json 或 jsonl。"}), 400

        task_id = submit_task(
            project_info,
            "export",
            {"format": export_format, "output": payload.get("output")},
        )
        return jsonify({"data": {"task_id": task_id}}), 202

    @app.get("/api/tasks")
    def api_tasks():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        return jsonify(
            {
                "data": [
                    {
                        "id": task.id,
                        "task_type": task.task_type,
                        "status": task.status,
                        "payload": task.payload,
                        "result": task.result,
                        "error": task.error,
                        "progress_current": task.progress_current,
                        "progress_total": task.progress_total,
                        "progress_message": task.progress_message,
                        "created_at": task.created_at,
                        "started_at": task.started_at,
                        "finished_at": task.finished_at,
                    }
                    for task in list_tasks(project_info)
                ]
            }
        )

    @app.get("/api/tasks/<int:task_id>")
    def api_task(task_id: int):
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        task = get_task(project_info, task_id)
        if task is None:
            return jsonify({"error": "任务不存在。"}), 404

        return jsonify(
            {
                "data": {
                    "id": task.id,
                    "task_type": task.task_type,
                    "status": task.status,
                    "payload": task.payload,
                    "result": task.result,
                    "error": task.error,
                    "progress_current": task.progress_current,
                    "progress_total": task.progress_total,
                    "progress_message": task.progress_message,
                    "created_at": task.created_at,
                    "started_at": task.started_at,
                    "finished_at": task.finished_at,
                }
            }
        )

    @app.post("/api/tasks/<int:task_id>/cancel")
    def api_cancel_task(task_id: int):
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        task = get_task(project_info, task_id)
        if task is None:
            return jsonify({"error": "任务不存在。"}), 404

        updated_task = cancel_task(project_info, task_id)
        return jsonify(
            {
                "data": {
                    "id": updated_task.id,
                    "task_type": updated_task.task_type,
                    "status": updated_task.status,
                    "payload": updated_task.payload,
                    "result": updated_task.result,
                    "error": updated_task.error,
                    "progress_current": updated_task.progress_current,
                    "progress_total": updated_task.progress_total,
                    "progress_message": updated_task.progress_message,
                    "created_at": updated_task.created_at,
                    "started_at": updated_task.started_at,
                    "finished_at": updated_task.finished_at,
                }
            }
        )

    @app.get("/api/config")
    def api_config():
        project_info = _get_project_from_request(app)
        if project_info is None:
            return jsonify({"status": "missing"}), 404

        model_config = get_model_config(project_info)
        if model_config is None:
            return jsonify({"data": None})

        return jsonify(
            {
                "data": {
                    "provider_id": model_config.provider_id,
                    "endpoint": model_config.endpoint,
                    "model_id": model_config.model_id,
                    "api_key_set": bool(model_config.api_key),
                    "complete": model_config.is_complete,
                }
            }
        )

    @app.post("/api/config")
    def api_set_config():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        allowed_keys = {"endpoint", "api_key", "model_id"}
        updates = {key: value for key, value in payload.items() if key in allowed_keys}
        if not updates:
            return jsonify({"error": "endpoint、api_key 和 model_id 至少需要提供一个。"}), 400

        config_record = set_model_config(project_info, provider_id="default", **updates)
        return jsonify(
            {
                "data": {
                    "provider_id": config_record.provider_id,
                    "endpoint": config_record.endpoint,
                    "model_id": config_record.model_id,
                    "api_key_set": bool(config_record.api_key),
                    "complete": config_record.is_complete,
                }
            }
        )

    @app.post("/api/export")
    def api_export():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        payload = request.get_json(silent=True) or {}
        export_format = payload.get("format", "json")
        if export_format not in {"json", "jsonl"}:
            return jsonify({"error": "format 只能是 json 或 jsonl。"}), 400

        output_path = payload.get("output")
        destination = (
            Path(output_path)
            if output_path
            else project_info.project_dir / "exports" / f"{project_info.name}.{export_format}"
        )

        datasets = list_datasets(project_info)
        if not datasets:
            return jsonify({"error": "未找到训练集数据。"}), 400

        rows = build_export_rows(
            questions=list_questions(project_info),
            chunks=list_chunks(project_info),
            datasets=datasets,
        )
        if not rows:
            return jsonify({"error": "未找到可导出的训练集记录。"}), 400

        if export_format == "json":
            export_json(rows, destination)
        else:
            export_jsonl(rows, destination)

        return jsonify(
            {
                "data": {
                    "format": export_format,
                    "rows": len(rows),
                    "output": str(destination),
                }
            }
        )

    @app.get("/api/export/download")
    def api_export_download():
        project_info, error_response = _require_project(app)
        if error_response is not None:
            return error_response

        export_format = request.args.get("format", "json")
        if export_format not in {"json", "jsonl"}:
            return jsonify({"error": "format 只能是 json 或 jsonl。"}), 400

        datasets = list_datasets(project_info)
        if not datasets:
            return jsonify({"error": "未找到训练集数据。"}), 400

        rows = build_export_rows(
            questions=list_questions(project_info),
            chunks=list_chunks(project_info),
            datasets=datasets,
        )
        if not rows:
            return jsonify({"error": "未找到可导出的训练集记录。"}), 400

        if export_format == "json":
            payload = (
                    "[\n"
                    + ",\n".join(
                [
                    '{\n  "instruction": '
                    + json.dumps(row.instruction, ensure_ascii=False)
                    + ',\n  "input": ""'
                    + ',\n  "output": '
                    + json.dumps(row.output, ensure_ascii=False)
                    + "\n}"
                    for row in rows
                ]
            )
                    + "\n]\n"
            )
            mimetype = "application/json"
        else:
            payload = "".join(
                [
                    json.dumps(
                        {
                            "instruction": row.instruction,
                            "input": row.input,
                            "output": row.output,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                    for row in rows
                ]
            )
            mimetype = "application/x-ndjson"

        buffer = io.BytesIO(payload.encode("utf-8"))
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"{project_info.name}.{export_format}",
            mimetype=mimetype,
        )

    return app


app = create_app()
