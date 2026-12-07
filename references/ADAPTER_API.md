# Контракт Agent Provider API

Нормативный языково-независимый контракт универсальной доски. Python ABC находится в `../templates/provider_adapter.py`. Реализация может использовать другой язык, но обязана сохранить семантику.

## 1. ProviderRegistry

Registry загружает built-in и явно configured providers. Provider ID стабилен: `kimi`, `claude-code`, `codex`, `custom-<name>`.

```python
provider = registry.get(provider_id)
capabilities = provider.capabilities(context)
```

Registry не создаёт session. Facade выбирает provider по `card.execution.providerId`, а для новой карточки — по project default. Не выбирать provider заново при каждом вызове messages/status.

Registry response содержит:

```json
{
  "id":"claude-code",
  "name":"Claude Code",
  "available":true,
  "version":"...",
  "transport":"official-cli-jsonl",
  "capabilities":{},
  "reason":""
}
```

Unavailable configured provider остаётся видимым для диагностики. Необнаруженный optional provider не должен спамить ошибками при каждом render.

## 2. Базовые типы

### ProviderContext

- `workspace`: resolved existing directory;
- `projectId`, `cardId`;
- `timeoutSeconds`;
- `cancellation`: cooperative cancellation token;
- `environment`: allowlisted env, без board secrets;
- `config`: provider-specific non-secret config.

### AgentSession

```json
{
  "providerId":"claude-code",
  "sessionId":"opaque-board-session-ref",
  "nativeSessionId":"optional-provider-ref",
  "model":"...",
  "cwd":"...",
  "status":"not_started",
  "createdAt":"...",
  "providerMeta":{}
}
```

`sessionId` — opaque string. Backend не парсит его. `providerMeta` не содержит credentials и не передаётся целиком в browser, если содержит internal refs.

### PromptRequest

```json
{
  "promptId":"kanban-...",
  "text":"...",
  "attachments":[],
  "model":"...",
  "permissionMode":"manual",
  "planMode":false,
  "skills":[],
  "acceptanceStage":""
}
```

Attachments содержат bytes/file reference и MIME. Адаптер либо поддерживает их нативно, либо отклоняет до изменения execution. Нельзя молча игнорировать файлы.

### PromptAck

```json
{
  "providerId":"claude-code",
  "sessionId":"...",
  "promptId":"kanban-...",
  "providerPromptId":"...",
  "status":"accepted|queued|completed",
  "createdAt":"..."
}
```

`accepted` не означает completed. `queued` должен сопровождаться способом получить position/status либо явной board queue metadata.

## 3. Обязательные методы dialog provider

```python
capabilities(context) -> ProviderCapabilities
health(context) -> ProviderHealth
list_models(context) -> list[ProviderModel]
create_session(context, spec) -> AgentSession
resume_session(context, execution) -> AgentSession
get_status(context, session) -> ProviderStatus
send_prompt(context, session, request) -> PromptAck
cancel(context, session, prompt_id=None) -> CancelResult
get_history(context, session, page_size, before) -> MessagePage
subscribe(context, session, callback) -> Subscription
close() -> None
```

Семантика:

- `capabilities` не выполняет prompt и не изменяет конфиги.
- `health` различает not installed/auth required/unavailable/ready.
- `list_models` возвращает пустой list, если используется единственный declared default и models capability отключена.
- `create_session` идемпотентен на facade lock. Если provider поддерживает idempotency key, передавать stable operation ID.
- `resume_session` не создаёт новую session при not found/network error.
- `get_status` возвращает normalized execution status и native activity.
- `send_prompt` принимает board promptId и не дублирует его при reconnect.
- `cancel` касается active turn/owned process, не удаляет историю.
- `get_history` поддерживает cursor или честно возвращает `hasMore:false`.
- `subscribe` имеет отдельный lifecycle и `close`; если streaming unsupported, facade использует bounded status monitor.
- `close` не останавливает pre-existing external provider service.

## 4. Optional methods

```python
compact_context(...)
respond_interaction(...)
get_interaction(...)
get_usage(...)
list_skills(...)
test_mcp(...)
download_attachment(...)
```

Любой optional method по умолчанию бросает `UnsupportedCapability(capability)`. Facade заранее проверяет flag, поэтому пользователь обычно не доходит до этой ошибки.

Нельзя реализовывать compact как обычный prompt и одновременно заявлять native `context.compact`. Эмуляция должна иметь отдельный capability/mode и объяснение.

