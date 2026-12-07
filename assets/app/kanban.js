const board = document.querySelector('#board');
const loading = document.querySelector('#loading');
const editor = document.querySelector('#editor');
const agentDialog = document.querySelector('#agent-dialog');
const cardForm = document.querySelector('#card-form');
const promptForm = document.querySelector('#prompt-form');
const saveStatus = document.querySelector('#save-status');
const search = document.querySelector('#search');
let state;
let projectItems = [];
let activeProjectId = window.localStorage.getItem('kanban.activeProject') || 'smartcom';
let editingId = null;
let editingGroupId = null;
let currentDocumentPath = '';
let currentPlantUmlPath = '';
let plantUmlPreviewTimer = null;
let draggedId = null;
let activeColumn = null;
const collapsedGroups = new Set();
let activeCardId = null;
let currentSession = null;
let currentInteraction = null;
let currentContext = { used: 0 };
let availableModels = [];
let usageLoading = false;
let interactionRenderKey = '';
let messagesRenderKey = '';
let resultRenderKey = '';
let selectedFiles = [];
const plantUmlCache = new Map();
let availableSkills = [];
let selectedSkills = [];
let currentSuggestions = [];
let suggestionIndex = 0;
let saveChain = Promise.resolve();
let messagesLoading = false;
let messagesLoadSequence = 0;
let boardLoadSequence = 0;
let projectSwitchSequence = 0;
let promptSendSequence = 0;
let conversationMessages = [];
let historyHasMore = false;
let historyBeforeOrdinal = null;
let historyLoaded = false;
let earlierMessagesLoading = false;
let scrollConversationToBottom = false;
let permissionModeSaving = false;
let compactingCardId = null;
let toastTimer;
let notificationItems = [];
let notificationRenderKey = '';
let notificationsLoading = false;
let pathPickerBusy = false;
let notificationChannel = null;
let eventSource = null;
let eventSourceDisconnected = false;
let activeNotificationTabId = window.localStorage.getItem('kanban.activeNotificationTab') || '';
const applicationTitle = document.title;
const kanbanTabId = window.sessionStorage.getItem('kanban.tabId') || window.crypto.randomUUID();
window.sessionStorage.setItem('kanban.tabId', kanbanTabId);
window.name = `kanban-tab-${kanbanTabId}`;

const DEFAULT_MODEL = 'kimi-code/k3.1-pro';

const commandCatalog = [
  ['/help', 'Справка по командам'],
  ['/login', 'Выбрать аккаунт и выполнить вход'],
  ['/logout', 'Выйти из выбранного аккаунта'],
  ['/provider', 'Управление провайдерами моделей'],
  ['/provider refresh ', 'Обновить список моделей провайдера'],
  ['/settings', 'Открыть настройки Kimi Code'],
  ['/experiments', 'Открыть экспериментальные возможности'],
  ['/editor', 'Настроить внешний редактор'],
  ['/theme', 'Выбрать тему интерфейса'],
  ['/new', 'Новая сессия'],
  ['/sessions', 'Выбор и восстановление сессии'],
  ['/fork', 'Создать fork текущей сессии'],
  ['/title ', 'Переименовать текущую сессию'],
  ['/compact ', 'Сжать контекст с необязательной инструкцией'],
  ['/undo ', 'Отменить последние запросы в диалоге'],
  ['/export-md ', 'Экспортировать диалог в Markdown'],
  ['/export-debug-zip ', 'Экспортировать диагностический архив сессии'],
  ['/import-sessions', 'Импортировать сессии Claude Code и Codex'],
  ['/init', 'Создать AGENTS.md после анализа проекта'],
  ['/copy', 'Скопировать последний ответ агента'],
  ['/add-dir ', 'Добавить рабочую директорию'],
  ['/model', 'Выбрать модель текущей сессии'],
  ['/secondary-model', 'Выбрать модель субагентов'],
  ['/permission', 'Изменить режим разрешений'],
  ['/plan ', 'Включить или выключить режим планирования'],
  ['/plan clear', 'Очистить текущий план'],
  ['/swarm ', 'Управление режимом Swarm'],
  ['/tower ', 'Управление режимом Tower'],
  ['/goal ', 'Создать или изменить автономную цель'],
  ['/usage', 'Показать использование токенов и лимиты'],
  ['/status', 'Показать состояние текущей сессии'],
  ['/tasks', 'Показать фоновые задачи и субагентов'],
  ['/btw ', 'Создать побочный диалог с вопросом'],
  ['/mcp', 'Показать MCP-серверы и их состояние'],
  ['/plugins', 'Показать установленные плагины'],
  ['/reload', 'Обновить конфигурацию и возможности сессии'],
  ['/web', 'Открыть текущую сессию в Web UI'],
  ['/desktop', 'Открыть страницу Kimi Code Desktop'],
  ['/feedback', 'Подготовить обратную связь по Kimi Code'],
  ['/exit', 'Завершить текущую сессию'],
  ['/version', 'Показать версию Kimi Code'],
].map(([name, description]) => ({ name, description, source: 'command' }));

const executionLabels = {
  not_started: 'Не запущено',
  running: 'Выполняется',
  attention: 'Требуется действие',
  completed: 'На проверке',
  failed: 'Ошибка',
  cancelled: 'Остановлено',
  blocked: 'Заблокировано',
};

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function appendInlineMarkdown(container, text) {
  const pattern = /(`[^`\n]+`|\\[*_~\[\]`\\]|\[[^\]\n]+\]\([^)\n]+\)|\*\*(?:`[^`\n]+`|[^*\n]|\*(?!\*))+\*\*|__[^_\n]+__|~~[^~\n]+~~|(?<!\*)\*(?!\*)(?:`[^`\n]+`|[^*\n])+(?<!\*)\*(?!\*))/g;
  let cursor = 0;
  for (const match of text.matchAll(pattern)) {
    container.append(document.createTextNode(text.slice(cursor, match.index)));
    const token = match[0];
    if (token.startsWith('\\')) {
      container.append(document.createTextNode(token.slice(1)));
    } else if (token.startsWith('`')) {
      container.append(element('code', '', token.slice(1, -1)));
    } else if (token.startsWith('[')) {
      const link = token.match(/^\[([^\]]+)\]\((\S+?)(?:\s+["'].*["'])?\)$/);
      let url;
      try {
        url = new URL(link?.[2] || '', window.location.href);
      } catch {}
      if (link && url && ['http:', 'https:', 'mailto:'].includes(url.protocol)) {
        const anchor = element('a', '', link[1]);
        anchor.href = url.href;
        if (url.protocol !== 'mailto:') {
          anchor.target = '_blank';
          anchor.rel = 'noopener noreferrer';
        }
        container.append(anchor);
      } else {
        container.append(document.createTextNode(token));
      }
    } else {
      const tag = token.startsWith('**') || token.startsWith('__')
        ? 'strong'
        : token.startsWith('~~') ? 'del' : 'em';
      const content = element(tag);
      appendInlineMarkdown(content, token.slice(tag === 'em' ? 1 : 2, tag === 'em' ? -1 : -2));
      container.append(content);
    }
    cursor = match.index + token.length;
  }
  container.append(document.createTextNode(text.slice(cursor)));
}

function markdownTableCells(line) {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim());
}

function isMarkdownTableSeparator(line) {
  if (!line?.includes('-')) return false;
  const cells = markdownTableCells(line);
  return cells.length > 0 && cells.every(cell => /^:?-{3,}:?$/.test(cell));
}

function startsMarkdownBlock(lines, index) {
  const line = lines[index] || '';
  return /^\s*(?:```|~~~)/.test(line)
    || /^\s{0,3}(?:#{1,6}\s+|>|(?:[-+*]|\d+[.)])\s+)/.test(line)
    || /^\s{0,3}([*_-])(?:\s*\1){2,}\s*$/.test(line)
    || (line.includes('|') && isMarkdownTableSeparator(lines[index + 1]));
}

function renderMarkdown(container, text) {
  container.classList.add('markdown');
  container.replaceChildren();
  const lines = String(text || '').replace(/\r\n?/g, '\n').split('\n');
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }

    const fence = line.match(/^\s*(```|~~~)(.*)$/);
    if (fence) {
      const codeLines = [];
      index += 1;
      while (index < lines.length && !lines[index].trim().startsWith(fence[1])) {
        codeLines.push(lines[index]);
        index += 1;
      }
      if (index < lines.length) index += 1;
      const language = fence[2].trim().split(/\s+/)[0];
      if (['plantuml', 'puml'].includes(language.toLowerCase())) {
        container.append(createPlantUmlDiagram(codeLines.join('\n')));
        continue;
      }
      const pre = document.createElement('pre');
      const code = element('code', '', codeLines.join('\n'));
      if (/^[\w#+.-]+$/.test(language)) code.className = `language-${language}`;
      pre.append(code);
      container.append(pre);
      continue;
    }

    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+)$/);
    if (heading) {
      const node = document.createElement(`h${heading[1].length}`);
      appendInlineMarkdown(node, heading[2].trim());
      container.append(node);
      index += 1;
      continue;
    }

    if (/^\s{0,3}([*_-])(?:\s*\1){2,}\s*$/.test(line)) {
      container.append(document.createElement('hr'));
      index += 1;
      continue;
    }

    if (line.includes('|') && isMarkdownTableSeparator(lines[index + 1])) {
      const headers = markdownTableCells(line);
      const alignments = markdownTableCells(lines[index + 1]).map(cell => cell.startsWith(':') && cell.endsWith(':')
        ? 'center' : cell.endsWith(':') ? 'right' : cell.startsWith(':') ? 'left' : '');
      const table = document.createElement('table');
      const head = document.createElement('thead');
      const headRow = document.createElement('tr');
      headers.forEach((value, cellIndex) => {
        const cell = document.createElement('th');
        cell.style.textAlign = alignments[cellIndex] || '';
        appendInlineMarkdown(cell, value);
        headRow.append(cell);
      });
      head.append(headRow);
      table.append(head);
      const body = document.createElement('tbody');
      index += 2;
      while (index < lines.length && lines[index].trim() && lines[index].includes('|')) {
        const row = document.createElement('tr');
        markdownTableCells(lines[index]).forEach((value, cellIndex) => {
          const cell = document.createElement('td');
          cell.style.textAlign = alignments[cellIndex] || '';
          appendInlineMarkdown(cell, value);
          row.append(cell);
        });
        body.append(row);
        index += 1;
      }
      table.append(body);
      container.append(table);
      continue;
    }

    if (/^\s{0,3}>/.test(line)) {
      const quoteLines = [];
      while (index < lines.length && /^\s{0,3}>/.test(lines[index])) {
        quoteLines.push(lines[index].replace(/^\s{0,3}>\s?/, ''));
        index += 1;
      }
      container.append(renderMarkdown(document.createElement('blockquote'), quoteLines.join('\n')));
      continue;
    }

    const listItem = line.match(/^\s{0,3}([-+*]|\d+[.)])\s+(.+)$/);
    if (listItem) {
      const ordered = /^\d/.test(listItem[1]);
      const list = document.createElement(ordered ? 'ol' : 'ul');
      while (index < lines.length) {
        const item = lines[index].match(/^\s{0,3}([-+*]|\d+[.)])\s+(.+)$/);
        if (!item || /^\d/.test(item[1]) !== ordered) break;
        const li = document.createElement('li');
        appendInlineMarkdown(li, item[2]);
        list.append(li);
        index += 1;
      }
      container.append(list);
      continue;
    }

    const paragraph = document.createElement('p');
    let firstLine = true;
    while (index < lines.length && lines[index].trim() && !startsMarkdownBlock(lines, index)) {
      if (!firstLine) paragraph.append(document.createElement('br'));
      appendInlineMarkdown(paragraph, lines[index].trim());
      firstLine = false;
      index += 1;
    }
    container.append(paragraph);
  }
  return container;
}

function createPlantUmlDiagram(source) {
  const wrapper = element('section', 'plantuml');
  const toolbar = element('div', 'plantuml-toolbar');
  toolbar.append(
    element('strong', '', 'PlantUML'),
    element('button', 'button compact', '−'),
    element('button', 'button compact', 'Сброс'),
    element('button', 'button compact', '+'),
    element('span', 'plantuml-scale', '100%'),
  );
  toolbar.children[1].dataset.zoom = 'out';
  toolbar.children[2].dataset.zoom = 'reset';
  toolbar.children[3].dataset.zoom = 'in';
  const status = element('div', 'plantuml-status', 'Рендеринг диаграммы…');
  const viewport = element('div', 'plantuml-viewport');
  viewport.hidden = true;
  const image = document.createElement('img');
  image.className = 'plantuml-image';
  image.alt = 'PlantUML диаграмма';
  image.draggable = false;
  viewport.append(image);
  const details = document.createElement('details');
  details.className = 'plantuml-source';
  details.append(element('summary', '', 'Исходный код PlantUML'));
  details.append(element('pre', '', source));
  wrapper.append(toolbar, status, viewport, details);

  if (!plantUmlCache.has(source)) {
    plantUmlCache.set(source, api('/api/plantuml/render', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source }),
    }));
  }
  plantUmlCache.get(source).then(result => {
    const loaded = new Promise((resolve, reject) => {
      image.addEventListener('load', resolve, { once: true });
      image.addEventListener('error', reject, { once: true });
      if (image.complete && image.naturalWidth > 0) resolve();
    });
    image.src = `data:${result.mediaType || 'image/png'};base64,${result.image}`;
    return loaded;
  }).then(() => {
    status.hidden = true;
    viewport.hidden = false;
    setupPlantUmlPanZoom(wrapper, viewport, image);
  }).catch(error => {
    status.textContent = `Не удалось отобразить диаграмму: ${error.message || error}`;
    status.classList.add('failed');
  });
  return wrapper;
}

function setupPlantUmlPanZoom(wrapper, viewport, image) {
  let scale = 1;
  let translateX = 0;
  let translateY = 0;
  let dragging = false;
  let startX = 0;
  let startY = 0;
  let startTranslateX = 0;
  let startTranslateY = 0;
  const scaleLabel = wrapper.querySelector('.plantuml-scale');

  function apply() {
    image.style.transform = `translate(${translateX}px, ${translateY}px) scale(${scale})`;
    scaleLabel.textContent = `${Math.round(scale * 100)}%`;
  }

  function reset() {
    const width = viewport.clientWidth || 800;
    const height = viewport.clientHeight || 420;
    const imageWidth = image.naturalWidth || 800;
    const imageHeight = image.naturalHeight || 600;
    scale = Math.min(1, width / imageWidth, height / imageHeight);
    translateX = (width - imageWidth * scale) / 2;
    translateY = (height - imageHeight * scale) / 2;
    apply();
  }

  function zoom(factor, centerX, centerY) {
    const nextScale = Math.min(5, Math.max(0.25, scale * factor));
    const worldX = (centerX - translateX) / scale;
    const worldY = (centerY - translateY) / scale;
    translateX = centerX - worldX * nextScale;
    translateY = centerY - worldY * nextScale;
    scale = nextScale;
    apply();
  }

  wrapper.querySelector('[data-zoom="out"]').addEventListener('click', () => zoom(1 / 1.25, viewport.clientWidth / 2, viewport.clientHeight / 2));
  wrapper.querySelector('[data-zoom="in"]').addEventListener('click', () => zoom(1.25, viewport.clientWidth / 2, viewport.clientHeight / 2));
  wrapper.querySelector('[data-zoom="reset"]').addEventListener('click', reset);
  viewport.addEventListener('dblclick', reset);
  viewport.addEventListener('wheel', event => {
    event.preventDefault();
    const rect = viewport.getBoundingClientRect();
    zoom(event.deltaY < 0 ? 1.12 : 1 / 1.12, event.clientX - rect.left, event.clientY - rect.top);
  }, { passive: false });
  viewport.addEventListener('pointerdown', event => {
    if (event.button !== 0) return;
    dragging = true;
    startX = event.clientX;
    startY = event.clientY;
    startTranslateX = translateX;
    startTranslateY = translateY;
    viewport.setPointerCapture(event.pointerId);
    viewport.classList.add('dragging');
  });
  viewport.addEventListener('pointermove', event => {
    if (!dragging) return;
    translateX = startTranslateX + event.clientX - startX;
    translateY = startTranslateY + event.clientY - startY;
    apply();
  });
  const stopDragging = () => {
    dragging = false;
    viewport.classList.remove('dragging');
  };
  viewport.addEventListener('pointerup', stopDragging);
  viewport.addEventListener('pointercancel', stopDragging);
  reset();
}

