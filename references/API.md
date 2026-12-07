# HTTP, SSE и upstream Kimi API

Base URL доски в штатном запуске: `http://127.0.0.1:8766`. Во всех маршрутах, кроме `/api/projects`, поддержан query `project=<projectId>`; default `smartcom`.

## 1. Общий контракт

- Success: HTTP 200, JSON UTF-8 либо static bytes; `Cache-Control:no-store`.
- Ошибка: `{ "error": "..." }`.
- 400 — invalid JSON/UTF-8/ValueError; 404 — NotFound; 409 — Conflict/revision; 502 — KimiError; 500 — OSError/unexpected.
- JSON Content-Length: 1 byte..4 MiB. Multipart prompt: до 50 MiB.
- Методы только GET/POST/PUT; unsupported route — 404.
- IDs в path URL-encoded; server делает unquote. Query парсится стандартно.

## 2. Static

| Метод | Path | Ответ |
|---|---|---|
| GET | `/`, `/kanban.html` | HTML UTF-8 |
| GET | `/kanban.css` | CSS |
| GET | `/kanban.js` | `text/javascript` |
| GET | `/favicon.ico`, `/assets/favicon.png` | PNG bytes `image/png` |

Любой другой static path не обслуживается произвольно из filesystem.

## 3. Доска и проекты

| Метод | Path | Body/query | Success |
|---|---|---|---|
| GET | `/api/kanban` | project | нормализованная Board |
| PUT | `/api/kanban` | полная Board с revision | сохранённая Board |
| GET | `/api/projects` | — | `{items,defaultProjectId:"smartcom"}` |
| POST | `/api/projects` | create или connect | `{projects,project,created}` |
| PUT | `/api/project/workspaces` | `{workspaces:[path],root}` | `{projects,project}` |

Create body:

```json
{"name":"Необязательно","id":"optional-id","workspaces":["C:/one","C:/two"],"root":"C:/one"}
```

Наличие ключа `workspaces` выбирает create flow. Connect body:

```json
{"path":"C:/project или C:/project/kanban.json","name":"Необязательно","id":"optional-id"}
```

PUT доски требует полный объект. Он не patch endpoint: отсутствующие cards могут быть нормализованы в пустой list и фактически удалить карточки. Frontend всегда отправляет полный snapshot.

События PUT: для каждой изменённой существующей/новой карточки — `card`; для удалённых — `cardRemoved`; notifications при column/status changes. Новые карточки получают ID в ensure_schema.

## 4. Health, models, usage

| Метод | Path | Success |
|---|---|---|
| GET | `/api/kimi/health` | `{available,cliInstalled,requiresAuthentication}` |
| POST | `/api/kimi/start` | `{available:true}` либо 502 |
| GET | `/api/kimi/models` | upstream data, обычно `{items:[Model]}` |
| GET | `/api/kimi/usage` | upstream OAuth usage |

Model fields, используемые UI: `model`, `display_name`, `max_context_size`.

Usage fields: `quota.usages.limit5h.usedRatio/resetAt`, `monthCode` или `monthTotal` с теми же полями.

## 5. Сессии и диалог

| Метод | Path | Body | Success |
|---|---|---|---|
| POST | `/api/cards/{id}/session` | empty | `{card}` |
| GET | `/api/cards/{id}/messages` | `page_size=30&before_ordinal=N` | MessagesPage |
| GET | `/api/cards/{id}/status` | — | `{card,session,interaction}` |
| POST | `/api/cards/{id}/prompt` | multipart | `{prompt,card}` |
| POST | `/api/cards/{id}/compact` | `{instruction:string}` | `{result,card}` |
| POST | `/api/cards/{id}/permission` | `{permissionMode}` | `{card,result}` |
| POST | `/api/cards/{id}/abort` | empty | `{card,result}` |
| GET | `/api/cards/{id}/skills` | — | upstream `{skills:[...]}` |
| GET | `/api/cards/{id}/attachments/{fileId}` | — | bytes + attachment Content-Disposition |

MessagesPage:

```json
{
  "card":{},
  "session":{},
  "messages":[{"id":"...","role":"assistant","content":[{"type":"text","text":"..."}],"created_at":"...","turn_ordinal":1}],
  "context":{"used":123},
  "hasMore":false,
  "nextBeforeOrdinal":null,
  "interaction":null
}
```

До session создания messages возвращает card с null session и пустые messages; session POST сам создаёт session. `page_size` 1..200; before_ordinal integer >=0. На первой странице добавляются queued:

```json
{"id":"...","role":"user","content":[],"created_at":"...","status":"queued","queue_position":1}
```

