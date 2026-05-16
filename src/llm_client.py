"""OpenAI-compatible LLM client primitives."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from urllib import error, request

from .project_store import ModelConfigRecord


logger = logging.getLogger(__name__)
MAX_LLM_RETRIES = 3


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
        started = time.monotonic()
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

        max_attempts = MAX_LLM_RETRIES + 1
        for attempt in range(1, max_attempts + 1):
            logger.debug(
                "LLM request attempt=%s/%s endpoint=%s payload=%s",
                attempt,
                max_attempts,
                endpoint,
                json.dumps(payload, ensure_ascii=False, indent=2),
            )
            try:
                with request.urlopen(http_request) as response:
                    response_text = response.read().decode("utf-8")
                    data = json.loads(response_text)
                try:
                    content = data["choices"][0]["message"]["content"]
                except (KeyError, IndexError, TypeError) as exc:
                    raise LlmClientError(
                        "LLM response did not contain a chat completion message."
                    ) from exc
                break
            except error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")
                request_error = LlmClientError(f"LLM request failed with HTTP {exc.code}: {detail}")
                if attempt == max_attempts:
                    logger.exception("LLM request failed with HTTP %s: %s", exc.code, detail)
                    raise request_error from exc
                logger.warning(
                    "LLM request attempt %s/%s failed with HTTP %s: %s",
                    attempt,
                    max_attempts,
                    exc.code,
                    detail,
                    exc_info=True,
                )
            except error.URLError as exc:
                request_error = LlmClientError(f"LLM request failed: {exc.reason}")
                if attempt == max_attempts:
                    logger.exception("LLM request failed: %s", exc.reason)
                    raise request_error from exc
                logger.warning(
                    "LLM request attempt %s/%s failed: %s",
                    attempt,
                    max_attempts,
                    exc.reason,
                    exc_info=True,
                )
            except json.JSONDecodeError as exc:
                request_error = LlmClientError("LLM response was not valid JSON.")
                if attempt == max_attempts:
                    logger.exception("LLM response was not valid JSON.")
                    raise request_error from exc
                logger.warning(
                    "LLM request attempt %s/%s returned invalid JSON.",
                    attempt,
                    max_attempts,
                    exc_info=True,
                )
            except LlmClientError as exc:
                if attempt == max_attempts:
                    logger.exception(str(exc))
                    raise
                logger.warning(
                    "LLM request attempt %s/%s failed: %s",
                    attempt,
                    max_attempts,
                    exc,
                    exc_info=True,
                )
        elapsed_ms = int((time.monotonic() - started) * 1000)
        logger.info("Model %s call succeeded, elapsed=%sms", self.config.model_id, elapsed_ms)
        logger.debug("LLM response payload=%s", json.dumps(data, ensure_ascii=False, indent=2))
        return content
