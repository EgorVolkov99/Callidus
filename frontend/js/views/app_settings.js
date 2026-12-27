import { esc } from '../core/utils.js';
import { api } from '../core/api/index.js';
import { renderDataTable } from '../components/data_table.js';

export async function viewAppSettings(root) {
  const cfg = await api.getAppSettings();
  root.innerHTML = `
    <div class="page-head">
      <div>
        <div class="micro-tag">КОНФИГУРАЦИЯ СЕРВЕРА И ХРАНИЛИЩА</div>
        <h1 class="page-title">Настройки программы</h1>
        <p class="page-sub">Системные параметры Callidus PDM</p>
      </div>
    </div>
    <div id="settingsHost"></div>`;

  const rows = [
    { k: 'Версия приложения', v: `${cfg.app_name} v${cfg.app_version}` },
    { k: 'Адрес сервера', v: `http://${cfg.host}:${cfg.port}` },
    { k: 'Перезапуск WINWORD.EXE (COM)', v: `каждые ${cfg.com_restart_every} документов` },
    { k: 'Очистка очереди при старте/стопе', v: cfg.clear_queue_on_lifecycle ? 'Включена' : 'Выключена' },
    { k: 'База данных SQLite (WAL)', v: cfg.db_path },
    { k: 'Хранилище версий (Vault)', v: cfg.vault_dir },
    { k: 'Каталог шаблонов', v: cfg.templates_dir },
  ];

  renderDataTable(root.querySelector('#settingsHost'), {
    rows,
    columns: [
      { label: 'Параметр', cls: 'muted', render: (r) => esc(r.k) },
      { label: 'Значение', cls: 'mono', render: (r) => esc(r.v) },
    ],
  });
}
