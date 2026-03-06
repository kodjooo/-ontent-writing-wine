"""Объекты и функции для загрузки конфигурации приложения."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv


def _require_env(name: str) -> str:
    """Получить обязательную переменную окружения или выбросить исключение."""
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Переменная окружения {name} обязательна")
    return value


def _env_flag(name: str, default: bool = True) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _get_int_env(*, primary: str, fallback: str, default: int) -> int:
    """Получить целое значение из переменных окружения с запасным именем."""
    raw_value = os.getenv(primary)
    if raw_value is None or raw_value.strip() == "":
        raw_value = os.getenv(fallback)

    if raw_value is None or raw_value.strip() == "":
        return default

    try:
        return int(raw_value)
    except ValueError as error:  # pragma: no cover - защитное приведение типов
        raise ValueError(
            f"Некорректное числовое значение для переменной {primary}"
        ) from error


def _tab_to_dir_name(tab_name: str) -> str:
    """Нормализовать имя вкладки в имя каталога с промтами."""
    sanitized = tab_name.strip().lower()
    if not sanitized:
        raise ValueError("Имя вкладки не может быть пустым")
    return (
        sanitized.replace(" ", "_")
        .replace("/", "_")
        .replace("\\", "_")
        .replace(".", "_")
    )


def _parse_tabs(raw_tabs: str, prompts_root_dir: Path) -> List["SheetConfig"]:
    tabs = [item.strip() for item in raw_tabs.split(",") if item.strip()]
    if not tabs:
        raise ValueError("Переменная окружения SHEETS_TABS должна содержать хотя бы одну вкладку")
    return [
        SheetConfig(
            tab=tab,
            prompt_dir=(prompts_root_dir / _tab_to_dir_name(tab)).resolve(),
        )
        for tab in tabs
    ]


@dataclass(frozen=True)
class SheetConfig:
    """Конфигурация обработки отдельной вкладки Google Sheets."""

    tab: str
    prompt_dir: Path

    def ensure_complete(self) -> None:
        if not self.tab.strip():
            raise ValueError("Имя вкладки не может быть пустым")
        if not self.prompt_dir.exists():
            raise ValueError(
                f"Для вкладки {self.tab} не найдена папка с промтами: {self.prompt_dir}"
            )


@dataclass(frozen=True)
class Settings:
    """Собранные настройки приложения."""

    openai_api_key: str
    openai_org_id: Optional[str]
    openai_project_id: Optional[str]
    openai_model: str
    spreadsheet_id: str
    service_account_file: Path
    google_drive_folder_id: str
    per_run_rows: int
    max_revisions: int
    lock_ttl_minutes: int
    sheets: List[SheetConfig] = field(default_factory=list)
    prompts_root_dir: Path = field(default_factory=lambda: Path("./prompts"))
    temp_dir: Path = field(default_factory=lambda: Path("./tmp"))
    log_level: str = "INFO"
    schedule_enabled: bool = False
    run_on_start: bool = False
    schedule_time: str = "08:30"
    schedule_timezone: str = "Europe/Moscow"

    @classmethod
    def load(cls) -> "Settings":
        """Загрузить конфигурацию из `.env` и переменных окружения."""
        load_dotenv()

        temp_dir = Path(os.getenv("TEMP_DIR", "./tmp")).expanduser().resolve()
        temp_dir.mkdir(parents=True, exist_ok=True)

        prompts_root_dir = Path(os.getenv("PROMPTS_ROOT_DIR", "./prompts")).expanduser().resolve()
        service_account_file = Path(
            _require_env("GOOGLE_SERVICE_ACCOUNT_FILE")
        ).expanduser().resolve()

        max_revisions_value = _get_int_env(
            primary="MODERATOR_MAX_ITERATIONS",
            fallback="PROCESSING_MAX_REVISIONS",
            default=5,
        )

        sheets = _parse_tabs(_require_env("SHEETS_TABS"), prompts_root_dir)

        return cls(
            openai_api_key=_require_env("OPENAI_API_KEY"),
            openai_org_id=os.getenv("OPENAI_ORG_ID") or None,
            openai_project_id=os.getenv("OPENAI_PROJECT_ID") or None,
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            spreadsheet_id=_require_env("GOOGLE_SHEETS_SPREADSHEET_ID"),
            service_account_file=service_account_file,
            google_drive_folder_id=_require_env("GOOGLE_DRIVE_FOLDER_ID"),
            per_run_rows=int(os.getenv("PROCESSING_PER_RUN_ROWS", "1")),
            max_revisions=max_revisions_value,
            lock_ttl_minutes=int(os.getenv("PROCESSING_LOCK_TTL_MINUTES", "15")),
            sheets=sheets,
            prompts_root_dir=prompts_root_dir,
            temp_dir=temp_dir,
            log_level=(os.getenv("LOG_LEVEL") or "INFO").upper(),
            schedule_enabled=_env_flag("SCHEDULE_ENABLED", False),
            run_on_start=_env_flag("RUN_ON_START", False),
            schedule_time=os.getenv("SCHEDULE_TIME", "08:30"),
            schedule_timezone=os.getenv("SCHEDULE_TIMEZONE", "Europe/Moscow"),
        )

    def get_sheet_config(self, tab_name: str) -> SheetConfig:
        for item in self.sheets:
            if item.tab == tab_name:
                item.ensure_complete()
                return item
        raise KeyError(f"Конфигурация для вкладки {tab_name} не найдена")
