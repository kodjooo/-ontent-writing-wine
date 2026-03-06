"""Загрузка и рендеринг файлов с промтами."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict


class PromptRepositoryError(RuntimeError):
    """Ошибка загрузки файлов с промтами."""


@dataclass(frozen=True)
class PromptSet:
    """Набор шаблонов промтов для отдельной вкладки."""

    writer_system: str
    writer_user: str
    revision_user: str
    moderator_system: str
    moderator_user: str

    @classmethod
    def load_from_dir(cls, prompt_dir: Path) -> "PromptSet":
        files = {
            "writer_system": prompt_dir / "writer_system.txt",
            "writer_user": prompt_dir / "writer_user.txt",
            "revision_user": prompt_dir / "revision_user.txt",
            "moderator_system": prompt_dir / "moderator_system.txt",
            "moderator_user": prompt_dir / "moderator_user.txt",
        }

        missing = [str(path) for path in files.values() if not path.exists()]
        if missing:
            raise PromptRepositoryError(
                "Не найдены обязательные файлы промтов: " + ", ".join(missing)
            )

        return cls(
            writer_system=files["writer_system"].read_text(encoding="utf-8").strip(),
            writer_user=files["writer_user"].read_text(encoding="utf-8").strip(),
            revision_user=files["revision_user"].read_text(encoding="utf-8").strip(),
            moderator_system=files["moderator_system"].read_text(encoding="utf-8").strip(),
            moderator_user=files["moderator_user"].read_text(encoding="utf-8").strip(),
        )

    def render_writer(self, *, title: str, keywords: str) -> Dict[str, str]:
        return {
            "system": self.writer_system,
            "user": self.writer_user.format(
                title=title,
                keywords=keywords or "Ключевики не указаны.",
            ),
        }

    def render_revision(
        self,
        *,
        title: str,
        keywords: str,
        draft: str,
        feedback: str,
    ) -> Dict[str, str]:
        return {
            "system": self.writer_system,
            "user": self.revision_user.format(
                title=title,
                keywords=keywords or "Ключевики не указаны.",
                draft=draft,
                feedback=feedback,
            ),
        }

    def render_moderator(
        self,
        *,
        title: str,
        keywords: str,
        content: str,
    ) -> Dict[str, str]:
        return {
            "system": self.moderator_system,
            "user": self.moderator_user.format(
                title=title,
                keywords=keywords or "Ключевики не указаны.",
                content=content,
            ),
        }
