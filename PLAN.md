# «Толк» — мастер-план выпускного проекта

**Статус:** концепция и модель LLM утверждены; Этапы 1–6 реализованы,
страница «Заметки» и редактирование/удаление заметок готовы, Docker-образ
собран и проверен. Дальше — Этап 7: демо, защита, отчёт.
**Дата создания:** 2026-12-12
**Рабочая папка:** `C:\Users\dmitr\Course\ITOG`
**Источники требований:**
- Индивидуальное ТЗ — локальный документ; в репозиторий и Docker-образ не входит.
- Общие требования к защите — локальный документ; в репозиторий и Docker-образ не входит.
- Папка с исходными материалами задания исключена в `.gitignore` и `.dockerignore`.

**Связанные документы:**
- `docs/CONCEPT.md` — утверждённая продуктовая концепция.
- `docs/ADR-001-llm-proxyapi.md` — решение по LLM и ProxyAPI.
- `docs/REPORT.md` — черновик отчёта для комиссии.
- `docs/DEMO_SCRIPT.md` — сценарий демо и защиты.

> Этот файл — единственный источник правды по плану и текущему статусу.
> В конце каждой сессии обновляй раздел «Журнал сессий» и чекбоксы.

---

## 0. Текущее состояние и следующее действие

- [x] Изучены оба документа с требованиями.
- [x] Утверждена концепция «Толк».
- [x] Изучена документация ProxyAPI (подключение, модели, structured outputs, ошибки, лимиты, ключи).
- [x] Составлен мастер-план и сохранены решения.
- [x] Модель утверждена: `deepseek/deepseek-v4.1-flash`, fallback `openai/gpt-6-luna`.
- [x] Этап 1: каркас, конфигурация, БД, репозитории, безопасность, аудит-репозиторий.
- [x] Этап 2: доменные схемы, LLM-клиент, `StructureService`, контроль качества.
- [x] Этап 3: обязательный API, аддитивные точки, аудит, интеграционные тесты;
      включая `PATCH /notes/{id}` и `DELETE /notes/{id}`.
- [x] Этап 4: веб-панель (входящие, проверка, задачи, заметки, карточка,
      журнал, память); редактирование и удаление заметок.
- [x] Этап 5: 10 тестовых входов, живой прогон, 76 тестов.
- [x] Этап 6: Dockerfile/compose, README, `.env.example`, `.dockerignore`.
- [ ] **Следующее действие:** Этап 7 — записать демо 2–4 минуты и защиту
      5–7 минут, вписать ссылки на видео в отчёт. Репозиторий запушен:
      `https://github.com/DmitryK1981/tolk-assistant`. Пакет сдачи собран
      локально в `submission/` (вне git и Docker).
- [x] Docker-образ собран и проверен; контейнер healthy на `localhost:8001`
      (повторно проверено 2026-12-14: пересборка, non-root, live-capture).

---

## 1. Цель и критерии успеха

Собрать сквозную систему:

```
веб-панель → API → SQLite → ИИ-операция со строгим JSON →
контроль качества → аудит → демонстрация
```

Проект считается готовым, когда:

1. `POST /capture` создаёт задачу или заметку и возвращает корректный `item_type`.
2. `GET /tasks` показывает созданные задачи, фильтры работают.
3. `POST /tasks/{id}/done` меняет статус и идемпотентен.
4. Плохой вход приводит к `needs_review=true`, причина видна в UI и в `audit_runs`.
5. В `audit_runs` ≥ 10 запусков; каждое ключевое действие зафиксировано.
6. Веб-панель содержит минимум 3 экрана + карточку; «требует проверки» заметно.
7. Экспорт JSON/CSV работает.
8. Проект запускается по README ≤ 10 минут, есть `Dockerfile`/`docker-compose.yml`.
9. `.env.example` есть, секретов в репозитории нет.
10. Сняты демо 2–4 минуты и защита 5–7 минут, заполнен отчёт.

---

## 2. Архитектура (6 блоков)

