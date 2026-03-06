"""Юнит-тесты утилит для OpenAI Responses API."""

import pytest

from app.services.openai_responses import (
    is_moderator_approved,
    normalize_moderator_reply,
)


@pytest.mark.parametrize(
    "value, expected",
    [
        (" Ок ", "ок"),
        ("OK", "ok"),
        ("  Хорошо", "хорошо"),
    ],
)
def test_normalize_moderator_reply(value: str, expected: str) -> None:
    """Проверяем, что нормализация убирает пробелы и приводит к нижнему регистру."""
    assert normalize_moderator_reply(value) == expected


@pytest.mark.parametrize(
    "value, approved",
    [
        ("ок", True),
        ("Ок", True),
        ("okay", True),
        ("хорошо", True),
        ("да", False),
        ("", False),
    ],
)
def test_is_moderator_approved(value: str, approved: bool) -> None:
    """Проверяем, что распознаются все допустимые варианты подтверждения."""
    assert is_moderator_approved(value) is approved
