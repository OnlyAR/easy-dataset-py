"""In-process background task runner for project operations."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from .answer_generator import generate_answer_for_question
from .eval_generator import generate_eval_questions_for_chunk
from .eval_summary import build_eval_summary
from .exporter import build_export_rows, export_json, export_jsonl
from .llm_client import LlmClientError
from .model_evaluator import evaluate_single_question
from .project_store import (
    append_eval_datasets_for_chunk,
    append_questions_for_chunk,
    ProjectInfo,
    create_task,
    get_model_config,
    get_eval_model,
    get_eval_question_bank,
    get_task,
    import_file_into_project,
    list_datasets,
    list_chunks,
    list_eval_datasets_for_bank,
    list_imported_files,
    list_questions,
    list_model_eval_results,
    merge_task_result,
    replace_answer_for_question,
    replace_chunks,
    replace_eval_datasets_for_chunk,
    replace_questions_for_chunk,
    save_model_eval_result,
    update_task_status,
)
from .question_generator import generate_questions_for_chunk
from .text_splitter import split_imported_file


_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="easydataset-task")


def _timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def submit_task(project: ProjectInfo, task_type: str, payload: dict[str, object]) -> int:
    task = create_task(project, task_type, payload)
    _EXECUTOR.submit(_run_task, project, task.id)
    return task.id


def _run_task(project: ProjectInfo, task_id: int) -> None:
    task = get_task(project, task_id)
    if task is None:
        return

    update_task_status(project, task_id, status="running", started_at=_timestamp(), progress_message="Task started")
    payload = json.loads(task.payload) if task.payload else {}

    try:
        if task.task_type == "import":
            result = _run_import(project, task_id, payload)
        elif task.task_type == "split":
            result = _run_split(project, task_id, payload)
        elif task.task_type == "generate-questions":
            result = _run_generate_questions(project, task_id, payload)
        elif task.task_type == "generate-answers":
            result = _run_generate_answers(project, task_id, payload)
        elif task.task_type == "generate-eval-datasets":
            result = _run_generate_eval_datasets(project, task_id, payload)
        elif task.task_type == "model-evaluation":
            result = _run_model_evaluation(project, task_id, payload)
        elif task.task_type == "model-evaluation-summary":
            result = _run_model_evaluation_summary(project, task_id, payload)
        elif task.task_type == "export":
            result = _run_export(project, task_id, payload)
        else:
            raise ValueError(f"Unsupported task type: {task.task_type}")

        update_task_status(
            project,
            task_id,
            status="completed",
            result=result,
            progress_message="Task completed",
            finished_at=_timestamp(),
        )
    except Exception as exc:
        current = get_task(project, task_id)
        if current is not None and current.status == "cancelled":
            return
        update_task_status(
            project,
            task_id,
            status="failed",
            error=str(exc),
            progress_message=str(exc),
            finished_at=_timestamp(),
        )


def _require_complete_model_config(project: ProjectInfo):
    model_config = get_model_config(project)
    if model_config is None or not model_config.is_complete:
        raise ValueError("LLM provider is not fully configured.")
    return model_config


def _check_cancelled(project: ProjectInfo, task_id: int) -> None:
    task = get_task(project, task_id)
    if task is not None and task.status == "cancelled":
        raise ValueError("Task cancelled")


def _question_exists(project: ProjectInfo, question_id: int) -> bool:
    return any(question.id == question_id for question in list_questions(project))


def _run_split(project: ProjectInfo, task_id: int, payload: dict[str, object]) -> dict[str, object]:
    strategy = str(payload.get("strategy", "recursive"))
    chunk_size = int(payload.get("chunk_size", 1500))
    chunk_overlap = int(payload.get("chunk_overlap", 200))
    imported_files = list_imported_files(project)
    if not imported_files:
        raise ValueError("No imported files were found.")

    requested_file_ids = payload.get("file_ids")
    if requested_file_ids:
        file_ids = {int(file_id) for file_id in requested_file_ids}
        imported_files = [item for item in imported_files if item.id in file_ids]
        if not imported_files:
            raise ValueError("No matching imported files were found.")

    total_files = len(imported_files)
    total_chunks = 0
    update_task_status(project, task_id, status="running", progress_total=total_files, progress_message="Splitting files")
    for index, imported_file in enumerate(imported_files, start=1):
        _check_cancelled(project, task_id)
        chunks = split_imported_file(
            imported_file,
            strategy=strategy,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        total_chunks += replace_chunks(project, imported_file.id, strategy, chunks)
        update_task_status(
            project,
            task_id,
            status="running",
            progress_current=index,
            progress_total=total_files,
            progress_message=f"Processed file {index}/{total_files}",
        )
    return {"files": total_files, "chunks": total_chunks, "strategy": strategy}


def _run_import(project: ProjectInfo, task_id: int, payload: dict[str, object]) -> dict[str, object]:
    source_path = payload.get("source_path")
    if not source_path:
        raise ValueError("source_path is required.")

    _check_cancelled(project, task_id)
    update_task_status(project, task_id, status="running", progress_total=1, progress_message="Importing file")
    imported_file = import_file_into_project(project, Path(str(source_path)))
    update_task_status(
        project,
        task_id,
        status="running",
        progress_current=1,
        progress_total=1,
        progress_message="Import complete",
    )
    return {
        "id": imported_file.id,
        "original_name": imported_file.original_name,
        "format": imported_file.format,
        "stored_path": str(imported_file.stored_path),
    }


def _run_generate_questions(project: ProjectInfo, task_id: int, payload: dict[str, object]) -> dict[str, object]:
    model_config = _require_complete_model_config(project)
    count = int(payload.get("count", 3))
    language = str(payload.get("language", "en"))
    chunks = list_chunks(project)
    if not chunks:
        raise ValueError("No chunks were found.")

    requested_chunk_ids = payload.get("chunk_ids")
    if requested_chunk_ids:
        chunk_ids = {int(chunk_id) for chunk_id in requested_chunk_ids}
        chunks = [item for item in chunks if item.id in chunk_ids]
        if not chunks:
            raise ValueError("No matching chunks were found.")

    total_questions = 0
    total_chunks = len(chunks)
    update_task_status(project, task_id, status="running", progress_total=total_chunks, progress_message="Generating questions")
    for index, chunk in enumerate(chunks, start=1):
        _check_cancelled(project, task_id)
        result = generate_questions_for_chunk(chunk, model_config, question_count=count, language=language)
        total_questions += append_questions_for_chunk(project, chunk.id, result.questions)
        update_task_status(
            project,
            task_id,
            status="running",
            progress_current=index,
            progress_total=total_chunks,
            progress_message=f"Processed chunk {index}/{total_chunks}",
        )

    return {"chunks": total_chunks, "questions": total_questions}


def _run_generate_answers(project: ProjectInfo, task_id: int, payload: dict[str, object]) -> dict[str, object]:
    model_config = _require_complete_model_config(project)
    language = str(payload.get("language", "en"))
    chunks_by_id = {chunk.id: chunk for chunk in list_chunks(project)}
    question_rows = list_questions(project)
    if not question_rows:
        raise ValueError("No questions were found.")

    requested_question_ids = payload.get("question_ids")
    if requested_question_ids:
        question_ids = {int(question_id) for question_id in requested_question_ids}
        question_rows = [item for item in question_rows if item.id in question_ids]
        if not question_rows:
            return {"questions": 0, "answers": 0, "skipped": len(question_ids)}

    total_answers = 0
    skipped_questions = 0
    total_questions = len(question_rows)
    update_task_status(project, task_id, status="running", progress_total=total_questions, progress_message="Generating answers")
    for index, question in enumerate(question_rows, start=1):
        _check_cancelled(project, task_id)
        if not _question_exists(project, question.id):
            skipped_questions += 1
            update_task_status(
                project,
                task_id,
                status="running",
                progress_current=index,
                progress_total=total_questions,
                progress_message=f"Skipped deleted question {index}/{total_questions}",
            )
            continue
        chunk = chunks_by_id.get(question.chunk_id)
        if chunk is None:
            raise ValueError(f"Chunk not found for question {question.id}.")
        result = generate_answer_for_question(question, chunk, model_config, language=language)
        if not _question_exists(project, question.id):
            skipped_questions += 1
            update_task_status(
                project,
                task_id,
                status="running",
                progress_current=index,
                progress_total=total_questions,
                progress_message=f"Skipped deleted question {index}/{total_questions}",
            )
            continue
        replace_answer_for_question(project, question.id, result.answer)
        total_answers += 1
        update_task_status(
            project,
            task_id,
            status="running",
            progress_current=index,
            progress_total=total_questions,
            progress_message=f"Processed question {index}/{total_questions}",
        )

    return {"questions": total_questions, "answers": total_answers, "skipped": skipped_questions}


def _run_model_evaluation(project: ProjectInfo, task_id: int, payload: dict[str, object]) -> dict[str, object]:
    model_id = int(payload.get("model_id", 0))
    bank_id = int(payload.get("bank_id", 0))
    model = get_eval_model(project, model_id)
    if model is None or not model.is_complete:
        raise ValueError("评测模型不存在或配置不完整。")
    bank = get_eval_question_bank(project, bank_id)
    if bank is None:
        raise ValueError("题库不存在。")

    eval_datasets = list_eval_datasets_for_bank(project, bank_id)
    if not eval_datasets:
        raise ValueError("题库中没有题目。")

    total_questions = len(eval_datasets)
    correct_questions = 0
    total_score = 0.0
    by_type: dict[str, dict[str, int]] = {
        "single_choice": {"total": 0, "correct": 0},
        "multiple_choice": {"total": 0, "correct": 0},
        "true_false": {"total": 0, "correct": 0},
    }
    update_task_status(
        project,
        task_id,
        status="running",
        progress_total=total_questions,
        progress_message="Evaluating model",
    )
    for index, eval_dataset in enumerate(eval_datasets, start=1):
        _check_cancelled(project, task_id)
        result = evaluate_single_question(eval_dataset, model)
        save_model_eval_result(
            project,
            task_id,
            eval_dataset.id,
            model_answer=result.model_answer,
            score=result.score,
            is_correct=result.is_correct,
            judge_response=result.judge_response,
            duration_ms=result.duration_ms,
            status=result.status,
            error_message=result.error_message,
        )
        type_summary = by_type.setdefault(eval_dataset.question_type, {"total": 0, "correct": 0})
        type_summary["total"] += 1
        if result.is_correct:
            correct_questions += 1
            type_summary["correct"] += 1
        total_score += result.score
        update_task_status(
            project,
            task_id,
            status="running",
            progress_current=index,
            progress_total=total_questions,
            progress_message=f"Evaluated question {index}/{total_questions}",
        )

    final_score = round((total_score / total_questions) * 100, 2) if total_questions else 0
    return {
        "model_id": model.id,
        "model_name": model.name,
        "bank_id": bank.id,
        "bank_name": bank.name,
        "score": final_score,
        "total_questions": total_questions,
        "correct_questions": correct_questions,
        "by_type": by_type,
    }


def _run_model_evaluation_summary(project: ProjectInfo, task_id: int, payload: dict[str, object]) -> dict[str, object]:
    model_config = _require_complete_model_config(project)
    target_task_id = int(payload.get("target_task_id", 0))
    target_task = get_task(project, target_task_id)
    if target_task is None or target_task.task_type != "model-evaluation":
        raise ValueError("模型评测任务不存在。")
    if target_task.status != "completed":
        raise ValueError("只能为已完成的模型评测任务生成总结。")

    target_payload = json.loads(target_task.payload) if target_task.payload else {}
    model = get_eval_model(project, int(target_payload.get("model_id", 0))) if target_payload.get("model_id") else None
    bank_id = int(target_payload.get("bank_id", 0))
    bank = get_eval_question_bank(project, bank_id) if bank_id else None
    if model is None or bank is None:
        raise ValueError("评测任务关联的模型或题库不存在。")

    eval_datasets = list_eval_datasets_for_bank(project, bank_id)
    eval_results = list_model_eval_results(project, target_task_id)
    if not eval_datasets or not eval_results:
        raise ValueError("评测任务没有可总结的答题结果。")

    update_task_status(
        project,
        task_id,
        status="running",
        progress_current=0,
        progress_total=1,
        progress_message="Generating evaluation summary",
    )
    _check_cancelled(project, task_id)
    summary = build_eval_summary(
        target_task,
        model_name=model.name,
        bank_name=bank.name,
        eval_datasets=eval_datasets,
        eval_results=eval_results,
        model_config=model_config,
    )
    generated_at = _timestamp()
    merge_task_result(
        project,
        target_task_id,
        {
            "summary": summary,
            "summary_generated_at": generated_at,
            "summary_task_id": task_id,
        },
    )
    update_task_status(
        project,
        task_id,
        status="running",
        progress_current=1,
        progress_total=1,
        progress_message="Summary generated",
    )
    return {"target_task_id": target_task_id, "summary": summary, "generated_at": generated_at}


def _run_generate_eval_datasets(project: ProjectInfo, task_id: int, payload: dict[str, object]) -> dict[str, object]:
    model_config = _require_complete_model_config(project)
    language = str(payload.get("language", "zh"))
    question_type = str(payload.get("question_type", "")).strip() or None
    count = int(payload.get("count", 3))
    chunks = list_chunks(project)
    if not chunks:
        raise ValueError("No chunks were found.")

    requested_chunk_ids = payload.get("chunk_ids")
    if requested_chunk_ids:
        chunk_ids = {int(chunk_id) for chunk_id in requested_chunk_ids}
        chunks = [item for item in chunks if item.id in chunk_ids]
        if not chunks:
            raise ValueError("No matching chunks were found.")

    total_questions = 0
    total_chunks = len(chunks)
    update_task_status(project, task_id, status="running", progress_total=total_chunks, progress_message="Generating eval datasets")
    for index, chunk in enumerate(chunks, start=1):
        _check_cancelled(project, task_id)
        result = generate_eval_questions_for_chunk(
            chunk,
            model_config,
            language=language,
            question_type=question_type,
            count=count,
        )
        total_questions += append_eval_datasets_for_chunk(
            project,
            chunk.id,
            [
                {
                    "question_type": item.question_type,
                    "question": item.question,
                    "options": item.options,
                    "correct_answer": item.correct_answer,
                    "tags": item.tags,
                    "note": item.note,
                }
                for item in result.questions
            ],
        )
        update_task_status(
            project,
            task_id,
            status="running",
            progress_current=index,
            progress_total=total_chunks,
            progress_message=f"Processed chunk {index}/{total_chunks}",
        )

    return {"chunks": total_chunks, "eval_datasets": total_questions}


def _run_export(project: ProjectInfo, task_id: int, payload: dict[str, object]) -> dict[str, object]:
    export_format = str(payload.get("format", "json"))
    output_path = payload.get("output")
    destination = (
        Path(str(output_path))
        if output_path
        else project.project_dir / "exports" / f"{project.name}.{export_format}"
    )
    datasets = list_datasets(project)
    if not datasets:
        raise ValueError("No datasets were found.")
    rows = build_export_rows(
        questions=list_questions(project),
        chunks=list_chunks(project),
        datasets=datasets,
    )
    if not rows:
        raise ValueError("No exportable dataset rows were found.")

    _check_cancelled(project, task_id)
    update_task_status(project, task_id, status="running", progress_total=1, progress_message="Exporting dataset")
    if export_format == "json":
        export_json(rows, destination)
    elif export_format == "jsonl":
        export_jsonl(rows, destination)
    else:
        raise ValueError(f"Unsupported export format: {export_format}")
    update_task_status(project, task_id, status="running", progress_current=1, progress_total=1, progress_message="Export complete")
    return {"format": export_format, "rows": len(rows), "output": str(destination)}
