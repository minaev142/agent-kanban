# UI/UX-контракт

Нормативные `kanban.html`, `kanban.css`, `kanban.js` в `../assets/app/` имеют приоритет. Не заменять vanilla UI фреймворком или другой темой в режиме 1:1.

## 1. Общая страница

`html lang=ru`, title `Канбан агентов Kimi Code`, favicon `/assets/favicon.png`. Светлая тема, min-width body 320px, font stack `Inter, "Segoe UI", Arial, sans-serif`.

Palette:

| Token | Value | Назначение |
|---|---|---|
| bg | `#f3f5f8` | страница |
| surface | `#fff` | панели, карточки |
| surface-muted | `#f8fafc` | secondary surface |
| text | `#17202a` | основной текст |
| muted | `#687587` | подписи |
| border | `#dfe5eb` | границы |
| accent | `#2563eb` | primary |
| accent-hover | `#1d4ed8` | hover |
| danger | `#c23934` | destructive |
| purple | `#7c3aed` | epic |

Shadow: `0 1px 2px rgb(15 23 42 / 5%), 0 5px 16px rgb(15 23 42 / 4%)`. Buttons radius 8px, cards 10px, groups 12px, dialogs 14px. `[hidden]{display:none!important}` обязателен: иначе flex/grid CSS переопределит hidden.

## 2. Header

Desktop: flex space-between, padding `24px 30px 20px`, white, bottom border. Левая часть:

- H1 текущего project, responsive 22–30px;
- project select max `min(340px,40vw)`;
- save status с цветной точкой: gray loading, green saved/online, orange saving, red error/offline;
- Kimi status button.

Subtitle `Обновлено DD.MM.YYYY`.

Правая actions с gap 10 и wrap:

1. Usage button: `5 ч`, `Месяц`, `Сброс 5 ч`.
2. Notification bell SVG + red count.
3. `+ Проект`.
4. `Воркспейсы`.
5. `Skills`.
6. `MCP`.
7. `Документы`.
8. `Экспорт JSON`.
9. `+ Эпик`.
10. Primary `+ Задача`.

Notification panel absolute right/top 46, z-index 300, width min(410px, viewport−28), max list height min(540px,70vh). Kinds имеют цветную left border. Floating pushes top/right 16, width min(410px, viewport−32), dark sticky header.

## 3. Status navigation и toolbar

Status nav padding `16px 30px 0`, tabs wrap. Tab min-height 36, font 12/600. Active blue border + `#eaf1ff`; drop target `#e0edff`. Right: compact `+ Группа`, `Настройка`.

Toolbar padding `18px 30px 4px`, search width min(380px,100%), placeholder `Поиск по задачам и эпикам…`. Hint: `Нажатие открывает диалог · перетаскивание меняет статус`. Main padding `14px 30px 30px`.

## 4. Board

Board — вертикальный список group sections. Section background `#eaf0f5`, margin-bottom 12, radius 12. Header padding 11/12, toggle font 14/700, add task right. Cards grid: `repeat(auto-fill,minmax(285px,1fr))`, gap 10, min-height 65, padding `0 12px 12px`. Collapsed скрывает grid. Empty — dashed centered.

Card white, padding 14, cursor grab, subtle shadow. Hover stronger shadow. Epic border-top 3px purple. Dragging opacity .4. Drop-before top blue shadow. Title 15px/1.4; summary 13px/1.5 pre-wrap. ID 11px muted bold. Badges rounded. Meta 11px with wrap. Actions bottom border/top padding, buttons равномерно flex.

Execution colors:

- running: `#e0edff` / `#1d4ed8`;
- attention: `#fff0cf` / `#a16207`;
- completed: `#dcfce7` / `#15803d`;
- failed/blocked: `#fee2e2` / `#b91c1c`.

Epic progress height 5, green `#22c55e`, rounded.

## 5. Диалоги

Native `<dialog>`, backdrop `rgb(15 23 42 / 45%)`. Editor width min(650px,viewport−28), max-height viewport−36. Skills/MCP width min(850px,...). Board settings min(760px,...). Header padding `20px 22px 12px`; body `0 22px 22px`; close × 32×32.

Form fields grid gap 6, margin-top 13. Inputs/select/textarea padding 9/11, radius 8, white. Description textarea min-height 90 and resizable. Two columns равные; legacy `1fr 160px`. Errors red min-height 20. Dialog actions right, delete margin-right auto.

Workspace row: auto | minmax path | auto browse | auto remove; radio label `Основной`. Existing project connect в `<details>` с top border.

### Markdown

Width 60vw, max viewport−28, height min(85vh,1100px), open flex column. Editor contenteditable min-height 360, padding 20, line-height 1.6, overflow auto. Toolbar wraps. Save status margin-left auto.

### PlantUML file

Width/height/max 90vw/90vh. Preview flex 1, source textarea dark `#17202a`, light text, Consolas 12, min-height 190/max 35vh. General diagram viewport height 420, light grid 24px, touch-action none, image transform-origin 0 0.

### Agent