Multipart fields:

```text
text=<string>
permissionMode=manual|yolo|auto
model=<model id>
planMode=true              (только если true)
acceptanceStage=planning|running|...
skills=[{"name":"...","path":"...","args":"..."}]
files=<binary>             (повторяемое поле)
```

Ответ prompt может иметь `status:"queued"`, `prompt_id`, `user_message_id`, `content`, `created_at`.

Attachment Content-Type из card metadata, Content-Disposition `attachment; filename*=UTF-8''...`. Несобственный fileId — 404. Важно: upstream fetch происходит до ownership check в нормативном коде, но наружу bytes не выдаются.

## 6. Эпики и interactions

| Метод | Path | Предусловие | Success |
|---|---|---|---|
| POST | `/api/cards/{childId}/sync` | child.epicId, новые parent messages | результат prompt |
| POST | `/api/cards/{epicId}/collect` | kind epic, >=1 child | результат prompt |
| POST | `/api/cards/{childId}/recreate` | child.epicId, session idle | `{card}` нового fork |
| POST | `/api/cards/{id}/interactions/{interactionId}` | payload frontend | `{result,card}` |

Approval payload:

```json
{"kind":"approval","decision":"approved"}
```

Decisions: approved/rejected/cancelled. Question examples:

```json
{"kind":"question","answers":{"q1":{"kind":"single","option_id":"yes"}},"method":"click"}
{"kind":"question","answers":{"q2":{"kind":"multi","option_ids":["a","b"]}},"method":"click"}
{"kind":"question","answers":{"q3":{"kind":"other","text":"свой ответ"}},"method":"click"}
{"kind":"question","answers":{"q4":{"kind":"multi_with_other","option_ids":["a"],"other_text":"ещё"}},"method":"click"}
{"kind":"question","dismissed":true}
```

## 7. Уведомления и SSE

| Метод | Path | Body | Success |
|---|---|---|---|
| GET | `/api/notifications` | — | `{items,unreadCount}` |
| POST | `/api/notifications/read` | `{id}` или `{all:true}` | тот же unread snapshot |
| GET | `/api/events` | project | бесконечный SSE |

SSE начало:

```text
retry: 3000

event: notifications
data: {"items":[],"unreadCount":0}

```

Последующие события имеют `id: N`, `event: TYPE`, однострочный JSON `data`. Keepalive: `: keepalive`. Types:

- `notifications`: `{items,unreadCount}`;
- `card`: `{projectId,card}`;
- `cardRemoved`: `{projectId,cardId}`;
- `context`: `{sessionId,context:{used,limit?}}`;
- `compaction`: `{sessionId,status,trigger?,tokensBefore?,tokensAfter?,message?}`.

## 8. Markdown, PlantUML, picker

| Метод | Path | Body/query | Success |
|---|---|---|---|
| GET | `/api/files/markdown?path=...` | path | `{path,name,content}` |
| POST | `/api/files/markdown` | `{path,content}` | `{path,backup,content}` |
| GET | `/api/files/plantuml?path=...` | path | `{path,name,content}` |
| POST | `/api/files/plantuml` | `{path,content}` | `{path,backup,content}` |
| POST | `/api/plantuml/render` | `{source}` | `{image:<base64>,mediaType:"image/svg+xml"}` |
| POST | `/api/system/select-path` | `{kind,initialPath}` | `{path,cancelled}` |

Picker kind: directory/markdown/plantuml/kanban. Non-Windows — 400. Отмена не ошибка. Все file paths URL-encoded. Relative file path разрешается от root выбранного проекта.

## 9. Skills и MCP

| Метод | Path | Body | Success |
|---|---|---|---|
| GET | `/api/project/skills` | — | `{items,project}` |
| POST | `/api/project/skills` | `{path}` | `{items,added,path}` |
| GET | `/api/project/mcp` | — | `{items,project}` |
| POST | `/api/project/mcp` | action object | `{items,name}` |
| POST | `/api/project/mcp/test` | `{name}` | `{name,success,output}` |

MCP upsert HTTP:

```json
{"action":"upsert","name":"docs","transport":"http","target":"https://host/mcp","bearerTokenEnvVar":"TOKEN_NAME","enabled":true}
```

stdio:

```json
{"action":"upsert","name":"local","transport":"stdio","target":"npx","args":["-y","server"],"enabled":true}
```

SSE использует transport sse + target. Toggle: `{action:"toggle",name,enabled}`. Delete: `{action:"delete",name}`.

## 10. Upstream Kimi API, используемый backend

