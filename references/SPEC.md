# Техническое задание: универсальная локальная канбан-доска агентов

Версия снимка: 2026-12-07. Нормативный **Kimi baseline** находится в `../assets/app/`. Разделы 1–20 описывают его фактическое поведение. Раздел 21 и `PROVIDERS.md`/`ADAPTER_API.md` обязательно расширяют baseline для Claude Code, Codex и других runtime. При конфликте Kimi-only предположения уступают provider-neutral facade; существующий Kimi flow должен сохраниться через KimiProvider.

## 1. Цель и границы

Создать независимое локальное кроссплатформенное приложение для управления несколькими канбан-досками и связанными с карточками сессиями Kimi Code. Поддерживаются Windows, Linux и macOS; платформенные адаптеры запуска не должны ограничивать переносимость основной доски. Приложение включает:

- браузерный UI на русском языке;
- локальный HTTP backend без сторонних Python-пакетов;
- JSON-хранилища с атомарной записью и оптимистической блокировкой;
- интеграцию с локальным HTTP и WebSocket API Kimi Code Desktop/CLI;
- SSE-доставку изменений в реальном времени;
- редакторы Markdown и PlantUML;
- управление проектными Skills и MCP;
- Windows: скрытый запуск, значок tray, автоматический перезапуск принадлежащих сервисов;
- Linux/macOS: headless-запуск без duplicate services, directory symlink для воркспейсов, возможность работы под пользовательским service manager.

Не входит: многопользовательская авторизация, облачная синхронизация, удалённый доступ, база данных, собственный agent runtime, мобильное native-приложение. Доска не должна переноситься внутрь подключаемых проектов: реестр ссылается на их собственные `kanban.json`, Skills, MCP и сессии.

## 2. Обязательный состав

```text
kanban_server.py          HTTP, JSON, проекты, Kimi, SSE, файлы
kimi_client.py            Bearer-клиент локального Kimi API
kimi_ws_bridge.cjs        Node stdin/stdout ↔ WebSocket-мост
kanban.html               Все диалоги и статическая разметка
kanban.css                Нормативный внешний вид и адаптивность
kanban.js                 UI, маршрутизация, Markdown, взаимодействия
kanban.json               Доска по умолчанию (в чистой установке пустая)
kanban_projects.json      Реестр досок и воркспейсов
kanban_notifications.json История уведомлений
start_kanban.cmd          Проверки и запуск Windows без дублирования
start_kanban.sh           Headless-запуск Linux/macOS без дублирования
kanban_tray.vbs           Скрытый запуск PowerShell
kanban_tray.ps1           Tray, health-check, ownership процессов
open_kanban.url           http://127.0.0.1:8766/
assets/favicon.png        Иконка UI/tray
assets/favicon.ico        Иконка Windows shortcut
vendor/plantuml.jar       Локальный PlantUML renderer
```

Использовать Python standard library, vanilla HTML/CSS/JS и Node standard runtime. Не добавлять npm/pip-зависимости ради базовой доски.

## 3. Среда и запуск

- Windows, Linux и macOS являются поддерживаемыми ОС для backend и browser UI. Нативный Win32-выбор путей и PowerShell tray — только Windows; их отсутствие не должно блокировать остальные функции на Linux/macOS.
- Использовать `pathlib`, `os.path.normcase`, resolved absolute paths и OS-specific link creation. Не хранить Windows separators как обязательный формат и не применять Windows reserved names как единственную модель путей Unix.
- Python должен поддерживать `Path.is_relative_to`; рекомендуется Python 3.12+ (эталон проверен на 3.14). На Unix launcher выбирает `python3`, затем `python`; можно переопределить через `PYTHON`.
- Для WebSocket нужен Node с глобальным `WebSocket` (рекомендуется Node 22+; эталон проверен на 24).
- Java нужен только для PlantUML. Локальный JAR обязателен, сетевой PlantUML-сервер не используется.
- Kimi Code CLI должен быть в `PATH`, если Desktop API ещё не запущен. Пользователь должен быть авторизован.
- Все launchers используют доску `127.0.0.1:8766` и Kimi CLI `127.0.0.1:58627`. Unix launcher допускает `KANBAN_BOARD_PORT`, `KANBAN_KIMI_PORT`, `KANBAN_START_KIMI=0` и `KANBAN_WAIT_SECONDS` для изолированного тестирования/эксплуатации.
- `python kanban_server.py` по умолчанию начинает с порта 8765 и пробует 100 последовательных портов. Штатные launchers явно передают 8766. Для фиксированного URL 8766 должен быть свободен либо занят именно этой доской.
- Backend слушает только loopback. Повторный запуск launcher не должен создавать второй экземпляр tray или сервисов.
- Браузер автоматически из launchers не открывается; они печатают URL. `--open` у Python разрешает автоматическое открытие.
- На Windows консольные окна сервисов не создаются. На Linux/macOS `start_kanban.sh` использует `nohup`, PID files и logs в `.kanban/`; foreground-режим остаётся доступен напрямую через Python.
- HTTP-логи успешных запросов подавлены, ошибки >=400 логируются.

### 3.1 Платформенная матрица

