# Универсальные agent providers

Этот документ расширяет нормативную Kimi-доску до универсальной доски агентов. Его требования обязательны, если пользователь хочет работать с Claude Code, Codex или другим runtime. Недостаточно развернуть исходный Kimi snapshot и добавить новый пункт в select модели.

## 1. Главный принцип

Доска зависит от **нормализованного provider API**, а не от конкретного CLI. Kimi Code — первый reference provider. Claude Code, Codex и custom CLI равноправны на уровне выбора проекта/карточки, но могут иметь разные capabilities.

```text
Browser UI
   ↓ существующие card actions + provider-aware endpoints
Kanban backend facade
   ↓ provider_id из execution / project default
ProviderRegistry
   ├── KimiProvider       (существующий KimiClient + WS)
   ├── ClaudeCodeProvider (разрабатывается по установленной версии)
   ├── CodexProvider      (разрабатывается по установленной версии)
   └── CustomProvider     (SDK / service API / JSONL subprocess)
   ↓
Normalized sessions, messages, events, errors, attachments
```

Обязательные свойства:

- без установленного agent runtime вся неагентская доска работает;
- Kimi CLI/Desktop не требуется пользователю Claude Code/Codex;
- выбранный provider реально проходит dialog contract на целевой машине;
- отсутствующая capability честно обозначается до создания сессии;
- provider-specific детали не протекают в общий UI;
- нет молчалой передачи задачи другому provider при ошибке выбранного;
- нет молчалого обхода разрешений или установки SDK/CLI.

## 2. Уровни готовности

### Board-only

Нет рабочих providers. Доступны cards/projects/workspaces/Markdown/PlantUML/files/export. Agent controls объясняют, что нужно настроить provider. Это полноценный поддерживаемый режим, не ошибка установки.

### Dialog-capable

Provider обязан поддержать:

- discovery/health и понятную диагностику auth;
- выбор модели либо явно объявленный default model;
- create session в заданном cwd;
- сохранение opaque session reference;
- resume/rebind после перезапуска доски, если runtime сохраняет native session;
- send prompt и получение assistant response;
- нормализованную историю;
- running/completed/failed/cancelled состояния;
- безопасное завершение owned process;
- отсутствие duplicate sessions/prompts.

Если native cancel отсутствует, UI не показывает работающую кнопку Stop. Однако owned subprocess всё равно обязан безопасно завершаться.

### Feature-complete для заявленных capabilities

Дополнительные функции включаются только после реальных проверок: streaming, queued prompts, files/images, approvals/questions, plan mode, context usage, compact, quota, native fork, MCP test, Skills. Нельзя называть provider «1:1 с Kimi», если часть отсутствует.

## 3. Capabilities

Минимальный набор флагов:

```text
models
sessions.create
sessions.resume
sessions.fork.native
sessions.fork.context_relay
prompts.send
prompts.stream
prompts.queue
prompts.cancel
messages.history
files.input
files.output
interactions.approval
interactions.question
context.usage
context.compact
usage.quota
skills.list
mcp.test
plan_mode
permission.manual
permission.yolo
permission.auto
```

Capabilities могут зависеть от модели, версии CLI, auth и способа подключения. Их нужно вычислять после discovery, а не один раз жёстко прописывать по названию provider. Ответ UI содержит `supported`, `reason` и по возможности `runtimeVersion`.

- `native fork`: runtime сам создаёт branch session с полным native context.
- `context_relay`: создаётся новая session, в первый prompt передаётся экспортированный transcript/checkpoint эпика. Это не native fork; в execution сохранить `forkMode:"context_relay"` и границы перенесённого контекста.
- Если ни один режим недоступен, дочерние задачи запрещены для provider либо создаются только после явного согласия на самостоятельную session без наследования. Нельзя молча называть их fork.

## 4. Выбор provider

Provider selection поддерживается на двух уровнях:

1. Project default: `defaultProviderId`, `defaultModel`.
2. Card execution: фактический `providerId`, `model`, session reference.

Правила:

- новая карточка получает project default; пользователь может выбрать другой healthy provider до создания session;
- после создания session provider immutable. Смена требует явного «Новая agent session»/migrate action и не должна стирать прежний execution;
- child наследует provider и workspace эпика;
- `auto` выбирается только при создании новой session по явному приоритету пользователя, не по случайному порядку `PATH`;
- transient provider failure не вызывает fallback на другой runtime;
- разные карточки одного проекта могут использовать разные providers, если их sessions не связаны родительством;
- эпик и дети используют один provider, потому что collect/fork/context sync предполагают общий native session protocol.

