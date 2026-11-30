// This source is also inlined verbatim (then formatted) into index.html.
// Only fixture navigation, DOM filtering, and local confirmation are implemented.
(() => {
  'use strict';
  const rows = JSON.parse(document.getElementById('fixture-index').textContent);
  const byKey = new Map(rows.map(row => [row.key, row]));
  const views = new Map([...document.querySelectorAll('template[data-user-view]')]
    .map(template => [template.dataset.userView, template]));
  const ranking = document.getElementById('ranking-page');
  const tableBody = ranking.querySelector('tbody');
  const tableRows = [...tableBody.rows];
  const dialog = document.getElementById('demo-dialog');
  const submitted = new Set();
  const $ = selector => document.querySelector(selector);
  const field = label => ranking.querySelector(`[aria-label="${label}"]`);
  const fmt = number => Number(number).toLocaleString('zh-CN', { maximumFractionDigits: 2 });
  const escape = text => String(text).replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[char]));
  let activeKey = $('#users-page').dataset.key;
  let bounds = [];

  // These functions switch saved HTML, not live application routes or API results.
  function showView(view) {
    if (location.hash.startsWith('#/kv/')) return;
    document.getElementById('kv-workbench').hidden = true;
    document.querySelector('.crumb span').textContent = '用户工作台';
    document.title = 'TokenScope V5 R2 · 最终整合 HTML DEMO';
    const isRanking = view === 'ranking';
    $('#users-page').hidden = isRanking;
    ranking.hidden = !isRanking;
    $('.crumb strong').textContent = isRanking ? '搜索与排行' : '用户监控';
    document.querySelectorAll('.nav-item').forEach(link => {
      const active = link.getAttribute('href') === (isRanking ? '#/users/ranking' : '#/users');
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
    document.querySelectorAll('[data-view]').forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.view === view));
    });
  }

  function openUser(key) {
    if (!views.has(key)) return;
    activeKey = key;
    $('#users-page').replaceWith(views.get(key).content.firstElementChild.cloneNode(true));
    showView('users');
    location.hash = '#/users';
  }

  function showDialog(title, html) {
    $('#demo-dialog-title').textContent = title;
    $('#demo-dialog-content').innerHTML = html;
    if (!dialog.open) dialog.showModal();
  }

  function unchangedControl() {
    showDialog('V4.1 原有操作', '<p>此控件保留原有位置与样式，正式功能沿用 V4.1。本静态文件仅演示本轮新增展示，不运行任务、修改配置或导出业务数据。</p>');
  }

  function confirmAnalysis(example = false) {
    const row = byKey.get(activeKey);
    const signal = example
      ? '独立交互示例：平均输入18,600 Token、理想命中32.4%。未替换页面中的B08合成数据。'
      : `当前合成结果：平均输入${fmt(row.mean)} Token、理想命中${(row.hit * 100).toFixed(2)}%。`;
    showDialog('确认低命中分析 · 提示交互样例', `
      <p class="notice">${signal}</p>
      <p>严格满足平均输入 &gt;10,000 Token 且理想命中率 &lt;50% 时显示推荐；由用户确认提交。</p>
      <p>确认对象：${escape(row.appid)} × ${escape(row.name)}<br>确认范围：当前固定结果。</p>
      <div class="actions"><button data-close-dialog>取消</button>
      <button class="primary" data-confirm-analysis>${submitted.has(activeKey) ? '查看已有演示任务' : '确认提交（演示）'}</button></div>`);
  }

  // Filter and sort existing static table rows; no asynchronous data loading.
  function drawRanking() {
    const sortMap = { mean: 'mean', request_count: 'count', ideal_hit_rate: 'hit',
      total_ideal_compute_tokens: 'compute', typical_ideal_compute_tokens: 'typical' };
    const property = sortMap[field('排行排序').value];
    const sign = field('排行顺序').value === 'asc' ? 1 : -1;
    const search = field('搜索APPID').value;
    const service = field('排行模型服务').value;
    let count = 0;
    tableRows.sort((a, b) => sign * (byKey.get(a.dataset.key)[property] - byKey.get(b.dataset.key)[property]));
    tableRows.forEach(tr => {
      const row = byKey.get(tr.dataset.key);
      const matches = row.appid.includes(search) && (!service || row.run === service)
        && bounds.every(bound => bound.side === '下限' ? row[bound.key] >= bound.value : row[bound.key] <= bound.value);
      tr.hidden = !matches;
      if (matches) count++;
      tableBody.append(tr);
    });
    ranking.querySelector('.v2-pagination span').textContent = `${count} 个匹配 · 每页20条 · 第1页`;
    ranking.querySelector('details summary').textContent = `数值条件 · ${bounds.length}个边界生效`;
    let empty = ranking.querySelector('.empty-demo');
    if (!empty) { empty = document.createElement('p'); empty.className = 'empty-demo muted v2-pad';
      empty.textContent = '没有匹配的已完成对象，请调整搜索或筛选条件。'; ranking.querySelector('.table-wrap').after(empty); }
    empty.hidden = count !== 0;
  }

  function applyBounds() {
    const next = [];
    for (const [label, key] of [['平均输入长度', 'mean'], ['请求数', 'count'], ['理想命中率', 'hit'],
      ['理想重算Token总量', 'compute'], ['典型重算长度', 'typical']]) {
      for (const side of ['下限', '上限']) {
        const input = field(label + side), raw = input.value.trim();
        input.setCustomValidity('');
        if (!raw) continue;
        const value = Number(raw);
        if (!Number.isFinite(value) || value < 0 || (key === 'hit' && value > 100)) {
          input.setCustomValidity(key === 'hit' ? '请输入0–100之间的数值' : '请输入非负数值');
          input.reportValidity(); return;
        }
        next.push({ key, side, value: key === 'hit' ? value / 100 : value });
      }
    }
    bounds = next;
    drawRanking();
  }

  document.addEventListener('click', event => {
    if (event.target.closest('#kv-workbench,#modal,#toast')) return;
    if (event.target.closest('a[href^="#/kv/"]')) return;
    const button = event.target.closest('button');
    const link = event.target.closest('a');
    if (button) {
      event.preventDefault();
      if (button.hasAttribute('data-close-dialog')) return dialog.close();
      if (button.dataset.view) { location.hash = button.dataset.view === 'ranking' ? '#/users/ranking' : '#/users'; return showView(button.dataset.view); }
      if (button.id === 'threshold-example') return confirmAnalysis(true);
      if (button.matches('.r2-confirm')) return confirmAnalysis();
      if (button.hasAttribute('data-confirm-analysis')) {
        submitted.add(activeKey);
        return showDialog('演示任务', '<p class="notice">演示任务已记录，重复确认复用同一演示任务。仅当前页面内存有效，未调用后端。</p>');
      }
      if (button.matches('.r2-open')) return openUser(button.dataset.run + '|' + button.dataset.app);
      if (button.matches('.r2-history')) {
        const row = byKey.get(button.closest('tr').dataset.key);
        return showDialog('当前服务的已完成结果', `<p>${escape(row.appid)} × ${escape(row.name)}</p><p>固定来源：${escape(row.run)}</p><p>本地B08合成样例仅保存一份完成结果。正式产品保留各对象历史，查看不会重新分析。</p>`);
      }
      if (ranking.contains(button)) {
        if (button.textContent === '应用条件') return applyBounds();
        if (button.textContent === '清空数值条件') {
          bounds = []; ranking.querySelectorAll('.v2-ranges input').forEach(input => { input.value = ''; input.setCustomValidity(''); });
          return drawRanking();
        }
        if (button.textContent === '刷新排行') return drawRanking();
      }
      return unchangedControl();
    }
    if (link) {
      const href = link.getAttribute('href');
      if (href === '#main') return;
      event.preventDefault();
      if (href === '#/users' || href === '#/users/ranking') {
        location.hash = href; return showView(href.endsWith('ranking') ? 'ranking' : 'users');
      }
      return showDialog('原有页面保持', '<p>MA集群监控与异常分析（含L4/L5）沿用V4.1，本次整合稿包含已确认的用户监控／搜索排行和升级后的 KV R2 三页；本入口继续沿用 V4.1 页面，不在 V5 重设计。MA分窗属于内部数据处理，固定prompt是个人操作材料，两者不新增产品界面。</p>');
    }
    if (event.target.closest('svg [role="button"]')) unchangedControl();
  });

  document.addEventListener('change', event => {
    if (event.target.closest('#kv-workbench,#modal')) return;
    const label = event.target.getAttribute('aria-label');
    if (label === '用户模型服务' && event.target.value) {
      return openUser(event.target.value + '|' + byKey.get(activeKey).appid);
    }
    if (label === '用户APPID') return openUser(byKey.get(activeKey).run + '|' + event.target.value);
    if (['排行模型服务', '排行排序', '排行顺序'].includes(label)) return drawRanking();
    // Unchanged V4.1 graph/settings controls are frozen in this reference.
    if (event.target.tagName === 'SELECT') {
      const original = event.target.querySelector('option[selected]');
      event.target.value = original ? original.value : event.target.options[0].value;
      unchangedControl();
    }
  });
  field('搜索APPID').addEventListener('input', drawRanking);
  document.addEventListener('submit', event => { event.preventDefault(); unchangedControl(); });
  window.addEventListener('hashchange', () => showView(location.hash.startsWith('#/users/ranking') ? 'ranking' : 'users'));
  showView(location.hash.startsWith('#/users/ranking') ? 'ranking' : 'users');
})();
