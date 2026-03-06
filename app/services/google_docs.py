"""Создание Google Docs в папке Google Drive."""

from __future__ import annotations

from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.logging import get_logger
from app.services.google_auth import load_credentials
from app.utils.retry import create_retrying

logger = get_logger(__name__)

GOOGLE_DOCS_SCOPES = [
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/drive",
]


class GoogleDocsError(RuntimeError):
    """Ошибка создания итогового Google Doc."""


class GoogleDocsRepository:
    """Клиент для создания документа и перемещения его в папку Drive."""

    def __init__(self, service_account_file: str | Path, folder_id: str) -> None:
        credentials = load_credentials(
            Path(service_account_file),
            scopes=GOOGLE_DOCS_SCOPES,
        )
        self._folder_id = folder_id
        self._docs_service = build(
            "docs",
            "v1",
            credentials=credentials,
            cache_discovery=False,
        )
        self._drive_service = build(
            "drive",
            "v3",
            credentials=credentials,
            cache_discovery=False,
        )
        self._retryer = create_retrying(
            name="google-docs",
            logger=logger,
            exceptions=(HttpError, GoogleDocsError),
            attempts=3,
            base_delay=1.0,
            max_delay=10.0,
        )

    def create_document(self, *, title: str, content: str) -> str:
        """Создать Google Doc, записать текст и вернуть публичную ссылку на редактирование."""

        def _call() -> str:
            created_document = self._docs_service.documents().create(
                body={"title": title}
            ).execute()
            document_id = created_document.get("documentId")
            if not document_id:
                raise GoogleDocsError("Google Docs API не вернул documentId")

            if content:
                self._docs_service.documents().batchUpdate(
                    documentId=document_id,
                    body={
                        "requests": [
                            {
                                "insertText": {
                                    "location": {"index": 1},
                                    "text": content,
                                }
                            }
                        ]
                    },
                ).execute()

            current_file = self._drive_service.files().get(
                fileId=document_id,
                fields="parents",
            ).execute()
            parents = current_file.get("parents", [])
            remove_parents = ",".join(parents) if parents else None

            update_kwargs = {
                "fileId": document_id,
                "addParents": self._folder_id,
                "fields": "id, webViewLink",
            }
            if remove_parents:
                update_kwargs["removeParents"] = remove_parents

            updated_file = self._drive_service.files().update(**update_kwargs).execute()
            return updated_file.get(
                "webViewLink",
                f"https://docs.google.com/document/d/{document_id}/edit",
            )

        try:
            return self._retryer(_call)
        except (HttpError, GoogleDocsError) as error:
            raise GoogleDocsError("Не удалось создать Google Doc") from error


def create_google_docs_repository(
    service_account_file: str | Path,
    folder_id: str,
) -> GoogleDocsRepository:
    """Фабричный метод для единообразного создания клиента Google Docs."""
    return GoogleDocsRepository(service_account_file, folder_id)