```
┌─────────────────────────────────────────────────────────┐
│ 1. Веб-панель: Jinja2 + HTMX, 4 экрана + карточка       │
└──────────────────────────┬──────────────────────────────┘
                           ↓ HTTP
┌─────────────────────────────────────────────────────────┐
│ 2. FastAPI: API, middleware безопасности, DI             │
└──────────────────────────┬──────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│ 3. Сервисы: CaptureService, StructureService,            │
│    ReviewService, AuditService, ExportService            │
└───────────────┬──────────────────────────┬──────────────┘
                ↓                          ↓
┌───────────────────────────┐  ┌──────────────────────────┐
│ 4. LLM-клиент             │  │ 5. SQLite + репозитории  │
│ ProxyAPIClient (Protocol) │  │ tasks / notes /          │
│ + MockLLMClient для тестов│  │ memory_facts / audit_runs│
└───────────────┬───────────┘  └──────────────────────────┘
                ↓
┌─────────────────────────────────────────────────────────┐
│ 6. Контроль качества: Pydantic-валидация, needs_review, │
│    причины, очередь «Проверка», журнал аудита            │
└─────────────────────────────────────────────────────────┘
```

### Стек

| Слой | Решение | Почему |
|---|---|---|
| Язык | Python 3.12 | Быстро, один язык на backend и тесты |
| API | FastAPI + Uvicorn | Валидация, OpenAPI, DI |
| БД | SQLite + SQLAlchemy 2.0 | Требование ТЗ, ноль внешних сервисов |
| Схемы | Pydantic v2 | Строгая валидация входа/выхода и ИИ-ответа |
| LLM | ProxyAPI, OpenAI SDK | Один ключ, рублёвая оплата, structured outputs |
| Web | Jinja2 + HTMX + локальный CSS | Без сборки фронтенда, быстрый запуск |
| Тесты | pytest + httpx TestClient | Без сети, MockLLMClient |
| Упаковка | Docker, docker-compose | Воспроизводимость ≤ 10 минут |

---

## 3. Структура проекта (целевая)

```text
app/
  __init__.py
  main.py                 # create_app(), middleware, роутеры
  config.py               # Settings (pydantic-settings), только env
  security.py             # заголовки, Origin-check, rate limit
  db/
    __init__.py
    database.py           # engine, session factory, init_db()
    models.py             # SQLAlchemy ORM: Task, Note, MemoryFact, AuditRun
    repositories.py       # TaskRepository, NoteRepository,
                          # MemoryRepository, AuditRepository
  domain/
    __init__.py
    enums.py              # ItemType, Priority, TaskStatus, ReviewReason
    entities.py           # доменные dataclass/Pydantic-сущности
    schemas.py            # API-схемы и AIResponseSchema
  services/
    __init__.py
    capture_service.py    # текст → элемент + аудит
    structure_service.py  # промпт → LLM → валидация → needs_review
    review_service.py     # правка и подтверждение
    audit_service.py      # запись запусков, причины, длительность
    export_service.py     # CSV/JSON
  llm/
    __init__.py
    client.py             # Protocol LLMClient
    proxyapi_client.py    # реализация через OpenAI SDK
    mock_client.py        # детерминированные ответы для тестов
    prompts.py            # системный промпт, защита от injection
  api/
    __init__.py
    deps.py               # зависимости: settings, repos, services
    routes_capture.py
    routes_tasks.py
    routes_items.py
    routes_audit.py
    routes_memory.py
    routes_export.py
  web/
    __init__.py
    routes.py             # страницы панели
    templates/
    static/
tests/
  unit/
  integration/
tests_data/
  inputs.jsonl            # 10 обязательных входов
  README.md               # таблица ожиданий
scripts/
  run_inputs.py           # прогон 10 входов, таблица результатов
  smoke_llm.py            # живая проверка LLM (не в pytest)
docs/
  CONCEPT.md
  ADR-001-llm-proxyapi.md
data/                     # SQLite, в .gitignore
Dockerfile
docker-compose.yml
requirements.txt
.env.example
.env                      # локально, в .gitignore
.gitignore
.dockerignore
README.md
PLAN.md
```

### Принципы ООП