Desktop width `max(1180px,80vw)` но max viewport−24; height 75vh; overflow hidden; open flex column. Header bottom border. Toolbar horizontal scroll, gap 7, padding 10/22. Tabs margin-left auto, gray container, active white.

Conversation grid rows: error | messages minmax | interaction max 280 | attachments | composer. Messages background `#f7f9fb`, padding 20/24, overflow auto. Message max 88%, white radius 11; user blue `#eff6ff`; queued yellow dashed; sending dashed opacity. Role 10px uppercase. Content 14px/1.55 with overflow-wrap anywhere.

Composer margin `12px 22px 18px`, padding 10, radius 11. Textarea min 70/max 180. Actions gap 9; model max 220, permission max 210; send right. Palette absolute above composer, max-height 330, z-index 20; suggestion grid name/description/source. Result panel padding 24/28, overflow auto, summary muted surface.

Markdown UI: code light inline, pre dark with horizontal scroll; links blue underline; table collapsed borders, th `#eaf0f5`; blockquote left border. PlantUML toolbar/viewer не должен ломать message width.

Interaction yellow, question options selectable cards, `allow_other` text input. Execution error red, technical pre max-height 180. Session attachments horizontal scroll.

## 6. Responsive

At <=760px:

- header padding 18, align start;
- toolbar column, hint hidden;
- status nav column, actions stretch;
- main 14/18/24;
- cards grid one minmax(0,1fr);
- Markdown width 100%;
- agent width/height 100%, no radius;
- messages padding 14, message max 100%;
- composer actions wrap, composer hint hidden.

At <=520px:

- header column;
- notification panel fixed top 72/right 14;
- pushes inset 10, width viewport−20;
- two-column forms become one;
- path rows wrap, input full width;
- workspace mobile grid радио/path в первой строке, browse/remove во второй;
- dialog actions wrap, delete full width;
- agent tabs order first full width, toolbar wrap.

Проверить, что 320px body не имеет непреднамеренного horizontal document scroll; внутренние toolbar/code/paths могут иметь собственный scroll/wrap.

## 7. Accessibility и клавиатура

- Все icon-only buttons имеют aria-label/title.
- Tabs role tablist/tab и aria-selected.
- Cards keyboard focus + Enter/Space.
- Dialog Escape закрывает соответствующий dialog; agent Escape также корректирует route.
- Notification Escape закрывает panel, но не должен дополнительно ломать dialog.
- Focus-visible outline 3px translucent blue + offset 2 для основных controls/cards/tabs.
- Messages aria-live polite; execution error assertive; toast role status.
- Command palette listbox/option, ArrowUp/Down циклически, Enter select, Escape close; outside click close.
- Confirmation required: delete card/status/group/MCP, abort, collect, recreate, send to epic.

## 8. XSS и DOM-совместимость

Использовать textContent/createTextNode. Запрещено встраивать пользовательский Markdown через innerHTML. Исключения toolbar WYSIWYG используют только фиксированные шаблоны и escaped selection. URL links whitelist. SVG проходит backend sanitization. Не выводить token в DOM.

Render keys предотвращают лишний DOM rebuild; message articles переиспользуются по ID. При реализации другим способом сохранить отсутствие мерцания, scroll jumps и дублирования.

## 9. Экраны пустого/ошибочного состояния

- Initial loading `Загрузка канбан-доски…`.
- Empty group `Перетащите карточку сюда`; search `Ничего не найдено`.
- Empty messages различают эпик и обычную задачу.
- No result placeholder о появлении финального ответа.
- Skills/MCP empty lists имеют понятный текст.
- Kimi unavailable не блокирует cards/groups/projects/files.
- Failed load пишет команду `python kanban_server.py`; failed app init включает error message.

## 10. Provider-aware universal UI

Универсальная версия сохраняет визуальные tokens и layout, добавляя:

- provider select рядом с project defaults;
- provider+model selection в карточке до создания session;
- provider badge в agent header и result metadata;
- панель unavailable/auth с официальным recovery выбранного runtime;
- capability-driven состояния всех agent controls.

Правила:

- select существующей session заблокирован; смена provider только через explicit new session с confirm;
- model list загружается из выбранного provider, не из `/api/kimi/models`;
- `auto` provider имеет явный user-configured priority;
- Stop, compact, files, plan, permissions, acceptance, sync/fork/collect, Skills/MCP test и usage зависят от effective capabilities;
- unsupported controls скрываются либо disabled с конкретной reason, но не отправляют заведомо неподдерживаемый request;
- board-only скрывает agent composer либо показывает empty state с настройкой provider; остальные карточки и редакторы доступны;
- нет Kimi quota link/названий в ошибках Claude/Codex;
- native fork, context relay и board queue подписаны по-разному;
- provider errors используют общий error panel, добавляя provider/code/capability;
- смена provider не меняет cards/groups/projects/Markdown UI;
- disabled unsupported feature не должна выглядеть как выполненная проверка или running process.

Необходимо сохранить keyboard/aria behavior новых selects/badges и responsive composer на 320px. Provider capabilities не загружаются отдельным быстрым polling каждого render; discovery кэшируется с TTL и обновляется по explicit refresh/provider event.
