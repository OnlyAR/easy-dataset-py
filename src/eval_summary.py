"""LLM-powered summaries for model evaluation tasks."""

from __future__ import annotations

import json

from .llm_client import ChatMessage, OpenAICompatibleClient
from .project_store import EvalDatasetRecord, ModelConfigRecord, ModelEvalResultRecord, TaskRecord


QUESTION_TYPE_LABELS = {
    "single_choice": "单选题",
    "multiple_choice": "多选题",
    "true_false": "判断题",
    "short_answer": "简答题",
    "open_ended": "开放题",
}


def _parse_json_or_text(value: str):
    if not value:
        return ""
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def build_eval_summary(
    task: TaskRecord,
    model_name: str,
    bank_name: str,
    eval_datasets: list[EvalDatasetRecord],
    eval_results: list[ModelEvalResultRecord],
    model_config: ModelConfigRecord,
) -> str:
    """Generate a concise Chinese summary for a completed model evaluation task."""

    result_by_question_id = {item.eval_dataset_id: item for item in eval_results}
    question_type_counts: dict[str, int] = {}
    correct_by_type: dict[str, int] = {}
    rows = []
    correct_count = 0
    total_score = 0.0

    for dataset in eval_datasets:
        result = result_by_question_id.get(dataset.id)
        is_correct = bool(result and result.is_correct)
        question_type_counts[dataset.question_type] = question_type_counts.get(dataset.question_type, 0) + 1
        if is_correct:
            correct_count += 1
            correct_by_type[dataset.question_type] = correct_by_type.get(dataset.question_type, 0) + 1
        if result:
            total_score += result.score
        rows.append(
            {
                "id": dataset.id,
                "type": QUESTION_TYPE_LABELS.get(dataset.question_type, dataset.question_type),
                "question": dataset.question,
                "options": _parse_json_or_text(dataset.options),
                "correct_answer": _parse_json_or_text(dataset.correct_answer),
                "model_answer": result.model_answer if result else "",
                "is_correct": is_correct,
                "score": result.score if result else 0,
                "status": result.status if result else "pending",
                "error": result.error_message if result else "",
            }
        )

    total_questions = len(eval_datasets)
    average_score = round((total_score / total_questions) * 100, 2) if total_questions else 0
    type_summary = [
        {
            "type": QUESTION_TYPE_LABELS.get(question_type, question_type),
            "total": total,
            "correct": correct_by_type.get(question_type, 0),
        }
        for question_type, total in sorted(question_type_counts.items())
    ]
    max_result_rows = 80
    summary_context = {
        "task_id": task.id,
        "model_name": model_name,
        "question_bank": bank_name,
        "total_questions": total_questions,
        "correct_questions": correct_count,
        "score": average_score,
        "question_types": type_summary,
        "included_results": rows[:max_result_rows],
        "omitted_result_count": max(0, len(rows) - max_result_rows),
    }

    system_prompt = (
        "你是严谨的模型评测分析师。请只根据用户提供的评测数据写中文总结，"
        "不要编造题目来源、业务背景或未出现的能力表现。"
    )
    user_prompt = (
        "请根据下面的模型评测任务数据生成一份 Markdown 总结。\n"
        "必须包含以下小节：\n"
        "1. 题目主题：从题干归纳主要主题，无法判断时说明主题较分散。\n"
        "2. 题目类型总体介绍：概括题型分布。\n"
        "3. 答题情况分析总结：结合正确率、错误题和得分说明表现。\n"
        "4. 模型能力总结：总结模型优势、短板和后续改进建议。\n"
        "不要输出任务创建时间、开始时间、结束时间或运行耗时。\n"
        "语气客观，篇幅控制在 600 字以内。\n\n"
        f"评测数据 JSON：\n{json.dumps(summary_context, ensure_ascii=False, indent=2)}"
    )
    client = OpenAICompatibleClient(model_config)
    return client.chat(
        [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=user_prompt),
        ],
        temperature=0.2,
    ).strip()