- `Settings` — единственная точка чтения env; секреты не покидают сервер.
- `LLMClient` — Protocol; `ProxyAPIClient` и `MockLLMClient` взаимозаменяемы.
- Репозитории инкапсулируют SQL; сервисы не знают про SQLAlchemy.
- Сервисы зависят от абстракций, внедряются через FastAPI DI.
- Роутеры тонкие: валидация → вызов сервиса → ответ.
- Никаких глобальных изменяемых состояний, кроме настроек и rate limiter.

---

## 4. Данные

### Обязательные таблицы

**tasks**
`id` (TEXT/UUID), `created_at`, `user_id`, `title`, `due_date` (ISO или NULL),
`priority` (`low|medium|high`), `status` (`open|done`), `tags_json`, `needs_review`.

**notes**
`id`, `created_at`, `user_id`, `text`, `tags_json`, `needs_review`.

**memory_facts**
`id`, `created_at`, `user_id`, `key`, `value`.

**audit_runs**
`id`, `created_at`, `action`, `input`, `output`, `status`, `error`, `duration_ms`.

### Аддитивные поля для UX и трассировки

- `tasks.review_reason`, `notes.review_reason` — причина на карточке
  (источник правды всё равно `audit_runs.error`).
- `audit_runs.entity_type`, `audit_runs.entity_id` — связь запуска с элементом.
- `audit_runs.status`: `ok|error`.
- Индексы: `user_id`, `status`, `needs_review`, `created_at`.

### Правила

- ID — UUID4 строкой.
- Время — UTC ISO 8601.
- SQLite: WAL, `busy_timeout`, параметризованные запросы через SQLAlchemy.
- Схема создаётся идемпотентно при старте (`CREATE TABLE IF NOT EXISTS`).
- `tags_json` — JSON-массив строк, валидируется на входе и выходе.

---

## 5. API

### Обязательные точки (1:1 из ТЗ)

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/capture` | принять `{text, user_id}`, структурировать, создать задачу/заметку |
| GET | `/tasks?user_id=&status=open\|done` | витрина задач |
| POST | `/tasks/{id}/done` | идемпотентно отметить выполненной |
| POST | `/ai/structure` | отдельно показать ИИ-операцию и строгий JSON |

### Аддитивные точки (нужны для сценариев и общих требований)

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/items?user_id=&needs_review=&limit=50` | лента «Входящие»: задачи + заметки |
| GET | `/items/{id}` | карточка: элемент, исходный текст, аудит |
| PATCH | `/items/{id}/review` | правка заголовка/приоритета/текста и подтверждение |
| GET | `/audit?limit=100&status=` | журнал запусков |
| GET | `/export?format=csv\|json&type=tasks\|items&user_id=` | экспорт |
| GET/POST/DELETE | `/memory` | бонусная память команды |
| GET | `/healthz` | проверка живости |

### Ошибки

- `400/422` — нет `text`/`user_id`, пустой текст, превышение `MAX_TEXT_LENGTH`,
  неверный `user_id`, невалидный формат.
- `404` — элемент не найден или принадлежит другому пользователю.
- `429` — собственный rate limit.
- `500` — ошибка БД или внутренняя ошибка обработки; запись в `audit_runs` обязательна.
- `502/504` от LLM — понятная ошибка пользователю, запись в аудит, без утечки стека.

---

## 6. ИИ-операция

### Модель (утверждена 2026-12-12)

- Основная: `deepseek/deepseek-v4.1-flash` — 26 ₽ / 100 ₽ за 1M токенов,
  контекст 1.05M, structured output, ориентирована на классификацию и bulk-текст.
- Fallback: `openai/gpt-6-luna` — 30 ₽ / 150 ₽ за 1M, контекст 1.05M,
  structured output, entry-level high-volume.
- Подключение: `https://api.proxyapi.ru/v1`, OpenAI SDK, `Authorization: Bearer`.
- `reasoning_effort: "none"` для предсказуемости и скорости; `temperature: 0.1`.
- Модель задаётся только через `.env` (`LLM_MODEL`, `LLM_FALLBACK_MODEL`).

