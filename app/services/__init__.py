"""Пакет для внешних сервисов (OpenAI, Google и др.)."""

from .google_auth import load_credentials
from .google_docs import (
    GoogleDocsError,
    GoogleDocsRepository,
    create_google_docs_repository,
)
from .google_sheets import SheetRow, SheetsRepository, create_sheets_repository
from .openai_responses import (
    APPROVAL_RESPONSES,
    ResponseGenerationError,
    ResponsesClient,
    ResponsesConfig,
    is_moderator_approved,
    normalize_moderator_reply,
)
from .prompt_repository import PromptRepositoryError, PromptSet

__all__ = [
    "load_credentials",
    "GoogleDocsError",
    "GoogleDocsRepository",
    "create_google_docs_repository",
    "SheetRow",
    "SheetsRepository",
    "create_sheets_repository",
    "APPROVAL_RESPONSES",
    "ResponseGenerationError",
    "ResponsesClient",
    "ResponsesConfig",
    "is_moderator_approved",
    "normalize_moderator_reply",
    "PromptRepositoryError",
    "PromptSet",
]
