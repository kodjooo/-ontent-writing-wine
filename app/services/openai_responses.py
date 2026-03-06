"""Функции и клиент для работы с OpenAI Responses API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from openai import OpenAI

try:
    from openai import OpenAIError
except ImportError:  # pragma: no cover - fallback для совместимости версий
    OpenAIError = Exception  # type: ignore

from app.logging import get_logger
from app.utils.retry import create_retrying

logger = get_logger(__name__)

APPROVAL_RESPONSES = {"ok", "ок", "okay", "хорошо"}


class ResponseGenerationError(RuntimeError):
    """Ошибка при взаимодействии с Responses API."""


@dataclass
class ResponsesConfig:
    """Параметры клиента Responses API."""

    api_key: str
    model: str
    org_id: Optional[str] = None
    project_id: Optional[str] = None
    retry_attempts: int = 3
    retry_base_delay: float = 1.0
    retry_max_delay: float = 10.0


class ResponsesClient:
    """Высокоуровневый клиент для вызовов Responses API."""

    def __init__(self, config: ResponsesConfig) -> None:
        self._config = config
        self._client = OpenAI(
            api_key=config.api_key,
            organization=config.org_id,
            project=config.project_id,
        )
        self._retryer = create_retrying(
            name="responses",
            logger=logger,
            exceptions=(OpenAIError, ResponseGenerationError),
            attempts=config.retry_attempts,
            base_delay=config.retry_base_delay,
            max_delay=config.retry_max_delay,
        )

    def generate(self, *, system_prompt: str, user_prompt: str) -> str:
        """Отправить системный и пользовательский промты и вернуть текст ответа."""

        def _call() -> str:
            response = self._client.responses.create(
                model=self._config.model,
                input=[
                    {
                        "role": "system",
                        "content": [
                            {
                                "type": "input_text",
                                "text": system_prompt,
                            }
                        ],
                    },
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_text",
                                "text": user_prompt,
                            }
                        ],
                    },
                ],
            )
            text = getattr(response, "output_text", "") or ""
            if text.strip():
                return text.strip()
            raise ResponseGenerationError("Responses API не вернул текстовый ответ")

        try:
            return self._retryer(_call)
        except (OpenAIError, ResponseGenerationError) as error:  # type: ignore[arg-type]
            raise ResponseGenerationError("Не удалось получить ответ от OpenAI") from error


def normalize_moderator_reply(reply: str) -> str:
    """Привести ответ модератора к канонической форме."""
    return reply.strip().lower()


def is_moderator_approved(reply: str) -> bool:
    """Проверить, является ли ответ модератора подтверждением."""
    normalized = normalize_moderator_reply(reply)
    return normalized in APPROVAL_RESPONSES
