"""Evaluation dataset generation workflow."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math

from .eval_prompts import build_eval_user_prompt, get_eval_system_prompt
from .llm_client import ChatMessage, LlmClientError, OpenAICompatibleClient
from .prompts import normalize_generation_language
from .project_store import ChunkRecord, ModelConfigRecord


DEFAULT_EVAL_QUESTION_GENERATION_LENGTH = 240
DEFAULT_EVAL_TYPE_RATIOS = {
    "true_false": 0,
    "single_choice": 1,
    "multiple_choice": 0,
    "short_answer": 0,
    "open_ended": 0,
}


@dataclass(slots=True)
class EvalQuestionItem:
    question: str
    question_type: str
    options: list[str]
    correct_answer: str
    tags: str = ""
    note: str = ""


@dataclass(slots=True)
class EvalGenerationResult:
    chunk_id: int
    questions: list[EvalQuestionItem]
    breakdown: dict[str, int]


def calculate_eval_question_counts(
    text_length: int,
    question_generation_length: int = DEFAULT_EVAL_QUESTION_GENERATION_LENGTH,
    ratios: dict[str, int] | None = None,
) -> dict[str, int]:
    if text_length <= 0:
        return {}

    normalized_ratios = {**DEFAULT_EVAL_TYPE_RATIOS, **(ratios or {})}
    active_types = [question_type for question_type, ratio in normalized_ratios.items() if ratio > 0]
    if not active_types:
        return {}

    total_questions = max(1, math.floor(text_length / max(1, question_generation_length)))
    total_ratio = sum(normalized_ratios[question_type] for question_type in active_types)
    raw_allocations = {
        question_type: total_questions * normalized_ratios[question_type] / total_ratio
        for question_type in active_types
    }
    counts = {question_type: math.floor(raw_count) for question_type, raw_count in raw_allocations.items()}
    assigned = sum(counts.values())
    if assigned < total_questions:
        remainders = sorted(
            active_types,
            key=lambda question_type: (
                raw_allocations[question_type] - counts[question_type],
                normalized_ratios[question_type],
            ),
            reverse=True,
        )
        for question_type in remainders[: total_questions - assigned]:
            counts[question_type] += 1

    return {question_type: count for question_type, count in counts.items() if count > 0}


def generate_eval_questions_for_chunk(
    chunk: ChunkRecord,
    config: ModelConfigRecord,
    *,
    language: str = "zh",
    question_type: str | None = None,
    count: int | None = None,
    question_generation_length: int = DEFAULT_EVAL_QUESTION_GENERATION_LENGTH,
    question_type_ratios: dict[str, int] | None = None,
) -> EvalGenerationResult:
    normalized_language = normalize_generation_language(language)
    client = OpenAICompatibleClient(config)
    if question_type is not None:
        normalized_question_type = str(question_type).strip()
        if normalized_question_type not in DEFAULT_EVAL_TYPE_RATIOS:
            raise ValueError(f"Unsupported eval question type: {question_type}")
        normalized_count = int(count or 0)
        if normalized_count <= 0:
            raise ValueError("Eval question count must be greater than 0.")
        question_counts = {normalized_question_type: normalized_count}
    else:
        question_counts = calculate_eval_question_counts(
            len(chunk.content),
            question_generation_length=question_generation_length,
            ratios=question_type_ratios,
        )
    if not question_counts:
        return EvalGenerationResult(chunk_id=chunk.id, questions=[], breakdown={})

    all_questions: list[EvalQuestionItem] = []
    for question_type, count in question_counts.items():
        raw_response = client.chat(
            [
                ChatMessage(role="system", content=get_eval_system_prompt(normalized_language)),
                ChatMessage(
                    role="user",
                    content=build_eval_user_prompt(
                        chunk.content,
                        question_type=question_type,
                        count=count,
                        language=normalized_language,
                    ),
                ),
            ]
        )
        items = _parse_eval_questions(raw_response, question_type)
        all_questions.extend(items[:count])

    return EvalGenerationResult(chunk_id=chunk.id, questions=all_questions, breakdown=question_counts)


def _parse_eval_questions(raw_response: str, question_type: str) -> list[EvalQuestionItem]:
    normalized_response = _extract_json_payload(raw_response)
    try:
        payload = json.loads(normalized_response)
    except json.JSONDecodeError as exc:
        raise LlmClientError("LLM response did not contain valid JSON eval questions.") from exc

    if not isinstance(payload, list):
        raise LlmClientError("LLM response did not contain a JSON array of eval questions.")

    items: list[EvalQuestionItem] = []
    for entry in payload:
        if not isinstance(entry, dict):
            continue
        question = str(entry.get("question", "")).strip()
        if not question:
            continue
        options = entry.get("options", [])
        if not isinstance(options, list):
            options = []
        normalized_options = [str(option).strip() for option in options if str(option).strip()]
        correct_answer_value = entry.get("correctAnswer", "")
        if isinstance(correct_answer_value, list):
            normalized_correct_answer = json.dumps([str(item).strip() for item in correct_answer_value], ensure_ascii=False)
        else:
            normalized_correct_answer = str(correct_answer_value).strip()
        if not normalized_correct_answer:
            continue
        items.append(
            EvalQuestionItem(
                question=question,
                question_type=question_type,
                options=normalized_options,
                correct_answer=normalized_correct_answer,
                tags=str(entry.get("tags", "")).strip(),
                note=str(entry.get("note", "")).strip(),
            )
        )

    if not items:
        raise LlmClientError("LLM response did not contain any usable eval questions.")
    return items


def _extract_json_payload(raw_response: str) -> str:
    normalized = raw_response.strip()
    if normalized.startswith("```"):
        lines = normalized.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        normalized = "\n".join(lines).strip()

    array_start = normalized.find("[")
    if array_start != -1:
        normalized = normalized[array_start:].strip()
    return normalized
