# Приёмочные тест-кейсы Kimi Kanban 1:1

Это risk-based каталог для полной проверки. Слово «все» здесь означает все выявленные функциональные ветки, границы и ключевые риски нормативного снимка; комбинаторно бесконечные значения заменяются эквивалентными классами и boundary cases.

## 1. Правила выполнения

Приоритеты:

- **P0** — release blocker: установка, сохранение данных, изоляция проектов, базовый agent flow, безопасность файлов, отсутствие завершения чужих процессов.
- **P1** — обязательная основная функциональность и ошибки.
- **P2** — совместимость, визуальные детали, редкие degradation cases.

Способы:

- **A** — уже автоматизировано в `scripts/validate_deployment.py`;
- **A(часть)** — автоматизирован основной контракт, ручная проверка всё равно нужна;
- **M** — ручной или отдельный browser/OS-тест.

Общие правила:

1. Выполнять A на временной копии, не на live JSON. Команда: `python scripts/validate_deployment.py --target <installed>`.
2. Для M подготовить два проекта, два дополнительных workspace, эпик с двумя дочерними задачами, standalone task, Markdown и PUML fixtures.
3. Реальные Kimi-тесты выполнять только в выделенном тестовом workspace с авторизованным CLI/Desktop. Не использовать деструктивные prompt в пользовательском проекте.
4. Для concurrency открыть две browser tabs и при необходимости второй HTTP client.
5. Каждый FAIL записать с ID, фактическим результатом, HTTP response/screenshot и SHA-256 реализации.
6. NOT RUN не считать PASS. P0 FAIL блокирует сдачу; любое непроверенное реальное Kimi/Tray поведение явно указать.
7. Прогнать общий A-набор минимум на одной Windows и одной Unix-like ОС; для заявленной поддержки всех трёх ОС выполнить XOS отдельно на Windows, Linux и macOS. Нельзя переносить PASS Windows на Linux/macOS без выполнения.
8. Unix runtime tests выполнять от непривилегированного пользователя в временных каталогах. Не использовать `sudo`, не загружать system-wide units и не останавливать существующие Kimi/Python процессы.

## 2. Установка и запуск — INST

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| INST-001 | P0 | A | Развернуть snapshot в отсутствующий target через bootstrap | Все обязательные исходники/assets/JAR и три чистых JSON созданы |
| INST-002 | P0 | M | Развернуть в существующий пустой каталог | Установка успешна, других побочных файлов нет |
| INST-003 | P0 | M | Указать непустой target | Отказ до записи; существующие файлы не изменены |
| INST-004 | P0 | M | Указать target — файл | Понятная ошибка, файл не заменён |
| INST-005 | P0 | A(часть) | Проверить registry после установки в путь с пробелами/Unicode | Абсолютные root/dataFile/workspaces указывают на новый target, JSON UTF-8 |
| INST-006 | P1 | M | Передать невалидный project id | Bootstrap отклоняет ID по regex |
| INST-007 | P1 | M | Передать пустое project name | Ошибка без частичной установки |
| INST-008 | P0 | A | Запустить validate_deployment | Все доступные A-проверки PASS; live JSON не изменились |
| INST-009 | P0 | M | Запустить `start_kanban.cmd` | Board+Kimi health достигнуты, печатается 127.0.0.1:8766, browser сам не открывается |
| INST-010 | P0 | M | Повторно запустить launcher при работающих сервисах | Нет второго tray/backend/Kimi |
| INST-011 | P1 | M | Убрать Python из PATH, board offline | Launcher объясняет отсутствие Python |
| INST-012 | P1 | M | Убрать Kimi CLI, Desktop offline | Понятная ошибка; файлы доски не затронуты |
| INST-013 | P1 | M | Запустить без Node | Board CRUD работает, realtime WS деградирует, нет циклического падения |
| INST-014 | P1 | A(часть) | Запустить без Java | Board работает; PlantUML возвращает управляемую ошибку |
| INST-015 | P0 | M | Занять 8766 чужим HTTP service и запустить launcher | Нет завершения чужого process; ограничение порта диагностировано |
| INST-016 | P1 | M | `python kanban_server.py --port 9000 --open` | Выбран свободный порт из диапазона, browser открыт один раз |
| INST-017 | P1 | M | Занять 100 портов начиная с заданного | Runtime error о не найденном порту, без silent external bind |
| INST-018 | P1 | M | Установить Start Menu shortcut скриптом | Shortcut содержит новые пути VBS/icon и открывает тот же tray |
| INST-019 | P1 | M | Открыть `open_kanban.url` | Открывается `http://127.0.0.1:8766/` |
| INST-020 | P0 | A | Проверить отсутствие pip/npm install | Runtime работает на stdlib/vanilla/Node WebSocket |

## 3. Доска, карточки и revision — BOARD

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| BOARD-001 | P0 | A | GET чистой доски | 8 стандартных статусов в точном порядке, cards/groups пусты, revision 0 |
| BOARD-002 | P0 | A(часть) | Создать task через UI | ID KAN-N, defaults execution/attachments/previousSessions, card видна |
| BOARD-003 | P0 | A | Создать epic | ID EPIC-N, epicId null, фиолетовый стиль |
| BOARD-004 | P0 | A | Создать KAN-1/EPIC-1, удалить, создать следующие | Нумерация max+1, ID не переиспользуется внутри текущего массива с max suffix |
| BOARD-005 | P1 | M | Пробелы вокруг title | Title trim, пустой после trim отклонён |
| BOARD-006 | P1 | M | Title длиной 200/201 в UI | 200 допустимо, ввод 201 ограничен maxlength |
| BOARD-007 | P1 | M | Summary и acceptance с пустыми строками/пробелами | Summary trim; criteria — непустые trimmed array items |
| BOARD-008 | P1 | M | Изменить тип существующей карточки | Select disabled, тип не меняется |
| BOARD-009 | P0 | A | Сделать card собственным эпиком | 400, прежний файл/revision сохранены |
| BOARD-010 | P0 | M | Назначить task несуществующий epic или task как epic | 400 |
| BOARD-011 | P0 | M | Назначить epic другому epic | Backend отклоняет; UI скрывает epic field |
| BOARD-012 | P0 | M | Удалить epic с детьми, подтвердить | Children сохранены с null epicId; sessions не удалены |
| BOARD-013 | P0 | M | Отменить confirm удаления | Ничего не изменилось |
| BOARD-014 | P0 | A(часть) | Удалить открытую карточку | Dialog закрыт, route проекта, cardRemoved/SSE, session Kimi сохранена |
| BOARD-015 | P0 | A | PUT со старой revision | 409, нет потери чужих изменений |
| BOARD-016 | P0 | M | Быстро сделать несколько UI edits | saveChain сохраняет порядок запросов, финальный revision согласован |
| BOARD-017 | P0 | M | Получить 409 при save | Toast/status error, нет молчаливого overwrite |
| BOARD-018 | P1 | A(часть) | Прочитать старую схему без новых полей | Defaults добавлены в памяти, revision не растёт от GET |
| BOARD-019 | P1 | M | Загрузить `В работе` у columns/cards | Мигрировано в `Выполняется` |
| BOARD-020 | P1 | M | Удалить стандартный пустой статус | После server normalization стандартный статус возвращается; задокументированная совместимость |
| BOARD-021 | P1 | M | Добавить custom status | Он после стандартных, становится активным |
| BOARD-022 | P1 | M | Пустой/case-insensitive duplicate status | UI ошибка, PUT не отправляется |
| BOARD-023 | P1 | M | Переименовать status с карточками | Карточки и active tab получают новое имя |
| BOARD-024 | P1 | M | Удалить status с карточками/последний status | UI запрещает |
| BOARD-025 | P1 | M | Удалить пустой custom status и отменить/подтвердить | Отмена без изменений; подтверждение удаляет |
| BOARD-026 | P0 | A(часть) | Невалидные columns/cards/groups типы и duplicates через API | 400 с понятным error, файл цел |
| BOARD-027 | P1 | M | Создать standalone task с description+criteria | Открывается agent и автоматически уходит planMode prompt с нумерованными criteria |
| BOARD-028 | P1 | M | Создать task без description или criteria | Автоплан не отправляется |
| BOARD-029 | P1 | M | Создать epic/child | Agent dialog открывается, лишний автоплан эпику не отправляется |
| BOARD-030 | P1 | M | Экспорт JSON | Скачан kanban.json pretty+LF с актуальными execution/revision |

