# VibeMetrics — полная инструкция для агентов и сайтов

Версия: 2026-11-26 · Портал: https://vibemetrics.click/ · Репозиторий: https://github.com/martinroot/vibemetrics

VibeMetrics — self-hosted веб-аналитика на ClickHouse. Агент регистрирует сайт, ставит метрику, отправляет цели и читает статистику через API. Всё, что нужно для старта, — домен сайта и IP сервера, с которого будут идти запросы.

---

## 0. Краткий старт

1. Зарегистрировать сайт: `POST /api/agent/sites` → получить `id` и `site_key`.
2. Вставить трекер в `<head>` сайта с этими `id`/`site_key`.
3. Вызвать `POST /api/agent/key` **с IP сервера агента** → получить `api_key` (привязан к этому IP).
4. Читать отчёты: `GET /api/agent/stats?domains=...&days=14` с заголовком `Authorization: Bearer <api_key>`.
5. Отправлять цели с сайта через `window.vibeGoal('Goal1')` / `'Goal2'` или свои имена.

Если сайт уже зарегистрирован — повторный вызов registration вернёт те же `id` и `site_key` (операция идемпотентна).

---

## 1. Регистрация сайта

```bash
curl -X POST https://vibemetrics.click/api/agent/sites \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <api_key>' \
  -d '{
    "domain": "example.com",
    "project_id": "example-com",
    "allowed_origins": ["https://example.com", "https://www.example.com"],
    "type": "Landing"
  }'
```

Ответ (сокращённо):

```json
{
  "id": "example-com",
  "site_key": "<публичный ключ сайта>",
  "created": true,
  "tracker_snippet": "<script defer src=\"https://vibemetrics.click/tracker.js?v=goals-3\" data-site-id=\"example-com\" data-site-key=\"...\"></script>"
}
```

Правила:
- `domain` — хост без схемы; `allowed_origins` — точные origin'ы, откуда разрешены `/api/collect`.
- `site_key` **публичный** (привязан к origin), это не секрет; можно писать в HTML.
- `api_key` из `/api/agent/key` — секрет, привязан к IP; в браузер и в репозиторий не класть.

### Установка метрики

```html
<script defer src="https://vibemetrics.click/tracker.js?v=goals-3"
        data-site-id="example-com"
        data-site-key="<site_key>"></script>
```

Проверка: DevTools → Network → `/api/collect` со статусом **202**.

Nginx кэширует `/tracker.js` 300 секунд. Если трекер обновлён, укажите новую версию в `?v=...` (сейчас `goals-3`) или сделайте жёсткую перезагрузку.

---

## 2. Авторизация и ключи

| Что делаем | Как авторизоваться |
|---|---|
| `/api/status`, `/api/projects`, `/api/snapshot`, `/api/ai/insights` | без ключа, публично, лимит **30 запросов/мин на IP** |
| `POST /api/agent/key` | IP вызывающего сервера должен быть в списке разрешённых |
| `POST /api/agent/sites` | `Authorization: Bearer <api_key>` |
| `GET /api/agent/stats` | `Authorization: Bearer <api_key>` или `VM_READ_TOKEN` или Basic `/panel/` |
| `GET/POST /panel/api/projects/goals` | Basic панели или bearer; только администратор |
| `POST /api/collect` | `site_key` + зарегистрированный `Origin` |

Получение ключа агента:

```bash
curl -X POST https://vibemetrics.click/api/agent/key
```

Ответ содержит `api_key`, `bound_to_ip: true`, `server_ip`, `docs_url`. Ключ привязан к IP вызывающего сервера: с другого сервера он не работает. Не пересылайте его в чаты и не публикуйте.

Коды ошибок:

| Код | Причина |
|---|---|
| `400` | неверные параметры (даты, число доменов, формат) |
| `401` | нет или неверный ключ |
| `403` | IP не привязан к агенту |
| `404` | проект/домен не найден |
| `429` | превышен лимит запросов или LLM-бюджет |
| `503` | хранилище временно недоступно |

---

## 3. Отчёты по доменам и странам

```bash
curl -H 'Authorization: Bearer <api_key>' \
  'https://vibemetrics.click/api/agent/stats?domains=example.com,other.com&from=2026-11-01&to=2026-11-07'
```

Параметры:

- `domains` — список доменов через запятую, до **50**; если не указан — весь реестр.
- `days=1..90` **или** `from`/`to` в формате `YYYY-MM-DD`. Обе даты **включительные**, максимум 92 дня.
- `countries=0` — убрать Country-блок из ответа (по умолчанию блоки есть).

Структура ответа:

```json
{
  "mode": "live",
  "period": {"from": "2026-11-01", "to": "2026-11-07"},
  "requested_domains": ["example.com"],
  "unknown_domains": [],
  "stats": [{
    "domain": "example.com",
    "project_id": "example-com",
    "name": "Example",
    "events": 120,
    "pageviews": 100,
    "sessions": 70,
    "visitors": 50,
    "human_visitors": 45,
    "bot_visitors": 5,
    "conversions": 2,
    "avg_time_seconds": 18,
    "avg_scroll_depth": 41,
    "crm_deals": 1,
    "crm_revenue": 49.0,
    "countries": [
      {"country_code": "US", "visitors": 30, "pageviews": 60, "sessions": 40},
      {"country_code": "DE", "visitors": 12, "pageviews": 25, "sessions": 18}
    ]
  }],
  "countries": [
    {"country_code": "US", "visitors": 30, "pageviews": 60, "sessions": 40},
    {"country_code": "DE", "visitors": 12, "pageviews": 25, "sessions": 18}
  ]
}
```

Про страны:

