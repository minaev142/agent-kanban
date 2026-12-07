---
name: kimi-kanban-replica
description: Развернуть или заново реализовать универсальную локальную канбан-доску агентов на Windows, Linux или macOS — с Kimi Code, Claude Code, Codex и custom providers через адаптеры, проектами, воркспейсами, эпиками, сессиями, SSE, уведомлениями, Markdown/PlantUML, Skills/MCP и capability-driven UI. Использовать для переноса доски, разработки provider adapter или независимой реализации по эталонному ТЗ.
---

# Universal Agent Kanban

Создай работающую локальную доску, эквивалентную эталону по интерфейсу и данным, с переносимым слоем agent providers. Не заменяй продукт упрощённым CRUD-клоном и не выдавай Kimi-only реализацию за поддержку Claude Code/Codex.

## Обязательный порядок

1. Прочитай `references/SPEC.md`, `references/DATA_MODEL.md`, `references/API.md`, `references/PROVIDERS.md`, `references/ADAPTER_API.md` и `references/DEPLOYMENT.md`.
2. Перед изменением UI прочитай `references/UI.md`; перед проверкой — `references/TEST_CASES.md`.
3. `assets/app/` — нормативный **Kimi baseline**, а не готовая Claude/Codex интеграция. Для Kimi-only копии разверни его через `scripts/bootstrap.py`. Для универсальной версии используй baseline как UI/CRUD/Kimi reference и реализуй provider facade сам.
4. Если пользователь выбрал Claude Code, Codex или custom runtime, разработай соответствующий adapter по `ADAPTER_API.md` и фактической документации установленной версии. Добавления provider ID в select недостаточно.
5. Для независимой реализации сохрани внешние контракты и визуальные параметры эталона. Не отключай существующий Kimi flow при добавлении других providers.
6. Не копируй реальные `kanban.json`, `kanban_projects.json`, `kanban_notifications.json`, токены, сессии и пользовательские документы. Используй `templates/` и динамические абсолютные пути.
7. Не устанавливай CLI/SDK и не меняй глобальные настройки Claude/Codex без разрешения. Не заявляй capabilities, не проверенные реальным runtime.
8. После реализации запусти `scripts/validate_deployment.py` и provider-specific P0/P1 из TEST_CASES. Mock не заменяет реальные create/prompt/resume/cancel tests выбранного provider.
9. Не объявляй готовность, пока обязательные проверки не пройдены. Board-only допустим только если пользователь согласен работать без агентов; это не замена запрошенному Claude/Codex диалогу. Перечисли непроверенные сценарии отдельно.

## Быстрое развёртывание

```bash
python scripts/bootstrap.py --target "/path/to/KimiKanban"
python scripts/validate_deployment.py --target "/path/to/KimiKanban"
```

Windows: запустить `start_kanban.cmd`; ярлык создаётся через `scripts/install_shortcut.ps1`.

Linux/macOS: запустить `./start_kanban.sh` из каталога установки. Либо использовать foreground-команду `python3 kanban_server.py --port 8766 --open`. Адрес доски на всех ОС — `http://127.0.0.1:8766`.

Основная доска, API, проекты, воркспейсы, Kimi, SSE, Markdown/PlantUML, Skills/MCP и уведомления обязаны работать на Windows, Linux и macOS. Windows tray и Win32 native picker — платформенные адаптеры, а не условие запуска backend. На Unix используются symlink и headless-запуск; для автозапуска/перезапуска применяются пользовательские `systemd`/`launchd` units. Не требуй Windows-only компоненты на других ОС и не объявляй всю доску неподдерживаемой из-за их отсутствия.

## Источники истины

- Поведение и Kimi baseline: `assets/app/`.
- Универсальная provider architecture: `references/PROVIDERS.md` и `references/ADAPTER_API.md`.
- Adapter scaffold: `templates/provider_adapter.py`; registry template: `templates/kanban_providers.json`.
- Продуктовые требования: `references/SPEC.md`.
- JSON и переходы состояний: `references/DATA_MODEL.md`.
- HTTP/SSE/Kimi-контракты: `references/API.md`.
- Пиксельная и интерактивная совместимость: `references/UI.md` плюс эталонные HTML/CSS/JS.
- Тонкости платформы: `references/DEPLOYMENT.md`.
- Приёмка: `references/TEST_CASES.md`.
- Контроль целостности снимка: `references/MANIFEST.sha256`.

Если Kimi baseline расходится с разделами 1–20 SPEC, сначала проверь фактическое поведение снимка; не меняй снимок и хеши молча. Provider facade из раздела 21 — обязательное расширение universal version, а не случайное отклонение. Любые другие отличия UI/данных/Kimi behavior от эталона зафиксируй пользователю.

## Критерий завершения

Чистая установка открывается без ручного создания JSON; задачи и эпики сохраняются и синхронизируются между вкладками; проекты изолированы; документы и PlantUML безопасно сохраняются. Пользователь без agent runtime получает рабочий board-only режим. Каждый заявленный provider реально создаёт и возобновляет session, выполняет prompt и cancel без orphan processes; provider/model сохраняются в карточке; Kimi regression проходит; UI отражает фактические capabilities. На Windows tray не дублирует и не завершает чужие процессы; на Linux/macOS работают headless-запуск и symlink-воркспейсы. Mock-only проверка не засчитывается как сертификация Claude/Codex/custom runtime.