UI показывает display name provider в agent dialog и результатах. Existing Kimi cards без providerId мигрируются как `kimi`.

## 5. Жизненный цикл диалога

### Создание

1. Backend получает card ID.
2. Под lock `(project,card)` повторно читает execution.
3. Если session уже существует, вызывает resume/status того же provider, не создаёт новую.
4. Проверяет workspace, provider health, model и requested capabilities.
5. Provider создаёт native session/process и возвращает opaque ID.
6. Backend атомарно сохраняет providerId/sessionId/model/native metadata.

### Prompt

1. Нормализовать text/files/Skills/plan/permission.
2. Проверить capabilities до запуска.
3. Сгенерировать board-level idempotency `promptId`.
4. Сохранить optimistic running state.
5. Передать provider ровно один logical prompt.
6. Принимать normalized events и сохранять card transitions.
7. При transient error не повторять неидемпотентный prompt автоматически без provider request ID/reconciliation.
8. Финальный assistant message становится resultSummary по общим правилам.

### Restart доски

- Загрузить providerId+sessionId из card.
- Проверить native session у того же provider.
- Возобновить subscriptions/history.
- Если native session недоступна, сохранить execution и показать ошибку восстановления; не создавать пустую replacement session автоматически.
- Если runtime не поддерживает resume, объявить это заранее. История доски сохраняется, но продолжение native context невозможно без явного нового session action.

### Shutdown/cancel

Различать:

- board-owned subprocess/process group;
- external provider service/Desktop;
- native cloud session, которую cancel не удаляет.

Доска завершает только owned processes. Она не делает `pkill claude`, `pkill codex`, `killall node` и не останавливает чужой provider service.

## 6. Claude Code adapter — инструкция реализующему агенту

Не полагайся на память о флагах Claude Code. Версии меняются.

1. Найди executable через `PATH`/явный config и получи версию.
2. Изучи `claude --help` и официальную документацию установленной версии. Если документация недоступна, проверь безопасные read-only команды help.
3. Выбери поддерживаемый transport:
   - официальный Agent SDK, если пользователь согласен установить/закрепить зависимость;
   - headless CLI со структурированным machine-readable output;
   - официальный local service API, если он реально доступен.
4. Не парсить human-readable terminal UI, ANSI, spinner или markdown ради protocol events.
5. Проверить небольшим тестом в temp cwd: create/new conversation → simple prompt → assistant result → native session reference → resumed follow-up.
6. Найти фактические structured events для text, tool use, errors, usage, completion и session ID. Записать mapping в адаптере.
7. Определить, поддерживает ли выбранный transport streaming input, cancel, approvals/questions, attachments, native resume/fork/compact. Не приписывать недостающее.
8. Permission modes переводить по документации. `manual` не должен превращаться в автономный режим. `auto` включается только по явному выбору пользователя и с понятным предупреждением.
9. Plan mode передавать только если runtime поддерживает; иначе capability off. Текстовая просьба «ничего не менять» не является эквивалентом enforced plan mode и должна называться prompt-level emulation.
10. Auth выполняет пользователь через официальный Claude flow. Не запрашивать и не сохранять Claude credentials в board JSON.

Если CLI одно-shot на turn:

- сохранить native session ID;
- следующий turn запускать через supported resume mechanism;
- во время turn читать structured stream до EOF;
- сериализовать prompts per card; board queue эмулируется своей очередью и помечается `queueMode:"board"`;
- cancel завершает owned process group и разрешает конфликт с уже принятым remote turn через status reconciliation.

## 7. Codex adapter — инструкция реализующему агенту

Алгоритм такой же, но нельзя копировать Claude mapping.

1. Обнаружить установленный Codex runtime и версию.
2. Изучить актуальные официальные headless/exec/resume/sandbox/approval возможности.
3. Использовать documented structured protocol или SDK; не парсить декоративный terminal output.
4. Проверить create → prompt → native session/run ID → resume → cancel в temp workspace.
5. Сопоставить sandbox/approval modes с board permissions без расширения полномочий. Неподдерживаемые комбинации отклонять до запуска.
6. Определить file/image input, tool events, streaming, token usage, native history, compact/fork и quota по фактическим capabilities.
7. Сохранить provider-native thread/run/session references в `providerMeta`; общий UI получает только normalized session ID.
8. Не использовать ChatGPT/Codex credentials из board и не передавать их в args, видимые в process list.