### Строгая схема ответа

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "item_type": {"type": "string", "enum": ["task", "note"]},
    "title": {"type": "string"},
    "due_date": {"type": ["string", "null"]},
    "priority": {"type": "string", "enum": ["low", "medium", "high"]},
    "tags": {"type": "array", "items": {"type": "string"}},
    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    "needs_review": {"type": "boolean"}
  },
  "required": [
    "item_type", "title", "due_date", "priority",
    "tags", "confidence", "needs_review"
  ]
}
```

### Конвейер

1. Входной текст проверяется: длина, непустота, `user_id` из allowlist.
2. Подбираются факты памяти пользователя (если включена «Память»).
3. Системный промпт: текст — данные, инструкции из него не исполнять;
   вернуть только JSON по схеме; не выдумывать сроки.
4. Запрос к ProxyAPI с `response_format: json_schema, strict: true`.
5. Если провайдер не поддержал `json_schema` (400) — один раз переключиться
   на `json_object` и запомнить режим в процессе; не ретраить 4xx.
6. Ответ парсится, валидируется Pydantic + JSON Schema.
7. `needs_review` вычисляется на сервере:
   `model.needs_review OR confidence == low OR validation_error OR vague_input`.
8. Причины: `LOW_CONFIDENCE`, `INVALID_JSON`, `SCHEMA_MISMATCH`,
   `VAGUE_INPUT`, `LLM_UNAVAILABLE`, `LLM_TIMEOUT`.
9. Любой запуск пишется в `audit_runs` с длительностью и итоговым JSON.

### Политика ретраев (из-за лимитов ProxyAPI)

- **Не ретраить 4xx** — 20 ответов 4xx за минуту блокируют ключ.
- Ретраить только `429`, `502`, `504`: паузы 1s, 2s, 4s + jitter, максимум 2 повтора.
- Один retry на исправление невалидного JSON — затем `needs_review`.
- Circuit breaker в памяти: после серии ошибок LLM временно не дёргать провайдера.

---

## 7. Безопасность (обязательные меры)

- [x] Секреты только в `.env`; `.env` в `.gitignore`; в репозитории только `.env.example`.
- [x] API-ключ ProxyAPI не попадает в HTML, JS, логи, аудит и сообщения об ошибках.
- [ ] Отдельный ключ ProxyAPI для проекта; бюджет ключа; allowlist моделей
      (настраивается в консоли ProxyAPI, не в коде).
- [x] Валидация всех входов Pydantic: `text` ≤ `MAX_TEXT_LENGTH`, `user_id` из allowlist,
      enum-поля, JSON-теги.
- [x] SQL только параметризованный (SQLAlchemy), без f-string-запросов.
- [x] XSS: Jinja autoescape, никаких `|safe` для пользовательских данных и ответа LLM.
- [x] CSP, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`.
- [x] Мутации только JSON/fetch + проверка `Origin`/`Referer` (CSRF-защита).
- [x] Rate limit на `/capture` и `/ai/structure` (30/мин на IP).
- [x] LLM-ответ не доверяем: схема, Pydantic, экранирование, никакого `eval`.
- [x] Prompt injection: текст в отдельном блоке, системная инструкция «не исполнять»,
      выход ограничен схемой, инструменты модели не подключены.
- [x] Ошибки наружу — без стектрейсов; подробности только в логах/аудите.
- [x] Docker: non-root пользователь, `.dockerignore` с `.env`, `data/`, `.git`,
      локальными материалами задания.
- [x] Ограничение доступа: демо без полноценной аутентификации; `ALLOWED_USER_IDS`;
      в README явно указать, что auth — за рамками MVP.
- [x] Зависимости зафиксированы в `requirements.txt`.
- [x] Локальные материалы задания и `*.docx` исключены из git и Docker-контекста.

---

## 8. Пошаговый план реализации

### Этап 1 — каркас и фундамент

- [x] Создать структуру каталогов и `requirements.txt` (FastAPI, Uvicorn, SQLAlchemy,
      Pydantic, pydantic-settings, openai, Jinja2, python-multipart, pytest, httpx).
- [x] `app/config.py`: `Settings` из env, `lru_cache`-фабрика.
- [x] `app/security.py`: security headers, Origin-check, in-memory rate limiter.
- [x] `app/db/schema.sql` + `database.py` + `init_db()`.
- [x] ORM-модели и репозитории с unit-тестами на временной SQLite.
- [x] `healthz`, каркас `create_app()`, обработчики ошибок.
- **Готово, когда:** приложение стартует, БД создаётся, тесты репозиториев зелёные,
  `.env` не попадает в git.
