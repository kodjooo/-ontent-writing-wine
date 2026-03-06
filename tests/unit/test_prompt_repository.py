"""Юнит-тесты загрузки и рендеринга промтов."""

from pathlib import Path

from app.services.prompt_repository import PromptSet


def test_prompt_set_renders_all_templates(tmp_path: Path) -> None:
    prompt_dir = tmp_path / "vk"
    prompt_dir.mkdir()

    (prompt_dir / "writer_system.txt").write_text("system", encoding="utf-8")
    (prompt_dir / "writer_user.txt").write_text(
        "title={title};keywords={keywords}",
        encoding="utf-8",
    )
    (prompt_dir / "revision_user.txt").write_text(
        "draft={draft};feedback={feedback};keywords={keywords}",
        encoding="utf-8",
    )
    (prompt_dir / "moderator_system.txt").write_text("moderator", encoding="utf-8")
    (prompt_dir / "moderator_user.txt").write_text(
        "content={content};title={title}",
        encoding="utf-8",
    )

    prompt_set = PromptSet.load_from_dir(prompt_dir)

    writer_prompt = prompt_set.render_writer(title="Заголовок", keywords="ключ")
    revision_prompt = prompt_set.render_revision(
        title="Заголовок",
        keywords="ключ",
        draft="Черновик",
        feedback="Доработать",
    )
    moderator_prompt = prompt_set.render_moderator(
        title="Заголовок",
        keywords="ключ",
        content="Текст",
    )

    assert writer_prompt == {
        "system": "system",
        "user": "title=Заголовок;keywords=ключ",
    }
    assert "draft=Черновик" in revision_prompt["user"]
    assert "feedback=Доработать" in revision_prompt["user"]
    assert moderator_prompt == {
        "system": "moderator",
        "user": "content=Текст;title=Заголовок",
    }
