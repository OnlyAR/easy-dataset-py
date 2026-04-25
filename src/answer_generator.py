"""Answer generation workflow built on top of the LLM client."""

from __future__ import annotations

import json
from dataclasses import dataclass

from .llm_client import ChatMessage, LlmClientError, OpenAICompatibleClient
from .project_store import ChunkRecord, ModelConfigRecord, QuestionRecord
from .prompts import build_answer_user_prompt, get_answer_system_prompt, normalize_generation_language


@dataclass(slots=True)
class AnswerGenerationResult:
    question_id: int
    answer: str


def generate_answer_for_question(
        question: QuestionRecord,
        chunk: ChunkRecord,
        config: ModelConfigRecord,
        language: str = "en",
) -> AnswerGenerationResult:
    normalized_language = normalize_generation_language(language)
    client = OpenAICompatibleClient(config)
    raw_response = client.chat(
        [
            ChatMessage(role="system", content=get_answer_system_prompt(normalized_language)),
            ChatMessage(
                role="user",
                content=build_answer_user_prompt(
                    chunk.content,
                    question.content,
                    language=normalized_language,
                ),
            ),
        ]
    )
    answer = _parse_answer(raw_response)
    return AnswerGenerationResult(question_id=question.id, answer=answer)


def _parse_answer(raw_response: str) -> str:
    normalized_response = _extract_json_payload(raw_response)
    try:
        payload = json.loads(normalized_response)
    except json.JSONDecodeError as exc:
        raise LlmClientError("LLM response did not contain valid JSON answer data.") from exc

    if isinstance(payload, dict):
        answer = payload.get("answer")
    elif isinstance(payload, str):
        answer = payload
    else:
        answer = None

    if not isinstance(answer, str) or not answer.strip():
        raise LlmClientError("LLM response did not contain a usable answer field.")
    return answer.strip()


def _extract_json_payload(raw_response: str) -> str:
    normalized = raw_response.strip()
    if normalized.startswith("```"):
        lines = normalized.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        normalized = "\n".join(lines).strip()

    object_start = normalized.find("{")
    string_start = normalized.find('"')
    start_positions = [position for position in (object_start, string_start) if position != -1]
    if start_positions:
        normalized = normalized[min(start_positions):].strip()
    return normalized