## 5. Capabilities schema

```json
{
  "models":{"supported":true},
  "sessions.create":{"supported":true},
  "sessions.resume":{"supported":true},
  "sessions.fork.native":{"supported":false,"reason":"Not exposed by selected transport"},
  "sessions.fork.context_relay":{"supported":true},
  "prompts.send":{"supported":true},
  "prompts.stream":{"supported":true},
  "prompts.queue":{"supported":true,"mode":"board"},
  "prompts.cancel":{"supported":true},
  "messages.history":{"supported":true},
  "files.input":{"supported":true},
  "files.output":{"supported":false},
  "interactions.approval":{"supported":false},
  "interactions.question":{"supported":false},
  "context.usage":{"supported":true},
  "context.compact":{"supported":false},
  "usage.quota":{"supported":false},
  "skills.list":{"supported":false},
  "mcp.test":{"supported":false},
  "plan_mode":{"supported":true,"mode":"native"},
  "permission.manual":{"supported":true},
  "permission.yolo":{"supported":true},
  "permission.auto":{"supported":false,"reason":"Disabled by policy"}
}
```

Схема может быть расширена, но unknown capability считается unsupported. Capability check выполняется на текущей версии/модели.

## 6. Нормализованные messages

```json
{
  "id":"provider-event-or-message-id",
  "role":"user|assistant|tool|system",
  "content":[{"type":"text","text":"..."}],
  "created_at":"...",
  "turn_ordinal":1,
  "providerId":"claude-code",
  "status":"completed|queued|sending"
}
```

Content parts: text, file, image, video, tool_use, tool_result. Provider tool payload хранится как data, UI отображает безопасно. Не терять text при unknown parts; можно добавить provider raw preview с sanitization.

History дедуплицируется по provider+session+message ID. При одинаковых timestamps использовать native sequence. Pending board queue всегда внизу.

## 7. Нормализованные events

```json
{
  "eventId":"...",
  "sequence":123,
  "providerId":"claude-code",
  "sessionId":"...",
  "type":"message.delta|message.completed|status|context|interaction|error",
  "createdAt":"...",
  "payload":{}
}
```

Facade переводит события в существующие SSE card/context/compaction/notifications. Event callback не выполняет длительную запись доски под provider reader lock: события кладутся в очередь.

Требования:

- monotonic native sequence, если доступен;
- dedup eventId;
- reconnect не повторяет prompt;
- после reconnect history+status reconciliation устраняет gap;
- late event старой session отбрасывается по sessionId/generation;
- provider reader не завершается из-за одного unknown event.

## 8. Errors

```python
ProviderError(code, message, provider_id, retryable=False, details=None)
UnsupportedCapability(provider_id, capability)
AuthenticationRequired(provider_id)
ProviderUnavailable(provider_id)
QuotaExceeded(provider_id, reset_at=None)
```

HTTP mapping facade:

- unavailable/auth/provider transport → 502 либо 503 с structured code;
- invalid model/request → 400;
- session not found → 404;
- busy/conflict → 409;
- unsupported capability → 501;
- cancelled operation не обязательно HTTP error, если cancel request успешен.

Response:

```json
{
  "error":"...",
  "code":"unsupported_capability",
  "providerId":"codex",
  "capability":"context.compact",
  "retryable":false,
  "details":{}
}
```

Не возвращать stack trace, env, Authorization или полный raw stderr без redaction.

## 9. Provider-aware HTTP facade

Существующие card endpoints сохраняются и становятся dispatcher:

```text
POST /api/cards/{id}/session
POST /api/cards/{id}/prompt
GET  /api/cards/{id}/messages
GET  /api/cards/{id}/status
POST /api/cards/{id}/abort
POST /api/cards/{id}/compact
POST /api/cards/{id}/permission
POST /api/cards/{id}/interactions/{interactionId}
POST /api/cards/{id}/sync|collect|recreate
```

Dispatcher использует provider из card. `/api/kimi/*` остаётся compatibility API.

Новые endpoints:

| Метод | Path | Назначение |
|---|---|---|
| GET | `/api/agent/providers` | Registry, health summary, capabilities |
| POST | `/api/agent/providers/{id}/health` | Fresh discovery/auth check |
| GET | `/api/agent/providers/{id}/models` | Models выбранного provider |
| GET | `/api/agent/providers/{id}/usage` | Quota, если supported |
| POST | `/api/project/provider` | Project default `{providerId,model}` |
| GET | `/api/cards/{id}/capabilities` | Effective card/provider capabilities |
| POST | `/api/cards/{id}/new-session` | Явная смена/new provider session с архивированием old execution |

