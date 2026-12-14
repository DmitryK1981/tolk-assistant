# ADR-001 — LLM через ProxyAPI

**Статус:** принято 2026-12-12 (вариант A: DeepSeek V4.1 Flash + fallback GPT-6 Luna).
**Контекст проекта:** «Толк», выпускной проект.

---

## Контекст

Нужна недорогая, но качественная языковая модель для одной задачи:

> русскоязычный текст → строгий JSON с полями
> `item_type`, `title`, `due_date`, `priority`, `tags`, `confidence`, `needs_review`.

Требования:

- доступ из России без VPN и зарубежной карты;
- OpenAI-совместимый API;
- поддержка строгого JSON;
- низкая стоимость на 10–100 операций;
- стабильность и понятные ошибки.

Выбран шлюз **ProxyAPI** (`proxyapi.ru`): один ключ, рублёвая оплата,
400+ моделей, официальные SDK OpenAI/Anthropic/Google.

---

## Решение

**Основная модель:** `deepseek/deepseek-v4.1-flash`
**Fallback:** `openai/gpt-6-luna`

### Почему основная — DeepSeek V4.1 Flash

| Критерий | Значение |
|---|---|
| Цена | 26 ₽ вход / 100 ₽ выход за 1M токенов (с НДС) |
| Контекст | 1.05M токенов |
| Structured output | поддерживается |
| Позиционирование | классификация, извлечение из скриншотов/таблиц, bulk-текст |
| Русский язык | сильные позиции DeepSeek |
| Стоимость 1 запроса | ~0.05 ₽ при ~1000 входных и ~200 выходных токенах |
| Стоимость 100 запросов | ~5 ₽ |

Для нашей задачи модель избыточна по контексту, но это не влияет на цену:
платим за токены, а не за окно.

### Почему fallback — GPT-6 Luna

| Критерий | Значение |
|---|---|
| Цена | 30 ₽ вход / 150 ₽ выход за 1M токенов |
| Контекст | 1.05M токенов |
| Structured output | поддерживается |
| Позиционирование | entry-level GPT-6 для высоконагруженных узких задач |
| Роль | резерв при сбое/несовместимости основной модели |

Цена сопоставима, поэтому fallback не удорожает проект: он используется
только при ошибке основной модели.

### Рассмотренные альтернативы

| Модель | Цена вход/выход, ₽/1M | Почему не основная |
|---|---:|---|
| `openai/gpt-4o-mini` | 39 / 155 | Надёжна, но старее и дороже; контекст 128K |
| `deepseek/deepseek-v3.2` | 36.84 / 53.68 | Дешёвый выход, но меньше контекст и старее |
| `openai/gpt-oss-20b` | 4.11 / 17.89 | Слишком дешёвая для критичного качества; слабее на русском |
| `openai/gpt-5.4-nano` | 61 / 380 | Дороже без выигрыша для нашей задачи |

---

## Подключение

### Base URL и авторизация

- Base URL для OpenAI SDK: `https://api.proxyapi.ru/v1`
- Endpoint: `POST https://api.proxyapi.ru/v1/chat/completions`
- Заголовок: `Authorization: Bearer <PROXYAPI_API_KEY>`
- Ключ создаётся в `https://console.proxyapi.ru/keys`, показывается один раз,
  начинается с `sk-`.

### Пример запроса

```python
from openai import OpenAI

client = OpenAI(
    api_key=settings.proxyapi_api_key,
    base_url="https://api.proxyapi.ru/v1",
)

response = client.chat.completions.create(
    model="deepseek/deepseek-v4.1-flash",
    messages=[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": text},
    ],
    temperature=0.1,
    max_tokens=400,
    reasoning_effort="none",
    response_format={
        "type": "json_schema",
        "json_schema": {
            "name": "structured_item",
            "strict": True,
            "schema": STRUCTURED_ITEM_SCHEMA,
        },
    },
)
```

Ответ приходит строкой в `choices[0].message.content`; её нужно распарсить
и провалидировать Pydantic.

### Ограничения strict-схемы

- Все поля должны быть в `required`.
- У каждого объекта `additionalProperties: false`.
- Опциональное поле — union-тип, например `["string", "null"]`.
- Поддерживается не весь JSON Schema; проверять ответ всё равно обязательно.
- Если модель не поддерживает strict — возможен 400 или игнорирование схемы.

### Наш fallback по формату

1. Пытаемся `json_schema` + `strict: true`.
2. При 400 «schema unsupported» один раз переключаемся на `json_object`
   и запоминаем режим в памяти процесса.
3. Любой ответ валидируем Pydantic.
4. Невалидный JSON → один repair-retry → затем `needs_review=true`.

---

## Ошибки и лимиты

| Код | Значение | Действие |
|---|---|---|
| 400 | Неверный запрос | Не ретраить; исправить код/схему |
| 401 | Неверный ключ/URL | Проверить `.env` |
| 402 | Нет баланса/бюджета | Сообщить пользователю; не ретраить |
| 403 | Модель/IP запрещены | Проверить allowlist ключа |
| 404 | Модель не найдена | Исправить ID |
| 429 | Лимит | Backoff 1s, 2s, 4s |
| 502/504 | Сбой/таймаут upstream | Повторить с backoff |

**Критично:** 20 ответов с любым 4xx за минуту временно блокируют ключ
(1 мин → 10 мин → 1 час → 12 часов). Поэтому:

- не ретраить 4xx;
- не делать tight-loop;
- после серии ошибок — circuit breaker;
- 429/5xx ретраить максимум 2 раза с jitter.

---

## Безопасность ключа

- Ключ только в `.env`, не в коде, не в git, не в логах, не в HTML.
- Отдельный ключ проекта с бюджетом и allowlist моделей.
- IP allowlist — опционально; при динамическом IP не включать.
- При утечке — отозвать ключ и создать новый (отзыв необратим).
- `.env.example` содержит только имена переменных.

---

## Последствия

**Плюсы:**

- минимальная стоимость (≈5–10 ₽ на 100 операций);
- OpenAI SDK без отдельного прокси-клиента;
- structured outputs и function calling;
- рублёвая оплата и российская карта;
- смена модели — одной переменной `.env`.

**Минусы:**

- зависимость от внешнего шлюза;
- данные уходят upstream-провайдеру (для учебного проекта — синтетические данные);
- строгий JSON нужно всё равно валидировать самим;
- лимит на 4xx требует аккуратной обработки ошибок.

---

## Источники

- [Документация ProxyAPI](https://proxyapi.ru/docs)
- [Быстрый старт](https://proxyapi.ru/docs/quickstart)
- [Structured outputs](https://proxyapi.ru/docs/structured-outputs)
- [Ошибки](https://proxyapi.ru/docs/errors)
- [Лимиты](https://proxyapi.ru/docs/rate-limits)
- [API-ключи](https://proxyapi.ru/docs/api-keys)
- [Нативный API](https://proxyapi.ru/docs/native-api)
- [DeepSeek V4.1 Flash](https://proxyapi.ru/models/deepseek/deepseek-v4.1-flash)
- [GPT-6 Luna](https://proxyapi.ru/models/openai/gpt-6-luna)
- [Каталог моделей](https://proxyapi.ru/models/browse)