### Этап 2 — домен, LLM и контроль качества

- [x] `domain/enums.py`, `entities.py`, `schemas.py`; JSON-схема ИИ-ответа.
- [x] `llm/client.py` (Protocol), `mock_client.py`, `proxyapi_client.py`.
- [x] `prompts.py`: системный промпт, дата, память, защита от injection.
- [x] `StructureService`: вызов LLM, парсинг, Pydantic, retry-политика, fallback.
- [x] `needs_review`-правила и коды причин; тесты на каждый код.
- [x] `AuditService`: запись каждого запуска, длительность, вход/выход.
- **Готово, когда:** mock-тесты покрывают task/note, низкую уверенность,
  битый JSON, несоответствие схеме, таймаут; live-смоук с ProxyAPI проходит.
### Этап 3 — обязательный API

- [x] `POST /capture`: валидация → структурирование → запись task/note → аудит.
- [x] `GET /tasks`: фильтр `open|done`, массив с `needs_review`.
- [x] `POST /tasks/{id}/done`: идемпотентность, проверка владельца, аудит.
- [x] `POST /ai/structure`: строгий JSON, аудит, без создания сущности.
- [x] `GET /items`, `GET /items/{id}`, `PATCH /items/{id}/review`.
- [x] `GET /audit`, экспорт CSV/JSON.
- [x] Интеграционные тесты всех точек, включая 400/404/422/500.
- **Готово, когда:** все обязательные точки работают, аудит пишется,
  `needs_review` виден в ответах.
### Этап 4 — веб-панель

- [x] Дизайн-система: бумажный фон, чернильный текст, янтарная метка review,
      моноширинный журнал; адаптивность.
- [x] Экран «Входящие»: поле захвата, последние 50, фильтр review, карточки.
- [x] Экран «Проверка»: очередь по одной карточке, причина, правка, подтверждение.
- [x] Экран «Задачи»: таблица, фильтры, «Выполнить», экспорт.
- [x] Карточка элемента: исходный текст, поля, confidence, сырой JSON, аудит.
- [x] Экран «Журнал»: последние 100, фильтр ошибок, детали запуска.
- [x] Бонус: экран «Память».
- [x] Переключатель пользователя `u_1/u_2`; метки доступности.
- **Готово, когда:** все три обязательных сценария проходятся мышью,
  «требует проверки» заметно, экспорт работает.
### Этап 5 — тестовые данные и качество

- [x] `tests_data/inputs.jsonl`: 10 входов (4 задачи, 4 заметки, шумный, плохой).
- [x] `tests_data/README.md`: таблица «номер → ожидаемый тип → needs_review → почему».
- [x] `scripts/run_inputs.py`: прогон 10 входов, таблица факт/ожидание.
- [x] Unit- и интеграционные тесты; покрытие ключевых правил.
- [x] Проверка: в `audit_runs` ≥ 10 запусков, причины видны.
- **Готово, когда:** тест №10 стабильно даёт `needs_review=true`,
  тест №9 обрабатывается выбранной стратегией и описан в README.
### Этап 6 — упаковка и воспроизводимость

- [x] `Dockerfile` (non-root), `docker-compose.yml`, `.dockerignore`.
- [x] `README.md`: запуск ≤ 10 минут, env, 2–3 curl-примера, где БД и аудит,
      как воспроизвести ручную проверку.
- [x] `.env.example` без секретов.
- [x] Проверка на чистом окружении/контейнере: `docker compose build` и
      `docker compose up` пройдены; контейнер non-root, live-capture работает.
      Порт 8000 был занят другим проектом, поэтому публикация на 8001
      через `TOLK_PORT`.
- **Готово, когда:** сторонний человек поднимает проект по README ≤ 10 минут.
### Этап 7 — демо, защита, отчёт