| Возможность | Windows | Linux | macOS |
|---|---|---|---|
| Board/API/SSE/projects | Да | Да | Да |
| Kimi Desktop/CLI, fork, WS | Да | Да, если установлен Kimi runtime | Да, если установлен Kimi runtime |
| Дополнительные workspaces | Junction | Symlink | Symlink |
| Markdown/PlantUML/Skills/MCP | Да | Да | Да |
| Ручной ввод пути файла | Да | Да | Да |
| Нативная кнопка «Обзор…» | Win32 PowerShell dialog | В нормативном backend недоступна; не блокирует ручной ввод | В нормативном backend недоступна; не блокирует ручной ввод |
| Tray icon/menu | PowerShell/WinForms | Не требуется для headless core; desktop-specific adapter опционален | Не требуется для headless core; desktop-specific adapter опционален |
| Автозапуск/перезапуск | Tray owned processes | Рекомендуется пользовательский `systemd` | Рекомендуется пользовательский `launchd` |

На Unix не вызывать `cmd`, `mklink`, `powershell`, `taskkill` и WinForms. Отсутствие native picker — честный HTTP 400 от `/api/system/select-path`, а не падение страницы; пользователь вводит путь в существующее текстовое поле. Для production с требованием автоматического restart использовать service manager с `Restart=on-failure`/KeepAlive и отдельными service units. Не запускать одновременно tray/launcher и service manager над одним экземпляром.

## 4. Проекты и изоляция данных

### 4.1 Реестр

`kanban_projects.json` — непустой JSON-массив объектов:

- `id`: стабильный идентификатор; создаваемый ID соответствует `[a-z0-9][a-z0-9-]*`;
- `name`: отображаемое имя;
- `root`: абсолютный основной воркспейс;
- `dataFile`: абсолютный путь к доске;
- `workspaces`: непустой список абсолютных путей.

Если реестр отсутствует, создаётся логический проект `smartcom` с `root` и `dataFile` в каталоге приложения. Старые записи без `workspaces` получают `[root]` в памяти, обязательной миграции файла нет. При загрузке пути нормализуются через `expanduser().resolve()`; дубликаты с учётом правил ОС запрещены. Если `root` не входит в список, основным становится первый воркспейс. Обнаруженные junction/symlink в `root/workspaces` автоматически дополняют список.

Все `/api/*`, кроме `/api/projects`, принимают query `project=<id>`; отсутствие означает `smartcom`. Неизвестный проект — HTTP 404. Frontend добавляет этот параметр централизованно, включая SSE и ссылки вложений. Контекст проекта должен быть per-request/thread-local: глобальная изменяемая переменная текущего проекта недопустима.

### 4.2 Создание и подключение

Создание проекта принимает один или несколько существующих каталогов и основной среди них. Основной перемещается в начало списка. Путь доски всегда `<root>/kanban.json`.

- Если доски нет, создать пустую с проектом, датой, 8 стандартными статусами, пустыми cards/groups и revision 0.
- Если доска есть, не перезаписывать карточки и структуру: нормализовать схему, провалидировать, обновить дату и revision.
- Повторное подключение того же `dataFile` при создании — 409.
- Название по умолчанию — имя основного каталога; для существующей доски при подключении — её `project`.
- Автоматический новый ID — первый свободный `project-N`.

Подключение существующей доски принимает каталог либо путь к файлу. Файл обязан существовать. Повтор уже подключённого файла возвращает существующий проект с `created:false` и не дублирует запись. После нормализации дата и revision обновляются.

Создание проекта синхронизирует связи воркспейсов и реестр; при ошибке откатывает созданные связи, созданную новую доску и по возможности прежние связи. Запись реестра атомарна через `.json.tmp` + replace.

### 4.3 Воркспейсы

- Основной воркспейс содержит доску и используется для новых карточек, Skills, MCP и документов по умолчанию.
- Дополнительные воркспейсы представлены связями в `<root>/workspaces/`.
- На Windows создавать junction через `cmd /c mklink /J`; на других ОС — directory symlink.
- Не требовать права администратора для junction. Проверить после создания тип связи и resolved target.
- `workspaces` сам обязан быть обычным каталогом, не файлом и не связью.
- Обычные каталоги/файлы внутри `workspaces` не трогать. Обрабатывать только symlink/junction.
- Автоматически обнаруживать существующие связи, исключать связь на сам root и битые/некаталожные target.
- Имя связи — очищенное имя target. Запрещённые Windows-символы заменяются `-`; trailing spaces/dots удаляются; пустое имя → `workspace`; reserved DOS names получают префикс `_`.
- Коллизии имён разрешаются стабильным суффиксом UUID5 от нормализованного target (8 hex), затем `-2`, `-3` и т.д. Сравнение занятых имён case-insensitive.
- Дубликаты связей на один target удаляются, остаётся первая. Удалённые из реестра связи убираются; source-каталоги никогда не удаляются.
- Синхронизация транзакционна по возможности: при ошибке удалить вновь созданные связи и восстановить удалённые.
- Нельзя сохранить пустой список, несуществующий/повторяющийся путь или root вне списка.
- Нельзя удалить воркспейс, если хотя бы одна карточка ссылается на него; HTTP 409 содержит ID карточек.
- Смена root не перемещает `dataFile`. После изменения реестра frontend обновляет проекты, но доска остаётся прежней.

## 5. Модель доски и стандартные статусы

Порядок стандартных статусов строго:

1. `Выполняется`
2. `На паузе`
3. `Готово`
4. `Черновик`
5. `Готово к запуску`
6. `Требуется действие`
7. `На проверке`
8. `Заблокировано`

