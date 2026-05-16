"""Model evaluation primitives for objective eval datasets."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

from .llm_client import ChatMessage, OpenAICompatibleClient
from .project_store import EvalDatasetRecord, EvalModelRecord, ModelConfigRecord


@dataclass(slots=True)
class SingleQuestionEvalResult:
    model_answer: str
    score: float
    is_correct: bool
    judge_response: str
    duration_ms: int
    status: str
    error_message: str


def _to_model_config(model: EvalModelRecord) -> ModelConfigRecord:
    return ModelConfigRecord(
        provider_id=f"eval-model-{model.id}",
        endpoint=model.endpoint,
        api_key=model.api_key,
        model_id=model.model_id,
    )


def _parse_json_or_text(value: str):
    if not value:
        return ""
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def _format_options(options: object) -> str:
    if not isinstance(options, list):
        return str(options or "")
    return "\n".join(f"{chr(65 + index)}. {option}" for index, option in enumerate(options))


def _build_answer_prompt(eval_dataset: EvalDatasetRecord) -> str:
    options = _parse_json_or_text(eval_dataset.options)
    options_text = _format_options(options)
    if eval_dataset.question_type == "true_false":
        return f"""# Role: 判断题回答助手

请回答以下判断题。

## 题目
{eval_dataset.question}

## 回答要求
仅输出 "✅" 或 "❌"。不要添加解释、说明或额外内容。
"""
    if eval_dataset.question_type == "single_choice":
        return f"""# Role: 单选题回答助手

请回答以下单选题。

## 题目
{eval_dataset.question}

## 选项
{options_text}

## 回答要求
仅输出正确选项的字母标识，例如 A、B、C 或 D。不要添加解释、说明或额外内容。
"""
    if eval_dataset.question_type == "multiple_choice":
        return f"""# Role: 多选题回答助手

请回答以下多选题。

## 题目
{eval_dataset.question}

## 选项
{options_text}

## 回答要求
输出所有正确选项的字母标识，使用 JSON 数组格式，例如 ["A", "C"]。不要添加解释、说明或额外内容。
"""
    raise ValueError("模型评测仅支持单选题、多选题和判断题。")


def _extract_letters(answer: object) -> str:
    if isinstance(answer, list):
        raw = "".join(str(item) for item in answer)
    else:
        raw = str(answer or "")
        match = re.search(r"\[[\s\S]*?\]", raw)
        if match:
            try:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, list):
                    raw = "".join(str(item) for item in parsed)
            except json.JSONDecodeError:
                pass
    return "".join(re.findall(r"[A-Za-z]", raw.upper()))


def _normalize_true_false(answer: object) -> str:
    raw = str(answer or "").strip()
    if "✅" in raw:
        return "✅"
    if "❌" in raw:
        return "❌"
    lowered = raw.lower()
    if lowered in {"true", "yes", "正确", "对"}:
        return "✅"
    if lowered in {"false", "no", "错误", "错"}:
        return "❌"
    return raw


def _evaluate_answer(eval_dataset: EvalDatasetRecord, model_answer: str) -> tuple[float, bool, str]:
    correct_answer = _parse_json_or_text(eval_dataset.correct_answer)
    if eval_dataset.question_type == "true_false":
        model_value = _normalize_true_false(model_answer)
        correct_value = _normalize_true_false(correct_answer)
        is_correct = model_value == correct_value and model_value in {"✅", "❌"}
        return (1.0 if is_correct else 0.0, is_correct, "")

    if eval_dataset.question_type == "single_choice":
        model_letters = _extract_letters(model_answer)
        correct_letters = _extract_letters(correct_answer)
        is_correct = bool(model_letters and correct_letters and model_letters[0] == correct_letters[0])
        return (1.0 if is_correct else 0.0, is_correct, "")

    if eval_dataset.question_type == "multiple_choice":
        model_letters = "".join(sorted(set(_extract_letters(model_answer))))
        correct_letters = "".join(sorted(set(_extract_letters(correct_answer))))
        is_correct = bool(model_letters and correct_letters and model_letters == correct_letters)
        return (1.0 if is_correct else 0.0, is_correct, "")

    return 0.0, False, "未知题型"


def evaluate_single_question(eval_dataset: EvalDatasetRecord, model: EvalModelRecord) -> SingleQuestionEvalResult:
    started = time.monotonic()
    try:
        prompt = _build_answer_prompt(eval_dataset)
        client = OpenAICompatibleClient(_to_model_config(model))
        model_answer = client.chat([ChatMessage(role="user", content=prompt)], temperature=0.0).strip()
        score, is_correct, judge_response = _evaluate_answer(eval_dataset, model_answer)
        status = "success"
        error_message = ""
    except Exception as exc:
        model_answer = ""
        score = 0.0
        is_correct = False
        judge_response = ""
        status = "api_error"
        error_message = str(exc)

    duration_ms = int((time.monotonic() - started) * 1000)
    return SingleQuestionEvalResult(
        model_answer=model_answer,
        score=score,
        is_correct=is_correct,
        judge_response=judge_response,
        duration_ms=duration_ms,
        status=status,
        error_message=error_message,
    )