function openDocument(path = '', baseDirectory = '') {
  const dialog = document.querySelector('#document-dialog');
  dialog.dataset.baseDirectory = baseDirectory || '';
  document.querySelector('#document-error').textContent = '';
  document.querySelector('#document-save-status').textContent = '';
  document.querySelector('#document-editor-area').hidden = true;
  document.querySelector('#save-document').disabled = true;
  document.querySelector('#document-path').value = path;
  if (!dialog.open) dialog.showModal();
  if (path) loadDocument(path, baseDirectory);
}

async function loadDocument(path, baseDirectory = '') {
  const resolvedPath = baseDirectory && !/^[A-Za-z]:[\\/]/.test(path)
    ? `${baseDirectory.replace(/[\\/]+$/, '')}/${path}`
    : path;
  const errorNode = document.querySelector('#document-error');
  errorNode.textContent = '';
  document.querySelector('#document-save-status').textContent = 'Загрузка…';
  try {
    const data = await api(`/api/files/markdown?path=${encodeURIComponent(resolvedPath)}`);
    currentDocumentPath = data.path;
    document.querySelector('#document-path').value = data.path;
    const editor = document.querySelector('#document-editor');
    renderMarkdown(editor, data.content);
    editor.querySelectorAll('.plantuml').forEach(diagram => {
      diagram.contentEditable = 'false';
      diagram.querySelector('.plantuml-source pre').contentEditable = 'true';
    });
    document.querySelector('#document-editor-area').hidden = false;
    document.querySelector('#save-document').disabled = false;
    document.querySelector('#document-save-status').textContent = '';
  } catch (error) {
    errorNode.textContent = error.message;
    document.querySelector('#document-save-status').textContent = '';
  }
}

function escapeDocumentText(text) {
  return text.replace(/[*`]/g, (character, offset, source) =>
    source[offset - 1] === '\\' ? character : `\\${character}`,
  );
}

function inlineDocumentMarkdown(node) {
  if (node.nodeType === Node.TEXT_NODE) return escapeDocumentText(node.textContent);
  if (node.nodeType !== Node.ELEMENT_NODE) return '';
  const tag = node.tagName.toLowerCase();
  if (tag === 'br') return '\n';
  if (tag === 'code') return `\`${node.textContent.replace(/`/g, '\\`')}\``;
  if (tag === 'a') {
    const href = node.getAttribute('href') || '';
    return /^(https?:|mailto:)/.test(href) ? `[${inlineDocumentChildren(node)}](${href})` : inlineDocumentChildren(node);
  }
  const content = inlineDocumentChildren(node);
  if (tag === 'strong' || tag === 'b') return `**${content}**`;
  if (tag === 'em' || tag === 'i') return `*${content}*`;
  if (tag === 'del' || tag === 's' || tag === 'strike') return `~~${content}~~`;
  return content;
}

function inlineDocumentChildren(node) {
  return [...node.childNodes].map(inlineDocumentMarkdown).join('');
}

function tableDocumentMarkdown(node) {
  const rows = [...node.querySelectorAll('tr')].map(row =>
    [...row.children].map(cell => inlineDocumentChildren(cell).replace(/\|/g, '\\|').trim()),
  );
  if (!rows.length) return '';
  const firstRow = node.querySelector('tr');
  const alignments = firstRow ? [...firstRow.children].map(cell => {
    const align = cell.style.textAlign;
    return align === 'center' ? ':---:' : align === 'right' ? '---:' : ':---';
  }) : [];
  const separator = rows[0].map((_, index) => alignments[index] || '---');
  return [rows[0], separator, ...rows.slice(1)]
    .map(row => `| ${row.join(' | ')} |`)
    .join('\n');
}

function blockDocumentMarkdown(node) {
  if (node.nodeType === Node.TEXT_NODE) {
    const text = node.textContent.trim();
    return text ? escapeDocumentText(text) : '';
  }
  if (node.nodeType !== Node.ELEMENT_NODE) return '';
  const tag = node.tagName.toLowerCase();
  if (tag === 'plantuml' || node.classList.contains('plantuml')) {
    return `\`\`\`plantuml\n${node.querySelector('.plantuml-source pre')?.textContent || ''}\n\`\`\``;
  }
  if (/^h[1-6]$/.test(tag)) return `${'#'.repeat(Number(tag[1]))} ${inlineDocumentChildren(node)}`;
  if (tag === 'p') return inlineDocumentChildren(node);
  if (tag === 'ul' || tag === 'ol') {
    return [...node.children].map((item, index) =>
      `${tag === 'ul' ? '-' : `${index + 1}.`} ${inlineDocumentChildren(item)}`,
    ).join('\n');
  }
  if (tag === 'pre') {
    const code = node.querySelector('code');
    const language = code?.className.match(/language-([\w#+.-]+)/)?.[1] || '';
    return `\`\`\`${language}\n${node.textContent}\n\`\`\``;
  }
  if (tag === 'blockquote') {
    const content = [...node.childNodes].map(blockDocumentMarkdown).filter(Boolean).join('\n\n');
    return content.split('\n').map(line => `> ${line}`).join('\n');
  }
  if (tag === 'table') return tableDocumentMarkdown(node);
  if (tag === 'hr') return '---';
  return [...node.childNodes].map(blockDocumentMarkdown).filter(Boolean).join('\n\n');
}

function documentToMarkdown() {
  const editor = document.querySelector('#document-editor');
  return `${[...editor.childNodes].map(blockDocumentMarkdown).filter(Boolean).join('\n\n')}\n`;
}

async function saveDocument() {
  if (!currentDocumentPath) return;
  const status = document.querySelector('#document-save-status');
  const button = document.querySelector('#save-document');
  button.disabled = true;
  status.textContent = 'Сохранение…';
  try {
    const content = documentToMarkdown();
    const result = await api('/api/files/markdown', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: currentDocumentPath, content }),
    });
    status.textContent = `Сохранено. Резервная копия: ${result.backup}`;
    const editor = document.querySelector('#document-editor');
    renderMarkdown(editor, content);
    editor.querySelectorAll('.plantuml').forEach(diagram => {
      diagram.contentEditable = 'false';
      diagram.querySelector('.plantuml-source pre').contentEditable = 'true';
    });
  } catch (error) {
    document.querySelector('#document-error').textContent = error.message;
    status.textContent = 'Не сохранено';
  } finally {
    button.disabled = false;
  }
}

function openPlantUmlFile(path = '', baseDirectory = '') {
  const dialog = document.querySelector('#plantuml-file-dialog');
  dialog.dataset.baseDirectory = baseDirectory || '';
  document.querySelector('#plantuml-file-error').textContent = '';
  document.querySelector('#plantuml-file-save-status').textContent = '';
  document.querySelector('#plantuml-file-editor-area').hidden = true;
  document.querySelector('#save-plantuml-file').disabled = true;
  document.querySelector('#plantuml-file-path').value = path;
  if (!dialog.open) {
    document.querySelector('#plantuml-file-code').open = false;
    dialog.showModal();
  }
  if (path) loadPlantUmlFile(path, baseDirectory);
}

async function loadPlantUmlFile(path, baseDirectory = '') {
  const resolvedPath = baseDirectory && !/^[A-Za-z]:[\\/]/.test(path)
    ? `${baseDirectory.replace(/[\\/]+$/, '')}/${path}`
    : path;
  const errorNode = document.querySelector('#plantuml-file-error');
  errorNode.textContent = '';
  document.querySelector('#plantuml-file-save-status').textContent = 'Загрузка…';
  try {
    const data = await api(`/api/files/plantuml?path=${encodeURIComponent(resolvedPath)}`);
    currentPlantUmlPath = data.path;
    document.querySelector('#plantuml-file-path').value = data.path;
    document.querySelector('#plantuml-file-source').value = data.content;
    renderPlantUmlFilePreview();
    document.querySelector('#plantuml-file-editor-area').hidden = false;
    document.querySelector('#save-plantuml-file').disabled = false;
    document.querySelector('#plantuml-file-save-status').textContent = '';
  } catch (error) {
    errorNode.textContent = error.message;
    document.querySelector('#plantuml-file-save-status').textContent = '';
  }
}

function renderPlantUmlFilePreview() {
  const source = document.querySelector('#plantuml-file-source').value;
  document.querySelector('#plantuml-file-preview').replaceChildren(createPlantUmlDiagram(source));
}

function schedulePlantUmlFilePreview() {
  clearTimeout(plantUmlPreviewTimer);
  plantUmlPreviewTimer = setTimeout(renderPlantUmlFilePreview, 500);
}

async function savePlantUmlFile() {
  if (!currentPlantUmlPath) return;
  const button = document.querySelector('#save-plantuml-file');
  const status = document.querySelector('#plantuml-file-save-status');
  button.disabled = true;
  status.textContent = 'Сохранение…';
  try {
    const result = await api('/api/files/plantuml', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        path: currentPlantUmlPath,
        content: document.querySelector('#plantuml-file-source').value,
      }),
    });
    status.textContent = `Сохранено. Резервная копия: ${result.backup}`;
  } catch (error) {
    document.querySelector('#plantuml-file-error').textContent = error.message;
    status.textContent = 'Не сохранено';
  } finally {
    button.disabled = false;
  }
}

function closePlantUmlFile() {
  clearTimeout(plantUmlPreviewTimer);
  document.querySelector('#plantuml-file-code').open = false;
  document.querySelector('#plantuml-file-dialog').close();
}

function formatDate(value) {
  if (!value) return '';
  const [year, month, day] = value.split('-');
  return day && month && year ? `${day}.${month}.${year}` : value;
}

function formatDateTime(value) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('ru');
}

function showToast(message) {
  const toast = document.querySelector('#toast');
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 5000);
}

function notificationLink(notification) {
  const route = `#/projects/${encodeURIComponent(notification.projectId)}/cards/${encodeURIComponent(notification.cardId)}`;
  return new URL(`${window.location.pathname}${window.location.search}${route}`, window.location.origin).href;
}

function notificationWindowName(projectId, cardId) {
  return `kanban-card-${projectId}-${cardId}`;
}

function notificationMatchesActiveCard(notification) {
  return activeNotificationTabId === kanbanTabId
    && agentDialog.open
    && notification.projectId === activeProjectId
    && notification.cardId === activeCardId;
}

function updateNotificationTitle() {
  const count = notificationItems.length;
  document.title = count ? `(${count}) ${applicationTitle}` : applicationTitle;
}

function raiseNotificationPushes(force = false) {
  const container = document.querySelector('#notification-pushes');
  const openDialogs = [...document.querySelectorAll('dialog[open]')];
  const parent = openDialogs.at(-1) || document.body;
  if (container.parentElement !== parent) parent.appendChild(container);
  if (!notificationItems.length) {
    container.classList.remove('visible');
    if (typeof container.hidePopover === 'function' && container.matches(':popover-open')) container.hidePopover();
    return;
  }
  container.classList.add('visible');
  if (typeof container.showPopover !== 'function') return;
  const open = container.matches(':popover-open');
  try {
    if (force && open) container.hidePopover();
    if (force || !open) container.showPopover();
  } catch {}
}

function buildNotificationItem(notification, push) {
  const item = element('article', `notification-item ${notification.kind || 'status'}`);
  const open = element('a', 'notification-open');
  open.href = notificationLink(notification);
  open.target = '_self';
  open.title = 'Перейти к задаче в текущей вкладке';
  open.append(
    element('span', 'notification-title', notification.title),
    element('span', 'notification-message', notification.message),
    element('span', 'notification-time', formatDateTime(notification.createdAt)),
  );
  open.addEventListener('click', event => {
    event.preventDefault();
    document.querySelector('#notifications-panel').hidden = true;
    document.querySelector('#notifications-toggle').setAttribute('aria-expanded', 'false');
    openNotification(notification);
    markNotificationRead(notification.id);
  });
  item.append(open);
  if (push) {
    const actions = element('div', 'notification-actions');
    const newTab = element('a', 'icon-button notification-new-tab', '↗');
    newTab.href = notificationLink(notification);
    newTab.target = '_blank';
    newTab.rel = 'noopener';
    newTab.setAttribute('aria-label', 'Открыть задачу в новой вкладке');
    newTab.title = 'Открыть в новой вкладке';
    newTab.addEventListener('click', () => markNotificationRead(notification.id));
    const close = element('button', 'icon-button notification-close', '×');
    close.type = 'button';
    close.setAttribute('aria-label', 'Прочитать и закрыть уведомление');
    close.title = 'Прочитать и закрыть';
    close.addEventListener('click', () => markNotificationRead(notification.id));
    actions.append(newTab, close);
    item.append(actions);
  }
  return item;
}

function openNotification(notification) {
  window.location.assign(notificationLink(notification));
}

function renderNotifications() {
  const count = notificationItems.length;
  const badge = document.querySelector('#notifications-count');
  badge.hidden = !count;
  badge.textContent = count > 99 ? '99+' : String(count);
  document.querySelector('#notifications-toggle').setAttribute('aria-label', `Уведомления: ${count} непрочитанных`);
  document.querySelector('#notifications-read-all').disabled = !count;
  document.querySelector('#notification-pushes-close-all').disabled = !count;
  updateNotificationTitle();

  const renderKey = JSON.stringify(notificationItems);
  if (renderKey === notificationRenderKey) return;
  notificationRenderKey = renderKey;
  const list = document.querySelector('#notifications-list');
  const pushes = document.querySelector('#notification-pushes-list');
  list.replaceChildren();
  pushes.replaceChildren();
  if (!count) {
    list.append(element('div', 'notifications-empty', 'Нет непрочитанных уведомлений'));
    document.querySelector('#notifications-panel').hidden = true;
    document.querySelector('#notifications-toggle').setAttribute('aria-expanded', 'false');
  }
  notificationItems.forEach(notification => {
    list.append(buildNotificationItem(notification, false));
    pushes.append(buildNotificationItem(notification, true));
  });
  raiseNotificationPushes(true);
}

async function markActiveNotificationsRead(ids) {
  if (!ids.length) return;
  try {
    await Promise.all(ids.map(id => api('/api/notifications/read', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id }),
    })));
    broadcastNotificationChange();
  } catch {}
}

async function applyNotificationItems(items) {
  const activeIds = items.filter(notificationMatchesActiveCard).map(item => item.id);
  notificationItems = items.filter(item => !activeIds.includes(item.id));
  renderNotifications();
  await markActiveNotificationsRead(activeIds);
}

async function loadNotifications() {
  if (notificationsLoading) return;
  notificationsLoading = true;
  try {
    const result = await api('/api/notifications');
    await applyNotificationItems(result.items || []);
  } catch {} finally {
    notificationsLoading = false;
  }
}

function connectEventStream() {
  eventSource?.close();
  eventSourceDisconnected = false;
  eventSource = new EventSource(apiUrl('/api/events'));
  eventSource.addEventListener('notifications', event => {
    const payload = JSON.parse(event.data);
    applyNotificationItems(payload.items || []);
  });
  eventSource.addEventListener('context', event => {
    const payload = JSON.parse(event.data);
    const card = cardById(activeCardId);
    if (card?.execution?.sessionId !== payload.sessionId) return;
    currentContext = payload.context || { used: 0 };
    renderAgentContext(card);
  });
  eventSource.addEventListener('compaction', event => {
    const payload = JSON.parse(event.data);
    const card = cardById(activeCardId);
    if (card?.execution?.sessionId !== payload.sessionId) return;
    if (compactingCardId === card.id) compactingCardId = null;
    renderExecution(card);
    if (payload.status === 'completed') {
      if (Number.isFinite(Number(payload.tokensAfter))) {
        currentContext = { ...currentContext, used: Math.max(0, Number(payload.tokensAfter)) };
        renderAgentContext(card);
      }
      showToast(`Контекст сжат: ${Math.max(0, Number(payload.tokensAfter) || 0).toLocaleString('ru')} токенов`);
    } else {
      setAgentError(payload.message || 'Не удалось сжать контекст');
      showToast(payload.message || 'Не удалось сжать контекст');
    }
    loadMessages();
  });
  eventSource.addEventListener('card', event => {
    const payload = JSON.parse(event.data);
    if (payload.projectId !== activeProjectId) return;
    const previousStatus = cardById(payload.card.id)?.execution?.status;
    replaceCard(payload.card);
    render();
    if (previousStatus !== payload.card.execution?.status
      && ['completed', 'failed', 'cancelled'].includes(payload.card.execution?.status)) {
      loadUsage();
    }
    if (activeCardId === payload.card.id) {
      renderAgentShell(payload.card);
      renderResult(payload.card);
      loadMessages();
    }
  });
  eventSource.addEventListener('cardRemoved', event => {
    const payload = JSON.parse(event.data);
    if (payload.projectId !== activeProjectId || !state) return;
    state.cards = state.cards.filter(card => card.id !== payload.cardId);
    if (activeCardId === payload.cardId) closeAgent();
    else render();
  });
  eventSource.onopen = () => {
    setSaveStatus('События подключены', 'saved');
    if (eventSourceDisconnected && state) {
      load().catch(() => {});
      loadUsage();
    }
    eventSourceDisconnected = false;
  };
  eventSource.onerror = () => {
    eventSourceDisconnected = true;
    setSaveStatus('Переподключение событий…', 'saving');
  };
}