При нормализации старое `В работе` заменяется на `Выполняется`, в том числе у карточек. Отсутствующие стандартные статусы добавляются. Стандартные идут в указанном порядке, пользовательские — после них в текущем относительном порядке. Это означает совместимостную особенность: удаление стандартного статуса через UI не закрепляется после серверной нормализации; самостоятельная реализация в режиме 1:1 должна воспроизвести это либо явно объявить отклонение.

Доска содержит непустое `project`, `updated` в ISO date, опциональную `note`, непустой уникальный список `columns`, `cards`, `groups`, целочисленную `revision`. Запись меняет `updated` на локальную системную дату и revision на `current.revision + 1`, игнорируя попытку клиента задать произвольный следующий номер.

### Оптимистическая блокировка

`PUT /api/kanban` передаёт revision полученной доски. Если он не равен текущему, вернуть 409 и не писать файл. Frontend сериализует сохранения через `saveChain`; payload фиксируется до постановки в очередь. Переключение проекта ждёт завершения очереди. Нельзя молча делать last-write-wins.

## 6. Карточки, эпики, группы

### 6.1 Создание и редактирование

Поля формы: тип task/epic, статус, название (обязательно, trim, max 200), эпик для task, workspace, описание (max 5000), критерии приёмки по одному на строку (max 10000), исторические period/sessions/sessionsRef. Тип существующей карточки заблокирован. Критерии сохраняются как массив trimmed непустых строк.

Новая карточка вставляется после последней карточки выбранного статуса либо в конец массива. ID генерирует backend: `KAN-N` или `EPIC-N`, max существующего числового суффикса + 1; группы — `gr-N`. ID не меняются при редактировании и экспорте.

Эпик не может иметь родителя. Task не может быть собственным эпиком. Родитель обязан существовать и быть epic. Удаление эпика отвязывает детей (`epicId:null`) и сохраняет их сессии. Удаление любой карточки требует confirm и не удаляет сессию Kimi. При удалении открытой карточки закрывается agent dialog и очищается route.

Дочерняя задача получает workspace эпика; выбор workspace блокируется. Backend повторно проверяет совпадение resolved workspace при создании fork.

Новый эпик или дочерняя задача после сохранения сразу открывает agent dialog. Обычная задача с непустым описанием и хотя бы одним критерием также открывается и автоматически отправляет planning prompt с `planMode:true` и моделью по умолчанию. Prompt требует изучить проект без изменений, представить план и ждать подтверждения; включает название, описание и нумерованные критерии.

### 6.2 Группы

Группа — `{id,name}` и не меняет эпик, статус или сессию. Секция `Без группы` всегда первая, затем группы в порядке массива. Секции сворачиваются только в памяти текущей вкладки. В заголовке: стрелка, имя, число видимых карточек, кнопка добавления задачи в эту группу.

Переименование и добавление запрещают пустые и case-insensitive duplicate names. Удаление требует confirm, оставляет карточки и ставит `groupId:null`. Быстрая `+ Группа` открывает настройки и фокусирует поле имени.

### 6.3 Настройка статусов

Переименование сохраняет карточки, заменяя их `column`, и переносит активный tab. Пустые и case-insensitive duplicate names запрещены. Пустой пользовательский статус можно удалить после confirm; статус с карточками удалять нельзя; должен остаться хотя бы один. Добавление делает новый статус активным. Ошибка сохранения показывается в диалоге, затем доска перезагружается.

## 7. Навигация, поиск, drag-and-drop, экспорт

- Верхние tabs соответствуют статусам и показывают суммарное число карточек без учёта поиска.
- Если одновременно есть `Выполняется` и `На проверке`, они объединяются в один tab `В работе` с id `Выполняется`; отдельный tab `На проверке` скрыт. Счётчик и содержимое объединяют оба. Drop в объединённый tab ставит `Выполняется`.
- По умолчанию активен первый tab. Внутри него секции групп образуют responsive card grid, а не классические горизонтальные колонки.
- Поиск case-insensitive для русской локали ищет по ID, title, summary, period, sessionsRef, названию родительского эпика (или его ID) и имени текущей группы. Фильтруются карточки, не статусы; пустые группы остаются с `Ничего не найдено`.
- Карточка открывается click, Enter или Space. Внутренние buttons не должны вызывать открытие карточки.
- DnD на tab меняет только статус и помещает после последней карточки target status. DnD внутри секции меняет группу, статус активного tab и порядок перед ближайшей карточкой над курсором. Во время drag render заблокирован; dragend очищает все CSS-состояния.
- На карточке отображать ID, тип, title, pre-wrap summary, execution badge, epic/group, число файлов, признак связанной сессии, period, исторические сессии и completedAt. Для эпика — `X из Y задач готово` по `column == Готово` и progress bar.
- Основные действия карточки: `Диалог`/`Контекст`, `Изменить`; для эпика `+ Задача` создаёт draft с унаследованным workspace.
- `Экспорт JSON` скачивает текущее нормализованное состояние как `kanban.json`, pretty JSON + LF, включая execution, вложения и revision.
- Toast исчезает через 5 секунд. Сохранение имеет индикаторы loading/saving/saved/error.

## 8. Прямые ссылки и проекты в browser

