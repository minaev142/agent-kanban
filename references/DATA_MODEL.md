# Модель данных и state machine

Все JSON — UTF-8. Основные записи атомарны через sibling temporary file и `replace`. Не используй пользовательский снимок как шаблон: чистые файлы находятся в `../templates/`.

## 1. `kanban.json`

```json
{
  "project": "Kimi Kanban",
  "updated": "2026-12-07",
  "note": "",
  "columns": ["Выполняется", "На паузе", "Готово", "Черновик", "Готово к запуску", "Требуется действие", "На проверке", "Заблокировано"],
  "cards": [],
  "groups": [],
  "revision": 0
}
```

- `project`: обязательная непустая строка.
- `updated`: серверная локальная дата `YYYY-MM-DD` при записи.
- `note`: свободный текст; frontend показывает под доской, если непустой.
- `columns`: непустой список уникальных непустых строк. Нормализация описана в SPEC.
- `cards`: list[Card], порядок массива определяет порядок отображения.
- `groups`: list[Group].
- `revision`: optimistic concurrency token; при успешной записи = previous current + 1.

## 2. `Group`

```json
{"id":"gr-1","name":"Релиз 1"}
```

ID стабилен и уникален. Имя непустое. UI дополнительно запрещает case-insensitive duplicate. Удаление группы обнуляет `groupId` у карточек.

## 3. `Card`

Нормализованная новая задача:

```json
{
  "kind": "task",
  "title": "Пример",
  "column": "Черновик",
  "epicId": null,
  "groupId": null,
  "workspace": "C:/absolute/existing/workspace",
  "period": "",
  "sessions": 0,
  "summary": "",
  "sessionsRef": "",
  "acceptanceCriteria": [],
  "id": "KAN-1",
  "attachments": [],
  "previousSessions": [],
  "execution": {
    "sessionId": null,
    "apiBaseUrl": "",
    "status": "not_started",
    "resultSummary": "",
    "error": null,
    "errorDetails": null,
    "failedAt": null,
    "lastPrompt": "",
    "lastSessionUpdatedAt": "",
    "permissionMode": "yolo",
    "planMode": false,
    "acceptanceStage": "",
    "model": "kimi-code/k3.1-pro"
  }
}
```

Для task с `epicId` дополнительно нормализуются:

```json
{
  "execution": {
    "contextSyncedAt": null,
    "forkedFrom": null,
    "forkSourceVersion": null
  }
}
```

После создания fork появляются `forkCreatedAt`; после запусков/опросов могут быть `sessionCreatedAt`, `startedAt`, `completedAt`, `lastSeenAt`, `promptId`. Это динамические поля, не удалять их при сохранении unrelated edit.

### Ограничения

- `kind`: только `task` или `epic`; отсутствующий/неизвестный при schema normalization становится task, затем валидация.
- `id`: стабильная непустая уникальная строка; генерация по max numeric suffix.
- `title`: обязательная непустая строка.
- `column`: обязан точно входить в columns.
- epic: `epicId:null`; task: либо null, либо ID существующего epic, не собственный ID.
- `groupId`: null или существующий group ID.
- `sessions`: integer >=0, не bool по смыслу; UI 0..9999.
- `acceptanceCriteria`, `attachments`, `previousSessions`: list.
- `period`, `summary`, `sessionsRef`, `workspace`: string.
- `execution`: object.
- Backend не ограничивает title/summary теми же max lengths, что HTML form; UI ограничения 200/5000/10000 и sessionsRef 1000.
- Backend валидация не требует, чтобы workspace входил в реестр; существование проверяется при создании сессии.

### Удаление

Удаление card не каскадно удаляет children и не отменяет/не удаляет Kimi session. Children эпика получают `epicId:null`. Вложения остаются в Kimi, но доступ через удалённую карточку исчезает.

## 4. `Attachment`

```json
{
  "fileId": "f_...",
  "name": "image.png",
  "mediaType": "image/png",
  "size": 59874,
  "createdAt": "2026-12-07T10:00:00Z",
  "promptId": "kanban-<32hex>"
}
```

`createdAt` берётся из Kimi metadata либо из времени начала prompt. Связь fileId→card обязательна при download. Одинаковый fileId у другой карточки не даёт права скачивания через эту карточку.

## 5. `previousSessions`

При recreate fork прежний execution копируется целиком в массив. Затем execution заменяется минимальным объектом:

```json
{"sessionId":null,"status":"not_started","resultSummary":"","error":null}
```

Последующие ensure/read normalization снова добавляют defaults. Это отличается от legacy `sessions` и `sessionsRef`, которые recreate не меняет.

## 6. Execution state machine

Состояния и labels:

| Код | UI |
|---|---|
| `not_started` | Не запущено |
| `running` | Выполняется |
| `attention` | Требуется действие |
| `completed` | На проверке |
| `failed` | Ошибка |
| `cancelled` | Остановлено |
| `blocked` | Заблокировано (label определён, автоматический refresh использует failed) |

Основные переходы:

```text
открытие карточки без session → ensure_session → not_started + sessionId
prompt accepted/queued        → running
session activity != idle      → running
pending interaction           → attention
abort API success             → cancelled
submit exception              → failed (+ errorDetails.stage=submit)
session failed или был failed → failed + column Заблокировано
idle completed после running/attention → completed + column На проверке
idle cancelled после running/attention → cancelled
other idle после running/attention     → completed + column На проверке
recreate fork                 → not_started с новой session, old в previousSessions
```

Column guards:

- prompt running: не менять ручные `На паузе` и `Готово`, иначе `Выполняется`;
- session running: менять только `Черновик`, `Готово к запуску`, `Требуется действие` на `Выполняется`;
- attention: не менять `На паузе` и `Готово`, иначе `Требуется действие`;
- failed: всегда `Заблокировано`;
- manual accept: `Готово` + completed;
- manual rework: `Выполняется`, execution.status не меняется этим действием.

