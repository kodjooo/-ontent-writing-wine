"""Интеграционные тесты оркестратора."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config.settings import Settings, SheetConfig
from app.orchestrator import runner


class FakeSheetsRepository:
    """Имитирует репозиторий Google Sheets без строк для обработки."""

    def __init__(self) -> None:
        self.calls = 0

    def acquire_prepared_row(self, tab_name: str, ttl_minutes: int):  # type: ignore[no-untyped-def]
        self.calls += 1
        return None

    def release_lock(self, row) -> None:  # type: ignore[no-untyped-def]
        raise AssertionError("release_lock не должен вызываться")


class FakeResponsesClient:
    """Заглушка клиента Responses API."""

    def generate(self, *, system_prompt: str, user_prompt: str) -> str:
        raise AssertionError("generate не должен вызываться")


def make_settings(tmp_path: Path) -> Settings:
    account_file = tmp_path / "service.json"
    account_file.write_text("{}", encoding="utf-8")
    prompts_root = tmp_path / "prompts"
    prompt_dir = prompts_root / "main"
    prompt_dir.mkdir(parents=True)
    for file_name in (
        "writer_system.txt",
        "writer_user.txt",
        "revision_user.txt",
        "moderator_system.txt",
        "moderator_user.txt",
    ):
        (prompt_dir / file_name).write_text("stub", encoding="utf-8")

    return Settings(
        openai_api_key="test-key",
        openai_org_id=None,
        openai_project_id=None,
        openai_model="gpt-4.1-mini",
        spreadsheet_id="spreadsheet",
        service_account_file=account_file,
        google_drive_folder_id="folder-id",
        per_run_rows=1,
        max_revisions=3,
        lock_ttl_minutes=15,
        sheets=[
            SheetConfig(
                tab="Main",
                prompt_dir=prompt_dir,
            )
        ],
        prompts_root_dir=prompts_root,
        temp_dir=tmp_path,
        log_level="INFO",
    )


def test_run_once_without_prepared_rows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = make_settings(tmp_path)
    repo = FakeSheetsRepository()

    monkeypatch.setattr(runner, "create_sheets_repository", lambda **_: repo)
    monkeypatch.setattr(runner, "create_google_docs_repository", lambda **_: object())
    monkeypatch.setattr(runner, "_init_responses", lambda _: FakeResponsesClient())

    runner.run_once(settings)

    assert repo.calls == 1