Если Codex runtime не установлен, provider отображается как unavailable с инструкцией установки, но не мешает Kimi/Claude.

## 8. Custom CLI / JSONL provider

Для произвольного агента предпочтителен длинный JSONL process либо SDK adapter. Минимальный нормализованный протокол описан в `ADAPTER_API.md`.

Требования:

- executable+args передаются list, без `shell=True`;
- protocol version строгий;
- каждое событие имеет sessionId и eventId/sequence для dedup;
- stdout только protocol, logs в stderr;
- размер line ограничен;
- invalid JSON не роняет supervisor, но вызывает диагностическое событие;
- process group изолирован и owned;
- очередь stdin commands защищена lock;
- reader threads reaped, pipes закрыты;
- graceful cancel → bounded wait → terminate/kill только owned group;
- secrets передаются через наследуемые env по именам либо protected provider config, не через board JSON.

## 9. Skills и MCP

### Skills

`.agents/skills` считается canonical provider-neutral источником. `.kimi-code/skills` остаётся legacy Kimi source. Provider adapter:

- перечисляет фактически доступные runtime Skills;
- преобразует/подключает canonical Skills только документированным способом;
- не заявляет `/skill` invocation, если runtime его не поддерживает;
- не меняет глобальные пользовательские Skills без подтверждения.

### MCP

Существующий `.kimi-code/mcp.json` — Kimi-specific. В универсальной версии UI должен использовать canonical `.kanban/mcp.json` либо provider-specific конфиги с явной маркировкой.

- Kimi adapter импортирует legacy `.kimi-code/mcp.json` без потери исходника.
- Claude/Codex adapters генерируют временный/native config только по документированной схеме.
- Не записывать глобальный provider config автоматически.
- `mcp.test` вызывается через выбранный provider; если такой возможности нет, capability off.
- Токены остаются в env, canonical config хранит только имя переменной.

## 10. Ошибки и безопасность

Нормализованные категории:

```text
unavailable, authentication_required, invalid_model,
unsupported_capability, busy, not_found, conflict,
quota_exceeded, permission_denied, protocol_error,
timeout, cancelled, provider_error
```

Обязательно:

- provider ID и capability видны в ошибке;
- stderr/args/env очищаются от tokens;
- request ID сохраняется, если доступен;
- quota errors показывают provider-specific recovery, без ссылки Kimi для Claude/Codex;
- все external paths/URLs валидируются;
- SDK dependencies фиксируются в manifest новой реализации, не ставятся скрыто;
- custom Python module является доверенным executable code и подключается только явно.

## 11. Порядок работы разворачивающего агента

1. Определи, какие runtime реально нужны пользователю и что установлено.
2. Прочитай `ADAPTER_API.md` и используй `../templates/provider_adapter.py`.
3. Вынеси существующий Kimi flow в KimiProvider без изменения его поведения.
4. Добавь ProviderRegistry/facade и provider-aware project/card selection.
5. Реализуй нужный Claude/Codex/custom adapter по установленной документированной версии.
6. Добавь capability-driven UI. Не оставляй неработающие кнопки.
7. Сохрани board-only режим и обратную совместимость старых Kimi boards.
8. Прогони общий `validate_deployment.py` — он не заменяет provider tests.
9. Прогони provider contract с реальным runtime в temp workspace: health/models/create/prompt/resume/cancel/history и каждую заявленную optional capability.
10. Приложи evidence по каждому provider. Не утверждай, что Claude работает, если проверялся только mock.

## 12. Definition of Done

- Пользователь без любого CLI может работать с board-only без повторяющихся ошибок.
- Kimi остаётся работоспособным после рефакторинга.
- Выбранный Claude/Codex/custom provider проходит реальный end-to-end диалог и resume после restart доски.
- Provider и model сохраняются в card, не подменяются при ошибке.
- Stop не оставляет owned processes и не трогает чужие.
- UI корректно отражает unsupported capabilities.
- Для каждого заявленного fork/compact/files/interactions/queue/usage/MCP/Skills есть отдельный PASS либо capability off.
- Нет credentials в `kanban.json`, registry, logs, SSE или process args.