function broadcastNotificationChange() {
  notificationChannel?.postMessage({ type: 'read' });
  try { window.localStorage.setItem('kanban.notifications.changed', `${Date.now()}-${Math.random()}`); } catch {}
}

async function markNotificationRead(id) {
  try {
    const result = await api('/api/notifications/read', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id }),
    });
    notificationItems = result.items || [];
    renderNotifications();
    broadcastNotificationChange();
  } catch (error) {
    showToast(`Не удалось отметить уведомление прочитанным: ${error.message}`);
  }
}

async function markAllNotificationsRead() {
  if (!notificationItems.length) return;
  try {
    const result = await api('/api/notifications/read', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ all: true }),
    });
    notificationItems = result.items || [];
    renderNotifications();
    broadcastNotificationChange();
  } catch (error) {
    showToast(`Не удалось закрыть уведомления: ${error.message}`);
  }
}

function activateNotificationTab() {
  const changed = activeNotificationTabId !== kanbanTabId;
  activeNotificationTabId = kanbanTabId;
  try { window.localStorage.setItem('kanban.activeNotificationTab', kanbanTabId); } catch {}
  notificationChannel?.postMessage({ type: 'active', tabId: kanbanTabId });
  if (changed) loadNotifications();
}

function initializeNotifications() {
  if ('BroadcastChannel' in window) {
    notificationChannel = new BroadcastChannel('kanban-notifications');
    notificationChannel.addEventListener('message', event => {
      if (event.data?.type === 'active') activeNotificationTabId = event.data.tabId;
      loadNotifications();
    });
  }
  window.addEventListener('storage', event => {
    if (event.key === 'kanban.notifications.changed') loadNotifications();
    if (event.key === 'kanban.activeNotificationTab') {
      activeNotificationTabId = event.newValue || '';
      loadNotifications();
    }
  });
  window.addEventListener('focus', activateNotificationTab);
  window.addEventListener('pointerdown', activateNotificationTab, { capture: true });
  window.addEventListener('keydown', activateNotificationTab, { capture: true });
  document.querySelector('#notifications-toggle').addEventListener('click', () => {
    const panel = document.querySelector('#notifications-panel');
    panel.hidden = !panel.hidden;
    document.querySelector('#notifications-toggle').setAttribute('aria-expanded', String(!panel.hidden));
    if (!panel.hidden) loadNotifications();
  });
  document.querySelector('#notifications-read-all').addEventListener('click', markAllNotificationsRead);
  document.querySelector('#notification-pushes-close-all').addEventListener('click', markAllNotificationsRead);
  document.addEventListener('click', event => {
    if (!event.target.closest('.notification-center')) {
      document.querySelector('#notifications-panel').hidden = true;
      document.querySelector('#notifications-toggle').setAttribute('aria-expanded', 'false');
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      document.querySelector('#notifications-panel').hidden = true;
      document.querySelector('#notifications-toggle').setAttribute('aria-expanded', 'false');
    }
  });
  new MutationObserver(() => {
    if (notificationItems.length) raiseNotificationPushes(true);
  }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ['open'] });
}

function setSaveStatus(text, kind = '') {
  saveStatus.textContent = text;
  saveStatus.className = `status ${kind}`;
}

function apiUrl(url) {
  const target = new URL(url, window.location.origin);
  if (target.pathname.startsWith('/api/') && target.pathname !== '/api/projects') {
    target.searchParams.set('project', activeProjectId);
  }
  return target.href;
}

async function api(url, options = {}) {
  const response = await fetch(apiUrl(url), options);
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(result.error || `Ошибка HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return result;
}

async function browsePath(input, kind, errorNode, baseDirectory = '') {
  if (pathPickerBusy) return '';
  pathPickerBusy = true;
  const buttons = [...document.querySelectorAll('.path-picker')];
  buttons.forEach(button => { button.disabled = true; });
  if (errorNode) errorNode.textContent = '';
  try {
    const result = await api('/api/system/select-path', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        kind,
        initialPath: input.value.trim() || baseDirectory || activeProject()?.root || '',
      }),
    });
    if (result.cancelled || !result.path) return '';
    input.value = result.path;
    return result.path;
  } catch (error) {
    if (errorNode) errorNode.textContent = error.message;
    else showToast(error.message);
    return '';
  } finally {
    pathPickerBusy = false;
    buttons.forEach(button => { button.disabled = false; });
  }
}

function cardById(id) {
  return state?.cards.find(card => card.id === id);
}

function routeCard() {
  const projectRoute = window.location.hash.match(/^#\/projects\/([A-Za-z0-9-]+)(?:\/cards\/([A-Za-z0-9._-]+))?$/);
  if (projectRoute) return { projectId: projectRoute[1], cardId: projectRoute[2] || null };
  const legacyRoute = window.location.hash.match(/^#\/cards\/([A-Za-z0-9._-]+)$/);
  return legacyRoute ? { projectId: 'smartcom', cardId: decodeURIComponent(legacyRoute[1]) } : null;
}

function routeCardId() {
  return routeCard()?.cardId || null;
}

function cardLink(cardId) {
  const route = `#/projects/${encodeURIComponent(activeProjectId)}/cards/${encodeURIComponent(cardId)}`;
  return new URL(`${window.location.pathname}${window.location.search}${route}`, window.location.origin).href;
}

function showRootRoute(replace = false) {
  const url = `${window.location.pathname}${window.location.search}#/projects/${encodeURIComponent(activeProjectId)}`;
  if (replace) window.history.replaceState(null, '', url);
  else window.history.pushState(null, '', url);
}

async function syncCardRoute() {
  if (!state) return;
  const route = routeCard();
  if (route?.projectId && route.projectId !== activeProjectId) {
    await switchProject(route.projectId, false);
    return;
  }
  const cardId = route?.cardId;
  if (!cardId) {
    if (activeCardId) closeAgent(false);
    return;
  }
  if (!cardById(cardId)) {
    showToast(`Карточка ${cardId} не найдена`);
    showRootRoute(true);
    return;
  }
  if (activeCardId !== cardId) openAgent(cardId, false);
}

async function switchProject(projectId, updateRoute = true) {
  if (!projectItems.some(project => project.id === projectId)) {
    showToast(`Проект ${projectId} не найден`);
    return;
  }
  const switchSequence = ++projectSwitchSequence;
  await saveChain.catch(() => {});
  if (switchSequence !== projectSwitchSequence) return;
  if (agentDialog.open) closeAgent(false, false);
  if (editor.open) closeEditor();
  activeProjectId = projectId;
  window.localStorage.setItem('kanban.activeProject', projectId);
  connectEventStream();
  state = undefined;
  activeCardId = null;
  activeColumn = null;
  collapsedGroups.clear();
  board.hidden = true;
  loading.hidden = false;
  loading.textContent = 'Загрузка канбан-доски…';
  renderProjectOptions();
  if (updateRoute) showRootRoute();
  await load();
}

function replaceCard(card) {
  if (!state) return;
  const index = state.cards.findIndex(item => item.id === card.id);
  if (index >= 0) state.cards[index] = card;
}

function groupById(id) {
  return state?.groups.find(group => group.id === id);
}

function visibleStatusTabs() {
  const combined = state.columns.includes('Выполняется') && state.columns.includes('На проверке');
  return state.columns
    .filter(column => !combined || column !== 'На проверке')
    .map(column => ({
      id: column,
      label: combined && column === 'Выполняется' ? 'В работе' : column,
      columns: combined && column === 'Выполняется' ? ['Выполняется', 'На проверке'] : [column],
      targetColumn: column,
    }));
}

function activeStatusColumns() {
  return visibleStatusTabs().find(tab => tab.id === activeColumn)?.columns || [activeColumn];
}

function render() {
  if (!state || draggedId) return;
  const statusTabs = visibleStatusTabs();
  const selectedTab = statusTabs.find(tab => tab.id === activeColumn)
    || statusTabs.find(tab => tab.columns.includes(activeColumn));
  activeColumn = selectedTab?.id || statusTabs[0]?.id;
  const tabs = document.querySelector('#status-tabs');
  tabs.replaceChildren();
  statusTabs.forEach(statusTab => {
    const count = state.cards.filter(card => statusTab.columns.includes(card.column)).length;
    const tab = element('button', `status-tab ${statusTab.id === activeColumn ? 'active' : ''}`);
    tab.type = 'button';
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-selected', statusTab.id === activeColumn ? 'true' : 'false');
    tab.append(element('span', '', statusTab.label), element('span', 'count', String(count)));
    tab.addEventListener('click', () => {
      activeColumn = statusTab.id;
      render();
    });
    tab.addEventListener('dragover', event => {
      if (!draggedId) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = 'move';
      document.querySelectorAll('.status-tab').forEach(node => node.classList.remove('drop-target'));
      tab.classList.add('drop-target');
    });
    tab.addEventListener('dragleave', () => tab.classList.remove('drop-target'));
    tab.addEventListener('drop', event => {
      event.preventDefault();
      tab.classList.remove('drop-target');
      if (draggedId) moveCard(draggedId, statusTab.targetColumn, null);
    });
    tabs.append(tab);
  });
  board.replaceChildren();
  const groups = [null, ...state.groups];
  groups.forEach(group => board.append(renderGroupSection(group)));
}

function renderGroupSection(group) {
  const groupId = group?.id || null;
  const groupKey = groupId || '__ungrouped__';
  const section = element('section', `group-section ${collapsedGroups.has(groupKey) ? 'collapsed' : ''}`);
  section.dataset.group = groupId || '';
  const query = search.value.trim().toLocaleLowerCase('ru');
  const groupCards = state.cards.filter(card => {
    if (!activeStatusColumns().includes(card.column) || (card.groupId || null) !== groupId) return false;
    const parentTitle = card.epicId ? cardById(card.epicId)?.title || card.epicId : '';
    const searchable = `${card.id} ${card.title} ${card.summary} ${card.period} ${card.sessionsRef} ${parentTitle} ${group?.name || ''}`.toLocaleLowerCase('ru');
    return !query || searchable.includes(query);
  });

  const header = element('div', 'group-header');
  const toggle = element('button', 'group-toggle', `${collapsedGroups.has(groupKey) ? '▸' : '▾'} ${group?.name || 'Без группы'}`);
  toggle.type = 'button';
  toggle.addEventListener('click', () => {
    if (collapsedGroups.has(groupKey)) collapsedGroups.delete(groupKey);
    else collapsedGroups.add(groupKey);
    render();
  });
  const add = element('button', 'icon-button group-add-card', '+');
  add.type = 'button';
  add.title = `Добавить задачу в группу «${group?.name || 'Без группы'}»`;
  add.setAttribute('aria-label', add.title);
  add.addEventListener('click', () => openEditor(null, { column: activeColumn, groupId }));
  header.append(toggle, element('span', 'count', String(groupCards.length)), add);
  section.append(header);

  const cards = element('div', 'group-cards');
  groupCards.forEach(card => cards.append(renderCard(card)));
  if (!groupCards.length) cards.append(element('div', 'empty', query ? 'Ничего не найдено' : 'Перетащите карточку сюда'));
  cards.addEventListener('dragover', event => {
    if (!draggedId) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    section.classList.add('drop-target');
    document.querySelectorAll('.drop-before').forEach(node => node.classList.remove('drop-before'));
    const after = dragAfterElement(cards, event.clientY);
    if (after) after.classList.add('drop-before');
  });
  cards.addEventListener('dragleave', () => section.classList.remove('drop-target'));
  cards.addEventListener('drop', event => {
    event.preventDefault();
    section.classList.remove('drop-target');
    if (!draggedId) return;
    const after = dragAfterElement(cards, event.clientY);
    moveCard(draggedId, activeColumn, after?.dataset.id || null, groupId);
  });
  section.append(cards);
  return section;
}

function renderCard(card) {
  const article = element('article', `card ${card.kind === 'epic' ? 'epic' : ''}`);
  article.draggable = true;
  article.tabIndex = 0;
  article.dataset.id = card.id;
  article.setAttribute('role', 'button');
  article.setAttribute('aria-label', `${card.kind === 'epic' ? 'Эпик' : 'Задача'} ${card.id}: ${card.title}`);

  const top = element('div', 'card-top');
  top.append(element('span', 'card-id', card.id));
  top.append(element('span', `badge ${card.kind}`, card.kind === 'epic' ? 'Эпик' : 'Задача'));
  article.append(top, element('h3', '', card.title));
  if (card.summary) article.append(element('p', '', card.summary));

  const execution = card.execution || {};
  const badges = element('div', 'meta');
  badges.append(element('span', `execution-badge ${execution.status || 'not_started'}`, executionLabels[execution.status] || execution.status));
  if (card.epicId) badges.append(element('span', '', `Эпик: ${card.epicId}`));
  if (card.groupId) badges.append(element('span', '', `Группа: ${groupById(card.groupId)?.name || card.groupId}`));
  if (card.attachments?.length) badges.append(element('span', '', `Файлов: ${card.attachments.length}`));
  if (execution.sessionId) badges.append(element('span', '', 'Сессия связана'));
  article.append(badges);

  if (card.kind === 'epic') {
    const children = state.cards.filter(item => item.epicId === card.id);
    const completed = children.filter(item => item.column === 'Готово').length;
    const progress = element('div', 'meta', `${completed} из ${children.length} задач готово`);
    article.append(progress);
    const progressBar = element('div', 'progress');
    const value = element('span');
    value.style.width = `${children.length ? Math.round(completed / children.length * 100) : 0}%`;
    progressBar.append(value);
    article.append(progressBar);
  }

  const meta = element('div', 'meta');
  if (card.period) meta.append(element('span', '', card.period));
  if (Number.isFinite(card.sessions) && card.sessions > 0) meta.append(element('span', '', `${card.sessions} ист. сессий`));
  if (execution.completedAt) meta.append(element('span', '', formatDateTime(execution.completedAt)));
  if (meta.childNodes.length) article.append(meta);

  const actions = element('div', 'card-actions');
  const open = element('button', 'button compact primary', card.kind === 'epic' ? 'Контекст' : 'Диалог');
  open.type = 'button';
  open.addEventListener('click', event => { event.stopPropagation(); openAgent(card.id); });
  actions.append(open);
  if (card.kind === 'epic') {
    const addTask = element('button', 'button compact', '+ Задача');
    addTask.type = 'button';
    addTask.addEventListener('click', event => {
      event.stopPropagation();
      openEditor(null, { epicId: card.id, workspace: card.workspace, column: 'Черновик' });
    });
    actions.append(addTask);
  }
  const edit = element('button', 'button compact', 'Изменить');
  edit.type = 'button';
  edit.addEventListener('click', event => { event.stopPropagation(); openEditor(card.id); });
  actions.append(edit);
  article.append(actions);

  article.addEventListener('click', event => {
    if (!event.target.closest('button')) openAgent(card.id);
  });
  article.addEventListener('keydown', event => {
    if ((event.key === 'Enter' || event.key === ' ') && !event.target.closest('button')) {
      event.preventDefault();
      openAgent(card.id);
    }
  });
  article.addEventListener('dragstart', event => {
    draggedId = card.id;
    article.classList.add('dragging');
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', card.id);
  });
  article.addEventListener('dragend', clearDragState);
  return article;
}

function dragAfterElement(container, y) {
  return [...container.querySelectorAll('.card:not(.dragging)')]
    .reduce((closest, card) => {
      const box = card.getBoundingClientRect();
      const offset = y - box.top - box.height / 2;
      return offset < 0 && offset > closest.offset ? { offset, node: card } : closest;
    }, { offset: Number.NEGATIVE_INFINITY, node: null }).node;
}

function clearDragState() {
  draggedId = null;
  document.querySelectorAll('.dragging, .drop-before, .drop-target').forEach(node => node.classList.remove('dragging', 'drop-before', 'drop-target'));
}

function moveCard(cardId, column, beforeId, groupId) {
  const fromIndex = state.cards.findIndex(card => card.id === cardId);
  const [card] = state.cards.splice(fromIndex, 1);
  card.column = column;
  if (groupId !== undefined) card.groupId = groupId;
  let insertAt;
  if (beforeId) {
    const beforeIndex = state.cards.findIndex(item => item.id === beforeId);
    insertAt = beforeIndex >= 0 ? beforeIndex : state.cards.length;
  } else {
    const lastIndex = state.cards.map(item => item.column).lastIndexOf(column);
    insertAt = lastIndex >= 0 ? lastIndex + 1 : state.cards.length;
  }
  state.cards.splice(insertAt, 0, card);
  clearDragState();
  render();
  persist().catch(() => {});
}

function renderCardWorkspaces(card) {
  const select = document.querySelector('#card-workspace');
  const project = activeProject();
  const workspaces = [project?.root || ''];
  const selected = card.workspace || project?.root || workspaces[0] || '';
  select.replaceChildren();
  workspaces.filter(Boolean).forEach(workspace => {
    const option = element('option', '', workspace === project?.root ? `${workspace} — основной` : workspace);
    option.value = workspace;
    select.append(option);
  });
  if (selected && ![...select.options].some(option => option.value === selected)) {
    const option = element('option', '', `${selected} — вне списка подключённых`);
    option.value = selected;
    select.append(option);
  }
  select.value = selected;
}

function updateEpicField() {
  const kind = document.querySelector('#editor-kind').value;
  document.querySelector('#epic-field').hidden = kind === 'epic';
  const epic = kind === 'task' ? cardById(document.querySelector('#card-epic').value) : null;
  const workspace = document.querySelector('#card-workspace');
  workspace.disabled = Boolean(epic);
  if (epic && [...workspace.options].some(option => option.value === epic.workspace)) {
    workspace.value = epic.workspace;
  }
}

function openEditor(id, defaults = {}) {
  editingId = id;
  editingGroupId = (id ? cardById(id)?.groupId : defaults.groupId) || null;
  const existing = id ? cardById(id) : null;
  const card = existing || {
    kind: defaults.kind || 'task',
    title: '',
    column: defaults.column || activeColumn || (state.columns.includes('Черновик') ? 'Черновик' : state.columns[0]),
    epicId: defaults.epicId || null,
    groupId: defaults.groupId || null,
    workspace: defaults.workspace || projectItems.find(project => project.id === activeProjectId)?.root || '',
    period: '',
    sessions: 0,
    summary: '',
    sessionsRef: '',
    acceptanceCriteria: [],
  };
  document.querySelector('#editor-title').textContent = existing ? 'Редактирование карточки' : (card.kind === 'epic' ? 'Новый эпик' : 'Новая задача');
  document.querySelector('#editor-id').textContent = existing?.id || '';
  document.querySelector('#editor-kind').value = card.kind;
  document.querySelector('#editor-kind').disabled = Boolean(existing);
  document.querySelector('#card-title').value = card.title;
  renderCardWorkspaces(card);
  document.querySelector('#card-period').value = card.period || '';
  document.querySelector('#card-sessions').value = card.sessions || 0;
  document.querySelector('#card-summary').value = card.summary || '';
  document.querySelector('#card-refs').value = card.sessionsRef || '';
  document.querySelector('#card-acceptance').value = (card.acceptanceCriteria || []).join('\n');
  document.querySelector('#delete-card').hidden = !existing;
  document.querySelector('#form-error').textContent = '';

  const columns = document.querySelector('#card-column');
  columns.replaceChildren();
  state.columns.forEach(name => {
    const option = element('option', '', name);
    option.value = name;
    option.selected = name === card.column;
    columns.append(option);
  });

  const epics = document.querySelector('#card-epic');
  epics.replaceChildren(element('option', '', 'Без эпика'));
  epics.firstChild.value = '';
  state.cards.filter(item => item.kind === 'epic' && item.id !== id).forEach(epic => {
    const option = element('option', '', `${epic.id} — ${epic.title}`);
    option.value = epic.id;
    option.selected = epic.id === card.epicId;
    epics.append(option);
  });
  updateEpicField();
  editor.showModal();
  document.querySelector('#card-title').focus();
}

function closeEditor() {
  editor.close();
  editingId = null;
  editingGroupId = null;
}

function persist() {
  state.updated = new Date().toISOString().slice(0, 10);
  document.querySelector('#updated').textContent = `Обновлено ${formatDate(state.updated)}`;
  const payload = JSON.stringify(state);
  setSaveStatus('Сохранение…', 'saving');
  const operation = saveChain.catch(() => {}).then(async () => {
    const result = await api('/api/kanban', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: payload,
    });
    state = result;
    setSaveStatus('Сохранено', 'saved');
    render();
    return result;
  });
  saveChain = operation.catch(error => {
    setSaveStatus('Не сохранено', 'error');
    showToast(error.message);
    throw error;
  });
  return operation;
}

