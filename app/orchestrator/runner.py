"""Каркас оркестратора обработки строк."""

from __future__ import annotations

from typing import Dict

from gspread.exceptions import GSpreadException
from googleapiclient.errors import HttpError

from app.config import Settings
from app.logging import get_logger
from app.orchestrator.processor import ProcessingError, process_row
from app.services import (
    PromptRepositoryError,
    PromptSet,
    ResponsesClient,
    ResponsesConfig,
    create_google_docs_repository,
    create_sheets_repository,
)

logger = get_logger(__name__)


def _init_responses(settings: Settings) -> ResponsesClient:
    config = ResponsesConfig(
        api_key=settings.openai_api_key,
        model=settings.openai_model,
        org_id=settings.openai_org_id,
        project_id=settings.openai_project_id,
    )
    return ResponsesClient(config)


def _load_prompt_sets(settings: Settings) -> Dict[str, PromptSet]:
    prompt_sets: Dict[str, PromptSet] = {}
    for sheet_cfg in settings.sheets:
        sheet_cfg.ensure_complete()
        prompt_sets[sheet_cfg.tab] = PromptSet.load_from_dir(sheet_cfg.prompt_dir)
    return prompt_sets


def run_once(settings: Settings) -> None:
    """Обработать до `per_run_rows` строк со статусом Prepared."""
    if not settings.service_account_file.exists():
        logger.warning(
            "Файл сервисного аккаунта %s не найден, пропускаем обращение к Google",
            settings.service_account_file,
        )
        return

    try:
        sheets_repo = create_sheets_repository(
            spreadsheet_id=settings.spreadsheet_id,
            service_account_file=settings.service_account_file,
        )
        docs_repository = create_google_docs_repository(
            service_account_file=settings.service_account_file,
            folder_id=settings.google_drive_folder_id,
        )
    except (FileNotFoundError, GSpreadException, HttpError) as error:
        logger.error("Не удалось инициализировать Google-клиенты: %s", error)
        return

    if not settings.sheets:
        logger.info("Список вкладок не задан, нечего обрабатывать")
        return

    try:
        responses_client = _init_responses(settings)
    except Exception as error:  # noqa: BLE001
        logger.error("Не удалось инициализировать клиента OpenAI: %s", error)
        return

    try:
        prompt_sets = _load_prompt_sets(settings)
    except (ValueError, PromptRepositoryError) as error:
        logger.error("Не удалось загрузить промты: %s", error)
        return

    max_rows = settings.per_run_rows if settings.per_run_rows > 0 else None
    processed = 0

    while True:
        row_found = False
        for sheet_cfg in settings.sheets:
            row = sheets_repo.acquire_prepared_row(
                tab_name=sheet_cfg.tab,
                ttl_minutes=settings.lock_ttl_minutes,
            )
            if not row:
                continue

            row_found = True
            try:
                status_value = process_row(
                    row=row,
                    sheet_cfg=sheet_cfg,
                    responses_client=responses_client,
                    prompt_set=prompt_sets[sheet_cfg.tab],
                    docs_repository=docs_repository,
                    settings=settings,
                )
                processed += 1
                logger.info(
                    "Строка %s вкладки %s завершена со статусом %s",
                    row.row_index,
                    sheet_cfg.tab,
                    status_value,
                )
                if max_rows is not None and processed >= max_rows:
                    logger.info(
                        "Достигнут лимит per_run_rows=%s, обработка остановлена",
                        max_rows,
                    )
                    return
            except ProcessingError as error:
                logger.error(
                    "Ошибка обработки строки %s вкладки %s: %s",
                    row.row_index,
                    sheet_cfg.tab,
                    error,
                )
                try:
                    row.update({
                        "Status": "Error",
                        "Moderator Note": str(error),
                    })
                except Exception as update_error:  # noqa: BLE001
                    logger.warning(
                        "Не удалось записать ошибку в строку %s: %s",
                        row.row_index,
                        update_error,
                    )
            except Exception as error:  # noqa: BLE001
                logger.exception(
                    "Непредвиденная ошибка при обработке строки %s вкладки %s",
                    row.row_index,
                    sheet_cfg.tab,
                )
                try:
                    row.update({
                        "Status": "Error",
                        "Moderator Note": str(error),
                    })
                except Exception as update_error:  # noqa: BLE001
                    logger.warning(
                        "Не удалось записать непредвиденную ошибку в строку %s: %s",
                        row.row_index,
                        update_error,
                    )
            finally:
                try:
                    sheets_repo.release_lock(row)
                except Exception as release_error:  # noqa: BLE001
                    logger.warning(
                        "Не удалось снять Lock для строки %s: %s",
                        row.row_index,
                        release_error,
                    )
            break

        if not row_found:
            if processed == 0:
                logger.info("Нет строк со статусом Prepared для обработки")
            else:
                logger.info("Новые строки для обработки отсутствуют")
            break
