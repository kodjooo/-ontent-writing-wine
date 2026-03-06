# Контент-пайплайн

Сервис автоматизирует выпуск контента из Google Sheets: генерирует статью через OpenAI Responses API, прогоняет модерацию, создает итоговый Google Doc в нужной папке Google Drive и записывает результат обратно в строку.

## Что делает сервис
- Берет первую доступную строку со статусом `Prepared` и ставит `Lock` с TTL.
- Читает `Title` и `Keywords`, подставляет их в файлы промтов нужной вкладки.
- Генерирует текст статьи, затем запускает цикл модерации до одобрения (`ok/ок/okay/хорошо`) или достижения лимита итераций.
- Создает Google Doc с итоговым названием и содержимым статьи в папке из `GOOGLE_DRIVE_FOLDER_ID`.
- Записывает в таблицу `Content`, `Post Link`, финальный `Status`, `Iteration`, `Moderator Note`.
- Всегда снимает `Lock` после попытки обработки.

## Контракт таблицы Google Sheets
Обязательные столбцы для всех вкладок:
- `Title`
- `Keywords`
- `Content`
- `Status`
- `Iteration`
- `Moderator Note`
- `Lock`
- `Post Link`

## Переменные окружения
Обязательные:
- `OPENAI_API_KEY`
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- `GOOGLE_SERVICE_ACCOUNT_FILE`
- `GOOGLE_DRIVE_FOLDER_ID`
- `SHEETS_TABS`

Ключевые опциональные:
- OpenAI: `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID`, `OPENAI_MODEL`
- Обработка: `PROCESSING_PER_RUN_ROWS`, `PROCESSING_LOCK_TTL_MINUTES`
- Лимит итераций: `MODERATOR_MAX_ITERATIONS` (fallback: `PROCESSING_MAX_REVISIONS`)
- Промты: `PROMPTS_ROOT_DIR`
- Планировщик: `SCHEDULE_ENABLED`, `RUN_ON_START`, `SCHEDULE_TIME`, `SCHEDULE_TIMEZONE`
- Прочее: `TEMP_DIR`, `LOG_LEVEL`

`SHEETS_TABS` задается списком вкладок через запятую:
```dotenv
SHEETS_TABS=VK,Dzen,Habr,Pikabu,Setka
```

Для каждой вкладки должна существовать отдельная папка в `PROMPTS_ROOT_DIR` с файлами:
- `writer_system.txt`
- `writer_user.txt`
- `revision_user.txt`
- `moderator_system.txt`
- `moderator_user.txt`

## Подготовка
1. Заполните `.env` по примеру `.env.example`.
2. Положите `google-credentials.json` в `secrets/`.
3. Убедитесь, что сервисный аккаунт имеет доступ к Google Sheets, Google Drive и Google Docs.

## Запуск через Docker
```bash
docker compose build
```

Разовый запуск:
```bash
docker compose run --rm app
```

Непрерывный запуск с планировщиком:
```bash
docker compose up -d app
```

## Тесты
```bash
docker compose run --rm app python -m pytest
```
