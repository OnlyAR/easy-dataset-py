"""Question generation workflow built on top of the LLM client."""

from __future__ import annotations

from dataclasses import dataclass
import json

from .llm_client import ChatMessage, LlmClientError, OpenAICompatibleClient
from .prompts import build_question_user_prompt, get_question_system_prompt, normalize_generation_language
from .project_store import ChunkRecord, ModelConfigRecord


@dataclass(slots=True)
class QuestionGenerationResult:
    chunk_id: int
    questions: list[str]


def generate_questions_for_chunk(
    chunk: ChunkRecord,
    config: ModelConfigRecord,
    question_count: int = 3,
    language: str = "en",
) -> QuestionGenerationResult:
    normalized_language = normalize_generation_language(language)
    client = OpenAICompatibleClient(config)
    raw_response = client.chat(
        [
            ChatMessage(role="system", content=get_question_system_prompt(normalized_language)),
            ChatMessage(
                role="user",
                content=build_question_user_prompt(
                    chunk.content,
                    question_count=question_count,
                    language=normalized_language,
                ),
            ),
        ]
    )
    questions = _parse_questions(raw_response)
    if not questions:
        raise LlmClientError("LLM response did not contain any usable questions.")
    return QuestionGenerationResult(chunk_id=chunk.id, questions=questions[:question_count])


def _parse_questions(raw_response: str) -> list[str]:
    normalized_response = _extract_json_payload(raw_response)
    try:
        payload = json.loads(normalized_response)
    except json.JSONDecodeError as exc:
        raise LlmClientError("LLM response did not contain valid JSON questions.") from exc

    if isinstance(payload, dict):
        payload = payload.get("questions")

    if not isinstance(payload, list):
        raise LlmClientError("LLM response did not contain a JSON array of questions.")

    questions = [item.strip() for item in payload if isinstance(item, str) and item.strip()]
    return questions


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
    object_start = normalized.find("{")
    start_positions = [position for position in (array_start, object_start) if position != -1]
    if start_positions:
        normalized = normalized[min(start_positions) :].strip()
    return normalized