Все project-scoped endpoints принимают `project`. `/api/agent/providers` глобальный, но project query может вычислять effective default.

## 10. Project/card config

`kanban_projects.json` extension:

```json
{
  "id":"project-1",
  "defaultProviderId":"claude-code",
  "defaultModel":"provider-model-id"
}
```

Card extension:

```json
{
  "execution": {
    "providerId":"claude-code",
    "sessionId":"...",
    "model":"...",
    "providerMeta":{},
    "forkMode":"native|context_relay",
    "queueMode":"native|board",
    "capabilitySnapshot":{}
  }
}
```

Старый Kimi `apiBaseUrl` сохраняется внутри Kimi provider. При отсутствии providerId inferred `kimi` только для cards со старым Kimi session/execution; новые cards получают project default, а не автоматически Kimi.

`capabilitySnapshot` диагностический, не источник разрешений навсегда: перед новой операции capabilities перепроверяются.

## 11. Provider registry file

Шаблон `../templates/kanban_providers.json` не содержит secrets. Поля custom provider:

```json
{
  "id":"custom-local",
  "type":"python-module",
  "name":"Local agent",
  "enabled":true,
  "module":"providers.local:create_provider",
  "config":{"executable":"/path/to/agent","args":["--jsonl"]}
}
```

- Module factory возвращает AgentProvider.
- Args — массив, не command string.
- Token fields запрещены; используются `envVarNames`.
- Загрузка arbitrary module — выполнение доверенного кода, поэтому config изменяется только локальным пользователем/explicit UI confirmation.
- Invalid one provider не мешает остальным загружаться; registry показывает ошибку.

## 12. JSONL subprocess protocol v1

Если разворачивающий агент создаёт собственный CLI bridge, использовать versioned envelope:

Command:

```json
{"protocol":"kanban-agent/v1","type":"create_session","requestId":"...","sessionId":null,"payload":{"cwd":"...","model":"...","permissionMode":"manual"}}
```

```json
{"protocol":"kanban-agent/v1","type":"prompt","requestId":"...","sessionId":"...","payload":{"promptId":"...","text":"...","attachments":[]}}
```

Event:

```json
{"protocol":"kanban-agent/v1","type":"message.completed","eventId":"...","sequence":1,"sessionId":"...","payload":{"message":{"id":"...","role":"assistant","content":[{"type":"text","text":"..."}]}}}
```

Errors используют `type:"error"` и нормализованный code. `hello` после старта возвращает runtimeVersion+capabilities. Неподдерживаемая версия — fatal protocol error до session.

Process rules:

1. Spawn с cwd, stdin/stdout/stderr pipes, no shell.
2. Новый process group: Windows CREATE_NEW_PROCESS_GROUP, POSIX start_new_session; применять только корректные ОС flags.
3. Stdout reader ограничивает line size и использует UTF-8.
4. Stderr читается отдельно, ring buffer с redaction.
5. Один writer lock для stdin JSON lines.
6. Один owner отвечает за reap/close.
7. Cancel сначала protocol command, затем graceful terminate process group, bounded wait, force kill только group.
8. На EOF reconcile status/history; не считать любой EOF успешным completion.
9. На restart subscriptions восстанавливаются по provider/session ID.
10. Никаких secrets в command line.

## 13. Contract test suite

Каждый adapter обязан пройти:

1. Import/factory и capabilities consistency.
2. Discovery без side effects.
3. Health not-installed/auth paths.
4. Create session в temp cwd.
5. Повторный ensure без duplicate.
6. Simple prompt и assistant result.
7. History содержит user/assistant с stable IDs.
8. Restart facade и resume той же native session.
9. Follow-up подтверждает native context простым ранее заданным фактом.
10. Long-running prompt и cancel без orphan process.
11. Provider unavailable не переключает карточку на другой runtime.
12. Invalid model/unsupported capability отклоняются до side effects.
13. Каждый заявленный optional flag проверен отдельным реальным тестом.
14. Logs/SSE/JSON не содержат credentials.
15. Kimi regression suite продолжает проходить.

Mock допустим для deterministic CI, но не заменяет хотя бы один реальный provider certification run на целевой версии runtime.
