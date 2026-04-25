"""OpenAI-compatible LLM client primitives."""

from __future__ import annotations

import json
from dataclasses import dataclass
from urllib import error, request

from .project_store import ModelConfigRecord


@dataclass(slots=True)
class ChatMessage:
    role: str
    content: str


class LlmClientError(RuntimeError):
    """Raised when the upstream LLM provider returns an invalid response."""


class OpenAICompatibleClient:
    def __init__(self, config: ModelConfigRecord) -> None:
        self.config = config

    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> str:
        payload = {
            "model": self.config.model_id,
            "messages": [{"role": message.role, "content": message.content} for message in messages],
            "temperature": temperature,
        }
        body = json.dumps(payload).encode("utf-8")
        endpoint = self.config.endpoint.rstrip("/") + "/chat/completions"
        headers = {
            "Content-Type": "application/json",
        }
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        http_request = request.Request(
            endpoint,
            data=body,
            headers=headers,
            method="POST",
        )

        try:
            with request.urlopen(http_request) as response:
                data = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise LlmClientError(f"LLM request failed with HTTP {exc.code}: {detail}") from exc
        except error.URLError as exc:
            raise LlmClientError(f"LLM request failed: {exc.reason}") from exc

        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmClientError("LLM response did not contain a chat completion message.") from exc