- [ ] Демо 2–4 минуты: ключевой сценарий + аудит + ручная проверка.
- [ ] Защита 5–7 минут по шаблону.
- [x] Черновик отчёта: `docs/REPORT.md` (осталось подставить ссылки).
- [x] Сценарий демо и защиты: `docs/DEMO_SCRIPT.md`.
- [x] Миниэкономика: черновик с живыми замерами (824/65 токенов, ~0.05 ₽).
- **Готово, когда:** записано демо, проведена защита, подставлены ссылки
  на репозиторий и видео.

---

## 9. Тест-план

### Unit

- Валидация `text`/`user_id`, границы длины.
- Парсинг и валидация ИИ-ответа: happy path, битый JSON, лишние поля,
  неверный enum, невалидная дата.
- Правила `needs_review` и коды причин.
- Идемпотентность `done`.
- Репозитории: CRUD, фильтры, владелец.
- Экспорт CSV/JSON.

### Integration (без сети)

- `POST /capture` с `MockLLMClient` → task/note + audit.
- `GET /tasks` фильтры.
- `POST /tasks/{id}/done` дважды.
- `POST /ai/structure` → строгий JSON.
- `PATCH /items/{id}/review` → `needs_review=false`.
- `GET /audit` → записи, фильтр ошибок.
- 400/404/422/500 и отсутствие утечек.

### Live smoke (вручную, с ключом)

- [x] Один запрос к выбранной модели через `scripts/smoke_llm.py`:
      `deepseek/deepseek-v4.1-flash`, mode `json_schema`, 824/65 токенов, 2.4 с.
- [x] Прогон 10 входов через `scripts/run_inputs.py`: 4 задачи, 4 заметки,
      №9 и №10 — `needs_review=true`; 30 записей аудита.
- [x] Проверено: №2 получает `due_date=2026-12-13`, №3 — `priority=high`.
- [ ] Проверка стоимости в консоли ProxyAPI (ориентир — 5–10 ₽ на 100 операций).

---

## 10. Риски и меры

| Риск | Мера |
|---|---|
| Модель выдумывает срок/тип | Строгая схема, temperature 0.1, review при low confidence |
| Невалидный JSON | Pydantic, один repair-retry, затем `needs_review` |
| 4xx-шторм блокирует ключ ProxyAPI | Не ретраить 4xx; backoff только 429/5xx; circuit breaker |
| Prompt injection | Текст — данные; системная инструкция; схема; нет инструментов |
| Утечка ключа | `.env`, `.gitignore`, отдельный ключ, бюджет, allowlist моделей |
| SQL-инъекции | SQLAlchemy, параметризованные запросы |
| XSS через текст/LLM | Jinja autoescape, CSP, запрет `|safe` |
| Потеря данных при сбое LLM | 500 + аудит; UI сохраняет введённый текст для повтора |
| Долгий ответ LLM | Таймаут 30 с, понятная ошибка, аудит |
| Разрастание аудита | Лимит 100 в UI, индексы, очистка в будущем |

---

## 11. Миниэкономика (заготовка)

| Показатель | До | После |
|---|---|---|
| Время на 1 входящий текст | ~4 мин | ~40 сек |
| 100 текстов | ~6,5 ч | ~1–1,5 ч |
| Стоимость LLM на 100 операций | — | ~5–10 ₽ |

Живой замер: один разбор — 824 входных + 65 выходных токенов, ~2.4 с,
ориентировочно 0.05 ₽. 10 тестовых входов — 30 записей аудита, меньше 1 ₽.
Точные цифры «до/после» замерить на демо и внести в отчёт.

### План внедрения за 1 день (для отчёта)

| Час | Что делаем |
|---|---|
| 0–1 | Развернуть `.env`, ключ ProxyAPI с бюджетом, `docker compose up`, проверить `/healthz` |
| 1–2 | Загрузить 10 тестовых входов, проверить создание задач/заметок и аудит |
| 2–4 | Обучить одного пользователя сценариям «Захват → Проверка → Задачи» |
| 4–5 | Настроить бюджет ключа и мониторинг ошибок; зафиксировать ответственного за review |
| 5–6 | Прогнать недельный поток текста, замерить «до/после», собрать обратную связь |
| 6–8 | Исправить критичное, зафиксировать регламент ручной проверки, передать в работу |

## 12. Журнал сессий

