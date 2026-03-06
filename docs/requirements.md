# Бизнес-требования и runtime-контракт

## 1. Назначение сервиса
Сервис автоматизирует выпуск контента из Google Sheets. За один цикл обработки строка проходит через цепочку:
`писатель -> модератор -> создание Google Doc -> публикация результата в таблицу`.

Целевые статусы строки:
- `Written` — модератор одобрил материал.
- `Written (not moderated)` — лимит итераций доработки исчерпан.
- `Error` — в процессе возникла ошибка.

## 2. Внешние зависимости
- Google Sheets (чтение/запись строк и блокировок).
- Google Docs API (создание итогового документа).
- Google Drive API (перемещение документа в нужную папку и получение ссылки).
- OpenAI Responses API (писатель и модератор).

## 3. Конфигурация окружения
Обязательные переменные:
- `OPENAI_API_KEY`
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- `GOOGLE_SERVICE_ACCOUNT_FILE`
- `GOOGLE_DRIVE_FOLDER_ID`
- `SHEETS_TABS`

Ключевые опциональные переменные:
- OpenAI: `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID`, `OPENAI_MODEL`
- Обработка: `PROCESSING_PER_RUN_ROWS`, `PROCESSING_LOCK_TTL_MINUTES`
- Лимит модерации: `MODERATOR_MAX_ITERATIONS` (приоритет), fallback `PROCESSING_MAX_REVISIONS`
- Промты: `PROMPTS_ROOT_DIR`
- Планировщик: `SCHEDULE_ENABLED`, `RUN_ON_START`, `SCHEDULE_TIME`, `SCHEDULE_TIMEZONE`
- Сервисные: `TEMP_DIR`, `LOG_LEVEL`

## 4. Контракт Google Sheets
### 4.1 Обязательные столбцы для всех вкладок
- `Title`
- `Keywords`
- `Content`
- `Status`
- `Iteration`
- `Moderator Note`
- `Lock`
- `Post Link`

### 4.2 Правила по вкладкам
- Список вкладок задается через `SHEETS_TABS` в `.env`.
- Для каждой вкладки должна существовать отдельная папка с промтами внутри `PROMPTS_ROOT_DIR`.
- Имя каталога с промтами строится из имени вкладки в нижнем регистре, пробелы и разделители заменяются на `_`.

## 5. Контракт файлов с промтами
Для каждой вкладки обязательны файлы:
- `writer_system.txt`
- `writer_user.txt`
- `revision_user.txt`
- `moderator_system.txt`
- `moderator_user.txt`

Поддерживаемые переменные шаблонов:
- писатель: `{title}`, `{keywords}`
- доработка: `{title}`, `{keywords}`, `{draft}`, `{feedback}`
- модератор: `{title}`, `{keywords}`, `{content}`

## 6. Алгоритм обработки строки
1. Найти первую строку со `Status=Prepared` и доступным `Lock` (пустым или просроченным), затем выставить новый TTL-lock.
2. Инициализировать `Iteration` (если пусто/некорректно — `0`) и сразу записать значение в таблицу.
3. Вызвать писателя через OpenAI Responses API с системным и пользовательским промтами из файлов нужной вкладки, используя `Title` и `Keywords`.
4. Сразу сохранить черновик в `Content`.
5. Вызвать модератора через OpenAI Responses API с текущим `Content`.
6. Сохранить ответ модератора в `Moderator Note`.
7. Если модератор подтвердил (`ok`, `ок`, `okay`, `хорошо`), завершить цикл ревизий.
8. Если не подтвердил:
- увеличить `Iteration` и записать в таблицу;
- если `Iteration >= max_revisions`, остановить ревизии;
- иначе собрать prompt доработки из файла `revision_user.txt` и снова вызвать писателя.
9. Создать Google Doc с заголовком из `Title` и итоговым содержимым из `Content`.
10. Переместить Google Doc в папку из `GOOGLE_DRIVE_FOLDER_ID`.
11. Финальная запись полей:
- `Content` — финальный текст;
- `Post Link` — ссылка на Google Doc;
- `Status` — `Written` или `Written (not moderated)`;
- `Iteration` и `Moderator Note` — актуальные значения.
12. `Lock` снимается в `finally`-блоке вне зависимости от результата.

## 7. Ошибки и устойчивость
- Ошибки модулей обработки строки поднимаются как `ProcessingError`.
- В `runner` на любую ошибку строки выставляются:
  - `Status=Error`
  - `Moderator Note=<текст ошибки>`
- После этого всегда выполняется попытка снять `Lock`.
- Для сетевых обращений используются экспоненциальные ретраи (`tenacity`) в сервисах:
  - Google Sheets
  - OpenAI Responses API
  - Google Docs API / Google Drive API

## 8. Режимы запуска
- Разовый запуск: `run_once` обрабатывает до `PROCESSING_PER_RUN_ROWS` строк. При `<=0` ограничение снимается.
- Планировщик: при `SCHEDULE_ENABLED=true` сервис выполняет запуск ежедневно в `SCHEDULE_TIME` в часовом поясе `SCHEDULE_TIMEZONE`.
- При `RUN_ON_START=true` в режиме планировщика сначала выполняется немедленный запуск, затем сервис переходит в ежедневный цикл.

## 9. Тестовые сценарии (минимум)
- Нет строк `Prepared` -> сервис корректно завершает цикл без ошибок.
- Подтверждение модератора распознается для `ok/ок/okay/хорошо`.
- При исчерпании лимита ревизий устанавливается `Written (not moderated)`.
- При ошибке создания Google Doc строка переводится в `Error` на уровне `runner`.
- `Lock` снимается после обработки как при успехе, так и при ошибке.
- Ключевые слова из столбца `Keywords` попадают в промты писателя и модератора.