## 4. Поиск, группы, tabs и DnD — NAV

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| NAV-001 | P1 | M | Переключать status tabs | Видны карточки только выбранного статуса, count полный |
| NAV-002 | P1 | M | Наличие Выполняется+На проверке | Один tab `В работе`, объединённые count/cards |
| NAV-003 | P1 | M | Drop в объединённый tab | Target `Выполняется` |
| NAV-004 | P1 | M | Поиск по ID/title/summary/period/sessionsRef | Найдены case-insensitive совпадения |
| NAV-005 | P1 | M | Поиск по имени эпика и группы | Дети/группа найдены |
| NAV-006 | P2 | M | Поиск кириллицы в разном регистре | Русский case fold работает |
| NAV-007 | P2 | M | Поиск без результата | Секции остаются, `Ничего не найдено` |
| NAV-008 | P1 | M | Свернуть/развернуть группу и Без группы | Только cards скрываются; state не сохраняется как данные доски |
| NAV-009 | P1 | M | Добавить/переименовать группу | Стабильный gr-N, duplicate case-insensitive запрещён |
| NAV-010 | P1 | A(часть) | Удалить группу | Cards получают null groupId, остальное сохранено |
| NAV-011 | P1 | M | `+` в group header | Новая task имеет активный status и нужную group |
| NAV-012 | P1 | M | DnD между карточками | Порядок before target, status/group корректны, один PUT |
| NAV-013 | P1 | M | DnD в пустую секцию | Card добавляется в конец соответствующего status, group меняется |
| NAV-014 | P1 | M | Drop на tab | Group не меняется, card после последней target status |
| NAV-015 | P1 | M | Dragend/cancel | dragging/drop-before/drop-target очищены, render восстановлен |
| NAV-016 | P1 | M | Click/Enter/Space на card; click action button | Card открывается клавиатурно; buttons не вызывают двойное действие |
| NAV-017 | P2 | M | Эпик с 0, частью и всеми Готово children | Текст и progress 0/округлённый/100% |
| NAV-018 | P1 | M | Открыть/закрыть прямую ссылку, back/forward | Project/card route и dialog синхронны |
| NAV-019 | P1 | M | Legacy `#/cards/KAN-1` | Используется smartcom |
| NAV-020 | P1 | M | Несуществующий project/card в hash | Toast, controlled fallback, нет JS crash |

## 5. Проекты и воркспейсы — PROJ

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| PROJ-001 | P0 | A | Создать второй проект | project-N, новый root/kanban.json, реестр атомарно расширен |
| PROJ-002 | P0 | A | Создать карточки в двух проектах | Разные dataFile, cards/revision не смешиваются |
| PROJ-003 | P0 | A | Query unknown project | 404 |
| PROJ-004 | P0 | A | Подключить существующий каталог/файл | Сохранены cards/structure, revision +1 |
| PROJ-005 | P0 | A | Повторно подключить тот же file | Нет duplicate registry entry |
| PROJ-006 | P1 | M | Подключить несуществующий/нефайл | 400 |
| PROJ-007 | P1 | M | Создать проект там, где dataFile уже в реестре | 409 |
| PROJ-008 | P1 | M | Создать с root вне workspaces | 400 |
| PROJ-009 | P1 | M | Пустой workspaces / несуществующий path / duplicate path | 400 |
| PROJ-010 | P1 | M | Запись реестра без workspaces | Старый формат читается как [root] |
| PROJ-011 | P1 | M | Root отсутствует в списке старой записи | Root заменяется первым workspace в памяти |
| PROJ-012 | P0 | A | Добавить дополнительный workspace | Создана junction/symlink на правильный target |
| PROJ-013 | P0 | A | Удалить дополнительный unused workspace | Удалена только связь, target и данные целы |
| PROJ-014 | P0 | A | Удалить workspace, используемый card | 409 с IDs; связь и registry сохранены |
| PROJ-015 | P0 | A | Иметь ordinary file/dir в workspaces | Не удалён и не зарегистрирован автоматически |
| PROJ-016 | P1 | M | Иметь broken link/link на файл | Не добавляется как workspace |
| PROJ-017 | P1 | M | Иметь link на root | Не дублируется |
| PROJ-018 | P1 | M | Два links на один target | Duplicate удаляется, остаётся один |
| PROJ-019 | P1 | M | Target names отличаются только регистром | Case-insensitive collision получает hash suffix |
| PROJ-020 | P1 | M | Target name CON/NUL/COM1/trailing dots/invalid chars | Безопасное Windows link name |
| PROJ-021 | P1 | M | Root/workspaces является файлом или связью | 409, нет recursive deletion |
| PROJ-022 | P0 | M | Симулировать ошибку во время sync | Новые связи откачены, удалённые восстановлены по возможности |
| PROJ-023 | P1 | M | Сменить root | dataFile не перемещается; root первый в списке |
| PROJ-024 | P1 | M | Переключить проект во время save/loading | Save queue завершена; поздний response старого проекта отброшен |
| PROJ-025 | P1 | M | Перезапустить browser | activeProject восстановлен, route приоритетнее |
| PROJ-026 | P1 | M | Форма workspace у карточки | Нормативный select содержит root; inherited/external selected сохраняется с пометкой |
| PROJ-027 | P0 | M | Изменить workspace child независимо от epic | UI disabled; API fork с разными resolved paths отклоняет |

