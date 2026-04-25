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
    delete_chunks,
    delete_eval_datasets,
    delete_imported_files,
    delete_questions,
    find_project_root,
    get_model_config,
    import_file_into_project,
    init_project,
    list_chunks,
    list_datasets,
    list_eval_datasets,
    list_imported_files,
    list_questions,
    load_project,
    replace_answer_for_question,
    replace_chunks,
    set_model_config,
)
from .project_store import get_task, list_tasks
from .question_generator import generate_questions_for_chunk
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
}


def create_app() -> Flask:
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