function renderProjectOptions() {
  const select = document.querySelector('#project-select');
  select.replaceChildren();
  projectItems.forEach(project => {
    const option = element('option', '', project.name);
    option.value = project.id;
    option.title = project.dataFile;
    select.append(option);
  });
  select.value = activeProjectId;
}

function activeProject() {
  return projectItems.find(project => project.id === activeProjectId);
}

function appendWorkspaceRow(container, value = '', primary = false) {
  const row = element('div', 'workspace-editor-row');
  const primaryLabel = element('label', 'workspace-primary');
  const radio = document.createElement('input');
  radio.type = 'radio';
  radio.name = container.dataset.radioName;
  radio.checked = primary;
  radio.setAttribute('aria-label', 'Основной воркспейс');
  primaryLabel.append(radio, document.createTextNode('Основной'));
  const input = document.createElement('input');
  input.type = 'text';
  input.className = 'workspace-path';
  input.maxLength = 4000;
  input.value = value;
  input.placeholder = 'C:\\Projects\\MyProject';
  input.setAttribute('aria-label', 'Путь к воркспейсу');
  const browse = element('button', 'button compact path-picker', 'Обзор…');
  browse.type = 'button';
  browse.setAttribute('aria-label', 'Выбрать папку воркспейса');
  browse.addEventListener('click', () => {
    browsePath(input, 'directory', container.closest('dialog')?.querySelector('.error-message'));
  });
  const remove = element('button', 'button compact danger', 'Удалить');
  remove.type = 'button';
  remove.addEventListener('click', () => {
    row.remove();
    if (radio.checked) {
      const first = container.querySelector('input[type="radio"]');
      if (first) first.checked = true;
    }
  });
  row.append(primaryLabel, input, browse, remove);
  container.append(row);
  return input;
}

function setWorkspaceRows(container, workspaces = [], root = '') {
  container.replaceChildren();
  workspaces.forEach((workspace, index) => appendWorkspaceRow(container, workspace, workspace === root || (!root && index === 0)));
  if (!workspaces.length) appendWorkspaceRow(container, '', true);
}

function workspaceFormValues(container) {
  const rows = [...container.querySelectorAll('.workspace-editor-row')];
  const workspaces = rows.map(row => row.querySelector('.workspace-path').value.trim()).filter(Boolean);
  if (!workspaces.length) throw new Error('Укажите хотя бы один воркспейс');
  const selected = rows.find(row => row.querySelector('input[type="radio"]').checked);
  const root = selected?.querySelector('.workspace-path').value.trim() || workspaces[0];
  return { workspaces, root };
}

function nextGroupId() {
  const numbers = state.groups.map(group => Number(group.id.match(/^gr-(\d+)$/)?.[1] || 0));
  return `gr-${Math.max(0, ...numbers) + 1}`;
}

function openBoardSettings() {
  if (!state) return;
  document.querySelector('#board-settings-error').textContent = '';
  renderBoardSettings();
  document.querySelector('#board-settings-dialog').showModal();
}

function closeBoardSettings() {
  document.querySelector('#board-settings-dialog').close();
}

function settingsError(message) {
  document.querySelector('#board-settings-error').textContent = message;
}

async function saveBoardSettings(change, successMessage) {
  try {
    change();
    await persist();
    renderBoardSettings();
    if (successMessage) showToast(successMessage);
  } catch (error) {
    settingsError(error.message);
    await load();
  }
}

function renderBoardSettings() {
  const statuses = document.querySelector('#status-editor-list');
  statuses.replaceChildren();
  state.columns.forEach((column, index) => {
    const row = element('div', 'settings-row');
    const input = document.createElement('input');
    input.value = column;
    input.setAttribute('aria-label', `Статус ${column}`);
    const save = element('button', 'button compact', 'Сохранить');
    save.type = 'button';
    save.addEventListener('click', () => {
      const name = input.value.trim();
      if (!name) return settingsError('Название статуса не может быть пустым');
      if (state.columns.some((item, itemIndex) => itemIndex !== index && item.toLocaleLowerCase('ru') === name.toLocaleLowerCase('ru'))) {
        return settingsError('Такой статус уже существует');
      }
      saveBoardSettings(() => {
        state.cards.filter(card => card.column === column).forEach(card => { card.column = name; });
        state.columns[index] = name;
        if (activeColumn === column) activeColumn = name;
      }, 'Статус переименован');
    });
    const remove = element('button', 'button compact danger', 'Удалить');
    remove.type = 'button';
    remove.addEventListener('click', () => {
      if (state.columns.length === 1) return settingsError('Должен остаться хотя бы один статус');
      if (state.cards.some(card => card.column === column)) return settingsError('Статус можно удалить только без карточек');
      if (!window.confirm(`Удалить статус «${column}»?`)) return;
      saveBoardSettings(() => {
        state.columns.splice(index, 1);
        if (activeColumn === column) activeColumn = state.columns[0];
      }, 'Статус удалён');
    });
    row.append(input, save, remove);
    statuses.append(row);
  });

  const groups = document.querySelector('#group-editor-list');
  groups.replaceChildren();
  state.groups.forEach((group, index) => {
    const row = element('div', 'settings-row');
    const input = document.createElement('input');
    input.value = group.name;
    input.setAttribute('aria-label', `Группа ${group.name}`);
    const save = element('button', 'button compact', 'Сохранить');
    save.type = 'button';
    save.addEventListener('click', () => {
      const name = input.value.trim();
      if (!name) return settingsError('Название группы не может быть пустым');
      if (state.groups.some((item, itemIndex) => itemIndex !== index && item.name.toLocaleLowerCase('ru') === name.toLocaleLowerCase('ru'))) {
        return settingsError('Такая группа уже существует');
      }
      saveBoardSettings(() => { state.groups[index].name = name; }, 'Группа переименована');
    });
    const remove = element('button', 'button compact danger', 'Удалить');
    remove.type = 'button';
    remove.addEventListener('click', () => {
      if (!window.confirm(`Удалить группу «${group.name}»? Карточки останутся без группы.`)) return;
      saveBoardSettings(() => {
        state.cards.filter(card => card.groupId === group.id).forEach(card => { card.groupId = null; });
        state.groups.splice(index, 1);
      }, 'Группа удалена');
    });
    row.append(input, save, remove);
    groups.append(row);
  });
}

async function loadProjects() {
  const data = await api('/api/projects');
  projectItems = data.items || [];
  const routedProject = routeCard()?.projectId;
  const storedProject = window.localStorage.getItem('kanban.activeProject');
  const requestedProject = routedProject || storedProject || data.defaultProjectId;
  activeProjectId = projectItems.some(project => project.id === requestedProject)
    ? requestedProject
    : data.defaultProjectId;
  window.localStorage.setItem('kanban.activeProject', activeProjectId);
  renderProjectOptions();
}

async function load() {
  const projectId = activeProjectId;
  const loadSequence = ++boardLoadSequence;
  try {
    const data = await api('/api/kanban');
    if (projectId !== activeProjectId || loadSequence !== boardLoadSequence) return;
    state = data;
    document.querySelector('#project').textContent = state.project;
    document.querySelector('#updated').textContent = `Обновлено ${formatDate(state.updated)}`;
    const note = document.querySelector('#note');
    note.textContent = state.note || '';
    note.hidden = !state.note;
    loading.hidden = true;
    board.hidden = false;
    setSaveStatus('Все изменения сохранены', 'saved');
    render();
    await syncCardRoute();
  } catch (error) {
    if (projectId !== activeProjectId || loadSequence !== boardLoadSequence) return;
    loading.textContent = 'Не удалось загрузить доску. Запустите: python kanban_server.py';
    setSaveStatus('Ошибка загрузки', 'error');
  }
}

async function loadHealth() {
  const status = document.querySelector('#kimi-status');
  try {
    const health = await api('/api/kimi/health');
    status.textContent = health.available ? 'Kimi: готов' : (health.cliInstalled ? 'Kimi: остановлен' : 'Kimi: CLI не найден');
    status.className = `status kimi-status ${health.available ? 'online' : 'offline'}`;
  } catch {
    status.textContent = 'Kimi: ошибка проверки';
    status.className = 'status kimi-status offline';
  }
}

function formatPercent(value) {
  return `${Number(value).toLocaleString('ru', { maximumFractionDigits: 1 })}%`;
}

function usedPercent(usage) {
  const ratio = Number(usage?.usedRatio);
  return Number.isFinite(ratio) ? Math.max(0, Math.min(100, ratio * 100)) : null;
}

function formatResetTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleTimeString('ru', { hour: '2-digit', minute: '2-digit' });
}

function renderUsage(data) {
  const usages = data.quota?.usages || {};
  const fiveHours = usages.limit5h;
  const month = usages.monthCode || usages.monthTotal;
  const fiveUsed = usedPercent(fiveHours);
  const monthUsed = usedPercent(month);
  if (fiveUsed === null || monthUsed === null) throw new Error('Kimi Code не вернул данные лимитов');

  const button = document.querySelector('#usage-summary');
  document.querySelector('#usage-5h').textContent = `5 ч: ${formatPercent(fiveUsed)}`;
  document.querySelector('#usage-month').textContent = `Месяц: ${formatPercent(monthUsed)}`;
  document.querySelector('#usage-5h-reset').textContent = `Сброс 5 ч: ${formatResetTime(fiveHours.resetAt)}`;
  button.classList.remove('offline');
  button.title = [
    'Использование лимитов. Нажмите, чтобы обновить.',
    fiveHours.resetAt ? `Пятичасовой лимит: сброс ${formatDateTime(fiveHours.resetAt)}` : '',
    month.resetAt ? `Месячный лимит Kimi Code: сброс ${formatDateTime(month.resetAt)}` : '',
    usages.monthTotal ? `Общий месячный лимит: использовано ${formatPercent(usedPercent(usages.monthTotal))}` : '',
  ].filter(Boolean).join('\n');
}

async function loadUsage() {
  if (usageLoading) return;
  usageLoading = true;
  const button = document.querySelector('#usage-summary');
  button.setAttribute('aria-busy', 'true');
  try {
    renderUsage(await api('/api/kimi/usage'));
  } catch (error) {
    document.querySelector('#usage-5h').textContent = '5 ч: —';
    document.querySelector('#usage-month').textContent = 'Месяц: —';
    document.querySelector('#usage-5h-reset').textContent = 'Сброс 5 ч: —';
    button.classList.add('offline');
    button.title = `Лимиты недоступны: ${error.message}. Нажмите, чтобы повторить.`;
  } finally {
    usageLoading = false;
    button.removeAttribute('aria-busy');
  }
}

function renderAgentContext(card) {
  const node = document.querySelector('#agent-context');
  const sessionId = card?.execution?.sessionId;
  node.hidden = !sessionId;
  if (!sessionId) return;

  const used = Math.max(0, Number(currentContext?.used) || 0);
  const modelName = card.execution?.model || DEFAULT_MODEL;
  const model = availableModels.find(item => item.model === modelName);
  const limit = Math.max(0, Number(currentContext?.limit) || Number(model?.max_context_size) || 0);
  const percent = limit ? used / limit * 100 : null;
  node.textContent = limit
    ? `Контекст: ${used.toLocaleString('ru')} / ${limit.toLocaleString('ru')} · ${formatPercent(percent)}`
    : `Контекст: ${used.toLocaleString('ru')} токенов`;
  node.title = limit
    ? `Входной контекст последнего вызова модели ${modelName}. Доступно примерно ${Math.max(0, limit - used).toLocaleString('ru')} токенов.`
    : `Входной контекст последнего вызова модели ${modelName}.`;
  node.className = `context-badge ${percent >= 95 ? 'critical' : percent >= 80 ? 'warning' : ''}`;
}

async function loadModels(card) {
  const projectId = activeProjectId;
  const select = document.querySelector('#model-select');
  select.disabled = true;
  select.replaceChildren(element('option', '', 'Загрузка моделей…'));
  try {
    const data = await api('/api/kimi/models');
    if (projectId !== activeProjectId || activeCardId !== card.id) return;
    const selected = card.execution?.model || DEFAULT_MODEL;
    availableModels = (data.items || []).filter(model => model.model);
    select.replaceChildren();
    availableModels.forEach(model => {
      const label = model.display_name || model.model;
      const option = element('option', '', model.model === DEFAULT_MODEL ? `${label} (по умолчанию)` : label);
      option.value = model.model;
      option.title = `${model.model} · контекст ${Number(model.max_context_size || 0).toLocaleString('ru')}`;
      select.append(option);
    });
    if (selected && ![...select.options].some(option => option.value === selected)) {
      const option = element('option', '', `${selected} (недоступна)`);
      option.value = selected;
      select.append(option);
    }
    select.value = selected;
    if (activeCardId === card.id) renderAgentContext(card);
  } catch (error) {
    if (projectId !== activeProjectId || activeCardId !== card.id) return;
    select.replaceChildren(element('option', '', 'K3.1 Pro (по умолчанию)'));
    select.firstChild.value = DEFAULT_MODEL;
    showToast(`Не удалось загрузить модели: ${error.message}`);
  } finally {
    select.disabled = false;
  }
}