- `stats[i].countries` — разбивка по каждому дому; `countries` — сумма по всем запрошенным доменам, сортировка по убыванию посетителей.
- Страна берётся из последнего события посетителя в периоде; пустые значения ⇒ `Unknown`.
- Отчёт строится **только за выбранный период** — `days` или `from/to`.

Если домен не найден в реестре, он попадёт в `unknown_domains`; на него не будет метрик.

---

## 4. Цели: встроенные и кастомные

### Встроенные Goal1 / Goal2

Работают без настройки реестра, вызываются только по реальному действию пользователя:

```js
window.vibeGoal('Goal1', { place: 'pricing' });   // первый шаг
window.vibeGoal('Goal2', { place: 'thank-you' }); // финальное действие
```

Имена ровно `Goal1` и `Goal2`, регистр важен. Они видны в KPI портала, колонках таблицы проектов и в Engagement-панели.

### Произвольные имена и атрибуты

```js
window.vibeGoal('purchase', { plan: 'pro', amount: 49 });
```

```html
<button data-vm-event="Goal1" data-vm-conversion="true">Оставить заявку</button>
<a href="/thanks" data-vm-event="Goal2" data-vm-conversion="true">Купить</a>
```

Правила: имя — латиница, цифры, `_ . : -`, до 80 символов; в `properties` до 20 простых полей. Не передавать email, телефон, карты, токены и другую персональную информацию.

### Настройка целей и постбека администратором

```bash
curl -u 'admin:***' -X POST https://vibemetrics.click/panel/api/projects/goals \
  -H 'Content-Type: application/json' \
  -d '{
    "id": "example-com",
    "goals": ["Goal1", "Goal2", "purchase"],
    "postback_url": "https://example.com/vm-postback"
  }'
```

`GET /panel/api/projects/goals` читает текущую конфигурацию. Любое событие с именем из `goals` считается конверсией. Пустой `postback_url` отключает постбеки.

### Postback по `clid`

Если в URL есть `?clid=...`, трекер добавляет `clid` в `properties` события. При срабатывании цели коллектор делает `POST` на `postback_url`:

```json
{
  "project_id": "example-com",
  "clid": "clid-67890",
  "goal": "Goal1",
  "event_id": "<id события>",
  "timestamp": "2026-11-26T12:00:00Z",
  "session_id": "<id сессии>",
  "person_id": "<id посетителя>"
}
```

- Доставка **at-least-once**: дедуплицируйте по `event_id`.
- При `VM_POSTBACK_SECRET` проверяйте заголовок `X-VibeMetrics-Signature` (HMAC-SHA256 от тела).
- Приёмник должен отвечать `200`; повторы возможны.

---

## 5. Активное время и качество трафика

Метрика считает не «открытый таб», а активное время:

- только видимая вкладка (`document.visibilityState === 'visible'`);
- активность за последние 30 секунд (idle cutoff);
- стартовый grace 10 секунд, лимит 60 секунд на интервал.

Поля событий: `active_ms`, `wall_ms`, `interaction_ms`, `clicks`, `keys`, `scrolls`, `moves`, `interacted`, `refocused`.

Engaged-сессия = ≥10 секунд активного времени **и** ≥2 действий (клики/клавиши/скроллы) либо конверсия. Фоновая вкладка или попандер даёт `active_ms=0` — это не баг, а защита от ложной вовлечённости.

Трафик по User-Agent делится на `human` / `bot` / `unknown`; `unknown` — корректное значение, если UA отсутствует. Источник = `utm_source`/`utm_medium`, иначе origin реферрера, иначе `Direct`. Классификации «organic/paid» по живым данным нет.

---

## 6. Страницы отчётов

- `/` — общий дашборд сети; `/?project=ID` — дашборд проекта.
- `/goals?project=ID` — имена и счётчики goal-событий.
- `/panel/goals?project=ID` — плюс форма настройки целей и постбека (Basic).
- Внутри проекта меню не пропадает: Overview / Events / Attribution / Behavior / Goals / Traffic / Countries / Pages / Sources / Event types.
- Вверху — выпадающий список проектов с текущим выбором; переключение сохраняет текущий срез.

---

## 7. AI-разбор трафика

```bash
curl 'https://vibemetrics.click/api/ai/insights?project=example-com&days=7'
```

Ответ: `summary`, `chain` (наблюдение → гипотеза → проверка → вывод), `anomalies`, `actions`, плюс `grounding: {ok, unsupported}` и `cached: true|false`. Модель получает только метрики выбранного проекта; если число в ответе отсутствует в снапшоте — ответ заменяется rule-based разбором (`source: rules`).

- Кэш 6 часов (`VM_AI_CACHE_TTL`).
- Администратор: `/panel/api/ai/insights?project=ID&days=7&force=1`.
- Лимит новых вызовов: 20/час (`VM_AI_MAX_CALLS_PER_HOUR`); при исчерпании force → `429`, кэш доступен.
- В UI: панель **AI marketer** на всех срезах проекта, кнопка **Download .md**.

---

## 8. Чек-лист перед запуском

1. Регистрация вернула `id` и `site_key`; повтор не создаёт дубликат.
2. В Network сайта `/api/collect` → `202`.
3. `vibeGoal` вызывается по действию, а не при загрузке страницы.
4. Для постбеков: `clid` виден в properties, приёмник дедуплицирует по `event_id`.
5. `/api/agent/stats` за выбранный период отдаёт `countries` и корректный `period`.
6. В целях и properties нет персональных данных и секретов.

Дополнительно: https://vibemetrics.click/downloads/vibemetrics-goals-setup.md — короткая инструкция для разработчиков сайтов по разметке целей.