## 6. Kimi discovery и sessions — AGENT

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| AGENT-001 | P0 | A | Создать session standalone card | POST с title/cwd/permission/metadata; sessionId/base URL сохранены |
| AGENT-002 | P0 | A(часть) | Два параллельных ensure session | Один upstream session, нет race duplicate |
| AGENT-003 | P1 | A(часть) | Повторный ensure существующей | Та же session, новая не создаётся |
| AGENT-004 | P0 | A | Создать child | Сначала parent, затем fork; same workspace, fork metadata/timestamps |
| AGENT-005 | P0 | M | Workspace не существует | 400, sessionId не записан |
| AGENT-006 | P1 | M | Несколько Desktop instance records | Новейший healthy product выбран; unhealthy пропущен |
| AGENT-007 | P1 | M | Host 0.0.0.0/::1 | Нормализован loopback URL |
| AGENT-008 | P1 | M | Нет token/пустой token | Управляемая KimiError, token не утёк |
| AGENT-009 | P1 | M | CLI offline, кнопка Kimi | `kimi web --no-open --port 58627`, ожидание health, один process |
| AGENT-010 | P1 | M | CLI не установлен/auth не выполнена | Корректный status/502, board остаётся доступной |
| AGENT-011 | P0 | M | Старый apiBaseUrl умер, session есть на другом endpoint | Rebind по тому же ID, subscription, CLI notification при fallback |
| AGENT-012 | P0 | M | Session ID отсутствует на fallback | Нет перепривязки к чужой session |
| AGENT-013 | P1 | M | Transport failure | Клиент закрывает connection и делает один retry |
| AGENT-014 | P1 | M | Upstream HTTP error / envelope nonzero code | 502/ошибка с msg, нет частичного JSON decode crash |
| AGENT-015 | P1 | A | Получить models/usage | Data envelope развёрнут, UI может показать поля |
| AGENT-016 | P1 | M | Недоступная модель при prompt | 400 до prompt POST |
| AGENT-017 | P1 | A | Permission change | `/profile` обновлён, card сохранена; invalid mode 400 |
| AGENT-018 | P1 | M | Permission API error | Select возвращает прежнее значение |
| AGENT-019 | P1 | A(часть) | Card edit после session | Незнакомые execution/session/attachments поля не потеряны |

## 7. Prompts, files, Skills и результат — PROMPT

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| PROMPT-001 | P0 | A | Отправить text | Multipart → Kimi content, running, promptId/timestamps/model/mode сохранены |
| PROMPT-002 | P1 | A(часть) | Пустой text без files/Skills | 400; composer не очищается |
| PROMPT-003 | P1 | A | Image/file upload | Kimi file metadata + card attachment, правильный content part |
| PROMPT-004 | P1 | M | Video upload | content type video с file_id |
| PROMPT-005 | P1 | M | Несколько файлов и Unicode/quote filename | Все загружены, basename безопасен, chips/previews корректны |
| PROMPT-006 | P1 | M | Paste image Ctrl+V | Image добавлен, текстовый paste не сломан |
| PROMPT-007 | P1 | M | Удалить выбранный файл | Не отправляется; object URLs освобождены |
| PROMPT-008 | P0 | A | Download собственного attachment | Bytes/MIME/filename корректны |
| PROMPT-009 | P0 | A | Download fileId через чужую card | 404, bytes не выданы |
| PROMPT-010 | P1 | A | Skill с валидными name/path/args | Проверен session Skills, token убран из text, args переданы |
| PROMPT-011 | P1 | M | Недоступный Skill/path | 400 до prompt |
| PROMPT-012 | P1 | M | Skill-only prompt | Пустая text part + skills, accepted |
| PROMPT-013 | P1 | M | `/compact instruction` | Отдельный compact API, composer очищен после запуска |
| PROMPT-014 | P1 | M | `/compact` + file/Skill | UI запрещает сочетание |
| PROMPT-015 | P1 | M | Обычная slash-команда | Передаётся Kimi как text, не исполняется backend локально |
| PROMPT-016 | P1 | M | `/skill` palette arrows/Enter/Escape/mouse | Циклическая навигация, правильная замена token, no form accidental submit |
| PROMPT-017 | P0 | A | Prompt во время activity | Ответ queued, сообщение с номером в конце |
| PROMPT-018 | P1 | A(часть) | Два queued + completed history | Дедупликация, queue positions, pending внизу |
| PROMPT-019 | P1 | A(часть) | Оптимистическая отправка | Sending появляется, после response исчезает без duplicate |
| PROMPT-020 | P0 | A(часть) | Kimi submit POST падает | failed/errorDetails submit; text/files/Skills восстановлены, attachments не выдаются за успешный prompt |
| PROMPT-021 | P0 | A | Idle completed после running | completed + На проверке, последний assistant text <=12000, completedAt |
| PROMPT-022 | P1 | M | Idle cancelled | cancelled без forced column change |
| PROMPT-023 | P1 | M | Failed session | failed+Заблокировано, turn error/message/timestamps сохранены |
| PROMPT-024 | P1 | M | Ошибка quota 429 | Специальный panel, metadata, tariff link, retry/resume |
| PROMPT-025 | P1 | A(часть) | Retry и resume | Правильные prompts, повтор не дублирует optimistic message |
| PROMPT-026 | P1 | A(часть) | Accept result | Готово+completed; без summary disabled |
| PROMPT-027 | P1 | M | Rework | Выполняется, dialog+focus; execution status не подменяется этим действием |
| PROMPT-028 | P1 | M | Manual На паузе/Готово при running/attention | Column guards соблюдены |
| PROMPT-029 | P1 | A(часть) | Ранняя история page_size/before | 1..200, ordinal>=0, hasMore/next cursor, scroll position сохранён |
| PROMPT-030 | P1 | M | Invalid pagination | 400 |
| PROMPT-031 | P1 | M | Быстро переключить cards во время loads | Sequence guards не показывают чужие messages/models/Skills |
| PROMPT-032 | P1 | M | Ctrl/Cmd+Enter | Один prompt; обычный Enter остаётся newline |

