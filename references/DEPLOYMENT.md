# Развёртывание и эксплуатационные тонкости

## 1. Безопасная чистая установка

Не запускать installer поверх рабочей доски без резервной копии. Скрипт `bootstrap.py` намеренно требует отсутствующий или пустой target и не поддерживает silently overwrite.

```bash
python scripts/bootstrap.py --target "C:/Apps/KimiKanban"
python scripts/validate_deployment.py --target "C:/Apps/KimiKanban"
```

Bootstrap:

- копирует нормативные исходники и binary assets;
- создаёт пустые board/notifications из templates;
- вычисляет абсолютные пути target и создаёт корректный registry;
- создаёт `open_kanban.url`;
- проверяет обязательные файлы, JSON и доступность команд;
- не копирует реальные задачи, уведомления, `server.token`, Kimi instances или пользовательский shortcut.

Не копируй `__pycache__`, `.tmp`, `.bak`, live data и старые logs в новую установку.

## 2. Предварительные требования

Проверь команды до установки:

Windows:

```bat
python --version
node --version
java -version
where kimi
where powershell
```

Linux/macOS:

```bash
python3 --version
node --version
java -version
command -v kimi
command -v sh
```

- Python отсутствует — доска не запускается вообще.
- Node отсутствует — базовая доска работает, но realtime WS отключён.
- Java отсутствует — базовая доска работает, PlantUML возвращает понятную ошибку.
- Kimi CLI отсутствует и Desktop не запущен — карточки доступны, session/prompt/models/usage возвращают ошибку.
- `server.token` отсутствует — health signals authentication required. Не проси пользователя вставлять token в UI или skill.
- PowerShell, WinForms, `cmd`, `wscript` и `taskkill` нужны только Windows-интеграциям и не являются зависимостями Linux/macOS.

Bootstrap запускается одинаково на всех ОС; используй `python` либо `python3`, который доступен. Пути `/opt/KimiKanban`, `$HOME/Apps/KimiKanban` и `/Users/name/Apps/KimiKanban` являются равноправными target-путями. Не требуй `sudo` для установки в пользовательский каталог или создания symlink.

## 3. Первый запуск

### Windows

Дважды щёлкнуть `start_kanban.cmd` либо выполнить его из cmd. Он:

1. переходит в собственный каталог;
2. проверяет board/Kimi health;
3. проверяет Python/Kimi CLI только если соответствующий service offline;
4. запускает VBS → PowerShell tray hidden;
5. до 60 циклов (~60 секунд) ждёт оба health;
6. выводит `http://127.0.0.1:8766` и не открывает browser.

Открыть `open_kanban.url` или URL вручную. Не запускать одновременно несколько installers/launchers при первом тесте.

### Linux/macOS

```bash
cd /path/to/KimiKanban
chmod +x start_kanban.sh
./start_kanban.sh
```

Launcher:

1. выбирает `$PYTHON`, `python3` или `python`, запуская probe версии >=3.10 и пропуская нерабочие aliases;
2. проверяет существующие health endpoints и не дублирует доступные сервисы;
3. при offline board запускает `kanban_server.py --port 8766` через `nohup`;
4. при offline Kimi и наличии CLI запускает `kimi web --no-open --port 58627`;
5. записывает PID только собственных процессов в `.kanban/board.pid` и `.kanban/kimi.pid`;
6. пишет stdout/stderr в `.kanban/*.log`, ждёт health и печатает URL;
7. не открывает browser автоматически.

Для foreground-запуска и отладки:

```bash
python3 kanban_server.py --port 8766 --open
```

Kimi можно запустить отдельно:

```bash
kimi web --no-open --port 58627
```

PID files предназначены для диагностики и не являются разрешением завершать произвольный процесс по старому PID. Не делай `pkill -f python`, `killall node` или `pkill kimi`: это может затронуть чужие приложения. Остановку production-процессов должен выполнять service manager либо оператор после проверки ownership.

Для автозапуска и автоматического restart создай **пользовательский** service:

- Linux — `systemd --user`, один unit для `kanban_server.py`, при необходимости отдельный для Kimi; `WorkingDirectory` указывает на установку, `ExecStart` — абсолютный Python + script, `Restart=on-failure`. Включи lingering только если это осознанно нужно для работы без login.
- macOS — `launchd` agent в `~/Library/LaunchAgents`, `WorkingDirectory`, абсолютные `ProgramArguments`, `KeepAlive` по необходимости, stdout/stderr в пользовательские logs.
- Не запускай параллельно `start_kanban.sh` и управляемый unit над одним data directory/портом.
- Не копируй чужой unit/plist с абсолютными путями без генерации на целевой машине.

`start_kanban.sh` сам не заменяет tray и не обещает постоянный supervision после выхода launcher. Если требуется поведение tray «остановившийся owned service автоматически перезапускается», его обеспечивает `systemd`/`launchd`, а не фоновый бесконечный shell-цикл.

### Native picker на Linux/macOS

Кнопка «Обзор…» вызывает Windows-only endpoint и на Unix получит управляемую ошибку. Основной сценарий — ввести абсолютный или project-relative путь в текстовое поле и нажать «Открыть». Это не ограничивает Markdown, PlantUML, Skills, projects или workspaces. Не добавляй `zenity`, `kdialog`, `osascript` или npm/pip-зависимости молча. Если пользователь отдельно требует нативный picker на Unix, реализуй платформенный adapter с теми же `{path,cancelled}` контрактом, serialization lock, timeout/cancel и безопасным spawn без shell interpolation.

### Портовая ловушка

Python может выбрать следующий порт, если 8766 занят. Tray/launcher продолжают проверять 8766, поэтому чужой процесс на 8766 приводит к нерабочему ожиданию, даже если backend поднялся на 8767. Перед штатным запуском освободи 8766 или убедись, что там уже именно эта доска. Не завершай неизвестный процесс автоматически.

Аналогично 58627 должен быть доступен для CLI, если Desktop не используется. Смена портов требует синхронного изменения server launch, tray, launcher, URL и docs — это уже отклонение от снимка.

## 4. Shortcut в меню «Пуск»