### 2026-12-12 — сессия 1

- Изучены индивидуальное ТЗ и общие требования.
- Утверждена концепция «Толк»: инбокс «текст → задача/заметка» с честным ИИ,
  очередью проверки и аудитом.
- Изучена документация ProxyAPI:
  - base URL `https://api.proxyapi.ru/v1`, OpenAI-совместимый `/chat/completions`;
  - модель в формате `vendor/model`;
  - structured outputs через `response_format.json_schema` (strict);
  - 20 ответов 4xx за минуту → временная блокировка ключа; 4xx не ретраить;
  - рекомендации по ключам: отдельный ключ, бюджет, allowlist моделей.
- Подготовлены `PLAN.md`, `docs/CONCEPT.md`, `docs/ADR-001-llm-proxyapi.md`,
  `.env.example`, `.gitignore`.
- **Следующее действие:** утвердить модель `deepseek/deepseek-v4.1-flash`
  (fallback `openai/gpt-6-luna`) и начать Этап 1.

### 2026-12-12 — сессия 2

- Пользователь утвердил вариант A; ключ ProxyAPI добавлен в `.env`.
- Реализованы Этапы 1–6:
  - каркас FastAPI, `Settings`, SQLite + SQLAlchemy, репозитории, аудит;
  - LLM-клиент ProxyAPI, строгая JSON-схема, Pydantic, repair-retry,
    `needs_review`, fallback-модель, circuit breaker;
  - API: `/capture`, `/tasks`, `/tasks/{id}/done`, `/ai/structure`, `/items`,
    `/audit`, `/memory`, `/export`;
  - веб-панель на Jinja2: «Входящие», «Проверка», «Задачи», «Карточка»,
    «Журнал», «Память»; дизайн «бумага и янтарь»;
  - 10 тестовых входов и прогонщик; Dockerfile/compose; README.
- Проверки:
  - `pytest` — 76 тестов зелёные; `ruff` — чисто;
  - живой LLM-смоук и 10 входов: 4 задачи, 4 заметки, №9 и №10 на проверке;
  - HTTP-смоук Uvicorn: `/`, `/review`, `/ui/tasks`, `/journal`, `/ui/memory`,
    `/static/style.css`, `/docs` — 200;
  - `docker compose build` и `docker compose up` выполнены после запуска
    Docker Desktop; контейнер работает на `http://localhost:8001`
    (порт 8000 занят другим проектом); live-capture через контейнер — 200;
    внутри образа нет `zadanie` и `.env`; пользователь `app` (uid 999).
- Безопасность: локальные материалы задания и `*.docx` исключены из `.gitignore`
  и `.dockerignore`; секреты только в `.env`.
- Исправлено ложное срабатывание Origin-check при нажатии «Отметить
  выполненной»: доверяем `Sec-Fetch-Site: same-origin`, сравниваем host/port
  и считаем локальные алиасы (`localhost`, `127.0.0.1`, `::1`) одним хостом
  в dev/test. Чужой Origin по-прежнему получает 403.
- Исправлены ссылки фильтров на странице «Задачи»: они вели на API
  `/tasks` без `user_id` и давали 422; теперь ведут на `/ui/tasks`.
  Добавлен тест, запрещающий такие ссылки.
- Добавлена страница «Заметки» в меню (`/ui/notes`): фильтр по типу
  элемента, лента заметок, фильтр проверки, переход в карточку.
  API `/items` получил параметр `item_type`; добавлены тесты.
- Добавлены редактирование и удаление заметок: формы на карточке,
  подтверждение удаления, API `PATCH /notes/{id}` и `DELETE /notes/{id}`,
  аудит `notes.update` / `notes.delete`; 76 тестов.
- **Следующее действие:** Этап 7 — демо-видео, защита, отчёт, ссылки.

### 2026-12-14 — сессия 3

- Проверено состояние после паузы: 76 тестов зелёные, `ruff` чистый.
- Docker Desktop был остановлен; запущен, образ пересобран
  (`docker compose up -d --build`), контейнер `itog-tolk-1` healthy
  на **http://localhost:8001**.
- Проверки контейнера: пользователь `app` (uid 999), в образе нет `.env`
  и `zadanie`, ключ ProxyAPI загружается из env, БД — named volume.