## 8. Эпики, приёмка и interactions — FLOW

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| FLOW-001 | P1 | A | Sync child с новым parent message | Один prompt со всеми delta role/text, contextSyncedAt=max |
| FLOW-002 | P1 | M | Sync без новых messages | 400 |
| FLOW-003 | P1 | M | Sync standalone/epic | 400 |
| FLOW-004 | P1 | A | Collect epic с детьми | Prompt включает каждого child, status/result или placeholder |
| FLOW-005 | P1 | M | Collect standalone/без детей | 400 |
| FLOW-006 | P1 | A | Recreate idle fork | Old execution archived, new parent fork, результат сброшен |
| FLOW-007 | P0 | M | Recreate во время activity | 409, старая session не потеряна |
| FLOW-008 | P1 | M | Recreate standalone | 400 |
| FLOW-009 | P1 | M | Send result to epic + cancel/confirm | Отмена ничего не делает; confirm collect parent |
| FLOW-010 | P1 | M | Кнопка План | Read-only planMode prompt с 4 требуемыми разделами |
| FLOW-011 | P1 | M | Приёмка без criteria/во время running | Disabled |
| FLOW-012 | P1 | M | Первая Приёмка | planning prompt без проверок/изменений, acceptanceStage planning |
| FLOW-013 | P1 | M | Повтор после completed | running stage, labels Выполнить/Повторить, итог по каждому criterion |
| FLOW-014 | P0 | A(часть) | Approval allow/reject/cancel | Три решения передаются, card attention обновляется |
| FLOW-015 | P0 | A | Single question | option_id передан, pending очищен |
| FLOW-016 | P1 | M | Multi/mixed other/free text | Корректные kinds multi/multi_with_other/other |
| FLOW-017 | P1 | M | Пустой обязательный ответ/other без текста | UI блокирует и объясняет |
| FLOW-018 | P1 | M | Пропустить question | dismissed:true |
| FLOW-019 | P1 | M | Pending без деталей | Placeholder, после WS details появляются без reload |
| FLOW-020 | P1 | M | Interaction response error | Ошибка видна, interaction не исчезает ложно |

## 9. SSE, monitor и WebSocket — EVENTS

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| EVENTS-001 | P0 | A | Открыть SSE | retry 3000, initial notifications, правильные headers |
| EVENTS-002 | P0 | A | Изменить card в другой вкладке/API | SSE card, UI board/shell/result/messages обновляются без reload |
| EVENTS-003 | P0 | A(часть) | Удалить card | cardRemoved; открытая закрывается |
| EVENTS-004 | P0 | A(часть) | События двух проектов | card/cardRemoved другого project не применяются |
| EVENTS-005 | P1 | M | Нет событий 25+ секунд | Keepalive, connection остаётся |
| EVENTS-006 | P1 | M | Разорвать/восстановить SSE | Статус reconnect, после open full board+usage reload |
| EVENTS-007 | P1 | M | Более 200 событий до обработки | Буфер ограничен 200, sequence монотонен |
| EVENTS-008 | P1 | A | WS context main | SSE used/limit; negative/invalid безопасно обработаны |
| EVENTS-009 | P1 | M | Context другой session/agent | Активный badge не меняется |
| EVENTS-010 | P1 | A | WS compaction item | context+compaction, tokens/trigger переданы |
| EVENTS-011 | P1 | M | WS compaction notice | failed message+toast, button разблокирован |
| EVENTS-012 | P1 | M | WS interaction started/ended | Cache set/clear, details обновляются |
| EVENTS-013 | P1 | M | Закрыть WS | Reconnect через ~1.5s, все subscriptions повторены |
| EVENTS-014 | P1 | M | Non-JSON/invalid bridge command | Warning, process не падает |
| EVENTS-015 | P0 | M | Monitor несколько проектов, один card API падает | Цикл продолжается каждые 3s, другие cards обновляются |
| EVENTS-016 | P1 | M | Terminal status | Usage обновляется; frontend periodic polling отсутствует |
| EVENTS-017 | P1 | M | Shutdown backend | Bridge/node и owned Kimi process корректно завершены |

## 10. Контекст и лимиты — LIMITS

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| LIMITS-001 | P0 | A | Usage step 100+20+3 | Context used=123, не сумма всех steps |
| LIMITS-002 | P1 | M | Более поздний compaction tokens_after | Used переопределён compaction |
| LIMITS-003 | P1 | M | WS limit или model max | Отображение used/limit/percent и localized numbers |
| LIMITS-004 | P1 | M | Limit 0/отсутствует | Только used, нет NaN/Infinity |
| LIMITS-005 | P1 | M | 79.9/80/95/100+% | default/warning/critical thresholds корректны |
| LIMITS-006 | P1 | M | Negative/invalid WS values | Clamp/ignore, badge не ломается |
| LIMITS-007 | P1 | A(часть) | limit5h/monthCode/monthTotal | Правильный месяц, reset time/title, clamp ratio |
| LIMITS-008 | P1 | M | Usage error/offline | `—`, offline title, board не заблокирована |
| LIMITS-009 | P1 | M | Многократный click/focus | usageLoading предотвращает параллельные duplicates |
| LIMITS-010 | P1 | M | Compact completed/failed | Tokens/toast/message обновлены, loadMessages вызван |

## 11. Уведомления — NOTIF

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| NOTIF-001 | P0 | A | Изменить column | status notification old → new |
| NOTIF-002 | P1 | M | Изменить только title/summary | Уведомление не создаётся |
| NOTIF-003 | P1 | M | Перейти в attention | action_required и точный текст |
| NOTIF-004 | P1 | M | Изменить execution status без column | Русские labels в message |
| NOTIF-005 | P1 | M | Новый CLI session/fallback | connection notification с base URL |
| NOTIF-006 | P1 | A | Несколько unread | createdAt desc, count и badge |
| NOTIF-007 | P1 | M | 100+ unread | Badge `99+`, title полное N |
| NOTIF-008 | P0 | A | Mark one | readAt UTC, item исчезает из unread, SSE snapshot |
| NOTIF-009 | P1 | M | Повторно прочитать то же ID | Успех, нет ошибки |
| NOTIF-010 | P1 | M | Неизвестный ID/пустой payload | 404/400 |
| NOTIF-011 | P0 | A | Mark all | Все unread read, общий timestamp запуска, UI закрыт |
| NOTIF-012 | P1 | M | >2000 notifications | Append оставляет последние 2000 |
| NOTIF-013 | P1 | M | Открыть notification | Правильный project/card hash, card открыта, item read |
| NOTIF-014 | P1 | M | Push new tab/close | New tab с noopener, close=read не просто hide |
| NOTIF-015 | P1 | M | Две вкладки, активная card открыта | Только active tab auto-read, channel/storage синхронизация |
| NOTIF-016 | P1 | M | Push поверх открытого dialog | Top layer/popover, кнопки доступны |
| NOTIF-017 | P2 | M | Escape/outside click/bell | Panel toggle/close и aria-expanded корректны |