async function loadSkills(card) {
  const projectId = activeProjectId;
  try {
    const data = await api(`/api/cards/${encodeURIComponent(card.id)}/skills`);
    if (projectId !== activeProjectId || activeCardId !== card.id) return;
    availableSkills = (data.skills || []).filter(skill => !skill.scopes?.length || skill.scopes.includes('web'));
  } catch (error) {
    if (projectId === activeProjectId && activeCardId === card.id) showToast(`Не удалось загрузить Skills: ${error.message}`);
  }
}

function renderProjectSkills(items) {
  const container = document.querySelector('#skills-list');
  container.replaceChildren();
  if (!items.length) {
    container.append(element('div', 'empty', 'В проекте пока нет Skills'));
    return;
  }
  items.forEach(skill => {
    const item = element('article', 'skill-item');
    const header = element('div', 'skill-item-header');
    header.append(
      element('span', 'skill-item-name', skill.name),
      element('span', 'badge', skill.directory),
      element('span', 'muted', skill.kind === 'file' ? 'Файл' : 'Каталог'),
    );
    item.append(header);
    if (skill.description) item.append(element('p', 'skill-item-description', skill.description));
    item.append(element('div', 'skill-item-path', skill.path));
    container.append(item);
  });
}

function renderProjectMcp(items) {
  const container = document.querySelector('#mcp-list');
  container.replaceChildren();
  if (!items.length) {
    container.append(element('div', 'empty', 'В проекте пока нет MCP-серверов'));
    return;
  }
  items.forEach(server => {
    const item = element('article', 'skill-item');
    const header = element('div', 'skill-item-header');
    header.append(
      element('span', 'skill-item-name', server.name),
      element('span', 'badge', server.transport),
      element('span', `execution-badge ${server.enabled ? 'completed' : ''}`, server.enabled ? 'Включён' : 'Выключен'),
    );
    item.append(header);
    item.append(element('p', 'skill-item-description', server.target));
    item.append(element('div', 'skill-item-path', server.path));
    const actions = element('div', 'mcp-item-actions');
    const enabledLabel = element('label', 'mcp-enabled');
    const enabled = document.createElement('input');
    enabled.type = 'checkbox';
    enabled.checked = server.enabled;
    enabled.addEventListener('change', () => updateMcpServer({ action: 'toggle', name: server.name, enabled: enabled.checked }));
    enabledLabel.append(enabled, document.createTextNode('Использовать в новых сессиях'));
    const remove = element('button', 'button compact danger delete-mcp', 'Удалить');
    remove.type = 'button';
    remove.addEventListener('click', () => {
      if (window.confirm(`Удалить MCP-сервер «${server.name}» из конфигурации проекта?`)) {
        updateMcpServer({ action: 'delete', name: server.name });
      }
    });
    actions.append(enabledLabel, remove);
    const test = element('button', 'button compact', 'Проверить');
    test.type = 'button';
    test.addEventListener('click', () => testMcpServer(server, test, item));
    actions.insertBefore(test, remove);
    item.append(actions);
    container.append(item);
  });
}

async function testMcpServer(server, button, item) {
  button.disabled = true;
  button.textContent = 'Проверка…';
  item.querySelector('.mcp-test-result')?.remove();
  const output = element('pre', 'mcp-test-result', 'Подключение к MCP…');
  item.append(output);
  try {
    const result = await api('/api/project/mcp/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: server.name }),
    });
    output.textContent = result.output || (result.success ? 'Подключено' : 'Не удалось подключиться');
    output.classList.add(result.success ? 'success' : 'failed');
  } catch (error) {
    output.textContent = error.message;
    output.classList.add('failed');
  } finally {
    button.disabled = false;
    button.textContent = 'Проверить';
  }
}

