"""Логика обработки одной строки контент-пайплайна."""

from __future__ import annotations

from typing import Optional

from app.config.settings import Settings, SheetConfig
from app.logging import get_logger
from app.services import (
    GoogleDocsError,
    GoogleDocsRepository,
    PromptSet,
    ResponseGenerationError,
    ResponsesClient,
    is_moderator_approved,
)
from app.services.google_sheets import SheetRow

logger = get_logger(__name__)


class ProcessingError(RuntimeError):
    """Ошибка во время обработки строки."""


def _parse_iteration(raw_value: Optional[str]) -> int:
    try:
        return int(raw_value) if raw_value is not None and raw_value != "" else 0
    except (TypeError, ValueError):
        return 0


def process_row(
    row: SheetRow,
    sheet_cfg: SheetConfig,
    responses_client: ResponsesClient,
    prompt_set: PromptSet,
    docs_repository: GoogleDocsRepository,
    settings: Settings,
) -> str:
    """Полностью обработать строку: текст, модерация и создание Google Doc."""
    if not row.title:
        raise ProcessingError("Столбец Title пустой, невозможно начать обработку")

    keywords = row.keywords.strip()
    iteration = _parse_iteration(row.values.get("Iteration"))
    row.update({"Iteration": str(iteration)})

    logger.info(
        "Старт обработки строки %s на вкладке %s", row.row_index, sheet_cfg.tab
    )

    writer_prompt = prompt_set.render_writer(title=row.title, keywords=keywords)
    try:
        draft = responses_client.generate(
            system_prompt=writer_prompt["system"],
            user_prompt=writer_prompt["user"],
        )
    except ResponseGenerationError as error:
        raise ProcessingError(f"Ошибка генерации статьи: {error}") from error

    row.update({"Content": draft})

    moderator_note = ""
    approved = False

    while True:
        moderator_prompt = prompt_set.render_moderator(
            title=row.title,
            keywords=keywords,
            content=draft,
        )
        try:
            moderator_reply = responses_client.generate(
                system_prompt=moderator_prompt["system"],
                user_prompt=moderator_prompt["user"],
            )
        except ResponseGenerationError as error:
            raise ProcessingError(f"Ошибка модератора: {error}") from error

        moderator_note = moderator_reply
        row.update({"Moderator Note": moderator_note})

        if is_moderator_approved(moderator_reply):
            approved = True
            break

        iteration += 1
        row.update({"Iteration": str(iteration)})
        if iteration >= settings.max_revisions:
            logger.warning(
                "Достигнут лимит итераций (%s) для строки %s",
                settings.max_revisions,
                row.row_index,
            )
            break

        revision_prompt = prompt_set.render_revision(
            title=row.title,
            keywords=keywords,
            draft=draft,
            feedback=moderator_reply,
        )
        try:
            draft = responses_client.generate(
                system_prompt=revision_prompt["system"],
                user_prompt=revision_prompt["user"],
            )
        except ResponseGenerationError as error:
            raise ProcessingError(f"Ошибка доработки статьи: {error}") from error

        row.update({"Content": draft})

    try:
        document_link = docs_repository.create_document(title=row.title, content=draft)
    except GoogleDocsError as error:
        raise ProcessingError(f"Ошибка создания Google Doc: {error}") from error

    status_value = "Written" if approved else "Written (not moderated)"
    row.update(
        {
            "Content": draft,
            "Post Link": document_link,
            "Status": status_value,
            "Iteration": str(iteration),
            "Moderator Note": moderator_note,
        }
    )

    logger.info(
        "Строка %s обработана, статус: %s", row.row_index, status_value
    )
    return status_value
