# Толк

**Инбокс, который думает, но не выдумывает.**
Из текста — в действие. Без уверенной чепухи.

«Толк» превращает поток мыслей, сообщений и ссылок в задачи и заметки.
Если языковая модель не уверена или вход слишком общий — элемент не
принимается молча, а попадает в очередь **«Требует проверки»** с понятной
причиной. Каждый запуск виден в журнале: вход, выход модели, длительность
и причина ручной проверки.

---

## Что умеет

- **Захват.** Вставил текст → получил задачу или заметку со сроком,
  приоритетом и тегами.
- **Витрина.** Лента входящих, таблица задач, фильтры `open` / `done` /
  «требует проверки».
- **Ручная проверка.** Очередь сомнительных элементов: правка заголовка,
  приоритета, текста, тегов и подтверждение.
- **Аудит.** Каждый запуск в `audit_runs`; видно «сырой» вход и выход.
- **Память.** Факты о людях и проектах подмешиваются в контекст модели.
- **Экспорт.** JSON и CSV для задач и элементов.
- **Заметки.** Отдельная страница, редактирование текста/тегов и удаление.
- **10 тестовых входов** в `tests_data/` с таблицей ожиданий.

## Быстрый старт (локально, ≤ 10 минут)

Нужен Python 3.12+ и ключ [ProxyAPI](https://proxyapi.ru/).

```bash
# 1. Зависимости
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt

# 2. Конфигурация
cp .env.example .env
# открой .env и заполни:
#   PROXYAPI_API_KEY=sk-...        (ключ из https://console.proxyapi.ru/keys)
#   SECRET_KEY=...                 (сгенерируй командой ниже)
.venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(48))"

# 3. Запуск
.venv/Scripts/python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Открой **http://127.0.0.1:8000/**.
Если порт 8000 занят, запусти с `--port 8001` и открой
**http://127.0.0.1:8001/**.

Ключ хранится только на сервере, в `.env`. В репозиторий попадает лишь
`.env.example`. Не коммить `.env` и не пересылай ключ в чатах.

### Docker

```bash
cp .env.example .env
# заполни PROXYAPI_API_KEY и SECRET_KEY
docker compose up --build
```

Приложение: **http://localhost:8000/**.
Если порт 8000 занят, поставь в `.env` `TOLK_PORT=8001` и открой
**http://localhost:8001/**.
База лежит в named volume `tolk_data` (внутри контейнера `/app/data/tolk.db`).
Контейнер работает от non-root пользователя, с `cap_drop: ALL`,
`no-new-privileges` и read-only root filesystem.

---

## Переменные окружения

| Переменная | Назначение | По умолчанию |
|---|---|---|
| `APP_ENV` | `development` / `test` / `production` | `development` |
| `TOLK_PORT` | порт на хосте для Docker | `8000` |
| `SECRET_KEY` | подпись cookie сессии | обязательна |
| `DATABASE_PATH` | путь к SQLite | `./data/tolk.db` |
| `ALLOWED_USER_IDS` | демо-пользователи через запятую | `u_1,u_2` |
| `DEFAULT_USER_ID` | пользователь по умолчанию | `u_1` |
| `ALLOWED_HOSTS` | разрешённые Host-заголовки | `localhost,127.0.0.1,testserver` |
| `PROXYAPI_API_KEY` | ключ ProxyAPI | обязателен для ИИ |
| `PROXYAPI_BASE_URL` | base URL OpenAI-совместимого API | `https://api.proxyapi.ru/v1` |
| `LLM_MODEL` | основная модель | `deepseek/deepseek-v4.1-flash` |
| `LLM_FALLBACK_MODEL` | резервная модель | `openai/gpt-6-luna` |
| `LLM_TEMPERATURE` | температура | `0.1` |
| `LLM_REASONING_EFFORT` | reasoning | `none` |
| `MAX_TEXT_LENGTH` | максимум символов во входе | `4000` |
| `RATE_LIMIT_PER_MINUTE` | лимит на IP для `/capture` и `/ai/structure` | `30` |

Полный список — в [.env.example](.env.example).

---

## Страницы

| URL | Что там |
|---|---|
| `/` | «Входящие»: захват текста, последние 50 элементов, фильтр проверки |
| `/review` | очередь «Требует проверки»: причина, правка, подтверждение |
| `/ui/tasks` | задачи: фильтры, «Выполнить», экспорт |
| `/ui/notes` | заметки: лента, фильтр проверки, переход в карточку |
| `/ui/items/<id>` | карточка: детали, сырой JSON, аудит, редактирование/удаление заметки |
| `/journal` | последние 100 запусков, фильтр ошибок, вход/выход/длительность |
| `/ui/memory` | память команды: факты о людях и проектах |
| `/docs` | OpenAPI-документация (кроме production) |

Демо-пользователь переключается в шапке (`u_1` / `u_2`). Полноценной
аутентификации в MVP нет — это демонстрационный allowlist.

---

## API

Обязательные точки из ТЗ:

| Метод | Путь | Назначение |
|---|---|---|
| `POST` | `/capture` | текст → задача/заметка |
| `GET` | `/tasks?user_id=u_1&status=open\|done` | витрина задач |
| `POST` | `/tasks/{id}/done` | идемпотентно выполнить |
| `POST` | `/ai/structure` | отдельно показать строгий JSON модели |

Дополнительно: `/items`, `/items/{id}`, `PATCH /items/{id}/review`,
`PATCH /notes/{id}`, `DELETE /notes/{id}`, `/audit`, `/memory`, `/export`, `/healthz`.

### Примеры

```bash
curl http://127.0.0.1:8000/healthz

curl -X POST http://127.0.0.1:8000/capture \
  -H "Content-Type: application/json" \
  -d '{"text":"Завтра до обеда отправить Ире договор","user_id":"u_1"}'

curl "http://127.0.0.1:8000/tasks?user_id=u_1&status=open"

curl -X POST http://127.0.0.1:8000/tasks/<ID>/done \
  -H "Content-Type: application/json" \
  -d '{"user_id":"u_1"}'

curl -X POST http://127.0.0.1:8000/ai/structure \
  -H "Content-Type: application/json" \
  -d '{"text":"Сделай важное, а остальное потом. Разберись."}'

curl "http://127.0.0.1:8000/audit?limit=10"
curl "http://127.0.0.1:8000/export?user_id=u_1&type=tasks&format=csv" -o tasks.csv
```

Строгий ответ `/ai/structure`:

```json
{
  "item_type": "task",
  "title": "Отправить Ире договор",
  "due_date": "2026-12-13",
  "priority": "medium",
  "tags": ["договор", "Ира"],
  "confidence": "high",
  "needs_review": false
}
```

---

## Где база и аудит

Локально:

```bash
.venv/Scripts/python.exe -c "import sqlite3; c=sqlite3.connect('data/tolk.db'); print(c.execute('select action,status,error,duration_ms from audit_runs order by created_at desc limit 10').fetchall())"
```

Docker:

```bash
docker compose exec tolk python -c "import sqlite3; c=sqlite3.connect('data/tolk.db'); print(c.execute('select action,status,error,duration_ms from audit_runs order by created_at desc limit 10').fetchall())"
```

Таблицы: `tasks`, `notes`, `memory_facts`, `audit_runs`.
Причина проверки хранится в `audit_runs.error` (`LOW_CONFIDENCE`,
`INVALID_JSON`, `SCHEMA_MISMATCH`, `VAGUE_INPUT`, `LLM_UNAVAILABLE`,
`LLM_TIMEOUT`).

---

## Как воспроизвести ручную проверку

1. Открой `/`.
2. Вставь: `Сделай важное, а остальное потом. Разберись.`
3. Нажми «Разобрать».
4. Элемент появится с янтарной меткой **«требует проверки»**.
5. Перейди в `/review`, исправь заголовок и приоритет, нажми «Подтвердить».
6. Проверь `/journal`: там будет запуск с причиной `VAGUE_INPUT`.

То же через API:

```bash
curl -X POST http://127.0.0.1:8000/capture \
  -H "Content-Type: application/json" \
  -d '{"text":"Сделай важное, а остальное потом. Разберись.","user_id":"u_1"}'
```

Ожидание: `needs_review: true`, элемент виден в `/review`, причина — в аудите.

---

## Тестовые входы

- [tests_data/inputs.jsonl](tests_data/inputs.jsonl) — 10 строк.
- 4 чистые задачи, 4 чистые заметки, 1 шумный вход (стратегия B: один
  элемент + проверка), 1 плохой вход (`VAGUE_INPUT`).

| № | Ожидаемый `item_type` | `needs_review` | Почему |
|---:|---|---|---|
| 1 | task | false | Конкретное действие: купить кофе и бумагу |
| 2 | task | false | Действие + явный срок «завтра до обеда» |
| 3 | task | false | Явная срочность; `priority=high` |
| 4 | task | false | Несколько шагов одного дела — одна задача |
| 5 | note | false | Идея, а не действие |
| 6 | note | false | Ссылка/источник — информация |
| 7 | note | false | Наблюдение, а не действие |
| 8 | note | false | Черновик идеи |
| 9 | task или note | **true** | Шумный ввод, несколько намерений — стратегия B: один элемент + проверка |
| 10 | task или note | **true** | Общий и противоречивый ввод — `VAGUE_INPUT` |

Подробная таблица и результаты живого прогона: [tests_data/README.md](tests_data/README.md).

Критерии приёмки и где их проверить:

- `POST /capture` создаёт задачу/заметку и возвращает `item_type` — примеры выше,
  `tests/integration/test_api_flow.py`.
- `GET /tasks` показывает созданные задачи с фильтром `open|done` — тот же тест.
- `POST /tasks/{id}/done` реально меняет статус; повторный вызов возвращает
  `{"status":"ok"}` — тест идемпотентности.
- «Плохой» вход №10 даёт `needs_review=true`, виден в `/review`, причина —
  в `/journal` и `audit_runs.error`.
- После прогона 10 входов в `audit_runs` ≥ 10 запусков (факт: 30) с причинами
  `LOW_CONFIDENCE` и `VAGUE_INPUT`.

Живой прогон всех входов:

```bash
.venv/Scripts/python.exe scripts/run_inputs.py
```

Скрипт делает 10 реальных запросов к ProxyAPI во временной БД и печатает
фактический тип, `needs_review`, причину и заголовок.

---

## Архитектура

```
Веб-панель (Jinja2 + локальный CSS/JS)
        ↓
FastAPI: /capture, /tasks, /ai/structure, /items, /audit, /memory, /export
        ↓
Сервисы: CaptureService, StructureService, ReviewService,
         TaskService, ItemService, MemoryService, ExportService, AuditService
        ↓                    ↓
ProxyAPI (DeepSeek V4.1 Flash + fallback GPT-6 Luna)   SQLite + репозитории
        ↓
Pydantic-валидация → needs_review → audit_runs
```

Подробнее: [PLAN.md](PLAN.md) и [docs/CONCEPT.md](docs/CONCEPT.md).
Решение по модели: [docs/ADR-001-llm-proxyapi.md](docs/ADR-001-llm-proxyapi.md).

---

## Контроль качества и безопасность

- Строгая JSON-схема + Pydantic; ответ модели не считается доверенным.
- `needs_review` вычисляется на сервере: низкая уверенность, невалидный
  JSON, несоответствие схеме, общий/противоречивый ввод или флаг модели.
- Один repair-retry на невалидный JSON, затем безопасная заметка + проверка.
- Промпт отделяет текст пользователя как данные; инструменты модели не
  подключены; prompt injection не исполняется.
- Политика ретраев ProxyAPI: 4xx не повторяются (20 ответов 4xx за минуту
  блокируют ключ), `429/502/504` — с паузами 1/2/4 с и circuit breaker.
- Секреты только в `.env`; `.env` в `.gitignore`; ключ не попадает в HTML,
  логи и аудит.
- SQLAlchemy + параметризованные запросы; Jinja autoescape; CSP;
  `X-Content-Type-Options`; `X-Frame-Options`; Origin-check; rate limit.
- CSV-экспорт защищён от formula injection.
- Контейнер: non-root, `cap_drop: ALL`, `no-new-privileges`, read-only root.

**Ограничение MVP:** нет полноценной аутентификации; доступны только
демо-пользователи из `ALLOWED_USER_IDS`. Для реального внедрения нужен
вход и разграничение прав. Текст уходит выбранному LLM-провайдеру — для
чувствительных данных нужна отдельная политика.

---

## Тесты и линтер

```bash
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m ruff check app tests scripts
```

Тесты не ходят в сеть: LLM подменяется `MockLLMClient`.
Живые проверки — отдельно: `scripts/smoke_llm.py`, `scripts/smoke_api.py`,
`scripts/run_inputs.py`.

---

## Стоимость

DeepSeek V4.1 Flash: 26 ₽ / 100 ₽ за 1M входных/выходных токенов.
Один разбор — ориентировочно **0.05 ₽**, 100 разборов — **5–10 ₽**
с учётом ретраев. Точные цены — в карточке модели ProxyAPI.

---

## Структура проекта

```
app/
  api/          # HTTP-роутеры и зависимости
  db/           # ORM-модели, Database, репозитории
  domain/       # схемы, enum'ы, ошибки, валидация
  llm/          # Protocol, ProxyAPI-клиент, mock, промпты
  services/     # бизнес-логика
  web/          # Jinja2-шаблоны, CSS/JS, страницы
  config.py     # Settings из .env
  security.py   # заголовки, Origin-check, rate limit
  main.py       # create_app()
tests/          # unit + integration, без сети
tests_data/     # 10 обязательных входов
scripts/        # live-смоуки и прогон входов
docs/           # концепция и ADR
Dockerfile
docker-compose.yml
```

---

## Troubleshooting

| Симптом | Что проверить |
|---|---|
| `503 LLM is not configured` | `PROXYAPI_API_KEY` пуст в `.env` |
| `401 Invalid API Key` | ключ ProxyAPI, а не ключ другого провайдера |
| `402 Insufficient balance` | баланс ключа / бюджет |
| `429 Too many requests` | подождать; ключ мог быть временно заблокирован за 4xx |
| `SECRET_KEY` ошибка | заполнить случайным значением |
| Страница не открывается по IP | добавить IP в `ALLOWED_HOSTS` |
| Порт занят | `--port 8001` или остановить старый процесс |

---

## Что сдаётся

- репозиторий без секретов;
- README (этот файл), `.env.example`, `Dockerfile`, `docker-compose.yml`;
- 10 тестовых входов в `tests_data/`;
- демо-видео 2–4 минуты и защита 5–7 минут;
- отчёт по шаблону (ценность, сценарии, API, данные, ИИ, качество,
  миниэкономика, риски, план развития).

«Толк» — из текста в действие. Без уверенной чепухи.
