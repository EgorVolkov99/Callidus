import { esc } from '../core/utils.js';

let monacoLoadPromise = null;
let themesRegistered = false;

function currentMonacoTheme() {
  return document.documentElement.dataset.theme === 'light' ? 'callidus-light' : 'callidus-dark';
}

function registerCallidusThemes(monaco) {
  if (themesRegistered) return;
  themesRegistered = true;

  monaco.editor.defineTheme('callidus-dark', {
    base: 'vs-dark',
    inherit: true,
    rules: [
      { token: 'string.key.json', foreground: '7CE3B4' },
      { token: 'string.value.json', foreground: 'F4D19B' },
      { token: 'number.json', foreground: '5DB5F7' },
      { token: 'keyword.json', foreground: 'FF9466', fontStyle: 'bold' },
      { token: 'delimiter', foreground: '8FA398' },
    ],
    colors: {
      'editor.background': '#101613',
      'editor.foreground': '#DAE2DD',
      'editorLineNumber.foreground': '#566A60',
      'editorLineNumber.activeForeground': '#2FD164',
      'editor.lineHighlightBackground': '#1A241F',
      'editor.selectionBackground': '#2FD16438',
      'editorCursor.foreground': '#2FD164',
      'editorWidget.background': '#18211C',
      'editorWidget.border': '#3E5348',
    },
  });

  monaco.editor.defineTheme('callidus-light', {
    base: 'vs',
    inherit: true,
    rules: [
      { token: 'string.key.json', foreground: '1D422A', fontStyle: 'bold' },
      { token: 'string.value.json', foreground: '9E3A14' },
      { token: 'number.json', foreground: '005B9E' },
      { token: 'keyword.json', foreground: 'B2528E', fontStyle: 'bold' },
    ],
    colors: {
      'editor.background': '#FAF9F6',
      'editor.foreground': '#222825',
      'editorLineNumber.foreground': '#8C9690',
      'editorLineNumber.activeForeground': '#1D422A',
      'editor.lineHighlightBackground': '#EEF1EC',
      'editor.selectionBackground': '#1D422A2A',
      'editorCursor.foreground': '#1D422A',
    },
  });
}

export function loadMonacoOffline() {
  if (window.monaco?.editor) return Promise.resolve(window.monaco);
  if (monacoLoadPromise) return monacoLoadPromise;

  monacoLoadPromise = new Promise((resolve, reject) => {
    const loaderUrl = '/static/vendor/monaco/vs/loader.js';
    const boot = () => {
      if (!window.require) { reject(new Error('AMD loader Monaco недоступен')); return; }
      window.require.config({ paths: { vs: '/static/vendor/monaco/vs' } });
      window.MonacoEnvironment = {
        getWorkerUrl() {
          const code = `self.MonacoEnvironment={baseUrl:'${location.origin}/static/vendor/monaco/'};importScripts('${location.origin}/static/vendor/monaco/vs/base/worker/workerMain.js');`;
          return URL.createObjectURL(new Blob([code], { type: 'text/javascript' }));
        },
      };
      window.require(['vs/editor/editor.main'], () => {
        if (window.monaco?.editor) {
          registerCallidusThemes(window.monaco);
          resolve(window.monaco);
        } else {
          reject(new Error('Не удалось инициализировать monaco.editor'));
        }
      }, reject);
    };

    if (window.require?.config) {
      boot();
      return;
    }
    const script = document.createElement('script');
    script.src = loaderUrl;
    script.async = true;
    script.onload = boot;
    script.onerror = () => reject(new Error('Локальный бандл Monaco не найден (запустите scripts/fetch_monaco.py)'));
    document.head.appendChild(script);
  });

  return monacoLoadPromise;
}

/**
 * Подключает прямоугольное / мультикурсорное выделение средней кнопкой мыши (как в PyCharm — А7).
 */
function attachMiddleButtonColumnSelect(editor, monaco) {
  const dom = editor.getDomNode();
  if (!dom) return () => {};

  let dragging = false;
  let anchorPos = null;

  const buildBoxSelections = (start, end) => {
    const topLine = Math.min(start.lineNumber, end.lineNumber);
    const botLine = Math.max(start.lineNumber, end.lineNumber);
    const model = editor.getModel();
    if (!model) return [];
    const sels = [];
    for (let ln = topLine; ln <= botLine; ln += 1) {
      const maxCol = model.getLineMaxColumn(ln);
      const c1 = Math.min(start.column, maxCol);
      const c2 = Math.min(end.column, maxCol);
      sels.push(new monaco.Selection(ln, c1, ln, c2));
    }
    return sels;
  };

  const onMouseDown = (e) => {
    if (e.button !== 1) return; // только колёсико мыши
    e.preventDefault();
    const target = editor.getTargetAtClientPoint(e.clientX, e.clientY);
    if (!target?.position) return;
    dragging = true;
    anchorPos = target.position;
    editor.focus();
    editor.setSelection(new monaco.Selection(anchorPos.lineNumber, anchorPos.column, anchorPos.lineNumber, anchorPos.column));
  };

  const onMouseMove = (e) => {
    if (!dragging || !anchorPos) return;
    const target = editor.getTargetAtClientPoint(e.clientX, e.clientY);
    if (!target?.position) return;
    const sels = buildBoxSelections(anchorPos, target.position);
    if (sels.length) editor.setSelections(sels);
  };

  const onMouseUp = () => {
    dragging = false;
    anchorPos = null;
  };

  const onAuxClick = (e) => {
    if (e.button === 1) e.preventDefault();
  };

  dom.addEventListener('mousedown', onMouseDown, true);
  window.addEventListener('mousemove', onMouseMove);
  window.addEventListener('mouseup', onMouseUp);
  dom.addEventListener('auxclick', onAuxClick, true);

  return () => {
    dom.removeEventListener('mousedown', onMouseDown, true);
    window.removeEventListener('mousemove', onMouseMove);
    window.removeEventListener('mouseup', onMouseUp);
    dom.removeEventListener('auxclick', onAuxClick, true);
  };
}