Канонический route: `#/projects/{projectId}/cards/{cardId}`; route проекта: `#/projects/{projectId}`. Legacy `#/cards/{cardId}` означает проект `smartcom`. Поддержать back/forward и hashchange.

При открытии карточки route меняется через pushState. Закрытие возвращает route проекта. Переход по ссылке на другой проект сначала переключает проект. Несуществующая карточка — toast и replaceState на проект. Несуществующий проект в route — toast, без падения UI.

Выбор проекта сохраняется в `localStorage.kanban.activeProject`; route имеет приоритет над stored value. При переключении дождаться save queue, закрыть agent/editor, пересоздать SSE, сбросить состояние карточек, групп, active card/column, показать loading и загрузить новую доску. Защититься sequence counters от поздних ответов предыдущего проекта.

## 9. Kimi API и сессии

### 9.1 Обнаружение

CLI base URL — `http://127.0.0.1:58627`. Desktop обнаруживается по `$KIMI_CODE_HOME/server/instances/*.json` (default `~/.kimi-code`), фильтруется `product == kimi-code-desktop` и `port`, сортируется по убыванию `started_at`. Host `0.0.0.0` заменяется на `127.0.0.1`, `::1`/`::` — на `[::1]`. Кандидат признаётся рабочим после health и GET `/api/v1/kap.md`. Предпочитать Desktop для новых сессий, иначе CLI.

Bearer token читается из `$KIMI_CODE_HOME/server.token`; никогда не выводить его в browser/log/SSE. HTTP connection переиспользуется под lock; при transport error один retry с новым connection. Ответы Kimi envelope `{code,msg,data}` разворачиваются; nonzero code — ошибка. Ошибки Kimi наружу — HTTP 502.

Health доски возвращает `available`, `cliInstalled`, `requiresAuthentication`. Кнопка статуса запускает CLI `kimi web --no-open --port 58627`, ждёт до 10 секунд (40×0.25), не запускает дубликат под lock. UI: `Kimi: готов`, `остановлен`, `CLI не найден`, `ошибка проверки`.

Для существующей карточки использовать её `execution.apiBaseUrl`. Если endpoint умер, попробовать Desktop и CLI, проверив доступность того же session ID. При успехе атомарно перепривязать `apiBaseUrl`, подписаться на events; при fallback на CLI создать connection notification. Нельзя без проверки открывать другую сессию с похожим названием.

### 9.2 Создание сессии

`ensure_session` идемпотентен под lock `(projectId,cardId)`: повторный вызов с существующим sessionId не создаёт дубликат. Workspace обязан существовать.

Обычная карточка: POST `/api/v1/sessions` с title `ID — title`, cwd, `agent_config.permission_mode`, metadata `{cwd,kanban_card_id,kanban_project_id}`. Дочерняя: сначала ensure parent, затем POST parent `:fork` с title и metadata `{kanban_card_id,kanban_project_id,epic_id}`; cwd наследуется от parent. Сохранить sessionId, actual base URL, sessionCreatedAt. Для fork дополнительно forkedFrom, forkSourceVersion=parent.updated_at, contextSyncedAt, forkCreatedAt. Execution status после создания `not_started`, error очищается.

### 9.3 Prompts, модели, разрешения и Skills

По умолчанию модель `kimi-code/k3.1-pro`, permission `yolo`. Режимы: `manual`, `yolo`, `auto`; другие значения 400. Модель проверяется по `/api/v1/models`; недоступная выбранная модель — 400. Для нового prompt сохранить выбранные model/permission/planMode. Permission select отдельно обновляет текущую сессию через `/profile`; при ошибке UI возвращает прежнее значение.

Prompt принимает multipart: text, files[], permissionMode, model, planMode, acceptanceStage, skills JSON. Пустой text без files/skills — 400. Text trim. Файлы сначала загружаются в Kimi, затем превращаются в content parts image/video/file. Имя файла очищается до basename; MIME определяется из part/filename с fallback octet-stream. Общий HTTP body limit 50 MiB. Метаданные каждого upload добавляются в card.attachments с promptId. Доступ к файлу разрешён только если fileId принадлежит этой карточке.

Skills из session API фильтруются для web scope. `/skill:name args` должно быть на отдельной строке; token удаляется из text, name/path/args проверяются против доступных Skills сессии. Skill-only prompt получает пустую text content part. `/compact [instruction]` обрабатывается отдельно и запрещает files/Skills. Остальные slash-команды передаются Kimi как обычный text.

До POST prompt execution переводится в running, ошибки/completedAt очищаются, сохраняются startedAt, UTC timestamps, promptId `kanban-<32hex>`, lastPrompt. Колонка меняется на `Выполняется`, кроме ручных `На паузе` и `Готово`. При transport/submit ошибке status=failed, errorDetails.stage=submit, failedAt фиксируется; пользовательский ввод и выбранные файлы/Skills восстанавливаются в composer.

Во время running/attention кнопка называется `Добавить в очередь`; queued prompts показываются в конце с номером и dashed style. Оптимистическое sending-сообщение не должно дублироваться после ответа. Ctrl/Cmd+Enter отправляет. Paste изображения добавляет файлы, не вставляет binary text. Можно удалить выбранный файл до отправки; image preview object URL освобождаются.

### 9.4 История, результат и ошибки