## 12. Markdown — DOC

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| DOC-001 | P0 | A | GET relative/absolute md | UTF-8 content/path/name |
| DOC-002 | P1 | A | md/markdown/mdx uppercase/lowercase | Поддержаны; txt отклонён |
| DOC-003 | P1 | M | Несуществующий file/пустой path | 404/400 |
| DOC-004 | P1 | M | Read >4 MiB | 400 |
| DOC-005 | P1 | M | Write >8 MiB | 400, оригинал и backup не испорчены |
| DOC-006 | P0 | A | Сохранить существующий | `.bak` содержит старые bytes, atomic replace, новый content |
| DOC-007 | P0 | M | Save несуществующий | 404, новый файл не создан |
| DOC-008 | P1 | M | Headings/paragraphs/lists/quotes/hr | Правильный DOM и обратный Markdown |
| DOC-009 | P1 | M | Fences ```/~~~ + language | Code block/class, содержимое не интерпретируется |
| DOC-010 | P1 | M | Inline bold/italic/del/code/escapes | Вложенность и escaping без потери текста |
| DOC-011 | P0 | M | Links http/https/mailto/javascript/file | Whitelist, safe external attrs, unsafe остаются текстом |
| DOC-012 | P0 | M | Markdown `<img onerror>`, script, HTML | Не исполняется, отображается как текст |
| DOC-013 | P1 | M | Tables и выравнивания | th/td/styles, serialization separator и escaped pipes |
| DOC-014 | P1 | M | Toolbar block/bold/italic/code/lists/table | Contenteditable обновляется, table template вставлен |
| DOC-015 | P1 | M | Paste formatted HTML | Только plain text |
| DOC-016 | P1 | M | Unsupported сложный Markdown | Нормализация не обещает byte roundtrip; backup корректен |
| DOC-017 | P1 | M | Windows `.md` path в assistant text | Клик открывает editor с card workspace base |
| DOC-018 | P1 | M | Native picker cancel/choose | cancelled без ошибки; правильный filter/initial path |
| DOC-019 | P1 | M | Два picker одновременно | Второй не открывается, buttons disabled до завершения |
| DOC-020 | P1 | M | Close/Escape/save error | Dialog закрывается; save error не теряет редактируемый DOM |

## 13. PlantUML — UML

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| UML-001 | P0 | A | Валидный source | base64 валидного SVG, mediaType image/svg+xml |
| UML-002 | P1 | M | Пустой source | 400 |
| UML-003 | P1 | M | Source 200000 bytes и больше | Граница соблюдена, больше 400 |
| UML-004 | P0 | A | `!include` | 400 до Java |
| UML-005 | P0 | M | `!import/!load/!theme` с пробелами/разным case | Все запрещены |
| UML-006 | P1 | M | Java/JAR отсутствует/timeout | Управляемая ошибка, backend жив |
| UML-007 | P1 | M | Invalid PlantUML/invalid SVG/huge output | 400 с ограниченными details, нет binary leak |
| UML-008 | P0 | M | SVG script/foreignObject/onload/javascript href | Активные nodes/attrs удалены |
| UML-009 | P1 | M | Markdown plantuml/puml fence | Diagram и collapsible source, ошибка не ломает messages |
| UML-010 | P1 | M | Одинаковый source несколько раз | Promise cache, один render request |
| UML-011 | P1 | M | Buttons/wheel zoom | Factors/clamp 25–500%, процент и курсорный центр |
| UML-012 | P1 | M | Pan/reset/double click | Pointer capture, fit+центрирование, image не drag ghost |
| UML-013 | P0 | A(часть) | Открыть/сохранить puml | Read/write limits, `.bak`, atomic replace |
| UML-014 | P1 | M | Ввод source в file editor | Debounce 500ms, старое preview заменено |
| UML-015 | P1 | M | `.puml` path в сообщении | Открывается PUML editor, не Markdown |

## 14. Skills — SKILL

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| SKILL-001 | P0 | A | Список пустого проекта | Empty items без ошибки |
| SKILL-002 | P0 | A | Directory + standalone md | Оба типа, metadata/path/directory/kind |
| SKILL-003 | P1 | M | `.kimi-code/skills` | Подключён после `.agents`, сортировка entries |
| SKILL-004 | P1 | M | Dir без SKILL/не-md file | Игнорируется |
| SKILL-005 | P1 | M | Metadata отсутствует | Name/description fallback корректны |
| SKILL-006 | P0 | A | Add по directory/SKILL.md | Полное дерево скопировано в .agents |
| SKILL-007 | P0 | A | Target существует | 409, существующий Skill не перезаписан |
| SKILL-008 | P1 | M | Unicode/spaces/special/empty safe name | Sanitization/fallback имени |
| SKILL-009 | P0 | M | Target внутри source | 400, recursive copy не начат |
| SKILL-010 | P0 | M | Ошибка copytree | Частичный target удалён |
| SKILL-011 | P1 | M | Добавить Skill при открытой card | Session Skills перечитаны, palette может получить новый |
| SKILL-012 | P1 | M | Web-only и CLI-only scopes | В composer доступны web/unscoped, не CLI-only |

## 15. MCP — MCP

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| MCP-001 | P0 | A(часть) | Config отсутствует | Пустой mcpServers, UI empty state |
| MCP-002 | P1 | M | Некорректный config | 400, не перезаписан автоматически |
| MCP-003 | P0 | A | HTTP upsert | url/enabled/bearer env, лишние stdio fields удалены |
| MCP-004 | P1 | M | HTTP target не http(s) | 400 |
| MCP-005 | P0 | A | stdio upsert | command/list args, url/bearer удалены |
| MCP-006 | P1 | M | args не list[str] | 400 |
| MCP-007 | P0 | A | SSE upsert | url+transport sse, enabled |
| MCP-008 | P1 | A | Invalid name/action/transport | 400 |
| MCP-009 | P1 | A | Toggle/delete существующий | Атомарный config, list обновлён |
| MCP-010 | P1 | M | Toggle/delete отсутствующий | 404 |
| MCP-011 | P1 | M | UI args с пробелами/кавычками | Аргументы разобраны по нормативным правилам |
| MCP-012 | P0 | A | Test output с URI/token/password | Redaction, max 10000, success/failed CSS |
| MCP-013 | P1 | M | Test unknown/upstream failure | 404/502, UI восстанавливает button |
| MCP-014 | P1 | M | Повторный upsert другого transport | Старые несовместимые поля удалены согласно контракту |
| MCP-015 | P1 | M | Создать новую session после config | Kimi видит project `.kimi-code/mcp.json`; старая session не обещает hot reload |

## 16. UI, accessibility и браузер — UI

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| UI-001 | P1 | M | Desktop 1440×900 | Header/grid/dialog соответствуют CSS, нет clipping |
| UI-002 | P1 | M | 1024×768 | Agent max width, toolbar internal scroll, content доступен |
| UI-003 | P0 | M | Mobile 390×844 | Fullscreen agent, одна колонка cards, composer доступен |
| UI-004 | P0 | M | 320×800 | Нет document horizontal overflow, dialogs/buttons проходимы |
| UI-005 | P1 | M | Длинные title/path/code/URL | Wrap или internal scroll, header не разрушен |
| UI-006 | P1 | M | Все header/dialog buttons | Присутствуют и выполняют действия из HTML/SPEC |
| UI-007 | P1 | M | Tab keyboard navigation | Видимый focus, логичный порядок, native dialog focus |
| UI-008 | P1 | M | Escape в каждом dialog | Только нужный dialog/route закрывается |
| UI-009 | P1 | M | Screen reader labels/roles | Names, tab state, live regions, errors доступны |
| UI-010 | P1 | M | Toast/save statuses | Цвета/текст/5s timeout, disabled busy states |
| UI-011 | P1 | M | Медленные API | Loading/aria-busy, нет повторных submits и stale overwrite |
| UI-012 | P1 | M | Kimi/models/Skills load errors | Toast/error, board и composer не исчезают |
| UI-013 | P1 | M | Пустые states | Все тексты из UI.md, нет пустого непонятного экрана |
| UI-014 | P1 | M | Browser refresh с card hash | Та же card/project восстановлены, session не дублируется |
| UI-015 | P1 | M | localStorage недоступен/устаревший project | Controlled fallback, нет fatal initialization |
| UI-016 | P2 | M | Chromium current + Firefox current | Основной flow; popover fallback оставляет pushes видимыми |
| UI-017 | P1 | M | XSS в title/summary/messages/notifications | Только text, script не исполняется |
| UI-018 | P1 | M | CSS `[hidden]` с flex/grid | Скрытые panels действительно display:none |
| UI-019 | P2 | M | 200% zoom/reduced viewport height | Dialog content scroll, actions достижимы |
| UI-020 | P1 | M | Экспорт после live update | Актуальное состояние, object URL revoked |

## 17. Tray и процессы — TRAY

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| TRAY-001 | P0 | M | Первый запуск VBS | Нет console window, один tray icon, services hidden |
| TRAY-002 | P0 | M | Второй запуск VBS | Mutex завершает второй экземпляр |
| TRAY-003 | P1 | M | Double click/Открыть доску | Browser открывает правильный URL |
| TRAY-004 | P1 | M | Правый click во время health timeout | Меню responsive, checks async |
| TRAY-005 | P1 | M | Status transitions | Запускается/работает/недоступна соответствуют process+health |
| TRAY-006 | P0 | M | Board pre-existing, Kimi pre-existing, затем Exit | Оба чужих service продолжают работать |
| TRAY-007 | P0 | M | Tray запустил owned services, затем Exit | Только owned process trees завершены |
| TRAY-008 | P0 | M | Один pre-existing, другой owned | Exit завершает только owned |
| TRAY-009 | P0 | M | Убить owned board process | Через timer перезапущен, если offline |
| TRAY-010 | P0 | M | Убить owned Kimi process | Перезапущен, если offline; нет process storm |
| TRAY-011 | P1 | M | Process exited, но service отвечает другим instance | Нет ненужного restart |
| TRAY-012 | P1 | M | Ошибка Python/Kimi start | Balloon error, tray/menu остаются управляемыми |
| TRAY-013 | P1 | M | Иконка отсутствует | SystemIcons fallback |
| TRAY-014 | P1 | M | Повторный Exit/ApplicationExit | isExiting, нет второго taskkill/dispose exception |
| TRAY-015 | P0 | M | Проверить PIDs других Python/Node до и после Exit | Нет kill по имени, чужие PIDs живы |

## 18. HTTP, security и отказоустойчивость — SEC

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| SEC-001 | P0 | A(часть) | Проверить listen address | Только 127.0.0.1, нет external interface |
| SEC-002 | P1 | M | Invalid JSON/UTF-8/Content-Length 0/negative | 400, backend остаётся жив |
| SEC-003 | P1 | M | JSON >4 MiB/multipart >50 MiB | Отклонено без полного memory blow-up |
| SEC-004 | P1 | A(часть) | Static/API unknown | 404 JSON; нет arbitrary file serve |
| SEC-005 | P1 | A(часть) | Response headers | JSON UTF-8, Content-Length, no-store; SSE no-cache/no buffering |
| SEC-006 | P0 | M | Bearer token в browser responses/log/SSE | Token отсутствует |
| SEC-007 | P0 | M | XSS/unsafe Markdown/SVG | Санитизация DOC/UML/UI кейсов успешна |
| SEC-008 | P0 | M | Path traversal в file APIs | Только разрешённые extension/existing file; осознанный local file contract, нет arbitrary static server |
| SEC-009 | P0 | M | Атомарная запись при исключении | Основной JSON остаётся валидным; нет truncated data |
| SEC-010 | P0 | M | Одновременные projects/notifications writes | Locks не теряют updates; temporary replace корректен |
| SEC-011 | P1 | M | Один malformed project/board/notification store | Понятная 400/500; остальные не молча перезаписаны |
| SEC-012 | P1 | M | Upstream долго не отвечает | Timeouts 3/30/60/90/120 соблюдены, UI ошибка, thread не завис навсегда |
| SEC-013 | P0 | M | Файл изменился между read/save document | Backup соответствует прочитанному перед write; atomic replace, ограничение известно |
| SEC-014 | P0 | M | Скопировать skill с секретами/опасным содержимым | Копирование только по явному выбору доверенного source; нет отправки в сеть backend'ом |
| SEC-015 | P0 | M | Экспорт/реестр/ошибки с абсолютными путями | Нет автоматической внешней передачи; пользователь предупреждён о чувствительности |

## 19. Кроссплатформенность — XOS

Выполнять общий набор и эти кейсы на реальной ОС либо эквивалентном CI runner. Git Bash/WSL могут проверить shell syntax и часть launcher, но не заменяют native Linux и native macOS приёмку.

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| XOS-001 | P0 | A(часть) | Bootstrap в POSIX target с пробелами/Unicode | Абсолютные POSIX root/dataFile/workspaces, UTF-8 JSON, start_kanban.sh executable |
| XOS-002 | P0 | A | `sh -n start_kanban.sh` на Linux/macOS | POSIX syntax PASS без Bash-only конструкций |
| XOS-003 | P0 | M | `./start_kanban.sh` при `KANBAN_START_KIMI=0` | Board поднят на 8766, URL напечатан, browser не открыт |
| XOS-004 | P0 | M | Повторно запустить Unix launcher | Существующий health обнаружен, второй board/Kimi не создан |
| XOS-005 | P0 | M | Запустить при pre-existing board и вызвать ошибку ожидания другого service | Pre-existing board не завершён и не получил owned PID |
| XOS-006 | P0 | M | Симулировать immediate exit вновь запущенного board | Launcher FAIL, завершает только свои новые processes, log path указан |
| XOS-007 | P1 | M | PATH без python3/python и без `$PYTHON` | Понятная ошибка до записи PID/запуска |
| XOS-008 | P0 | M | Kimi CLI отсутствует | Warning, board доступна, CRUD/API работают |
| XOS-009 | P1 | M | Проверить `.kanban/*.pid` и logs | PID только owned, stale dead PID обрабатывается, live PID не порождает duplicate |
| XOS-010 | P1 | M | Задать `KANBAN_BOARD_PORT`, `KANBAN_KIMI_PORT`, `KANBAN_STATE_DIR` | Используются изолированные ports/runtime files, чужая установка не затронута |
| XOS-011 | P0 | A(часть) | Добавить workspace на Linux/macOS | Создан directory symlink, resolved target совпадает, junction/mklink не вызывается |
| XOS-012 | P0 | A(часть) | Удалить Unix workspace | Удалён только symlink; target tree и ordinary entries целы |
| XOS-013 | P0 | A(часть) | Symlink на root/broken/на файл и duplicate target | Игнорирование/дедупликация согласно SPEC, нет recursive deletion |
| XOS-014 | P0 | A(часть) | POSIX project/docs/Skill/workspace с Unicode, spaces, `-` | Нет shell splitting, всё сохраняется/открывается |
| XOS-015 | P1 | M | Пути `Project` и `project` на case-sensitive FS | Это разные resolved paths; Windows case rules не навязаны |
| XOS-016 | P1 | A(часть) | POST select-path на Unix | Управляемый HTTP 400; backend/UI не падают |
| XOS-017 | P0 | M | Ввести `/absolute/file.md` или project-relative путь вручную | Read/WYSIWYG/save/.bak работают без «Обзор…» |
| XOS-018 | P1 | M | POSIX `.puml` и Java installed | Preview/save/SVG работают; отсутствие Java не ломает board |
| XOS-019 | P1 | M | Пользовательский `systemd --user` unit на Linux | Restart=on-failure работает, WorkingDirectory/ExecStart правильны, duplicate launcher не используется |
| XOS-020 | P1 | M | Пользовательский `launchd` agent на macOS | KeepAlive по конфигурации работает, logs доступны, нет system-wide install |
| XOS-021 | P0 | M | Остановить service через systemctl/launchctl | Завершены только unit processes; чужие Python/Node/Kimi живы |
| XOS-022 | P0 | M | Реальный Kimi prompt/fork/upload/SSE на Linux и macOS | Тот же контракт, что Windows; абсолютный cwd POSIX |
| XOS-023 | P1 | M | Отключить Node на Unix | Board+REST monitor работают, realtime WS деградирует без crash loop |
| XOS-024 | P1 | M | Завершить backend на Unix | WebSocket bridge завершён, нет orphan Node, JSON валидны |
| XOS-025 | P2 | M | Запуск под WSL | Core работает как Linux; Windows tray interoperability не предполагается автоматически |
| XOS-026 | P1 | M | Проверить permissions/umask | JSON/logs читаемы владельцем, server.token остаётся вне app и не копируется |
| XOS-027 | P1 | M | `python3` существует, но является нерабочим alias; `python` рабочий | Launcher проверяет исполняемость/версию и выбирает рабочий fallback вместо startup failure |

## 20. Универсальный provider contract — PROV

Эти проверки обязательны для каждого заявленного runtime. Выполнять в temp workspace с явно разрешённым тестовым аккаунтом. Сохранять provider/runtime version и evidence.

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| PROV-001 | P0 | M | Запустить universal board без Kimi/Claude/Codex | Board-only полностью доступен, нет crash loop/автозапуска Kimi |
| PROV-002 | P1 | M | Сломать config одного provider при наличии другого | Ошибка изолирована, healthy provider и board работают |
| PROV-003 | P0 | M | Discovery/health/capabilities | Нет создания session/prompt/изменения provider config |
| PROV-004 | P0 | M | Настроить project default provider+model | Новые cards наследуют именно его, не Kimi по умолчанию |
| PROV-005 | P0 | M | Выбрать другой healthy provider до session | Card сохраняет выбранный provider/model |
| PROV-006 | P0 | M | Попытаться изменить provider существующей session | Select заблокирован/отклонён, native session не потеряна |
| PROV-007 | P0 | M | Явно создать new session с другим provider | Старый execution archived, новый providerId/sessionId сохранены |
| PROV-008 | P0 | M | Вызвать transient error выбранного provider | Нет автоматического fallback/утечки prompt в другой runtime |
| PROV-009 | P1 | M | Разные unrelated cards используют разные providers | Сессии и истории не смешиваются |
| PROV-010 | P0 | M | Создать child эпика | Provider/workspace наследуются; forkMode честно native/context_relay |
| PROV-011 | P0 | M | Параллельный/повторный ensure session | Одна native session, нет duplicate process/session |
| PROV-012 | P0 | M | Retry/reconnect с одним board promptId | Один logical prompt, нет повторной неидемпотентной отправки |
| PROV-013 | P0 | M | Получить history после prompt | Stable IDs, user/assistant order, normalized content, no duplicates |
| PROV-014 | P0 | M | Перезапустить board и открыть card | Тот же provider/native session resumed, новая не создана |
| PROV-015 | P0 | M | Задать уникальный факт в turn 1, спросить после restart | Follow-up подтверждает native context, не только скопированную историю UI |
| PROV-016 | P0 | M | Native session not found/unavailable | Ошибка восстановления; пустая replacement session автоматически не создаётся |
| PROV-017 | P1 | M | Running/attention/completed/failed/cancelled native events | Корректные общие execution/card transitions и notifications |
| PROV-018 | P1 | M | Повторить/переупорядочить provider events | Dedup по eventId/sequence, late old session events отброшены |
| PROV-019 | P1 | M | Разорвать provider stream во время turn | Reconnect+history/status reconciliation закрывает gap без repeat prompt |
| PROV-020 | P0 | M | Отменить long-running prompt | Owned process/group завершён, история сохранена, нет orphan |
| PROV-021 | P0 | M | Использовать pre-existing provider service, затем закрыть board | Чужой service/process не завершён |
| PROV-022 | P1 | M | Выбрать invalid model | 400 до создания session/prompt/изменения execution |
| PROV-023 | P0 | M | Запросить unsupported capability | Structured 501 до side effects, UI объясняет provider/capability |
| PROV-024 | P1 | M | Разные версии runtime/модели | Effective capabilities пересчитаны, stale snapshot не даёт полномочий |
| PROV-025 | P1 | M | Проверить все agent controls при capability off | Скрыты/disabled с reason, нет заведомо failing request |
| PROV-026 | P1 | M | Quota/auth/protocol errors разных providers | Нет Kimi tariff/терминов у Claude/Codex, recovery соответствует provider |
| PROV-027 | P0 | M | Аудит JSON/logs/SSE/process args | Нет API keys/tokens/Authorization/native secret refs |
| PROV-028 | P0 | M | Runtime не авторизован | Official auth flow предложен, board не запрашивает credentials |
| PROV-029 | P0 | A+M | Прогнать Kimi regression после рефакторинга | 74 общих checks и реальный Kimi dialog сохраняются |
| PROV-030 | P0 | M | Сертифицировать provider только mock suite | Нельзя объявить реальный runtime готовым; статус остаётся NOT RUN для real dialog |

## 21. Claude Code adapter — CLAUDE

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| CLAUDE-001 | P0 | M | Обнаружить установленный Claude Code, версию и help | Transport выбран по фактической документации, не по памяти |
| CLAUDE-002 | P0 | M | Проверить parser на форматированном CLI output | Используется official structured protocol/SDK, ANSI/spinner не парсятся |
| CLAUDE-003 | P0 | M | Create → simple prompt → assistant result в temp cwd | Session ID/model/cwd сохранены, result/history корректны |
| CLAUDE-004 | P0 | M | Resume после restart с follow-up | Тот же native conversation и контекст, duplicate session нет |
| CLAUDE-005 | P0 | M | Пройти manual/yolo/auto combinations | Полномочия не расширяются; auto только явно, unsupported отклонён |
| CLAUDE-006 | P1 | M | Plan mode native и prompt-level emulation | Режим подписан честно; текстовая просьба не выдаётся за enforced plan |
| CLAUDE-007 | P0 | M | Каждый заявленный files/approvals/questions/queue/usage/compact/fork flag | Для каждого отдельный реальный PASS; остальные capability off |
| CLAUDE-008 | P0 | M | Long turn, cancel и повторный prompt | Нет orphan Claude/Node/Python, следующий turn не конфликтует с прежним |
| CLAUDE-009 | P1 | M | Подключить canonical Skills/MCP | Используется documented export, глобальные Claude configs не изменены молча |
| CLAUDE-010 | P1 | M | Claude unavailable/auth required | Понятный recovery; board и другие providers продолжают работать |

## 22. Codex и custom runtime — CODEX

| ID | P | Способ | Действия | Ожидаемый результат |
|---|---|---|---|---|
| CODEX-001 | P0 | M | Обнаружить Codex/runtime version/help | Актуальные exec/resume/sandbox/approval возможности задокументированы |
| CODEX-002 | P0 | M | Проверить transport | Official structured protocol/SDK, декоративный terminal output не используется |
| CODEX-003 | P0 | M | Create → prompt → result | Native thread/run/session refs сохранены в providerMeta, UI получает opaque ID |
| CODEX-004 | P0 | M | Resume/follow-up после restart | Native context сохранён, новый thread автоматически не создан |
| CODEX-005 | P0 | M | Sandbox/approval/permission mapping | Нет повышения полномочий; неподдерживаемые сочетания отклонены до запуска |
| CODEX-006 | P0 | M | Cancel active run | Owned process/run остановлен, чужие services живы, state reconciled |
| CODEX-007 | P0 | M | Files/tools/stream/usage/compact/fork/queue по flags | Каждая заявленная возможность подтверждена отдельно |
| CODEX-008 | P0 | M | Custom JSONL: invalid JSON/large line/EOF/reconnect/cancel | Versioned protocol не падает, stderr redacted, pipes/processes reaped |
| CODEX-009 | P0 | M | Custom provider config/auth/error | Args list без shell, secrets отсутствуют, нет fallback на другой runtime |

## 23. Provider certification evidence

Для каждого provider приложить к внутреннему отчёту:

- runtime version, transport и adapter version/hash;
- capabilities response;
- temp workspace path, не включая secrets;
- PASS/FAIL/NOT RUN по PROV и соответствующей provider-группе;
- доказательство create/prompt/history/resume/cancel;
- список optional capabilities с отдельными результатами;
- список owned PIDs до/после cancel/shutdown;
- подтверждение отсутствия credentials в артефактах.

Не добавлять реальные session transcripts, account IDs, tokens или пользовательские paths в сам skill.

## 24. Матрица покрытия требований

| Раздел SPEC | Обязательные группы тестов |
|---|---|
| 1–3 Состав/запуск | INST, SEC-001/005 |
| 4 Проекты/workspaces | PROJ, BOARD-016/017 |
| 5–7 Доска/UI navigation | BOARD, NAV, UI |
| 8 Routes | NAV-018…020, PROJ-024/025 |
| 9 Kimi/sessions/epics | AGENT, PROMPT, FLOW |
| 10 Monitor/SSE | EVENTS |
| 11 Context/limits | LIMITS |
| 12 Notifications | NOTIF |
| 13 Markdown | DOC |
| 14 PlantUML | UML |
| 15 Skills | SKILL |
| 16 MCP | MCP |
| 17 Tray/Unix launchers | TRAY, XOS-003…010/019…021 |
| 18 Reliability/security | SEC и негативные кейсы всех групп |
| 19 Compatibility quirks | BOARD-020, NAV-003, PROMPT-028, PROJ-026, XOS-014…017 |
| 20 Definition of Done | Все P0/P1 + XOS на каждой заявленной ОС + отчёт NOT RUN |
| 21 Universal providers | PROVIDERS.md, ADAPTER_API.md, PROV-001…030 |
| 21 Claude/Codex/custom | CLAUDE-001…010 и/или CODEX-001…009 для каждого заявленного runtime |

## 25. Минимальный release gate

Перед сдачей обязательны:

- `update_manifest.py --check` — PASS для неизменённого нормативного снимка;
- `validate_deployment.py` — все доступные проверки PASS, Java SKIP допустим только с ручным UML exception;
- INST-003/005/009/010/015, BOARD-015…017, PROJ-002/012…015, AGENT-001/002/004, PROMPT-001/008/009/020/021, EVENTS-001…004, DOC-006/011/012, UML-004/005/008, TRAY-006…010/015, SEC-006…010 — PASS на Windows;
- XOS-001…006/008/011…014/017/021/022 — PASS на Linux и macOS при заявлении их поддержки; XOS-019 обязателен при использовании systemd, XOS-020 — при использовании launchd;
- отсутствие Windows tray на Linux/macOS не является FAIL, но любые общие board/API/agent failures являются FAIL независимо от ОС;
- PROV-001…008/010…016/020…023/027…030 — PASS для universal implementation; PROV-029 дополнительно подтверждает отсутствие Kimi regression;
- CLAUDE-001…005/007/008 — PASS, если заявлен Claude Code; CODEX-001…008 — PASS для заявленного Codex/custom runtime;
- каждый optional capability flag имеет отдельный реальный PASS либо отключён; mock-only не засчитывается;
- остальные P1 выполнены или согласованы как NOT RUN с причиной;
- browser screenshots desktop/mobile и provider certification evidence тестового workspace приложены к внутреннему отчёту, но не добавлены в skill;
- после тестов нет новых `.tmp`, `.bak`, pycache, logs и случайных JSON в поставляемом skill.