async function updateMcpServer(payload) {
  const errorNode = document.querySelector('#mcp-add-error');
  errorNode.textContent = '';
  try {
    const result = await api('/api/project/mcp', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    renderProjectMcp(result.items || []);
    showToast(`MCP «${result.name}» сохранён`);
  } catch (error) {
    errorNode.textContent = error.message;
  }
}

async function loadProjectMcp() {
  const container = document.querySelector('#mcp-list');
  container.replaceChildren(element('div', 'loading', 'Загрузка MCP…'));
  try {
    const data = await api('/api/project/mcp');
    renderProjectMcp(data.items || []);
  } catch (error) {
    container.replaceChildren(element('div', 'empty', error.message));
  }
}

function updateMcpFormFields() {
  const transport = document.querySelector('#mcp-transport').value;
  document.querySelector('#mcp-args-field').hidden = transport !== 'stdio';
  document.querySelector('#mcp-token-field').hidden = transport === 'stdio';
}

function closeMcpManager() {
  document.querySelector('#mcp-dialog').close();
}

async function loadProjectSkills() {
  const container = document.querySelector('#skills-list');
  container.replaceChildren(element('div', 'loading', 'Загрузка Skills…'));
  try {
    const data = await api('/api/project/skills');
    renderProjectSkills(data.items || []);
  } catch (error) {
    container.replaceChildren(element('div', 'empty', error.message));
  }
}

function closeSkillsManager() {
  document.querySelector('#skills-dialog').close();
}

function hideCommandPalette() {
  document.querySelector('#command-palette').hidden = true;
  currentSuggestions = [];
}

function renderCommandPalette() {
  const palette = document.querySelector('#command-palette');
  palette.replaceChildren();
  if (!currentSuggestions.length) {
    palette.append(element('div', 'command-palette-empty', 'Нет подходящих команд или Skills'));
    return;
  }
  currentSuggestions.forEach((suggestion, index) => {
    const button = element('button', `command-suggestion ${index === suggestionIndex ? 'active' : ''}`);
    button.type = 'button';
    button.setAttribute('role', 'option');
    button.setAttribute('aria-selected', index === suggestionIndex ? 'true' : 'false');
    button.append(
      element('span', 'command-suggestion-name', suggestion.name.trimEnd()),
      element('span', 'command-suggestion-description', suggestion.description || ''),
      element('span', 'command-suggestion-source', suggestion.source),
    );
    button.addEventListener('mousedown', event => {
      event.preventDefault();
      selectCommandSuggestion(index);
    });
    palette.append(button);
  });
}

function updateCommandPalette() {
  const input = document.querySelector('#prompt-text');
  const beforeCaret = input.value.slice(0, input.selectionStart);
  const trigger = beforeCaret.match(/(^|\s)\/([^\s]*)$/);
  if (!trigger) {
    hideCommandPalette();
    return;
  }
  const query = trigger[2].toLocaleLowerCase('ru');
  const skills = availableSkills.map(skill => ({
    name: `/skill:${skill.name}`,
    description: skill.description,
    source: skill.name.includes(':') ? 'plugin' : skill.source,
    skill,
  }));
  currentSuggestions = [...skills, ...commandCatalog].filter(item =>
    `${item.name} ${item.description} ${item.source}`.toLocaleLowerCase('ru').includes(query),
  ).slice(0, 60);
  suggestionIndex = Math.min(suggestionIndex, Math.max(currentSuggestions.length - 1, 0));
  document.querySelector('#command-palette').hidden = false;
  renderCommandPalette();
}

function selectCommandSuggestion(index) {
  const suggestion = currentSuggestions[index];
  if (!suggestion) return;
  const input = document.querySelector('#prompt-text');
  const beforeCaret = input.value.slice(0, input.selectionStart);
  const trigger = beforeCaret.match(/(^|\s)\/([^\s]*)$/);
  if (!trigger) return;
  const start = input.selectionStart - trigger[2].length - 1;
  input.setRangeText(`${suggestion.name.trimEnd()} `, start, input.selectionStart, 'end');
  if (suggestion.skill) {
    selectedSkills = selectedSkills.filter(item => item.name !== suggestion.skill.name);
    selectedSkills.push({ name: suggestion.skill.name, path: suggestion.skill.path });
  }
  hideCommandPalette();
  input.focus();
}

function extractSkillRequest(text) {
  let promptText = text;
  const skills = [];
  selectedSkills.forEach(selected => {
    const token = `/skill:${selected.name}`.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const pattern = new RegExp(`(^|\\n)[\\t ]*${token}(?:[\\t ]+([^\\n]*))?(?=\\n|$)`);
    const match = promptText.match(pattern);
    if (!match) return;
    skills.push({ name: selected.name, path: selected.path, args: match[2] || '' });
    promptText = promptText.replace(pattern, (_, newline) => newline).trim();
  });
  return { text: promptText, skills };
}

cardForm.addEventListener('submit', async event => {
  event.preventDefault();
  const title = document.querySelector('#card-title').value.trim();
  if (!title) {
    document.querySelector('#form-error').textContent = 'Введите название карточки.';
    return;
  }
  const isNew = !editingId;
  const existing = editingId ? cardById(editingId) : null;
  const fields = {
    kind: document.querySelector('#editor-kind').value,
    title,
    column: document.querySelector('#card-column').value,
    epicId: document.querySelector('#editor-kind').value === 'task' ? document.querySelector('#card-epic').value || null : null,
    groupId: editingGroupId,
    workspace: document.querySelector('#card-workspace').value.trim(),
    period: document.querySelector('#card-period').value.trim(),
    sessions: Number(document.querySelector('#card-sessions').value) || 0,
    summary: document.querySelector('#card-summary').value.trim(),
    sessionsRef: document.querySelector('#card-refs').value.trim(),
    acceptanceCriteria: document.querySelector('#card-acceptance').value.split('\n').map(item => item.trim()).filter(Boolean),
  };
  if (existing) Object.assign(existing, fields);
  else {
    const target = state.cards.map(item => item.column).lastIndexOf(fields.column);
    state.cards.splice(target >= 0 ? target + 1 : state.cards.length, 0, fields);
  }
  closeEditor();
  render();
  try {
    const saved = await persist();
    const card = isNew ? saved.cards[saved.cards.length - 1] : saved.cards.find(item => item.id === fields.id);
    const created = isNew
      ? saved.cards.find(item => item.title === fields.title && item.kind === fields.kind && item.epicId === fields.epicId)
      : existing;
    if (created && isNew) {
      const shouldPlan = created.kind === 'task'
        && created.summary?.trim()
        && created.acceptanceCriteria?.length > 0;
      if (created.kind === 'epic' || created.epicId || shouldPlan) await openAgent(created.id);
      if (shouldPlan) await sendPrompt(buildPlanningPrompt(created), [], { planMode: true, model: DEFAULT_MODEL });
    }
  } catch (error) {
    document.querySelector('#form-error').textContent = error.message;
  }
});

document.querySelector('#delete-card').addEventListener('click', async () => {
  if (!editingId) return;
  const card = cardById(editingId);
  const children = state.cards.filter(item => item.epicId === editingId);
  const suffix = children.length ? ` Дочерние задачи станут самостоятельными, их сессии сохранятся.` : '';
  if (!window.confirm(`Удалить карточку «${card.title}»?${suffix} Связанная сессия Kimi Code не будет удалена.`)) return;
  children.forEach(child => { child.epicId = null; });
  if (activeCardId === editingId) {
    if (routeCardId()) showRootRoute();
    activeCardId = null;
    window.name = `kanban-tab-${kanbanTabId}`;
    currentSession = null;
    currentInteraction = null;
    if (agentDialog.open) agentDialog.close();
  }
  state.cards = state.cards.filter(item => item.id !== editingId);
  closeEditor();
  render();
  try {
    await persist();
  } catch {
    await load();
  }
});

function setAgentError(message) {
  const error = document.querySelector('#agent-error');
  error.textContent = message || '';
  error.hidden = !message;
}

async function ensureSession(cardId) {
  const projectId = activeProjectId;
  const result = await api(`/api/cards/${encodeURIComponent(cardId)}/session`, { method: 'POST' });
  if (projectId !== activeProjectId || activeCardId !== cardId) return null;
  replaceCard(result.card);
  render();
  return result.card;
}

async function openAgent(cardId, updateRoute = true) {
  const projectId = activeProjectId;
  if (updateRoute && routeCardId() !== cardId) {
    window.history.pushState(null, '', `#/projects/${encodeURIComponent(activeProjectId)}/cards/${encodeURIComponent(cardId)}`);
  }
  activeCardId = cardId;
  window.name = notificationWindowName(activeProjectId, cardId);
  loadNotifications();
  selectedFiles = [];
  availableSkills = [];
  selectedSkills = [];
  hideCommandPalette();
  currentSession = null;
  currentInteraction = null;
  currentContext = { used: 0 };
  compactingCardId = null;
  interactionRenderKey = '';
  messagesRenderKey = '';
  resultRenderKey = '';
  conversationMessages = [];
  historyHasMore = false;
  historyBeforeOrdinal = null;
  historyLoaded = false;
  earlierMessagesLoading = false;
  messagesLoadSequence += 1;
  messagesLoading = false;
  scrollConversationToBottom = false;
  document.querySelector('#prompt-text').value = '';
  document.querySelector('#prompt-files').value = '';
  const messagesContainer = document.querySelector('#messages');
  messagesContainer.replaceChildren(element('div', 'messages-empty', 'Загрузка диалога…'));
  delete messagesContainer.dataset.cardId;
  document.querySelector('#session-attachments').replaceChildren();
  renderInteraction(null, null);
  renderSelectedFiles();
  setAgentError('');
  showConversation();
  const card = cardById(cardId);
  renderAgentShell(card);
  loadModels(card);
  loadSkills(card);
  if (!agentDialog.open) agentDialog.showModal();
  try {
    const sessionCard = await ensureSession(cardId);
    if (!sessionCard || projectId !== activeProjectId || activeCardId !== cardId) return;
    await loadMessages();
  } catch (error) {
    if (projectId !== activeProjectId || activeCardId !== cardId) return;
    setAgentError(error.message);
    document.querySelector('#messages').replaceChildren(element('div', 'messages-empty', 'Сессия не создана. Проверьте Kimi Code и рабочую директорию.'));
  }
}

function renderAgentShell(card) {
  if (!card) return;
  document.querySelector('#agent-id').textContent = card.id;
  document.querySelector('#agent-kind').textContent = card.kind === 'epic' ? 'Эпик' : 'Задача';
  document.querySelector('#agent-kind').className = `badge ${card.kind}`;
  document.querySelector('#agent-title').textContent = card.title;
  const parent = card.epicId ? cardById(card.epicId) : null;
  document.querySelector('#agent-epic').textContent = parent ? `Эпик: ${parent.id} — ${parent.title}` : (card.workspace || 'Рабочая директория по умолчанию');
  document.querySelector('#agent-add-task').hidden = card.kind !== 'epic';
  document.querySelector('#agent-collect').hidden = card.kind !== 'epic';
  document.querySelector('#agent-sync').hidden = !card.epicId;
  document.querySelector('#agent-recreate').hidden = !card.epicId;
  document.querySelector('#send-result-to-epic').hidden = !card.epicId;
  if (!permissionModeSaving) {
    document.querySelector('#permission-mode').value = card.execution?.permissionMode || 'yolo';
  }
  renderExecution(card);
  renderAgentContext(card);
}

function renderExecution(card) {
  const status = card.execution?.status || 'not_started';
  const badge = document.querySelector('#agent-status');
  badge.textContent = executionLabels[status] || status;
  badge.className = `execution-badge ${status}`;
  document.querySelector('#send-prompt').textContent = ['running', 'attention'].includes(status) ? 'Добавить в очередь' : 'Отправить';
  document.querySelector('#agent-stop').hidden = !['running', 'attention'].includes(status);
  document.querySelector('#agent-sync').disabled = ['running', 'attention'].includes(status);
  document.querySelector('#agent-recreate').disabled = ['running', 'attention'].includes(status);
  const compactButton = document.querySelector('#agent-compact');
  const compacting = compactingCardId === card.id;
  compactButton.textContent = compacting ? 'Сжатие…' : 'Сжать контекст';
  compactButton.disabled = compacting || !card.execution?.sessionId || ['running', 'attention'].includes(status);
  const acceptanceButton = document.querySelector('#agent-acceptance');
  const acceptanceStage = card.execution?.acceptanceStage || '';
  acceptanceButton.textContent = acceptanceStage === 'planning' && status === 'completed'
    ? 'Выполнить приёмку'
    : acceptanceStage === 'running' && status === 'completed' ? 'Повторить приёмку' : 'Приёмка';
  acceptanceButton.disabled = !card.acceptanceCriteria?.length || ['running', 'attention'].includes(status);
  acceptanceButton.title = card.acceptanceCriteria?.length
    ? 'Сначала план приёмки, после согласования — проверки по плану'
    : 'Сначала добавьте критерии приёмки в карточку';
  renderExecutionError(card);
}

function renderExecutionError(card) {
  const panel = document.querySelector('#execution-error');
  const execution = card.execution || {};
  const details = execution.errorDetails || {};
  const message = execution.error || details.message || '';
  panel.replaceChildren();
  if (execution.status !== 'failed' && !message) {
    panel.hidden = true;
    return;
  }
  panel.hidden = false;
  const isQuota = details.status_code === 429 || /usage limit|quota|лимит/i.test(message);
  panel.append(element('h3', '', isQuota ? 'Лимит использования Kimi исчерпан' : 'Выполнение завершилось с ошибкой'));
  if (message) panel.append(element('p', '', message));
  panel.append(element('p', 'execution-error-hint', isQuota
    ? 'Дождитесь сброса лимита, измените тариф или выберите другую доступную модель. Затем повторите запрос либо продолжите работу в том же диалоге.'
    : 'Проверьте детали ошибки. Можно повторить последний запрос или продолжить работу с сохранённым контекстом.'));

  const meta = element('div', 'execution-error-meta');
  [
    details.code && `Код: ${details.code}`,
    details.status_code && `HTTP: ${details.status_code}`,
    details.name && `Тип: ${details.name}`,
    execution.model && `Модель: ${execution.model}`,
    details.request_id && `Request ID: ${details.request_id}`,
    execution.failedAt && `Время: ${formatDateTime(execution.failedAt)}`,
  ].filter(Boolean).forEach(value => meta.append(element('span', '', value)));
  if (meta.childNodes.length) panel.append(meta);

  const actions = element('div', 'execution-error-actions');
  const retry = element('button', 'button compact primary error-recovery', 'Повторить последний запрос');
  retry.type = 'button';
  retry.disabled = !execution.lastPrompt;
  retry.title = execution.lastPrompt ? execution.lastPrompt : 'Последний запрос не найден';
  retry.addEventListener('click', () => sendPrompt(execution.lastPrompt, []));
  const resume = element('button', 'button compact error-recovery', 'Продолжить с места остановки');
  resume.type = 'button';
  resume.addEventListener('click', () => sendPrompt(
    'Продолжи работу с места остановки после ошибки. Сначала проверь, что уже сделано и какие изменения сохранены, затем выполни незавершённые шаги. Не повторяй уже завершённую работу.',
    [],
  ));
  actions.append(retry, resume);
  if (isQuota) {
    const quota = element('a', '', 'Тарифы и лимиты');
    quota.href = 'https://www.kimi.com/settings/subscription?tab=quota';
    quota.target = '_blank';
    quota.rel = 'noopener noreferrer';
    actions.append(quota);
  }
  panel.append(actions);

  const technical = document.createElement('details');
  technical.append(element('summary', '', 'Технические детали'));
  technical.append(element('pre', '', JSON.stringify({
    ...details,
    model: execution.model || undefined,
    failedAt: execution.failedAt || undefined,
  }, null, 2)));
  panel.append(technical);
}

function mergeMessages(...groups) {
  const merged = new Map();
  groups.flat().forEach(message => {
    const key = message.id || JSON.stringify([message.created_at, message.role, message.content]);
    merged.set(key, message);
  });
  return [...merged.values()];
}

async function loadMessages() {
  if (!activeCardId || messagesLoading || earlierMessagesLoading) return;
  const projectId = activeProjectId;
  const cardId = activeCardId;
  const loadSequence = ++messagesLoadSequence;
  messagesLoading = true;
  try {
    const data = await api(`/api/cards/${encodeURIComponent(cardId)}/messages`);
    if (loadSequence !== messagesLoadSequence || projectId !== activeProjectId || cardId !== activeCardId) return;
    replaceCard(data.card);
    currentSession = data.session;
    currentInteraction = data.interaction;
    currentContext = data.context || { used: 0 };
    if (historyLoaded) {
      conversationMessages = mergeMessages(
        conversationMessages.filter(message => message.status !== 'queued'),
        data.messages,
      );
    } else {
      conversationMessages = mergeMessages(
        data.messages,
        conversationMessages.filter(message => message.status === 'sending'),
      );
      historyHasMore = Boolean(data.hasMore);
      historyBeforeOrdinal = data.nextBeforeOrdinal;
    }
    renderAgentShell(data.card);
    renderMessages(conversationMessages, data.card);
    renderAttachments(data.card);
    renderResult(data.card);
    renderInteraction(data.interaction, data.session);
    render();
  } catch (error) {
    if (loadSequence === messagesLoadSequence && projectId === activeProjectId && cardId === activeCardId) setAgentError(error.message);
  } finally {
    if (loadSequence === messagesLoadSequence) messagesLoading = false;
  }
}

async function loadEarlierMessages() {
  if (!activeCardId || !historyHasMore || historyBeforeOrdinal === null || messagesLoading || earlierMessagesLoading) return;
  const projectId = activeProjectId;
  const cardId = activeCardId;
  const container = document.querySelector('#messages');
  const previousScrollHeight = container.scrollHeight;
  const previousScrollTop = container.scrollTop;
  earlierMessagesLoading = true;
  renderMessages(conversationMessages, cardById(cardId));
  try {
    const data = await api(`/api/cards/${encodeURIComponent(cardId)}/messages?page_size=100&before_ordinal=${encodeURIComponent(historyBeforeOrdinal)}`);
    if (projectId !== activeProjectId || cardId !== activeCardId) return;
    historyLoaded = true;
    conversationMessages = mergeMessages(data.messages, conversationMessages);
    historyHasMore = Boolean(data.hasMore);
    historyBeforeOrdinal = data.nextBeforeOrdinal;
    setAgentError('');
  } catch (error) {
    if (projectId === activeProjectId && cardId === activeCardId) setAgentError(error.message);
  } finally {
    earlierMessagesLoading = false;
    if (projectId === activeProjectId && cardId === activeCardId) {
      renderMessages(conversationMessages, cardById(cardId));
      requestAnimationFrame(() => {
        container.scrollTop = previousScrollTop + container.scrollHeight - previousScrollHeight;
      });
    }
  }
}

function contentText(content) {
  if (typeof content === 'string') return content;
  if (!Array.isArray(content)) return '';
  return content.filter(part => part?.type === 'text' && part.text).map(part => part.text).join('\n').trim();
}

function appendDocumentFileLinks(container, text, card) {
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
  const textNodes = [];
  while (walker.nextNode()) textNodes.push(walker.currentNode);
  textNodes.forEach(node => {
    if (node.parentElement.closest('a, .plantuml')) return;
    const value = node.textContent;
    const pattern = /[A-Za-z]:[\\/][^\r\n<>"']+?\.(?:md|puml)\b/gi;
    if (!pattern.test(value)) return;
    pattern.lastIndex = 0;
    const fragment = document.createDocumentFragment();
    let cursor = 0;
    for (const match of value.matchAll(pattern)) {
      if (match.index > cursor) fragment.append(document.createTextNode(value.slice(cursor, match.index)));
      const path = match[0];
      const link = element('a', 'markdown-file-link', path);
      link.href = '#';
      const isPlantUml = path.toLowerCase().endsWith('.puml');
      link.title = isPlantUml ? 'Открыть в редакторе PlantUML' : 'Открыть в редакторе Markdown';
      link.addEventListener('click', event => {
        event.preventDefault();
        if (isPlantUml) openPlantUmlFile(path, card.workspace);
        else openDocument(path, card.workspace);
      });
      fragment.append(link);
      cursor = match.index + path.length;
    }
    if (cursor < value.length) fragment.append(document.createTextNode(value.slice(cursor)));
    node.replaceWith(fragment);
  });
}

function createMessageArticle(message, card) {
  const roleNames = { user: 'Вы', assistant: 'Kimi Code', tool: 'Инструмент', system: 'Система' };
  const queued = message.status === 'queued';
  const sending = message.status === 'sending';
  const article = element('article', `message ${message.role || 'system'}${queued ? ' queued' : ''}${sending ? ' sending' : ''}`);
  article.append(element('div', 'message-role', `${roleNames[message.role] || message.role || 'Сообщение'} · ${formatDateTime(message.created_at)}`));
  if (sending) article.append(element('div', 'message-send-status', 'Отправка сообщения…'));
  if (queued) {
    article.append(element('div', 'message-queue-status', `Ожидает выполнения · № ${message.queue_position || 1} в очереди. Агент возьмёт сообщение в работу после текущего запроса.`));
  }
  const text = contentText(message.content);
  if (text) {
    article.append(renderMarkdown(element('div', 'message-content'), text));
    appendDocumentFileLinks(article, text, card);
  }
  if (Array.isArray(message.content)) {
    message.content.forEach(part => {
      if (!part || part.type === 'text') return;
      if (['file', 'image', 'video'].includes(part.type)) {
        const fileId = part.file_id || part.source?.file_id;
        const attachment = card.attachments.find(item => item.fileId === fileId);
        if (attachment) {
          const link = element('a', 'message-attachment', `Вложение: ${attachment.name}`);
          link.href = apiUrl(`/api/cards/${encodeURIComponent(card.id)}/attachments/${encodeURIComponent(fileId)}`);
          link.target = '_blank';
          article.append(link);
        } else {
          article.append(element('div', 'message-attachment', `Вложение: ${part.name || fileId || part.type}`));
        }
      } else if (part.type === 'tool_use') {
        article.append(element('div', 'message-content', `Инструмент: ${part.name || part.tool_name || 'вызов'}\n${JSON.stringify(part.input || {}, null, 2)}`));
      } else if (part.type === 'tool_result') {
        const value = typeof part.content === 'string' ? part.content : JSON.stringify(part.content || '', null, 2);
        article.append(element('div', 'message-content', value.slice(0, 10000)));
      }
    });
  }
  if (!text && !article.querySelector('.message-content, .message-attachment')) {
    article.append(element('div', 'message-content', 'Событие без текстового содержимого'));
  }
  return article;
}

function renderMessages(messages, card) {
  const container = document.querySelector('#messages');
  const renderKey = JSON.stringify({ messages, historyHasMore, earlierMessagesLoading });
  if (renderKey === messagesRenderKey) return;
  messagesRenderKey = renderKey;
  const wasAtBottom = container.scrollHeight - container.scrollTop - container.clientHeight < 100;
  const previousArticles = new Map();
  if (container.dataset.cardId === card.id) {
    container.querySelectorAll(':scope > .message').forEach(article => {
      previousArticles.set(article.dataset.messageKey, article);
    });
  }
  container.replaceChildren();
  if (historyHasMore || earlierMessagesLoading) {
    const earlier = element('button', 'history-button', earlierMessagesLoading ? 'Загрузка предыдущих сообщений…' : 'Загрузить более ранние сообщения');
    earlier.type = 'button';
    earlier.disabled = earlierMessagesLoading;
    earlier.addEventListener('click', loadEarlierMessages);
    container.append(earlier);
  }
  if (!messages.length) {
    container.append(element('div', 'messages-empty', card.kind === 'epic'
      ? 'Сформируйте общий контекст эпика. Вложения и история попадут в новые fork-задачи.'
      : 'Отправьте задание агенту. Диалог сохранится и будет связан с этой карточкой.'));
    return;
  }
  [...messages].sort((a, b) => {
    const aPending = ['queued', 'sending'].includes(a.status);
    const bPending = ['queued', 'sending'].includes(b.status);
    if (aPending !== bPending) return aPending ? 1 : -1;
    return String(a.created_at).localeCompare(String(b.created_at));
  }).forEach((message, index) => {
    const messageKey = String(message.id || `message-${index}`);
    const messageRenderKey = JSON.stringify(message);
    let article = previousArticles.get(messageKey);
    if (!article || article.kanbanRenderKey !== messageRenderKey) {
      article = createMessageArticle(message, card);
      article.dataset.messageKey = messageKey;
      article.kanbanRenderKey = messageRenderKey;
    }
    container.append(article);
  });
  container.dataset.cardId = card.id;
  if (wasAtBottom || scrollConversationToBottom) {
    scrollConversationToBottom = false;
    requestAnimationFrame(() => { container.scrollTop = container.scrollHeight; });
  }
}

function renderAttachments(card) {
  const container = document.querySelector('#session-attachments');
  container.replaceChildren();
  card.attachments.forEach(item => {
    const link = element('a', 'attachment-link', item.name || item.fileId);
    link.href = apiUrl(`/api/cards/${encodeURIComponent(card.id)}/attachments/${encodeURIComponent(item.fileId)}`);
    link.target = '_blank';
    link.title = `${item.mediaType || 'файл'} · ${item.size || 0} байт`;
    container.append(link);
  });
}

function renderResult(card) {
  const execution = card.execution || {};
  const summaryText = execution.resultSummary || 'Финальный ответ появится здесь после завершения работы агента.';
  if (summaryText !== resultRenderKey) {
    renderMarkdown(document.querySelector('#result-summary'), summaryText);
    appendDocumentFileLinks(document.querySelector('#result-summary'), summaryText, card);
    resultRenderKey = summaryText;
  }
  document.querySelector('#result-meta').textContent = [
    `Статус: ${executionLabels[execution.status] || execution.status}`,
    execution.acceptanceStage ? `Этап приёмки: ${execution.acceptanceStage}` : '',
    execution.sessionId ? `Сессия: ${execution.sessionId}` : '',
    execution.startedAt ? `Запуск: ${formatDateTime(execution.startedAt)}` : '',
    execution.completedAt ? `Завершение: ${formatDateTime(execution.completedAt)}` : '',
    execution.error ? `Ошибка: ${execution.error}` : '',
  ].filter(Boolean).join('\n');
  document.querySelector('#accept-result').disabled = !execution.resultSummary;
  document.querySelector('#rework-result').disabled = ['running', 'attention'].includes(execution.status);
  document.querySelector('#send-result-to-epic').disabled = !execution.resultSummary;
}

function renderInteraction(interaction, session) {
  const container = document.querySelector('#interaction');
  const renderKey = JSON.stringify({ interaction, pending: session?.pending_interaction });
  if (renderKey === interactionRenderKey) return;
  interactionRenderKey = renderKey;
  container.replaceChildren();
  if (!interaction && session?.pending_interaction && session.pending_interaction !== 'none') {
    container.hidden = false;
    container.append(element('h3', '', 'Агент ожидает подтверждения или ответа'));
    container.append(element('p', '', 'Детали запроса появятся после получения WebSocket-события. Обновление происходит автоматически.'));
    return;
  }
  if (!interaction) {
    container.hidden = true;
    return;
  }
  container.hidden = false;
  const request = interaction.request || interaction;
  const kind = interaction.kind || request.kind || session?.pending_interaction || 'approval';
  container.append(element('h3', '', kind === 'question' ? 'Агент задал вопрос' : 'Требуется подтверждение действия'));
  const requestText = request.title || request.description || request.question || request.tool_name || '';
  if (requestText) container.append(element('p', '', requestText));
  if (kind !== 'question') {
    container.append(element('pre', '', JSON.stringify(request, null, 2)));
  }

  if (kind === 'question') {
    const answers = [];
    (request.questions || []).forEach(question => {
      const id = question.id || question.question_id;
      const field = element('section', 'question-block');
      if (question.header) field.append(element('div', 'question-header', question.header));
      field.append(element('p', 'question-text', question.text || question.question || question.title || id));
      if (question.body) field.append(element('p', 'muted', question.body));
      const options = question.options || [];
      const multiple = Boolean(question.multi_select || question.multiple || String(question.kind).includes('multi'));
      const allowOther = Boolean(question.allow_other);
      const groupName = `question-${interaction.interaction_id || interaction.id}-${id}`;
      const optionInputs = [];
      const optionList = element('div', 'question-options');
      options.forEach((option, optionIndex) => {
        const value = option.id || option.option_id || option.label;
        const label = element('label', 'question-option');
        const input = element('input');
        input.type = multiple ? 'checkbox' : 'radio';
        input.name = groupName;
        input.value = value;
        input.checked = !multiple && optionIndex === 0;
        const content = element('span', 'question-option-content');
        content.append(element('strong', '', option.label || option.text || option.name || value));
        if (option.description) content.append(element('span', 'question-option-description', option.description));
        label.append(input, content);
        optionList.append(label);
        optionInputs.push(input);
      });
      let otherInput = null;
      let otherText = null;
      if (allowOther) {
        const label = element('label', 'question-option');
        otherInput = element('input');
        otherInput.type = multiple ? 'checkbox' : 'radio';
        otherInput.name = groupName;
        otherInput.value = '__other__';
        const content = element('span', 'question-option-content');
        content.append(element('strong', '', question.other_label || 'Другой ответ'));
        if (question.other_description) content.append(element('span', 'question-option-description', question.other_description));
        label.append(otherInput, content);
        optionList.append(label);
        optionInputs.push(otherInput);
        otherText = element('input', 'question-other-input');
        otherText.type = 'text';
        otherText.placeholder = 'Введите свой ответ';
        otherText.disabled = true;
        optionList.append(otherText);
        optionInputs.forEach(input => input.addEventListener('change', () => {
          otherText.disabled = !otherInput.checked;
          if (otherInput.checked) otherText.focus();
        }));
      }
      if (!options.length && !allowOther) {
        otherText = element('input', 'question-other-input');
        otherText.type = 'text';
        otherText.placeholder = 'Введите ответ';
        optionList.append(otherText);
      }
      field.append(optionList);
      container.append(field);
      answers.push({ id, inputs: optionInputs, otherText, multiple, hasOptions: options.length > 0, allowOther });
    });
    const actions = element('div', 'interaction-actions');
    const answer = element('button', 'button primary', 'Отправить ответ');
    answer.type = 'button';
    answer.addEventListener('click', () => {
      const payload = {};
      for (const item of answers) {
        const selected = item.inputs.filter(input => input.checked);
        const optionIds = selected.filter(input => input.value !== '__other__').map(input => input.value);
        const otherSelected = selected.some(input => input.value === '__other__');
        const otherText = item.otherText?.value.trim() || '';
        if (!item.hasOptions && !item.allowOther) {
          if (!otherText) {
            setAgentError('Введите ответ на вопрос или нажмите «Пропустить».');
            return;
          }
          payload[item.id] = { kind: 'other', text: otherText };
        } else if (item.multiple) {
          if (!optionIds.length && !otherSelected) {
            setAgentError('Выберите хотя бы один вариант или нажмите «Пропустить».');
            return;
          }
          if (otherSelected && !otherText) {
            setAgentError('Введите свой вариант ответа.');
            return;
          }
          payload[item.id] = optionIds.length && otherSelected
            ? { kind: 'multi_with_other', option_ids: optionIds, other_text: otherText }
            : optionIds.length ? { kind: 'multi', option_ids: optionIds } : { kind: 'other', text: otherText };
        } else if (otherSelected) {
          if (!otherText) {
            setAgentError('Введите свой вариант ответа.');
            return;
          }
          payload[item.id] = { kind: 'other', text: otherText };
        } else {
          payload[item.id] = { kind: 'single', option_id: optionIds[0] };
        }
      }
      setAgentError('');
      respondInteraction(interaction, { kind: 'question', answers: payload, method: 'click' });
    });
    const dismiss = element('button', 'button', 'Пропустить');
    dismiss.type = 'button';
    dismiss.addEventListener('click', () => respondInteraction(interaction, { kind: 'question', dismissed: true }));
    actions.append(answer, dismiss);
    container.append(actions);
  } else {
    const actions = element('div', 'interaction-actions');
    [
      ['approved', 'Разрешить', 'button primary'],
      ['rejected', 'Отклонить', 'button'],
      ['cancelled', 'Отменить действие', 'button danger'],
    ].forEach(([decision, label, className]) => {
      const button = element('button', className, label);
      button.type = 'button';
      button.addEventListener('click', () => respondInteraction(interaction, { kind: 'approval', decision }));
      actions.append(button);
    });
    container.append(actions);
  }
}

async function respondInteraction(interaction, payload) {
  const id = interaction.interaction_id || interaction.id;
  try {
    await api(`/api/cards/${encodeURIComponent(activeCardId)}/interactions/${encodeURIComponent(id)}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    currentInteraction = null;
    interactionRenderKey = '';
    await loadMessages();
  } catch (error) {
    setAgentError(error.message);
  }
}

function showConversation() {
  document.querySelector('#conversation-panel').hidden = false;
  document.querySelector('#result-panel').hidden = true;
  document.querySelector('#show-dialog').classList.add('active');
  document.querySelector('#show-result').classList.remove('active');
}

function showResult() {
  const card = cardById(activeCardId);
  if (card) renderResult(card);
  document.querySelector('#conversation-panel').hidden = true;
  document.querySelector('#result-panel').hidden = false;
  document.querySelector('#show-dialog').classList.remove('active');
  document.querySelector('#show-result').classList.add('active');
}

function closeAgent(updateRoute = true, reload = true) {
  if (updateRoute && routeCardId()) showRootRoute();
  activeCardId = null;
  window.name = `kanban-tab-${kanbanTabId}`;
  currentSession = null;
  currentInteraction = null;
  if (agentDialog.open) agentDialog.close();
  if (reload) load().catch(() => {});
}

function renderSelectedFiles() {
  const container = document.querySelector('#selected-files');
  container.querySelectorAll('img').forEach(image => URL.revokeObjectURL(image.src));
  container.replaceChildren();
  selectedFiles.forEach((file, index) => {
    const chip = element('span', 'file-chip');
    if (file.type.startsWith('image/')) {
      const preview = element('img', 'file-chip-preview');
      preview.src = URL.createObjectURL(file);
      preview.alt = '';
      chip.append(preview);
    }
    chip.append(element('span', '', `${file.name} · ${Math.ceil(file.size / 1024)} КБ`));
    const remove = element('button', '', '×');
    remove.type = 'button';
    remove.title = 'Удалить вложение';
    remove.setAttribute('aria-label', `Удалить вложение ${file.name}`);
    remove.addEventListener('click', () => {
      selectedFiles.splice(index, 1);
      renderSelectedFiles();
    });
    chip.append(remove);
    container.append(chip);
  });
}

function buildPlanningPrompt(card) {
  return [
    'Составь план реализации этой задачи. Работай только в режиме планирования: изучи проект и существующий код, но не вноси изменения. Представь план на согласование и не переходи к реализации без моего подтверждения.',
    '',
    `Задача: ${card.title}`,
    '',
    'Описание:',
    card.summary,
    '',
    'Критерии приёмки:',
    ...card.acceptanceCriteria.map((criterion, index) => `${index + 1}. ${criterion}`),
  ].join('\n');
}

function buildTaskStatusPrompt(card) {
  return [
    `Проверь текущий статус ${card.kind === 'epic' ? 'эпика' : 'задачи'} «${card.title}».`,
    'Сопоставь исходный план, критерии приёмки, историю диалога и фактические изменения. Дай:',
    '1. Что уже реализовано и проверено.',
    '2. Что осталось сделать, с указанием конкретных следующих шагов.',
    '3. Какие есть блокеры, риски и невыполненные проверки.',
    '4. Какое действие рекомендуется выполнить следующим.',
    'Работай только в режиме планирования и ничего не изменяй.',
  ].join('\n');
}

function buildAcceptancePlanPrompt(card) {
  return [
    `Составь план приёмки задачи «${card.title}» по критериям ниже.`,
    'Сначала изучи критерии, текущее состояние реализации и доступные способы проверки. Не запускай проверки и не меняй код.',
    'В плане укажи среду, тестовые данные, сценарии и команды для каждого критерия, ожидаемые результаты и критерии остановки. Представь план на согласование и жди подтверждения.',
    '',
    'Критерии приёмки:',
    ...card.acceptanceCriteria.map((criterion, index) => `${index + 1}. ${criterion}`),
  ].join('\n');
}

function buildAcceptanceRunPrompt(card) {
  return [
    `План приёмки задачи «${card.title}» согласован. Проведи приёмку по согласованному плану.`,
    'Выполни необходимые проверки и зафиксируй доказательства по каждому критерию. Не меняй код и конфигурацию.',
    'В итоге перечисли каждый критерий с результатом «принят» или «не принят», фактическими проверками, артефактами и оставшимися проблемами.',
    '',
    'Критерии приёмки:',
    ...card.acceptanceCriteria.map((criterion, index) => `${index + 1}. ${criterion}`),
  ].join('\n');
}

async function compactContext(instruction = '', clearComposer = false) {
  const cardId = activeCardId;
  const projectId = activeProjectId;
  if (!cardId || compactingCardId) return;
  compactingCardId = cardId;
  setAgentError('');
  renderExecution(cardById(cardId));
  try {
    const result = await api(`/api/cards/${encodeURIComponent(cardId)}/compact`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ instruction }),
    });
    if (projectId !== activeProjectId || cardId !== activeCardId) return;
    replaceCard(result.card);
    if (clearComposer) {
      document.querySelector('#prompt-text').value = '';
      hideCommandPalette();
    }
    showToast('Сжатие контекста запущено');
    await loadMessages();
  } catch (error) {
    if (compactingCardId === cardId) compactingCardId = null;
    if (projectId !== activeProjectId || cardId !== activeCardId) return;
    renderExecution(cardById(cardId));
    setAgentError(error.message);
    showToast(error.message);
  }
}

async function sendPrompt(text, files = selectedFiles, options = {}) {
  const projectId = activeProjectId;
  const cardId = activeCardId;
  if (!cardId) return;
  const compactCommand = (text || '').trim().match(/^\/compact(?:\s+([\s\S]*))?$/i);
  if (compactCommand) {
    if (files.length || selectedSkills.length) {
      setAgentError('Команда /compact не поддерживает вложения и Skills');
      return;
    }
    await compactContext((compactCommand[1] || '').trim(), true);
    return;
  }
  const button = document.querySelector('#send-prompt');
  const recoveryButtons = [...document.querySelectorAll('.error-recovery')];
  const data = new FormData();
  const skillRequest = extractSkillRequest(text || '');
  if (!skillRequest.text.trim() && !files.length && !skillRequest.skills.length) {
    setAgentError('Введите запрос или прикрепите файл');
    return;
  }
  const sendSequence = ++promptSendSequence;
  const composerText = document.querySelector('#prompt-text').value;
  const restoreComposer = text === composerText;
  const previousSkills = selectedSkills;
  const optimisticId = `sending-${window.crypto.randomUUID()}`;
  const optimisticContent = [];
  if ((text || '').trim()) optimisticContent.push({ type: 'text', text: text.trim() });
  files.forEach(file => optimisticContent.push({ type: 'file', name: file.name }));
  conversationMessages = mergeMessages(conversationMessages, {
    id: optimisticId,
    role: 'user',
    content: optimisticContent,
    created_at: new Date().toISOString(),
    status: 'sending',
  });
  data.append('text', skillRequest.text);
  if (skillRequest.skills.length) data.append('skills', JSON.stringify(skillRequest.skills));
  data.append('permissionMode', document.querySelector('#permission-mode').value);
  data.append('model', options.model || document.querySelector('#model-select').value || DEFAULT_MODEL);
  if (options.planMode) data.append('planMode', 'true');
  if (options.acceptanceStage) data.append('acceptanceStage', options.acceptanceStage);
  files.forEach(file => data.append('files', file, file.name));
  document.querySelector('#prompt-text').value = '';
  selectedFiles = [];
  selectedSkills = [];
  hideCommandPalette();
  document.querySelector('#prompt-files').value = '';
  renderSelectedFiles();
  showConversation();
  scrollConversationToBottom = true;
  renderMessages(conversationMessages, cardById(cardId));
  button.disabled = true;
  button.textContent = 'Отправка…';
  recoveryButtons.forEach(item => { item.disabled = true; });
  setAgentError('');
  try {
    const result = await api(`/api/cards/${encodeURIComponent(cardId)}/prompt`, { method: 'POST', body: data });
    if (projectId !== activeProjectId || cardId !== activeCardId) return;
    replaceCard(result.card);
    conversationMessages = conversationMessages.filter(message => message.id !== optimisticId);
    if (result.prompt) {
      const queued = result.prompt.status === 'queued';
      conversationMessages = mergeMessages(conversationMessages, {
        id: result.prompt.user_message_id || result.prompt.prompt_id,
        role: 'user',
        content: result.prompt.content || [],
        created_at: result.prompt.created_at || new Date().toISOString(),
        status: queued ? 'queued' : undefined,
        queue_position: queued ? conversationMessages.filter(message => message.status === 'queued' && message.id !== (result.prompt.user_message_id || result.prompt.prompt_id)).length + 1 : undefined,
      });
    }
    scrollConversationToBottom = true;
    renderMessages(conversationMessages, cardById(cardId));
    if (result.prompt?.status === 'queued') showToast('Сообщение добавлено в очередь');
    else showToast('Сообщение отправлено');
    loadMessages();
  } catch (error) {
    if (projectId !== activeProjectId || cardId !== activeCardId) return;
    conversationMessages = conversationMessages.filter(message => message.id !== optimisticId);
    if (restoreComposer && !document.querySelector('#prompt-text').value.trim()) {
      document.querySelector('#prompt-text').value = composerText;
    }
    if (!selectedFiles.length && files.length) selectedFiles = files;
    if (!selectedSkills.length && previousSkills.length) selectedSkills = previousSkills;
    renderSelectedFiles();
    renderMessages(conversationMessages, cardById(cardId));
    setAgentError(error.message);
  } finally {
    if (sendSequence === promptSendSequence) {
      button.disabled = false;
      const card = cardById(activeCardId);
      if (card) renderExecution(card);
      recoveryButtons.forEach(item => { item.disabled = false; });
    }
  }
}

promptForm.addEventListener('submit', event => {
  event.preventDefault();
  sendPrompt(document.querySelector('#prompt-text').value);
});

async function cardAction(action, confirmation) {
  const id = activeCardId;
  if (!id) return;
  if (confirmation && !window.confirm(confirmation)) return;
  setAgentError('');
  try {
    const result = await api(`/api/cards/${encodeURIComponent(id)}/${action}`, { method: 'POST' });
    if (result.card) replaceCard(result.card);
    await loadMessages();
  } catch (error) {
    setAgentError(error.message);
    showToast(error.message);
  }
}

document.querySelector('#agent-stop').addEventListener('click', () => cardAction('abort', 'Остановить текущее выполнение агента?'));
document.querySelector('#agent-sync').addEventListener('click', () => cardAction('sync'));
document.querySelector('#agent-collect').addEventListener('click', () => cardAction('collect', 'Отправить результаты дочерних задач в диалог эпика и запустить сбор итога?'));
document.querySelector('#agent-recreate').addEventListener('click', () => cardAction('recreate', 'Создать новый fork из актуального контекста эпика? Текущая сессия будет сохранена в истории карточки.'));
document.querySelector('#agent-add-task').addEventListener('click', () => {
  const epic = cardById(activeCardId);
  if (epic) openEditor(null, { epicId: epic.id, workspace: epic.workspace, column: 'Черновик' });
});
document.querySelector('#agent-edit').addEventListener('click', () => {
  if (activeCardId) openEditor(activeCardId);
});
document.querySelector('#agent-copy-link').addEventListener('click', async () => {
  if (!activeCardId) return;
  const link = cardLink(activeCardId);
  try {
    await navigator.clipboard.writeText(link);
    showToast('Ссылка на карточку скопирована');
  } catch {
    setAgentError(`Не удалось скопировать автоматически. Ссылка: ${link}`);
  }
});
document.querySelector('#agent-plan').addEventListener('click', () => {
  const card = cardById(activeCardId);
  if (card) sendPrompt(buildTaskStatusPrompt(card), [], { planMode: true });
});
document.querySelector('#agent-compact').addEventListener('click', () => compactContext());
document.querySelector('#agent-acceptance').addEventListener('click', () => {
  const card = cardById(activeCardId);
  if (!card?.acceptanceCriteria?.length) return;
  const stage = card.execution?.acceptanceStage;
  const status = card.execution?.status;
  if (['planning', 'running'].includes(stage) && status === 'completed') {
    sendPrompt(buildAcceptanceRunPrompt(card), [], { acceptanceStage: 'running' });
  } else {
    sendPrompt(buildAcceptancePlanPrompt(card), [], { planMode: true, acceptanceStage: 'planning' });
  }
});
document.querySelector('#show-dialog').addEventListener('click', showConversation);
document.querySelector('#show-result').addEventListener('click', showResult);
document.querySelector('#close-agent').addEventListener('click', closeAgent);
agentDialog.addEventListener('cancel', event => { event.preventDefault(); closeAgent(); });

document.querySelector('#accept-result').addEventListener('click', async () => {
  const card = cardById(activeCardId);
  if (!card) return;
  card.column = 'Готово';
  card.execution.status = 'completed';
  render();
  await persist().catch(() => {});
  renderResult(card);
});

document.querySelector('#rework-result').addEventListener('click', async () => {
  const card = cardById(activeCardId);
  if (!card) return;
  card.column = 'Выполняется';
  render();
  await persist().catch(() => {});
  showConversation();
  document.querySelector('#prompt-text').focus();
});

document.querySelector('#send-result-to-epic').addEventListener('click', async () => {
  const card = cardById(activeCardId);
  if (!card?.epicId) return;
  if (!window.confirm('Передать результаты задач эпика в родительский диалог и запустить сбор итога?')) return;
  try {
    await api(`/api/cards/${encodeURIComponent(card.epicId)}/collect`, { method: 'POST' });
    showToast('Результаты переданы в эпик');
  } catch (error) {
    setAgentError(error.message);
  }
});

document.querySelector('#prompt-files').addEventListener('change', event => {
  selectedFiles.push(...event.target.files);
  event.target.value = '';
  renderSelectedFiles();
});
document.querySelector('#prompt-text').addEventListener('paste', event => {
  const images = [...(event.clipboardData?.files || [])].filter(file => file.type.startsWith('image/'));
  if (!images.length) return;
  event.preventDefault();
  selectedFiles.push(...images);
  renderSelectedFiles();
});
document.querySelector('#prompt-text').addEventListener('input', () => {
  suggestionIndex = 0;
  updateCommandPalette();
});
document.querySelector('#prompt-text').addEventListener('keydown', event => {
  const palette = document.querySelector('#command-palette');
  if (!palette.hidden && event.key === 'Escape') {
    event.preventDefault();
    hideCommandPalette();
    return;
  }
  if (!palette.hidden && currentSuggestions.length && ['ArrowDown', 'ArrowUp'].includes(event.key)) {
    event.preventDefault();
    suggestionIndex = (suggestionIndex + (event.key === 'ArrowDown' ? 1 : -1) + currentSuggestions.length) % currentSuggestions.length;
    renderCommandPalette();
    palette.children[suggestionIndex]?.scrollIntoView({ block: 'nearest' });
    return;
  }
  if (!palette.hidden && currentSuggestions.length && event.key === 'Enter') {
    event.preventDefault();
    selectCommandSuggestion(suggestionIndex);
    return;
  }
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    promptForm.requestSubmit();
  }
});
document.addEventListener('click', event => {
  if (!event.target.closest('.composer')) hideCommandPalette();
});

document.querySelector('#permission-mode').addEventListener('change', async event => {
  const select = event.target;
  const cardId = activeCardId;
  if (!cardId) return;
  const permissionMode = select.value;
  const previousMode = cardById(cardId)?.execution?.permissionMode || 'yolo';
  permissionModeSaving = true;
  select.disabled = true;
  setAgentError('');
  try {
    const result = await api(`/api/cards/${encodeURIComponent(cardId)}/permission`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ permissionMode }),
    });
    replaceCard(result.card);
    if (activeCardId === cardId) showToast(`Режим «${select.selectedOptions[0].textContent}» применён к текущей сессии`);
  } catch (error) {
    if (activeCardId === cardId) select.value = previousMode;
    setAgentError(error.message);
  } finally {
    permissionModeSaving = false;
    select.disabled = false;
  }
});

document.querySelector('#board-settings').addEventListener('click', openBoardSettings);
document.querySelector('#close-board-settings').addEventListener('click', closeBoardSettings);
document.querySelector('#cancel-board-settings').addEventListener('click', closeBoardSettings);
document.querySelector('#board-settings-dialog').addEventListener('cancel', event => {
  event.preventDefault();
  closeBoardSettings();
});
document.querySelector('#add-status').addEventListener('click', () => {
  const input = document.querySelector('#new-status-name');
  const name = input.value.trim();
  if (!name) return settingsError('Введите название статуса');
  if (state.columns.some(column => column.toLocaleLowerCase('ru') === name.toLocaleLowerCase('ru'))) {
    return settingsError('Такой статус уже существует');
  }
  input.value = '';
  saveBoardSettings(() => {
    state.columns.push(name);
    activeColumn = name;
  }, 'Статус добавлен');
});
function addGroupFromSettings() {
  const input = document.querySelector('#new-group-name');
  const name = input.value.trim();
  if (!name) return settingsError('Введите название группы');
  if (state.groups.some(group => group.name.toLocaleLowerCase('ru') === name.toLocaleLowerCase('ru'))) {
    return settingsError('Такая группа уже существует');
  }
  input.value = '';
  saveBoardSettings(() => {
    state.groups.push({ id: nextGroupId(), name });
  }, 'Группа добавлена');
}
document.querySelector('#add-group-settings').addEventListener('click', addGroupFromSettings);
document.querySelector('#add-group').addEventListener('click', () => {
  openBoardSettings();
  document.querySelector('#new-group-name').focus();
});

document.querySelector('#open-documents').addEventListener('click', () => openDocument('', projectItems.find(project => project.id === activeProjectId)?.root));
document.querySelector('#agent-document').addEventListener('click', () => {
  openDocument('', cardById(activeCardId)?.workspace);
});
document.querySelector('#browse-document').addEventListener('click', async () => {
  const dialog = document.querySelector('#document-dialog');
  const input = document.querySelector('#document-path');
  const path = await browsePath(
    input,
    'markdown',
    document.querySelector('#document-error'),
    dialog.dataset.baseDirectory,
  );
  if (path) await loadDocument(path);
});
document.querySelector('#document-open-form').addEventListener('submit', event => {
  event.preventDefault();
  const path = document.querySelector('#document-path').value.trim();
  if (path) loadDocument(path);
});
document.querySelector('#save-document').addEventListener('click', saveDocument);
function closeDocument() {
  document.querySelector('#document-dialog').close();
}
document.querySelector('#close-document').addEventListener('click', closeDocument);
document.querySelector('#cancel-document').addEventListener('click', closeDocument);
document.querySelector('#document-dialog').addEventListener('cancel', event => {
  event.preventDefault();
  closeDocument();
});
document.querySelector('#browse-plantuml-file').addEventListener('click', async () => {
  const dialog = document.querySelector('#plantuml-file-dialog');
  const input = document.querySelector('#plantuml-file-path');
  const path = await browsePath(
    input,
    'plantuml',
    document.querySelector('#plantuml-file-error'),
    dialog.dataset.baseDirectory,
  );
  if (path) await loadPlantUmlFile(path);
});
document.querySelector('#plantuml-file-open-form').addEventListener('submit', event => {
  event.preventDefault();
  const path = document.querySelector('#plantuml-file-path').value.trim();
  if (path) loadPlantUmlFile(path);
});
document.querySelector('#plantuml-file-source').addEventListener('input', schedulePlantUmlFilePreview);
document.querySelector('#save-plantuml-file').addEventListener('click', savePlantUmlFile);
document.querySelector('#close-plantuml-file').addEventListener('click', closePlantUmlFile);
document.querySelector('#cancel-plantuml-file').addEventListener('click', closePlantUmlFile);
document.querySelector('#plantuml-file-dialog').addEventListener('cancel', event => {
  event.preventDefault();
  closePlantUmlFile();
});
document.querySelector('#document-block-format').addEventListener('change', event => {
  document.querySelector('#document-editor').focus();
  document.execCommand('formatBlock', false, `<${event.target.value}>`);
});
document.querySelectorAll('[data-document-command]').forEach(button => {
  button.addEventListener('click', () => {
    const command = button.dataset.documentCommand;
    const editor = document.querySelector('#document-editor');
    editor.focus();
    if (command === 'inlineCode') {
      const selection = window.getSelection().toString();
      if (selection) document.execCommand('insertHTML', false, `<code>${escapeDocumentText(selection)}</code>`);
    } else if (command === 'insertTable') {
      document.execCommand('insertHTML', false, '<table><tbody><tr><th>Колонка 1</th><th>Колонка 2</th></tr><tr><td>Значение</td><td>Значение</td></tr></tbody></table><p><br></p>');
    } else {
      document.execCommand(command, false);
    }
  });
});
document.querySelector('#document-editor').addEventListener('paste', event => {
  event.preventDefault();
  const text = event.clipboardData.getData('text/plain');
  document.execCommand('insertText', false, text);
});

document.querySelector('#manage-mcp').addEventListener('click', () => {
  document.querySelector('#mcp-project').textContent = state?.project || '';
  document.querySelector('#mcp-add-form').reset();
  document.querySelector('#mcp-add-error').textContent = '';
  updateMcpFormFields();
  document.querySelector('#mcp-dialog').showModal();
  loadProjectMcp();
});
document.querySelector('#close-mcp').addEventListener('click', closeMcpManager);
document.querySelector('#cancel-mcp').addEventListener('click', closeMcpManager);
document.querySelector('#mcp-dialog').addEventListener('cancel', event => {
  event.preventDefault();
  closeMcpManager();
});
document.querySelector('#mcp-transport').addEventListener('change', updateMcpFormFields);
document.querySelector('#mcp-add-form').addEventListener('submit', event => {
  event.preventDefault();
  const rawArgs = document.querySelector('#mcp-args').value.trim();
  const args = (rawArgs.match(/"[^"]*"|'[^']*'|\S+/g) || []).map(value => value.replace(/^["']|["']$/g, ''));
  updateMcpServer({
    action: 'upsert',
    name: document.querySelector('#mcp-name').value.trim(),
    transport: document.querySelector('#mcp-transport').value,
    target: document.querySelector('#mcp-target').value.trim(),
    args,
    bearerTokenEnvVar: document.querySelector('#mcp-token-variable').value.trim(),
    enabled: true,
  });
});

document.querySelector('#manage-skills').addEventListener('click', () => {
  document.querySelector('#skills-project').textContent = state?.project || '';
  document.querySelector('#skill-add-error').textContent = '';
  document.querySelector('#skills-dialog').showModal();
  loadProjectSkills();
});
document.querySelector('#close-skills').addEventListener('click', closeSkillsManager);
document.querySelector('#cancel-skills').addEventListener('click', closeSkillsManager);
document.querySelector('#skills-dialog').addEventListener('cancel', event => {
  event.preventDefault();
  closeSkillsManager();
});
document.querySelector('#browse-skill-source').addEventListener('click', () => {
  browsePath(
    document.querySelector('#skill-source-path'),
    'directory',
    document.querySelector('#skill-add-error'),
  );
});
document.querySelector('#skill-add-form').addEventListener('submit', async event => {
  event.preventDefault();
  const input = document.querySelector('#skill-source-path');
  const button = event.target.querySelector('button[type="submit"]');
  const errorNode = document.querySelector('#skill-add-error');
  button.disabled = true;
  errorNode.textContent = '';
  try {
    const result = await api('/api/project/skills', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: input.value.trim() }),
    });
    input.value = '';
    renderProjectSkills(result.items || []);
    const card = cardById(activeCardId);
    if (card) loadSkills(card);
    showToast(`Skill «${result.added}» подключён к проекту`);
  } catch (error) {
    errorNode.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

document.querySelector('#browse-project-directory').addEventListener('click', () => {
  browsePath(
    document.querySelector('#project-path'),
    'directory',
    document.querySelector('#project-connect-error'),
  );
});
document.querySelector('#browse-project-file').addEventListener('click', () => {
  browsePath(
    document.querySelector('#project-path'),
    'kanban',
    document.querySelector('#project-connect-error'),
  );
});
document.querySelector('#project-select').addEventListener('change', event => switchProject(event.target.value));
document.querySelector('#connect-project').addEventListener('click', () => {
  document.querySelector('#project-form').reset();
  document.querySelector('#project-connect-form').reset();
  document.querySelector('#project-error').textContent = '';
  document.querySelector('#project-connect-error').textContent = '';
  document.querySelector('#connect-existing-project').open = false;
  setWorkspaceRows(document.querySelector('#project-workspace-list'));
  document.querySelector('#project-dialog').showModal();
  document.querySelector('#project-name').focus();
});
document.querySelector('#add-project-workspace').addEventListener('click', () => {
  appendWorkspaceRow(document.querySelector('#project-workspace-list')).focus();
});
function closeProjectDialog() {
  document.querySelector('#project-dialog').close();
}
document.querySelector('#close-project').addEventListener('click', closeProjectDialog);
document.querySelector('#cancel-project').addEventListener('click', closeProjectDialog);
document.querySelector('#project-dialog').addEventListener('cancel', event => {
  event.preventDefault();
  closeProjectDialog();
});

async function applyRegisteredProject(result, message) {
  projectItems = result.projects;
  closeProjectDialog();
  renderProjectOptions();
  await switchProject(result.project.id);
  showToast(message);
}

document.querySelector('#project-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button = event.target.querySelector('button[type="submit"]');
  const errorNode = document.querySelector('#project-error');
  button.disabled = true;
  errorNode.textContent = '';
  try {
    const workspaceFields = workspaceFormValues(document.querySelector('#project-workspace-list'));
    const result = await api('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: document.querySelector('#project-name').value.trim(),
        ...workspaceFields,
      }),
    });
    await applyRegisteredProject(result, 'Проект создан');
  } catch (error) {
    errorNode.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

document.querySelector('#project-connect-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button = event.target.querySelector('button[type="submit"]');
  const errorNode = document.querySelector('#project-connect-error');
  button.disabled = true;
  errorNode.textContent = '';
  try {
    const result = await api('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        path: document.querySelector('#project-path').value.trim(),
        name: document.querySelector('#connected-project-name').value.trim(),
      }),
    });
    await applyRegisteredProject(result, 'Проект подключён');
  } catch (error) {
    errorNode.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

function closeWorkspaceManager() {
  document.querySelector('#workspaces-dialog').close();
}
document.querySelector('#manage-workspaces').addEventListener('click', () => {
  const project = activeProject();
  if (!project) return;
  document.querySelector('#workspaces-project').textContent = project.name;
  document.querySelector('#workspaces-error').textContent = '';
  setWorkspaceRows(
    document.querySelector('#workspace-list'),
    project.workspaces?.length ? project.workspaces : [project.root],
    project.root,
  );
  document.querySelector('#workspaces-dialog').showModal();
});
document.querySelector('#add-workspace').addEventListener('click', () => {
  appendWorkspaceRow(document.querySelector('#workspace-list')).focus();
});
document.querySelector('#close-workspaces').addEventListener('click', closeWorkspaceManager);
document.querySelector('#cancel-workspaces').addEventListener('click', closeWorkspaceManager);
document.querySelector('#workspaces-dialog').addEventListener('cancel', event => {
  event.preventDefault();
  closeWorkspaceManager();
});
document.querySelector('#workspaces-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button = event.target.querySelector('button[type="submit"]');
  const errorNode = document.querySelector('#workspaces-error');
  button.disabled = true;
  errorNode.textContent = '';
  try {
    const workspaceFields = workspaceFormValues(document.querySelector('#workspace-list'));
    const result = await api('/api/project/workspaces', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(workspaceFields),
    });
    projectItems = result.projects;
    renderProjectOptions();
    closeWorkspaceManager();
    showToast('Воркспейсы сохранены');
  } catch (error) {
    errorNode.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

document.querySelector('#add-card').addEventListener('click', () => openEditor(null));
document.querySelector('#add-epic').addEventListener('click', () => openEditor(null, { kind: 'epic' }));
document.querySelector('#editor-kind').addEventListener('change', updateEpicField);
document.querySelector('#card-epic').addEventListener('change', updateEpicField);
document.querySelector('#close-editor').addEventListener('click', closeEditor);
document.querySelector('#cancel-editor').addEventListener('click', closeEditor);
editor.addEventListener('cancel', event => { event.preventDefault(); closeEditor(); });
search.addEventListener('input', render);
document.querySelector('#kimi-status').addEventListener('click', async () => {
  try {
    await api('/api/kimi/start', { method: 'POST' });
  } catch (error) {
    showToast(error.message);
  }
  await loadHealth();
  await loadUsage();
});

document.querySelector('#usage-summary').addEventListener('click', loadUsage);

window.addEventListener('focus', () => {
  loadUsage();
  if (activeCardId && agentDialog.open) loadMessages();
});

document.querySelector('#export').addEventListener('click', () => {
  if (!state) return;
  const blob = new Blob([`${JSON.stringify(state, null, 2)}\n`], { type: 'application/json;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'kanban.json';
  link.click();
  URL.revokeObjectURL(url);
});

window.addEventListener('popstate', syncCardRoute);
window.addEventListener('hashchange', syncCardRoute);

async function initialize() {
  try {
    await loadProjects();
    connectEventStream();
    await Promise.all([load(), loadHealth(), loadUsage()]);
  } catch (error) {
    loading.textContent = `Не удалось загрузить приложение: ${error.message}`;
    setSaveStatus('Ошибка загрузки', 'error');
  }
}

initializeNotifications();
initialize();