История загружается страницами turn API: default 30, ранняя история 100, допустимо 1..200, before_ordinal >=0. Из turn items брать только непустые user_message/assistant_message. Ответ включает hasMore/nextBeforeOrdinal и queued messages только на первой странице. Дедупликация по ID. При подгрузке ранних сообщений сохранять визуальную scroll position. Pending messages всегда внизу. Автоскролл вниз только если пользователь был у низа или отправил сообщение.

После перехода в completed сохранить последний непустой assistant text, максимум 12000 символов, как resultSummary и completedAt. Вкладка `Результат` рендерит summary Markdown, metadata статуса/приёмки/session/start/end/error. `Принять результат` ставит column Готово и status completed; disabled без summary. `Вернуть на доработку` ставит Выполняется, открывает диалог и фокусирует composer. Дочерняя задача может передать итог через collect родителя после confirm.

Ошибка показывает message, code/status_code/name/request_id/model/failedAt, технические details, retry последнего prompt и continue-without-repeating prompt. HTTP 429 или usage limit/quota/лимит даёт специальный заголовок, подсказку и ссылку тарифов.

### 9.5 Интеракции

Pending session приводит к attention и обычно колонке `Требуется действие`, кроме ручных `На паузе`/`Готово`. Approval UI: Разрешить/Отклонить/Отменить действие → approved/rejected/cancelled. Question UI поддерживает несколько вопросов, single/multi, описания, free text, `allow_other`, mixed multi+other, пропуск. Пустые обязательные ответы блокируются с понятной ошибкой. После ответа interaction очищается и сообщения обновляются. До получения деталей показывать placeholder ожидания.

### 9.6 Epic context

- `Обновить контекст эпика` доступен только дочерней задаче, disabled во время running/attention. Взять parent messages после `contextSyncedAt`; если новых нет — 400. Отправить в child один prompt с маркером роли и текстами; затем contextSyncedAt=max created_at изменений.
- `Собрать итог эпика` доступен только epic с детьми. Сформировать prompt с ID/title, column и resultSummary (или `Результат ещё не получен`) каждого ребёнка и отправить эпику.
- `Пересоздать fork` только у дочерней задачи. Если session activity не idle — 409. Скопировать прежний execution в previousSessions, заменить execution минимальным not_started объектом, затем создать новый fork из актуального parent. Старый session не удалять.

### 9.7 План и приёмка

Кнопка `План` отправляет read-only planning prompt о реализованном, остатке, блокерах и следующем действии. Кнопка `Приёмка` disabled без критериев или во время running/attention. Первый этап `planning`: read-only план среды, данных, сценариев, команд, expected results и stop criteria. После completed в planning/running кнопка меняется на `Выполнить приёмку`/`Повторить приёмку`; этап running запускает проверки без изменения кода и требует решение по каждому критерию.

## 10. Мониторинг и SSE

Background monitor каждые 3 секунды проходит все проекты и обновляет только карточки running/attention с sessionId. Ошибки отдельной карточки/проекта не должны останавливать цикл.

Переходы refresh:

- pending interaction → attention; колонка Требуется действие, кроме На паузе/Готово;
- activity != idle → running; из Черновик/Готово к запуску/Требуется действие → Выполняется;
- last_turn_outcome failed либо прежний failed → failed + Заблокировано, собрать последнюю turn error;
- idle после running/attention + completed → completed + На проверке;
- idle + cancelled → cancelled без обязательной смены колонки;
- иной idle после running/attention → completed + На проверке;
- running/attention/completed очищают error/errorDetails/failedAt.

`GET /api/events` — HTTP/1.1 SSE: retry 3000, первый notifications snapshot, event id sequence, keepalive comment каждые 25 секунд, `X-Accel-Buffering:no`. In-memory буфер последних 200 событий. `card`/`cardRemoved` фильтруются по projectId текущего SSE; notifications/context/compaction доставляются согласно эталону. Frontend фильтрует context/compaction по sessionId активной карточки.

События: notifications, card, cardRemoved, context, compaction. По card обновить карточку, board, открытый shell/result/messages; terminal completed/failed/cancelled обновляет usage. По cardRemoved закрыть открытую карточку или rerender. SSE reconnect — native EventSource; status `Переподключение событий…`; после восстановления полностью load board+usage. Периодический frontend polling не добавлять. Focus обновляет usage и открытые messages.

WebSocket bridge: Node процесс на каждый Kimi base URL, bearer через subprotocol `kimi-code.bearer.<token>`, subscribe `{type:subscribe,request_id,session_id,agent_ids:[main]}`. Команды поступают JSON lines stdin; события JSON lines stdout. Reconnect через 1.5 секунды и повторная подписка всех session IDs. Context main event использует `context_tokens`, `max_context_tokens`. Compaction item.ended/notice порождает context/compaction. Interaction cache обновляется и очищается на ended. Node отсутствует — основная доска и 3-секундный REST monitor продолжают работать, realtime degradation допустим.

## 11. Контекст и лимиты

REST context вычисляется по последнему по времени usage step: сумма `input_other + input_cache_read + input_cache_creation`; более поздний compaction item с tokens_after переопределяет used. Limit берётся из WS либо `max_context_size` выбранной модели. UI показывает used/limit/percent либо только used; thresholds: warning >=80%, critical >=95%. Нулевой limit не должен давать Infinity/NaN.

