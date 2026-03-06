"""Интеграционные тесты процессора строки с локальными заглушками."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pytest

from app.config.settings import Settings, SheetConfig
from app.orchestrator.processor import ProcessingError, process_row
from app.services.google_docs import GoogleDocsError
from app.services.google_sheets import SheetRow
from app.services.prompt_repository import PromptSet


class DummyRepository:
    """Запоминает обновления строки вместо реального доступа к Google Sheets."""

    def __init__(self) -> None:
        self.updates: list[Dict[str, str]] = []

    def update_row(self, row, updates: Dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
        self.updates.append({key: str(value) for key, value in updates.items()})
        row.values.update({key: str(value) for key, value in updates.items()})


class FakeResponsesClient:
    """Возвращает заранее заданные ответы для OpenAI."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def generate(self, *, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        if not self._responses:
            raise AssertionError("Закончились ответы Responses API")
        return self._responses.pop(0)


class FakeGoogleDocsRepository:
    """Эмуляция создания Google Doc."""

    def __init__(self, link: str | None = None, error: Exception | None = None) -> None:
        self.link = link or "https://docs.google.com/document/d/123/edit"
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def create_document(self, *, title: str, content: str) -> str:
        self.calls.append((title, content))
        if self.error:
            raise self.error
        return self.link


def make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    """Быстро собрать объект Settings для тестов."""
    account_file = tmp_path / "service.json"
    account_file.write_text("{}", encoding="utf-8")
    prompts_root = tmp_path / "prompts"
    prompts_root.mkdir(exist_ok=True)
    sheet_dir = prompts_root / "main"
    sheet_dir.mkdir(exist_ok=True)

    data: Dict[str, Any] = {
        "openai_api_key": "test-key",
        "openai_org_id": None,
        "openai_project_id": None,
        "openai_model": "gpt-4.1-mini",
        "spreadsheet_id": "spreadsheet",
        "service_account_file": account_file,
        "google_drive_folder_id": "folder-id",
        "per_run_rows": 1,
        "max_revisions": 3,
        "lock_ttl_minutes": 15,
        "sheets": [],
        "prompts_root_dir": prompts_root,
        "temp_dir": tmp_path,
        "log_level": "INFO",
    }
    data.update(overrides)
    return Settings(**data)


def build_row(repository: DummyRepository) -> SheetRow:
    return SheetRow(
        repository=repository,
        context=None,  # type: ignore[arg-type]
        row_index=2,
        values={
            "Title": "Статья",
            "Keywords": "вино, терруар",
            "Content": "",
            "Status": "Prepared",
            "Iteration": "0",
            "Moderator Note": "",
            "Lock": "",
            "Post Link": "",
        },
    )


@pytest.fixture
def base_sheet_cfg(tmp_path: Path) -> SheetConfig:
    prompt_dir = tmp_path / "prompts" / "main"
    prompt_dir.mkdir(parents=True, exist_ok=True)
    return SheetConfig(tab="Main", prompt_dir=prompt_dir)


@pytest.fixture
def prompt_set() -> PromptSet:
    return PromptSet(
        writer_system="writer-system",
        writer_user="title={title};keywords={keywords}",
        revision_user="draft={draft};feedback={feedback};keywords={keywords}",
        moderator_system="moderator-system",
        moderator_user="content={content};title={title};keywords={keywords}",
    )


def test_process_row_success(
    tmp_path: Path,
    base_sheet_cfg: SheetConfig,
    prompt_set: PromptSet,
) -> None:
    responses = FakeResponsesClient(["Черновик", " Ок "])
    docs_repository = FakeGoogleDocsRepository()
    repository = DummyRepository()
    row = build_row(repository)

    settings = make_settings(tmp_path)

    status = process_row(
        row=row,
        sheet_cfg=base_sheet_cfg,
        responses_client=responses,
        prompt_set=prompt_set,
        docs_repository=docs_repository,
        settings=settings,
    )

    assert status == "Written"
    assert row.values["Content"] == "Черновик"
    assert row.values["Status"] == "Written"
    assert row.values["Moderator Note"] == " Ок "
    assert row.values["Post Link"] == "https://docs.google.com/document/d/123/edit"
    assert docs_repository.calls == [("Статья", "Черновик")]


def test_process_row_hits_revision_limit(
    tmp_path: Path,
    base_sheet_cfg: SheetConfig,
    prompt_set: PromptSet,
) -> None:
    responses = FakeResponsesClient(
        ["Черновик 1", "нужно доработать", "Черновик 2", "всё ещё плохо"]
    )
    docs_repository = FakeGoogleDocsRepository()
    repository = DummyRepository()
    row = build_row(repository)

    settings = make_settings(tmp_path, max_revisions=2)

    status = process_row(
        row=row,
        sheet_cfg=base_sheet_cfg,
        responses_client=responses,
        prompt_set=prompt_set,
        docs_repository=docs_repository,
        settings=settings,
    )

    assert status == "Written (not moderated)"
    assert row.values["Content"] == "Черновик 2"
    assert row.values["Iteration"] == "2"
    assert row.values["Moderator Note"] == "всё ещё плохо"
    assert row.values["Status"] == "Written (not moderated)"
    assert row.values["Post Link"] == "https://docs.google.com/document/d/123/edit"


def test_process_row_google_docs_failure(
    tmp_path: Path,
    base_sheet_cfg: SheetConfig,
    prompt_set: PromptSet,
) -> None:
    responses = FakeResponsesClient(["Черновик", "ок"])
    docs_repository = FakeGoogleDocsRepository(error=GoogleDocsError("Drive недоступен"))
    repository = DummyRepository()
    row = build_row(repository)

    settings = make_settings(tmp_path)

    with pytest.raises(ProcessingError) as error:
        process_row(
            row=row,
            sheet_cfg=base_sheet_cfg,
            responses_client=responses,
            prompt_set=prompt_set,
            docs_repository=docs_repository,
            settings=settings,
        )

    assert "Ошибка создания Google Doc" in str(error.value)
    assert row.values["Status"] == "Prepared"
