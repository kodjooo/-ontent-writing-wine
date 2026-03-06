# Архитектура контент-пайплайна

## 1. Обзор
Приложение состоит из модулей пакета `app` и запускается через `python -m app.main`.
Главный сценарий: найти строку `Prepared`, собрать промты из файлов вкладки, сгенерировать и промодерировать статью через OpenAI Responses API, создать итоговый Google Doc, записать результат в Google Sheets.

## 2. Точка входа и режимы запуска
Файл: `app/main.py`
- Загружает настройки через `Settings.load()`.
- Настраивает логирование.
- Выбирает режим:
  - разовый запуск (`run_once`) при `SCHEDULE_ENABLED=false`;
  - ежедневный встроенный планировщик при `SCHEDULE_ENABLED=true`.
- Планировщик:
  - интерпретирует `SCHEDULE_TIME` в формате `HH:MM`;
  - использует `SCHEDULE_TIMEZONE` через `pytz`;
  - при `RUN_ON_START=true` выполняет немедленный запуск перед циклом ожидания.

## 3. Конфигурация
Файл: `app/config/settings.py`
- Источник конфигурации: `.env` + переменные окружения.
- Обязательные поля:
  - `OPENAI_API_KEY`
  - `GOOGLE_SHEETS_SPREADSHEET_ID`
  - `GOOGLE_SERVICE_ACCOUNT_FILE`
  - `GOOGLE_DRIVE_FOLDER_ID`
  - `SHEETS_TABS`
- `SHEETS_TABS` парсится в список `SheetConfig`.
- Для каждой вкладки вычисляется каталог с промтами внутри `PROMPTS_ROOT_DIR`.
- `max_revisions` читается из `MODERATOR_MAX_ITERATIONS` с fallback на `PROCESSING_MAX_REVISIONS`.

## 4. Оркестратор
Файл: `app/orchestrator/runner.py`

### 4.1 Инициализация
- Проверяет существование файла сервисного аккаунта.
- Инициализирует:
  - `SheetsRepository`
  - `GoogleDocsRepository`
  - `ResponsesClient`
  - кеш `PromptSet` по вкладкам

### 4.2 Цикл `run_once`
- Обходит вкладки из `settings.sheets`.
- Для каждой вкладки вызывает `acquire_prepared_row(...)`.
- Обрабатывает максимум `per_run_rows` строк (`<=0` означает без ограничения).
- При ошибке `process_row` записывает в строку:
  - `Status=Error`
  - `Moderator Note=<ошибка>`
- В блоке `finally` всегда вызывает `release_lock(row)`.

## 5. Процессор строки
Файл: `app/orchestrator/processor.py`

### 5.1 Поток обработки
1. Проверяет `Title`.
2. Читает `Keywords`.
3. Инициализирует `Iteration` и записывает в таблицу.
4. Рендерит writer-промт из файлов вкладки.
5. Вызывает OpenAI и сохраняет черновик в `Content`.
6. Запускает цикл модерации:
- пишет `Moderator Note` после каждой проверки;
- при неуспехе увеличивает `Iteration`;
- собирает prompt доработки через `revision_user.txt`;
- останавливается на одобрении или лимите итераций.
7. Создает Google Doc с итоговым текстом.
8. Финально обновляет: `Content`, `Post Link`, `Status`, `Iteration`, `Moderator Note`.

### 5.2 Статусы
- `Written` — если модератор одобрил.
- `Written (not moderated)` — если лимит итераций достигнут без одобрения.

## 6. Работа с Google Sheets
Файл: `app/services/google_sheets.py`
- Авторизация через сервисный аккаунт (`google_auth.load_credentials`).
- Кеширует контекст вкладки (worksheet + headers).
- Валидирует обязательные столбцы:
  - `Title`
  - `Keywords`
  - `Content`
  - `Status`
  - `Iteration`
  - `Moderator Note`
  - `Lock`
  - `Post Link`
- `acquire_prepared_row(...)`:
  - ищет первую строку `Status=Prepared`;
  - проверяет `Lock` на просрочку;
  - выставляет новый `Lock` с TTL (`PROCESSING_LOCK_TTL_MINUTES`).
- `release_lock(...)` очищает `Lock`.

## 7. OpenAI Responses API
Файл: `app/services/openai_responses.py`
- `ResponsesClient.generate(...)`:
  - отправляет `system` и `user` сообщения через `client.responses.create(...)`;
  - читает `output_text`;
  - оборачивает ошибки в `ResponseGenerationError`.
- Утилиты:
  - `normalize_moderator_reply`
  - `is_moderator_approved`

## 8. Файлы промтов
Файл: `app/services/prompt_repository.py`
- `PromptSet.load_from_dir(...)` загружает 5 обязательных файлов вкладки.
- Поддерживает шаблоны для:
  - первичной генерации;
  - доработки после модерации;
  - модерации.
- Рендерит переменные `title`, `keywords`, `draft`, `feedback`, `content`.

## 9. Google Docs / Drive
Файл: `app/services/google_docs.py`
- Создает Google Doc через Docs API.
- Записывает итоговый текст через `batchUpdate`.
- Перемещает документ в целевую папку через Drive API.
- Возвращает `webViewLink`, который сохраняется в `Post Link`.

## 10. Надежность и ретраи
Файл: `app/utils/retry.py`
- Единая фабрика `create_retrying(...)` на `tenacity`.
- Применяется в сервисах Google Sheets, OpenAI Responses API и Google Docs / Drive.

## 11. Тестовая структура
- `tests/unit`:
  - утилиты модерации;
  - загрузка и рендеринг промтов;
  - логика lock/required columns;
  - планировщик (`RUN_ON_START`).
- `tests/integration`:
  - сценарии `process_row` с фейковыми клиентами OpenAI и Google Docs;
  - сценарий `run_once` без строк для обработки.

## 12. Docker-контур
- `Dockerfile`: базовый образ `python:3.12-slim`, установка зависимостей из `requirements.txt`, запуск `python -m app.main`.
- `docker-compose.yml`: сервис `app`, подключение `.env`, volume для `tmp` и `secrets`.