Usage — Kimi `/api/v1/oauth/usage`: `quota.usages.limit5h`, месяц `monthCode || monthTotal`. Показывать проценты usedRatio×100 clamp 0..100, 5h reset HH:mm и полные reset timestamps в title. Если monthCode выбран, общий monthTotal дополнительно в title. Кнопка обновляет вручную; защита от параллельных запросов; ошибка показывает `—` и offline title, не ломает доску.

## 12. Уведомления

Хранилище — JSON array, история append ограничена последними 2000. Непрочитанные — `!readAt`, сортировка createdAt desc. Событие создаётся только при изменении column или execution.status, не при простом редактировании текста.

- attention из другого status: kind action_required, текст ожидания подтверждения/ответа;
- смена column: kind status, `Статус: old → new`;
- смена execution status: kind status, русские labels;
- CLI fallback/new CLI session: kind connection с base URL.

Запись `{id:notification-<32hex>,projectId,cardId,cardTitle,kind,title,message,createdAt,readAt:null}`. Mark one/all атомарно ставит общий UTC readAt и публикует unread snapshot. Повторная отметка существующего прочитанного не ошибка; неизвестный ID — 404. Пустой payload — 400.

UI: badge >99 как `99+`, document.title `(N) …`, center list и floating push list. Push находится в top layer последнего открытого dialog через popover при поддержке. Открытие notification строит прямую ссылку на проект/карточку и отмечает read. Push дополнительно имеет new-tab и close. Close all = read all, не просто скрыть.

Активная вкладка координируется sessionStorage UUID + localStorage + BroadcastChannel. Уведомление для карточки, открытой в активной вкладке, автоматически read и не показывается. Остальные вкладки обновляются через channel/storage. Click/keydown/focus делают вкладку активной. Нельзя делать browser notifications без запроса разрешения — эталон использует in-page UI.

## 13. Markdown WYSIWYG

Диалог открывает существующий абсолютный или relative-to-root `.md`, `.markdown`, `.mdx`. Абсолютные пути могут быть Windows или POSIX. Native picker поддерживает directory/markdown/plantuml/kanban только на Windows: topmost owner, один одновременно, отмена возвращает cancelled. На Linux/macOS поле пути и кнопка «Открыть» обязаны работать без native picker. Read limit 4 MiB; write content limit 8 MiB; только UTF-8. Write требует существующий файл, создаёт sibling `.bak` со старыми bytes, затем `.tmp` + replace. Не создавать произвольный новый файл через save.