| Метод | Upstream path | Назначение |
|---|---|---|
| GET | `/api/v1/healthz` | health, data envelope |
| GET | `/api/v1/kap.md` | Desktop discovery validation |
| GET | `/api/v1/models` | models |
| GET | `/api/v1/oauth/usage` | quota |
| POST | `/api/v1/sessions` | новая session |
| GET | `/api/v1/sessions/{sid}` | session activity/outcome |
| POST | `/api/v1/sessions/{sid}:fork` | fork с title+metadata |
| GET | `/api/v1/sessions/{sid}/agents/main/turns?page_size=N[&before_ordinal=N]` | история |
| POST | `/api/v1/sessions/{sid}/prompts` | prompt/queue |
| GET | `/api/v1/sessions/{sid}/prompts` | queued |
| POST | `/api/v1/sessions/{sid}:compact` | compact |
| POST | `/api/v1/sessions/{sid}:cancel` | abort |
| POST | `/api/v1/sessions/{sid}/profile` | permission profile |
| GET | `/api/v1/sessions/{sid}/skills` | available Skills |
| GET | `/api/v1/sessions/{sid}/interactions` | pending interactions |
| POST | `/api/v1/sessions/{sid}/interactions/{iid}` | answer |
| POST | `/api/v1/files` | multipart upload |
| GET | `/api/v1/files/{fid}` | download bytes |
| POST | `/api/v1/mcp/servers:test` | test `{name,cwd}` |
| WS | `/api/v1/ws` | events и subscribe |

Authorization: `Authorization: Bearer <server.token>`. WebSocket auth: subprotocol. Envelope nonzero `code` — ошибка даже при HTTP 200. Binary GET не пытаться декодировать как JSON.

Session fields, используемые доской: `id`, `updated_at`, `pending_interaction` (`none` означает отсутствие), `activity` (`idle` либо активность), `last_turn_outcome` (`completed`/`failed`/`cancelled`), `last_prompt`.

Turn structure: `{ordinal,started_at,ended_at,error,items,steps}`. Messages items types user_message/assistant_message; compaction item type system + kind compaction. Usage step fields перечислены в DATA_MODEL.

## 11. Kimi WebSocket protocol

Node bridge подключается к `ws://host:port/api/v1/ws` и отправляет:

```json
{"type":"subscribe","request_id":"kanban-...","session_id":"session_...","agent_ids":["main"]}
```

Обрабатываемые входящие types:

- `context` с `agent_id:main`, `session_id`, `context_tokens`, `max_context_tokens`;
- `item.ended` main с system/compaction item;
- `notice` main, код начинается `compaction.`;
- `interaction` с session_id/interaction_id/status; ended удаляет cached interaction.

Неподдерживаемые events игнорируются. Non-JSON input/output не должен ронять bridge: stdout warning object. При close reconnect 1.5 sec, подписки сохраняются.

## 12. Universal provider facade

Для универсальной реализации описанные выше `/api/cards/*` становятся provider-neutral. Они выбирают adapter по `card.execution.providerId`; `/api/kimi/*` остаются Kimi compatibility endpoints. Полный контракт и schemas — `ADAPTER_API.md`.

Новые endpoints:

| Метод | Path | Ответ/действие |
|---|---|---|
| GET | `/api/agent/providers` | `{items:[ProviderDescriptor],defaultProviderId}` |
| POST | `/api/agent/providers/{id}/health` | Fresh ProviderHealth, без session side effects |
| GET | `/api/agent/providers/{id}/models` | `{items:[ProviderModel]}` |
| GET | `/api/agent/providers/{id}/usage` | Provider usage либо 501 unsupported |
| POST | `/api/project/provider` | Сохранить project default `{providerId,model}` |
| GET | `/api/cards/{id}/capabilities` | Effective provider/model capabilities |
| POST | `/api/cards/{id}/new-session` | Явно архивировать old execution и создать новый provider session |

Provider errors дополнительно имеют structured fields:

```json
{
  "error":"Capability is unavailable",
  "code":"unsupported_capability",
  "providerId":"codex",
  "capability":"context.compact",
  "retryable":false
}
```

HTTP 501 используется для unsupported capability; 409 для busy/state conflict; 400 для invalid model/request; 502/503 для provider transport/unavailable. Provider ID обязателен в diagnostics. Нельзя автоматически повторять request через другой provider.

`POST /api/cards/{id}/prompt` по-прежнему multipart. Adapter обязан проверить files/Skills/plan/permission capabilities до execution running. Неподдерживаемые parts не игнорируются. SSE formats остаются прежними для UI; normalized provider events преобразуются facade. При необходимости diagnostics содержит providerId, но не secrets/native env.