Из PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install_shortcut.ps1 -TargetDir "C:\Apps\KimiKanban"
```

Скрипт создаёт shortcut в пользовательском Start Menu, не требует общесистемной записи. Target — `wscript.exe` с `kanban_tray.vbs`, WorkingDirectory — target, icon — `assets/favicon.ico`. После этого shortcut можно закрепить в Start вручную.

Скопированный с другой машины `.lnk` содержит чужие абсолютные пути и не является переносимым ресурсом. Всегда создавай заново.

## 5. Что делает tray

Tray не заменять бесконечным visible PowerShell. Обязательны mutex, async status, ownership и hidden processes. При тестировании:

- если доска/Kimi уже работали до tray, они не становятся owned;
- Exit не должен их завершить;
- если tray сам запустил service, Exit завершает process tree;
- killed owned service перезапускается, если health offline;
- двойной запуск shortcut оставляет один tray;
- двойной click открывает browser, правый click меню.

Не используй `taskkill` по имени `python.exe`/`kimi.exe`: это завершит чужие процессы. Только saved PID с `/T /F`, как эталон.

## 6. Перенос существующей доски

Если нужно сохранить данные:

1. Остановить записи/закрыть вкладки; лучше остановить owned board через tray.
2. Скопировать только нужный `kanban.json` в новый основной workspace.
3. Подключить его через `+ Проект → Подключить существующую доску`, не через перезапись registry вручную.
4. Проверить `workspace` каждой карточки: старые абсолютные пути могут не существовать. Изменить через карточку/контролируемый migration до открытия сессии.
5. Старые sessionId и apiBaseUrl могут указывать на недоступный Kimi instance. Fallback ищет тот же session, но не переносит его между машинами. Для новой машины обычно нужна новая session/fork; не обещай восстановление облачной истории без проверки.
6. Вложения хранятся в Kimi file API, не внутри `kanban.json`; перенос JSON сам по себе их не переносит.

Notifications глобальны для приложения. При переносе очищай их либо сознательно мигрируй projectId/cardId. Не переносить read state случайно на другую доску.

## 7. Workspaces/junction/symlink pitfalls

- Target каталоги должны существовать до create/update.
- Не помещай root в `workspaces` как дополнительный link на самого себя.
- Не заменяй `<root>/workspaces` symlink/junction: backend отклонит это, чтобы избежать неожиданного удаления.
- Обычные dirs внутри workspaces могут содержать пользовательские данные и не включаются в реестр автоматически.
- Удаление связи на Windows через `os.rmdir`, symlink через unlink. Не использовать recursive delete на junction/symlink: риск затронуть target.
- На Linux/macOS создание symlink выполняется без `mklink` и обычно не требует `sudo`. Не исправляй неправильный ownership root повышением привилегий.
- На case-sensitive filesystem `Project` и `project` могут быть разными путями. Не dedupe их вручную через `.lower()`; используй platform `normcase`.
- Пути с пробелами, Unicode и начальным `-` передавай как отдельные аргументы OS API, не как неэкранированную shell command.
- Имена `CON`, `NUL`, `COM1`, trailing dots и duplicate case требуют обработки. См. SPEC.
- Не тестировать rollback на единственной копии пользовательских данных; используй temp dirs.

## 8. JSON/concurrency pitfalls

- Не запускать два backend на одних JSON файлах. Locks поточные, не межпроцессные. Port reuse выключен, но ручной второй каталог с общим dataFile всё равно опасен.
- Всегда сохранять revision из последнего GET. При 409 перезагрузить и повторить осознанно, не overwrite.
- SSE — не replacement revision check. Событие может прийти во время редактирования.
- Temporary filename фиксирован `.json.tmp`; не добавлять второй writer.
- `read_board` normalization в памяти не сохраняется автоматически. Не ожидай миграцию файла без PUT/connect.

## 9. Kimi integration pitfalls

- Desktop instance discovery должна проверять health+kap.md, а не доверять последнему JSON.
- Токен общий для локального API и хранится вне app. Не логировать headers/subprotocol.
- Session binds by ID and base URL. При Desktop restart port меняется; fallback ищет session ID.
- Создание fork требует parent session и same workspace. Не создавай independent child session с пустым контекстом.
- Отправка prompt может быть queued, HTTP 200 не означает completed.
- Monitor обновляет только running/attention. Если вручную поставить странное execution state, автообновление может прекратиться.
- REST 3-sec monitor и WS выполняют разные задачи. Не удаляй monitor при добавлении WS.
- Node global WebSocket отсутствует в старых версиях; установка npm `ws` не требуется на поддерживаемом Node.
- При shutdown закрыть stdin bridge и terminate child. Не оставлять node processes.

## 10. Markdown/PlantUML pitfalls

- Editors перезаписывают только существующие файлы. Сначала создать файл штатными средствами ОС.
- Relative path root-based, но UI может заранее склеить workspace. Не склеивай абсолютный Windows или POSIX path второй раз.
- `.bak` — предыдущая версия, а не история всех версий. Каждое save заменяет backup.
- WYSIWYG нормализует Markdown; сложный unsupported Markdown может изменить представление. Перед mass edit сохрани копию.
- Не разрешай PlantUML include/theme ради «удобства»: это внешние ресурсы и риск exfiltration.
- SVG должен санитизироваться даже если local renderer доверенный.
- JAR должен лежать именно `vendor/plantuml.jar`, иначе render отклоняется.

## 11. Обновление эталонных файлов

Если меняются файлы в `assets/app/`:

1. Обновить SPEC/API/UI/DATA_MODEL при изменении поведения.
2. Обновить TEST_CASES и automated validator.
3. Пересоздать `MANIFEST.sha256` командой из раздела ниже.
4. Не обновлять manifest просто чтобы скрыть случайное изменение.

Из корня skill:

```bash
python scripts/update_manifest.py
python scripts/validate_deployment.py --target "/path/to/clean/install"
```

## 12. Диагностика

- Board UI unavailable: проверь `GET /api/notifications`, Python process и занятость 8766.
- Board works, Kimi offline: `GET /api/kimi/health`, CLI/Desktop, token/auth.
- Cards не обновляются live: browser EventSource `/api/events`, Node, WebSocket reconnect, затем REST monitor.
- PlantUML error: Java, JAR, запрещённые directives, timeout, source syntax.
- Project wrong board: query project и absolute dataFile в registry.
- Save 409: другой writer; reload/merge.
- Tray Exit убил чужой service — реализация ownership не соответствует требованию; прекрати использование до исправления.

Логи успешных HTTP намеренно отключены. Для диагностики используй API responses/browser network, не включай постоянно чувствительный verbose logging с Bearer/multipart content.

## 13. Тестовая изоляция

`validate_deployment.py` должен работать на временной копии и не менять развёрнутые live JSON. Даже если target содержит реальные данные, тест обязан скопировать installation во temp и переписать paths там. Mock Kimi использует случайный loopback port и temporary KIMI_CODE_HOME; не занимает 58627 и не трогает реальный token.

Никогда не запускай destructive workspace/tray tests на боевой установке. Для tray используй отдельные test services и явно отслеживаемые PIDs.

## 14. Развёртывание с Claude Code, Codex или без Kimi

### Board-only

`bootstrap.py` и базовая доска не требуют Kimi CLI. Предупреждение `kimi: not found` не является ошибкой установки. Пользователь может управлять карточками, проектами, файлами и документами. Agent controls должны объяснять отсутствие provider. Не запускай автоматически `kimi web`, если Kimi не выбран.

### Universal implementation

`assets/app/` сам по себе остаётся Kimi baseline. Если пользователю нужен Claude/Codex/custom runtime:

1. Прочитай `PROVIDERS.md` и `ADAPTER_API.md`.
2. Определи установленные runtime и их версии командами discovery/help. Не требуй Kimi.
3. Реализуй ProviderRegistry/facade, вынеси Kimi в adapter и добавь запрошенный provider.
4. Скопируй `templates/provider_adapter.py` в подходящий package реализации и используй контракт.
5. На основе `templates/kanban_providers.json` создай registry на целевой машине. Само наличие файла не реализует adapter.
6. Настрой project default и UI capabilities.
7. Проведи реальный dialog/resume/cancel test в temp workspace.

### Claude Code

- Требуется отдельно установленный и авторизованный Claude Code runtime, если пользователь выбрал его.
- Не устанавливай/не обновляй CLI и SDK молча. Согласуй package manager и зафиксируй версию новой зависимости.
- Используй documented headless structured protocol/SDK установленной версии.
- Auth выполняется официальным Claude flow вне board. Board не хранит Claude API keys/session tokens.

### Codex/custom

Аналогично: discovery и auth выполняются соответствующим runtime. Custom Python module/JSONL executable включается только явно как доверенный local code.

### Registry и секреты

- `kanban_providers.json` содержит только non-secret config.
- Используй `envVarNames`, а не значения tokens.
- Не записывай credentials в project/card JSON, logs, SSE или process args.
- Invalid/unavailable provider не блокирует остальные providers и board.
- Не переключай карточку на Kimi/Claude/Codex автоматически при ошибке выбранного provider.

### Обновление и перенос

При переносе universal board сохраняй providerId/session refs, но проверь наличие совместимой версии runtime и native session на новой машине. Если native sessions недоступны, создавай новую только по явному действию пользователя. Старый execution архивируется.

`validate_deployment.py` проверяет общий Kimi/mock contract и не сертифицирует Claude/Codex. Для них обязательны provider tests из TEST_CASES с реальным runtime либо явный статус NOT RUN; в последнем случае нельзя объявлять соответствующий диалог готовым.