Renderer без HTML injection: DOM/textContent, не innerHTML для пользовательского Markdown. Поддержать headings 1–6, paragraphs+br, fenced code ```/~~~ с language class, inline code, bold **/__, italic *, strikethrough ~~, escapes, safe links http/https/mailto, ul/ol, blockquote recursive, hr, tables и alignment. Другие URL остаются текстом; external links получают target blank + noopener noreferrer.

WYSIWYG редактирует rendered DOM. Toolbar: p/h1/h2/h3/blockquote/pre, bold, italic, inline code, ul, ol, table. Paste только plain text. Сериализация обратно в Markdown нормализует таблицы, escaping, блоки и финальный newline; не обещать byte-preserving roundtrip неподдержанного Markdown.

В сообщениях Windows absolute paths к `.md`/`.puml` становятся кликабельными и открывают соответствующий editor с workspace как base directory. Это специфичное поведение нормативного regex; POSIX paths можно открыть через форму редактора. Не интерпретировать произвольные пути как ссылки.

## 14. PlantUML

Fences `plantuml` и `puml` рендерятся локально через `java -Dfile.encoding=UTF-8 -jar vendor/plantuml.jar -tsvg -charset UTF-8 -pipe`, cwd приложения, timeout 30 секунд. Source nonempty и <=200000 UTF-8 bytes. Регулярно запрещать строки `!include`, `!import`, `!load`, `!theme` в любом регистре. Output <=20 MiB и обязан быть валидным SVG.

Перед base64 удалить script/foreignObject, on* attributes, href с javascript: или data:text/html. Вернуть mediaType `image/svg+xml`. Кэшировать Promise по исходному source, включая ошибку. Ошибка рендера видна в diagram status, исходник доступен.

Viewer: fit/reset, zoom buttons 1.25, wheel 1.12 вокруг курсора, scale clamp 0.25..5, pointer pan, double-click reset, процент scale. Drag image отключён. Отдельный `.puml` editor: read/write <=4 MiB, `.bak` + atomic replace, preview debounce 500 ms, collapsible source.

## 15. Skills проекта

Показывать `.agents/skills` затем `.kimi-code/skills` в основном root. Поддержать каталог с `SKILL.md` и standalone `.md`; прочие entries игнорировать. Сортировка по имени entry case-insensitive. Metadata name/description из простых YAML-строк; fallback name=dir name, для standalone=file stem; description fallback=первая содержательная строка. Возвращать absolute path, directory и kind.

Добавление принимает каталог или путь к его SKILL.md, требует существующий SKILL.md и копирует всё дерево в `.agents/skills/<safe-name>`. Safe name только `[A-Za-z0-9._-]`, fallback к имени каталога, затем `skill-<8hex>`. Существующий target не перезаписывать (409). Не допускать target внутри source. При copy error удалить частичный target. Секреты в копируемом skill не фильтруются автоматически — пользователь должен выбирать доверенный source.

## 16. MCP проекта

Файл `<root>/.kimi-code/mcp.json`, формат `{mcpServers:{...}}`; отсутствие = пустой dict, неправильный формат = 400. Имя `[A-Za-z0-9._-]+`. List вычисляет transport из transport/type/url/command, enabled default true, target=url/command.

Upsert:

- http: target начинается http:// или https://; сохранить url, enabled, опционально bearerTokenEnvVar; удалить command/args/transport;
- stdio: command, args как list[str] (default []), enabled; удалить url/bearer/transport;
- sse: url + transport:sse, enabled; удалить command/args; bearer сохраняется согласно существующему config/поведению эталона;
- неизвестные transport/action — 400.

Toggle и delete требуют существующее имя (404). Сохранение атомарно. UI args разбирает пробелы и простые одинарные/двойные кавычки. Пользователь вводит только имя env variable, не token. Новые серверы применяются к новым сессиям. Test вызывает Kimi `/api/v1/mcp/servers:test` с name+cwd, timeout 90; success не является HTTP error. Output redact database URI и token/password/secret, максимум 10000 символов; UI показывает success/failed.

## 17. Windows tray, Unix launchers и ownership

### 17.1 Windows tray

- Mutex `Local\KimiCodeKanbanTray` предотвращает второй tray.
- Меню: Открыть доску; неактивные статусы доски/Kimi; Выход. Double click открывает доску.
- Иконка favicon.png, fallback SystemIcons.Application.
- Health checks каждые 5 секунд, asynchronous HttpClient, не блокируют меню. Board health GET notifications; Kimi health предпочтительно board `/api/kimi/health.available`.
- Запускать только недоступные сервисы hidden ProcessStartInfo. Запоминать Process только для собственных запусков.
- Автоматически перезапускать собственный остановившийся процесс, только если соответствующий service offline.
- Выход и ApplicationExit завершают только owned process trees (`taskkill /PID ... /T /F`), не ранее работавшие экземпляры. Повторный Stop защищён isExiting.
- Корректно dispose timer/http/menu/icon/process и освободить mutex в finally. Startup errors — balloon, не голое console exception.

### 17.2 Linux/macOS headless launcher

`start_kanban.sh` должен быть POSIX shell с LF и executable bit 0755 на Unix. Он использует только POSIX utilities, Python urllib и `nohup`; curl/wget не являются обязательными. Python выбирается в порядке `$PYTHON`, `python3`, `python`, но кандидат принимается только после успешного запуска проверки версии >=3.10; нерабочий alias пропускается.

- Board/Kimi health проверяются до запуска. Уже доступные сервисы не становятся owned и не дублируются.
- Offline board запускается с переданным `--port`; offline Kimi — только при `KANBAN_START_KIMI!=0` и наличии CLI. Если CLI отсутствует, launcher предупреждает, но доска запускается.
- PID записываются только для процессов, порождённых этим launcher. Pre-existing services PID files не получают.
- Live PID file при offline health не порождает duplicate: launcher ждёт/завершается ошибкой. Stale dead PID file удаляется перед новым запуском.
- `.kanban/board.log`, `.kanban/kimi.log` получают stdout/stderr. `KANBAN_STATE_DIR` позволяет изолировать runtime files в тестах.
- При ошибке/timeout launcher останавливает только процессы, которые он породил в этом вызове; pre-existing processes не завершаются. После SIGTERM выполняется bounded wait до 5 секунд, затем SIGKILL и `wait` для остающегося owned PID. После успеха процессы остаются работать.
- Launcher идемпотентен и печатает board URL. Browser автоматически не открывается.
- Launcher не является daemon supervisor. Для restart после успешного запуска нужен отдельный user service manager; не добавлять скрытый endless loop.
- Никогда не использовать `pkill`, `killall` или завершение по имени Python/Node/Kimi. Старый PID file сам по себе не доказывает ownership из-за PID reuse.

## 18. Надёжность и безопасность

- Все JSON writes: UTF-8, ensure_ascii=false, indent=2, trailing LF, временный sibling + replace. Никогда не оставлять частично записанный основной JSON.
- Локальные locks для board/projects/notifications, sessions, Kimi start, native path dialog. Не держать board lock во время долгого Kimi request, кроме кратких атомарных обновлений эталона.
- JSON body <=4 MiB, prompt multipart <=50 MiB; Content-Length обязателен и положителен.
- Ошибки: 400 validation/JSON, 404 not found, 409 revision/ownership/running conflict, 502 Kimi, 500 filesystem/unexpected. Тело `{error:string}`; успех Content-Type JSON UTF-8 и Cache-Control:no-store.
- Static также no-store. `/favicon.ico` намеренно отдаёт PNG bytes с image/png, как эталон.
- Не экранировать ошибки через `eval`/innerHTML. Пользовательский Markdown и SVG санитизируются согласно разделам выше.
- Локальный loopback не является сетевой auth-системой. Не выставлять порт на 0.0.0.0 без отдельного требования.

## 19. Совместимостные особенности, которые нельзя упустить

1. `ensure_schema` дописывает все стандартные статусы при каждом read/write; это влияет на удаление стандартных статусов.
2. Форма выбора workspace в нормативном JS наполняется только основным root; дополнительные пути сохраняются у существующих/inherited карточек и помечаются `вне списка подключённых`, если не равны root. Не выдавать это за выбор любого воркспейса из реестра.
3. Drop в объединённый `В работе` всегда выбирает `Выполняется`, не `На проверке`.
4. Ручные колонки На паузе/Готово имеют приоритет над автоматическим переводом в running/attention, но failed всё равно переводит в Заблокировано.
5. Создание session не меняет column и не запускает работу: status остаётся not_started.
6. `previousSessions` хранит прежние execution objects, а исторические `sessions`/`sessionsRef` — отдельные legacy-поля.
7. SSE card буфер общий, но card/cardRemoved фильтруются проектом на запись; notifications являются глобальным unread snapshot.
8. Context/compaction SSE не содержат projectId; browser сопоставляет sessionId.
9. Отсутствие Node/Java/Kimi не должно мешать открыть и редактировать доску. Соответствующие функции деградируют с ошибкой.
10. Markdown WYSIWYG является нормализующим редактором, а не lossless текстовым roundtrip.
11. Экспорт включает чувствительную локальную историю execution и пути; не публиковать файл автоматически.
12. Вспомогательные скрипты установки обязаны пересоздавать абсолютные root/dataFile/workspaces, а не копировать пути исходной машины.
13. Пути и symlink на Linux/macOS обычно case-sensitive; не эмулировать Windows case-insensitivity вне сравнения занятых link names нормативного алгоритма. `normcase` учитывает текущую ОС.
14. Native picker и tray не нужно молча заменять внешними зависимостями. Ручной path input и foreground Python — поддерживаемый Unix fallback, а не ошибка установки.
15. Windows absolute path links в Markdown-сообщениях остаются Windows-совместимостью. На Unix прямой editor доступен через поле пути; не выдавать regex `C:\...` за универсальный POSIX path detector.
16. Перенос доски между ОС требует миграции абсолютных `root`, `dataFile`, `workspaces` и `card.workspace`; JSON нельзя просто перенести со старыми путями.

## 20. Definition of Done

- Все файлы и иконки/JAR присутствуют; Python/JS синтаксис проверен.
- Чистая установка проходит automated smoke без доступа к реальному Kimi.
- CRUD, revision conflict, projects/workspaces, notifications, files и SSE проверены на копии данных.
- Реальные Kimi session/prompt/fork/interaction/upload/collect/recreate проверены, если есть авторизация; иначе явно указано, что проверено только mock-контрактом.
- Desktop 1440×900, 1024×768 и mobile 390×844/320×800 не имеют переполнения и непроходимых диалогов.
- Tray проверен на Windows на повторный запуск, restart owned и сохранение pre-existing services.
- На Linux и macOS проверены чистая установка, `sh -n`, headless launcher, повторный запуск без duplicates, symlink workspaces и ручной ввод POSIX paths. Native Win32 picker/tray не требуются на Unix.
- При использовании автозапуска проверен отдельно `systemd --user` на Linux либо `launchd` на macOS; отсутствие desktop tray не считается дефектом core.
- Полный тестовый отчёт отделяет PASS, FAIL и NOT RUN; нет скрытых отклонений от снимка.

## 21. Универсальные agent providers

Универсальная реализация обязана вынести Kimi-интеграцию раздела 9 в `KimiProvider` и диспетчеризовать все card actions через ProviderRegistry. Старые `/api/kimi/*` остаются compatibility endpoints, а `/api/cards/*` работают с provider, сохранённым в execution карточки.

Полный обязательный контракт: `PROVIDERS.md` и `ADAPTER_API.md`. Минимальные продуктовые требования:

- отсутствие любого runtime не мешает board-only;
- Claude Code/Codex не требуют установки Kimi;
- provider/model выбираются до создания session и сохраняются в `execution.providerId/model`;
- provider существующей session не меняется при reconnect или ошибке;
- child наследует provider эпика; native fork и context relay различаются;
- UI получает effective capabilities и не предлагает неподдерживаемые действия;
- Claude/Codex adapters создаются по документации установленной версии через official SDK, documented structured CLI либо service API;
- не разрешается парсинг декоративного terminal output вместо machine protocol;
- required dialog contract: health/create/prompt/history/resume/status/cancel либо явно ограниченный capability mode;
- любые files/interactions/compact/quota/fork/queue/MCP/Skills включаются только после отдельного PASS;
- custom subprocess использует versioned JSONL, process groups, bounded read/write, stderr redaction и owned-only shutdown;
- provider credentials не появляются в board JSON/logs/SSE/args;
- mock не заменяет реальную сертификацию выбранного runtime.

В `kanban_projects.json` добавляются `defaultProviderId/defaultModel`; provider registry задаётся `kanban_providers.json` без secrets. Старые Kimi карточки без providerId трактуются как Kimi. Новая универсальная установка не должна автоматически выбирать Kimi, если пользователь настроил другой default.

Существующие единые операции session/prompt/messages/status/abort/permission/compact/interactions/sync/collect/recreate являются facade. Неподдерживаемая операция возвращает structured `unsupported_capability` (HTTP 501) до side effects. Нельзя молча игнорировать файл, заменять compact обычным prompt или называть новую пустую session fork.

UI добавляет provider select в project defaults и карточку до session creation, отображает provider в agent dialog и использует capabilities для моделей, permission, plan, Stop, compact, acceptance, attachments, fork, Skills/MCP и лимитов. Визуальный стиль остаётся нормативным.

Поставка универсальной версии без реализованного provider, запрошенного пользователем, считается partial delivery. Board-only нельзя выдать за выполненный запрос «работает с Claude Code».