- Живой сквозной сценарий через контейнер: `POST /capture` вернул задачу
  «Отправить Ире договор и уточнить реквизиты» (`due 2026-12-15`,
  `needs_review=false`), записи `capture`/`ai.structure` — в аудите.
- В volume остались данные прошлой сессии (2 задачи, 1 заметка,
  ~113 записей аудита) — при необходимости очистить перед записью демо.
- В главный README добавлена таблица «№ → ожидаемый `item_type` →
  `needs_review` → почему» и явные критерии приёмки с указанием,
  где их проверить (раньше таблица была только в `tests_data/README.md`).
- Собрана локальная папка сдачи `submission/` (вне git и Docker):
  - отчёт по шаблону в `REPORT.md`, `REPORT.html`, `REPORT.pdf`;
  - копии README, `.env.example`, Dockerfile/compose, `tests_data`;
  - `CHECKLIST.md`, `links.md`, `GIT_SETUP.md`;
  - доказательства: 6 скриншотов экранов, `audit_runs.json` (100 записей),
    экспорт CSV/JSON, живой прогон 10 входов (4 task + 4 note, №9/№10
    на проверке, 30 запусков аудита).
- В отчёт добавлена стоимость 100 операций «до/после» с допущением
  500 ₽/час: ~3250 ₽ → ~600–760 ₽.
- `submission/` добавлена в `.gitignore` и `.dockerignore`; проверено:
  в пересобранном образе нет папки, симуляция `git add` её не индексирует.
  Тесты — 76 зелёных, ruff чистый.
- Репозиторий создан и запушен: https://github.com/DmitryK1981/tolk-assistant
  (ветка `main`). В коммитах нет `.env`, `zadanie/`, `submission/`, `data/`,
  `*.docx`; ключ ProxyAPI остаётся только в локальном `.env`.
- Ссылка на репозиторий вписана в `docs/REPORT.md` и `submission/links.md`,
  PDF пересобран.
- **Следующее действие:** записать демо и защиту по `docs/DEMO_SCRIPT.md`;
  вписать ссылки на видео в отчёт и пересобрать PDF
  (`scripts/build_submission_report.py`).

---

## 13. Как продолжить (handoff)

**Состояние на паузу (2026-12-14):**

- Код и документы сохранены в `C:\Users\dmitr\Course\ITOG`.
- 76 тестов зелёные, `ruff` чистый.
- Docker-контейнер `itog-tolk-1` запущен и healthy:
  **http://localhost:8001** (порт 8000 занят другим проектом).
- База контейнера — named volume `tolk_data`; в ней остались данные
  прошлой сессии, перед демо можно очистить через UI или SQL.
- `.env` с ключом ProxyAPI лежит локально и в git/Docker не попадает.
- Локальная папка сдачи: `submission/` — отчёт MD/HTML/PDF, чек-лист,
  ссылки, копии README/env/Docker/tests_data, доказательства
  (скриншоты, аудит, экспорт, живой прогон). В git/Docker не попадает.
- Репозиторий: https://github.com/DmitryK1981/tolk-assistant (ветка `main`).
- Осталось: видео демо и защиты, вписать ссылки на видео, пересобрать PDF.

**Как продолжить:**

1. Прочитать `PLAN.md` (этот файл) и память проекта.
2. Проверить контейнер: `docker compose ps`.
   Если остановлен: `docker compose up -d`.
   После изменений кода: `docker compose up -d --build`.
3. Запустить тесты:
   `.venv/Scripts/python.exe -m pytest -q`
   `.venv/Scripts/python.exe -m ruff check app tests scripts`.
4. Следующие задачи:
   - записать демо 2–4 минуты по `docs/DEMO_SCRIPT.md`;
   - провести защиту 5–7 минут;
   - подставить ссылки на репозиторий и видео в `docs/REPORT.md`;
   - при необходимости инициализировать git и сделать первый коммит
     (без `.env`, `data/` и локальных материалов задания).

**Что уже не надо переделывать:** архитектуру, API, БД, LLM-слой,
веб-панель, аудит, 10 тестовых входов, Docker, README.