export async function mountMonacoJsonEditor(container, {
  initialValue = '{}',
  readOnly = false,
  onChange = null,
  onSaveShortcut = null,
}) {
  let editor = null;
  let detachMiddle = null;
  let themeObserver = null;
  let fallbackEl = null;
  let suppressChange = false;

  try {
    const monaco = await loadMonacoOffline();
    container.innerHTML = '';
    editor = monaco.editor.create(container, {
      value: initialValue,
      language: 'json',
      theme: currentMonacoTheme(),
      readOnly,
      automaticLayout: true,
      minimap: { enabled: false },
      fontSize: 13,
      fontFamily: "'IBM Plex Mono', Consolas, monospace",
      lineHeight: 20,
      tabSize: 2,
      insertSpaces: true,
      wordWrap: 'on',
      folding: true,
      bracketPairColorization: { enabled: true },
      formatOnPaste: true,
      scrollBeyondLastLine: false,
      multiCursorModifier: 'alt',
      renderWhitespace: 'selection',
      smoothScrolling: true,
    });

    detachMiddle = attachMiddleButtonColumnSelect(editor, monaco);

    editor.onDidChangeModelContent(() => {
      if (!suppressChange) onChange?.(editor.getValue());
    });

    if (onSaveShortcut) {
      editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => onSaveShortcut());
    }

    // Синхронизация темы при переключении Светлая / Тёмная
    themeObserver = new MutationObserver(() => {
      monaco.editor.setTheme(currentMonacoTheme());
    });
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  } catch (err) {
    // Graceful fallback если vendor/monaco ещё не скачан
    container.innerHTML = `
      <div class="muted" style="padding:6px 10px;font-size:11.5px;border-bottom:1px solid var(--border-subtle);">
        Monaco Editor недоступен (${esc(err.message)}). Используется резервный редактор.
      </div>
      <textarea class="textarea json-editor" style="border:none;border-radius:0;height:calc(100% - 30px);" ${readOnly ? 'readonly' : ''}>${esc(initialValue)}</textarea>`;
    fallbackEl = container.querySelector('textarea');
    fallbackEl.addEventListener('input', () => {
      if (!suppressChange) onChange?.(fallbackEl.value);
    });
  }

  return {
    isMonaco: Boolean(editor),
    getValue() {
      return editor ? editor.getValue() : (fallbackEl?.value ?? '');
    },
    setValue(text) {
      suppressChange = true;
      if (editor) {
        const pos = editor.getPosition();
        editor.setValue(text);
        if (pos) editor.setPosition(pos);
      } else if (fallbackEl) {
        fallbackEl.value = text;
      }
      suppressChange = false;
    },
    format() {
      const parsed = JSON.parse(this.getValue());
      const formatted = JSON.stringify(parsed, null, 2);
      this.setValue(formatted);
      return parsed;
    },
    openFind() {
      if (editor) editor.getAction('actions.find')?.run();
    },
    openReplace() {
      if (editor) editor.getAction('editor.action.startFindReplaceAction')?.run();
    },
    revealLine(lineNum) {
      if (!lineNum || lineNum < 1) return;
      if (editor) {
        editor.revealLineInCenter(lineNum);
        editor.setPosition({ lineNumber: lineNum, column: 1 });
        editor.focus();
      } else if (fallbackEl) {
        fallbackEl.focus();
      }
    },
    setValidationErrors(errors = []) {
      if (!editor || !window.monaco) return;
      const model = editor.getModel();
      if (!model) return;
      const markers = errors
        .filter((e) => e.line && e.line >= 1)
        .map((e) => ({
          startLineNumber: e.line,
          startColumn: 1,
          endLineNumber: e.line,
          endColumn: model.getLineMaxColumn(Math.min(e.line, model.getLineCount())),
          message: `${e.path}: ${e.message}`,
          severity: window.monaco.MarkerSeverity.Error,
        }));
      window.monaco.editor.setModelMarkers(model, 'callidus-pydantic', markers);
    },
    dispose() {
      detachMiddle?.();
      themeObserver?.disconnect();
      editor?.dispose();
    },
  };
}