`running`, `attention`, `completed` очищают error/errorDetails/failedAt. Summary заполняется один раз при переходе в completed из другого состояния; completedAt сохраняется при последующих refresh.

## 7. Контекст

REST response context: `{used:number}`; WS context: `{used:number,limit:number}`. Значения неотрицательные. Вычисление latest usage/compaction — по timestamps, не по сумме всех turns. `limit=0` означает неизвестный limit, frontend может взять model max.

Compaction SSE:

```json
{
  "sessionId":"session_...",
  "status":"completed",
  "trigger":"manual",
  "tokensBefore":100000,
  "tokensAfter":20000
}
```

При failed вместо token fields — `message`.

## 8. `kanban_projects.json`

```json
[
  {
    "id": "smartcom",
    "name": "Kimi Kanban",
    "root": "C:/Apps/KimiKanban",
    "dataFile": "C:/Apps/KimiKanban/kanban.json",
    "workspaces": ["C:/Apps/KimiKanban"]
  }
]
```

Все пути должны быть вычислены на целевой машине. Пример выше — Windows; на Linux допустимы `/opt/KimiKanban` и `/home/user/KimiKanban`, на macOS `/Users/user/Apps/KimiKanban`. Список непустой. Дополнительные workspace links автоматически merge при чтении реестра, даже если ещё не записаны в файл. Пути сериализуются как JSON strings с separators текущей ОС; не конвертируй их вручную через string replace. Сравнение identity использует `Path.resolve()` и `os.path.normcase`, поэтому case semantics остаются платформенными.

Ответ создания/подключения:

```json
{"projects":[...],"project":{...},"created":true}
```

`created` здесь означает создание registry entry через create flow; повторное подключение existing file возвращает false.

## 9. `kanban_notifications.json`

```json
[
  {
    "id":"notification-<32hex>",
    "projectId":"smartcom",
    "cardId":"KAN-1",
    "cardTitle":"Пример",
    "kind":"status",
    "title":"KAN-1 — Пример",
    "message":"Статус: Черновик → Выполняется",
    "createdAt":"2026-12-07T10:00:00+00:00",
    "readAt":null
  }
]
```

Kinds: `status`, `action_required`, `connection`. `GET` возвращает только unread, newest first:

```json
{"items":[...],"unreadCount":1}
```

Append хранит только последние 2000; mark read сохраняет полный текущий массив и timestamp. Это не per-project store: фильтрация происходит при открытии ссылки, а не в GET.

## 10. `.kimi-code/mcp.json`

HTTP:

```json
{"mcpServers":{"docs":{"url":"https://example/mcp","bearerTokenEnvVar":"DOCS_TOKEN","enabled":true}}}
```

stdio:

```json
{"mcpServers":{"local":{"command":"npx","args":["-y","some-server"],"enabled":true}}}
```

SSE legacy:

```json
{"mcpServers":{"legacy":{"url":"https://example/sse","transport":"sse","enabled":true}}}
```

Не записывать значение токена в config. `bearerTokenEnvVar` — только имя переменной.

## 11. Skills

Skill не имеет отдельного JSON index. Filesystem является источником истины:

```text
<root>/.agents/skills/my-skill/SKILL.md
<root>/.agents/skills/standalone.md
<root>/.kimi-code/skills/other/SKILL.md
```

API item: `{name,description,path,directory,kind}`, где directory — именно `.agents/skills` или `.kimi-code/skills`, kind — `directory`/`file`.

## 12. Даты и revision

- `utcnow()` — timezone-aware UTC ISO string.
- Kimi timestamps могут быть `Z` или offset; сравнения context sync используют строки как в эталоне.
- `updated` доски — date, не datetime.
- При conflict никакие изменения, notifications и SSE последующей записи не создаются.
- Read normalization происходит в памяти и не увеличивает revision; create/connect существующей доски явно пишет и увеличивает.

## 14. Universal provider extensions

Универсальная версия добавляет в project registry:

```json
{
  "defaultProviderId": "claude-code",
  "defaultModel": "provider-specific-model-id"
}
```

Execution карточки расширяется без удаления Kimi fields:

```json
{
  "execution": {
    "providerId": "claude-code",
    "sessionId": "opaque-session-reference",
    "model": "provider-specific-model-id",
    "providerMeta": {},
    "forkMode": "",
    "queueMode": "",
    "capabilitySnapshot": {}
  }
}
```

- `providerId` обязателен после создания universal session.
- `sessionId` opaque и интерпретируется только provider adapter.
- `providerMeta` содержит native refs, но никогда credentials. В browser отдавать allowlist.
- `forkMode`: `native` или `context_relay`; пустое — fork ещё не создавался.
- `queueMode`: `native` или `board`.
- `capabilitySnapshot` диагностический, перед операцией capabilities перепроверяются.
- Старые карточки с Kimi session и без providerId мигрируются как `kimi`. Новая карточка наследует project default.
- Provider неизменен, пока execution содержит sessionId. Явная новая session архивирует старый execution в previousSessions.
- Parent/child должны иметь один providerId.

`kanban_providers.json` — глобальный non-secret registry, шаблон в `../templates/kanban_providers.json`. Custom config хранит executable/args/module/env variable names, но не tokens. Ошибка одного provider не делает весь registry недоступным.

Canonical provider-neutral MCP config для новой реализации — `.kanban/mcp.json`; `.kimi-code/mcp.json` импортируется Kimi adapter как legacy. Skills canonical source — `.agents/skills`, provider-specific exports не удаляют исходник.
