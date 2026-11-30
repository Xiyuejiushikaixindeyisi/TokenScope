// One-time export helper. Opening index.html does NOT run this file or need Node.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { chromium } = require('../../../../../../../apps/viewer/node_modules/playwright');
const prettier = require('../../../../../../../apps/viewer/node_modules/prettier');

const parent = path.dirname(__dirname);
const base = 'http://127.0.0.1:18766/baseline/index.html?review=after';
const sha = value => crypto.createHash('sha256').update(value).digest('hex');

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true,
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1050 } });
    await page.goto(base + '#/users');
    await page.locator('.r2-mean-card').waitFor();
    const models = await page.evaluate(() => window.REVIEW_DATA.models.map(m => ({
      run: m.receipt.user_run_id, name: m.receipt.common_name, model: m.receipt.model_id,
      rows: m.ranking.rows.map(r => ({
        appid: r.appid, count: Number(r.request_count), hit: r.ideal_hit_rate,
        mean: Number(r.total_prompt_tokens) / Number(r.request_count),
        prompt: Number(r.total_prompt_tokens), compute: Number(r.total_ideal_compute_tokens),
        typical: Number(r.typical_compute_tokens.numerator) / Number(r.typical_compute_tokens.denominator),
      })),
    })));
    const defaultKey = models[3].run + '|' + models[3].rows[0].appid;
    const snapshots = [];
    let shell, styles;
    for (const model of models) {
      for (const row of model.rows) {
        const key = model.run + '|' + row.appid;
        await page.goto(base + '#/users?run=' + model.run + '&appid=' + row.appid);
        await page.getByRole('button', { name: '查看请求 1', exact: true }).waitFor();
        await page.locator('.r2-mean-card').waitFor();
        const capture = await page.evaluate(({ key, models, run, row }) => {
          const user = document.querySelector('main > div').cloneNode(true);
          user.id = 'users-page'; user.dataset.key = key; user.removeAttribute('hidden');
          // Serialize live form state, otherwise the HTML would revert to first options.
          const live = document.querySelector('main > div');
          [...user.querySelectorAll('select')].forEach((select, index) => {
            const value = live.querySelectorAll('select')[index].value;
            [...select.options].forEach(option => option.toggleAttribute('selected', option.value === value));
          });
          const service = user.querySelector('[aria-label="用户模型服务"]');
          [...service.options].forEach(option => {
            if (!option.value) return;
            const parsed = JSON.parse(option.value);
            option.value = models.find(model => model.name === parsed[2]).run;
            option.toggleAttribute('selected', option.value === run);
          });
          // Serialize the approved condition deterministically. The old DOM patch
          // could append the signal before the selected fixture finished loading.
          const signal = user.querySelector('.r2-threshold');
          signal.querySelector('.r2-confirm')?.remove();
          if (row.mean > 10000 && row.hit < 0.5) {
            const button = document.createElement('button');
            button.className = 'r2-confirm';
            button.textContent = '查看低命中分析推荐';
            signal.append(button);
          }
          const clone = document.querySelector('#root').cloneNode(true);
          clone.querySelector('main').innerHTML = '<!-- STATIC_PAGES -->';
          return { user: user.outerHTML, shell: clone.outerHTML,
            styles: [...document.querySelectorAll('style')].map(s => s.textContent).join('\n') };
        }, { key, models, run: model.run, row });
        snapshots.push({ key, ...row, run: model.run, name: model.name, html: capture.user });
        if (key === defaultKey) { shell = capture.shell; styles = capture.styles; }
      }
    }
    await page.goto(base + '#/users/ranking');
    await page.locator('.r2-ranking tbody tr').nth(15).waitFor();
    const ranking = await page.evaluate(() => {
      const panel = document.querySelector('.r2-ranking').cloneNode(true);
      panel.id = 'ranking-page'; panel.hidden = true;
      panel.querySelector('[aria-label="排行排序"] option[value="mean"]').setAttribute('selected', '');
      for (const tr of panel.querySelectorAll('tbody tr')) {
        const button = tr.querySelector('.r2-open');
        tr.dataset.key = button.dataset.run + '|' + button.dataset.app;
      }
      return panel.outerHTML;
    });
    const css = fs.readFileSync(path.join(parent, 'baseline/assets/index-B33oT_dk.css'), 'utf8');
    const controller = fs.readFileSync(path.join(__dirname, 'interactions.js'), 'utf8');
    const current = snapshots.find(s => s.key === defaultKey);
    const templates = snapshots.map((s, index) => `
      <!-- Saved user view ${index + 1}: ${s.name} / ${s.appid}. Literal HTML; no rendering framework. -->
      <template data-user-view="${s.key}">${s.html}</template>`).join('\n');
    const metadata = snapshots.map(({ html, ...value }) => value);
    const raw = `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'">
  <title>TokenScope · 已确认展示方案 · 静态 HTML</title>
  <!-- 1. Existing V4.1/B08 CSS, unchanged rules; readable formatting only. -->
  <style id="v41-styles">${css}</style>
  <!-- 2. Approved R2 incremental styling. No new product layout. -->
  <style id="r2-styles">${styles}</style>
  <!-- 3. Reference toolbar is outside the product canvas. -->
  <style>
    [hidden] { display: none !important; }
    .reference-toolbar { box-sizing:border-box; min-height:54px; display:flex; align-items:center; gap:10px; padding:8px 16px; border-bottom:1px solid #dce3ee; background:white; font:12px "Segoe UI","Microsoft YaHei",sans-serif; color:#233750; }
    .reference-toolbar button { font:inherit; padding:7px 11px; border:1px solid #d5deea; border-radius:5px; background:white; color:#28456f; cursor:pointer; }
    .reference-toolbar button[aria-pressed="true"] { background:#3468e8; color:white; border-color:#3468e8; }
    .reference-toolbar small { color:#6a7b90; margin-left:auto; }
    @media(max-width:760px) { .reference-toolbar { flex-wrap:wrap; gap:5px; } .reference-toolbar strong,.reference-toolbar small { width:100%; margin:0; } }
  </style>
</head>
<body>
  <!-- Development reference: main screens and all SVG charts below are real HTML.
       Single file. No React, iframe, fetch, API, CDN, server, or build step required.
       Synthetic B08 fixtures only. The toolbar is not a product requirement. -->
  <div class="reference-toolbar" aria-label="静态参考工具栏">
    <strong>已确认方案 · 静态 HTML</strong>
    <button data-view="users" aria-pressed="true">用户监控</button>
    <button data-view="ranking" aria-pressed="false">搜索与排行</button>
    <button id="threshold-example">长低提示样例</button>
    <small>独立文件 · 合成数据 · 仅展示参考</small>
  </div>
  <!-- 4. Product shell. Keep original navigation, six cards, P90 and distribution panels. -->
  ${shell.replace('<!-- STATIC_PAGES -->', `
    <!-- 4a. User monitoring; third card is the approved average input replacement. -->
    ${current.html}
    <!-- 4b. Global completed-service ranking; all 16 rows are literal HTML. -->
    ${ranking}`)}
  <!-- 5. Dialog structure; content is populated only for local demonstrations. -->
  <dialog id="demo-dialog" class="v2-dialog" aria-labelledby="demo-dialog-title">
    <div class="panel-head"><h2 id="demo-dialog-title"></h2><button data-close-dialog aria-label="关闭弹窗">关闭</button></div>
    <div id="demo-dialog-content" class="v2-pad"></div>
  </dialog>
  <!-- 6. Pre-rendered fixture views. Switching a service copies its saved HTML. -->
  ${templates}
  <!-- 7. Small fixture index for searching/sorting. Not a backend contract. -->
  <script id="fixture-index" type="application/json">${JSON.stringify(metadata).replace(/</g, '\\u003c')}</script>
  <!-- 8. Readable, framework-free demo interactions. No network or persistent writes. -->
  <script>${controller}</script>
</body>
</html>`;
    const html = await prettier.format(raw, { parser: 'html', printWidth: 110, htmlWhitespaceSensitivity: 'css' });
    fs.writeFileSync(path.join(__dirname, 'index.html'), html);
    fs.writeFileSync(path.join(__dirname, 'export-manifest.json'), JSON.stringify({
      source: 'Approved R2 DOM + original B08 CSS; export is a delivery-format change only',
      viewCount: snapshots.length, defaultKey, bytes: Buffer.byteLength(html), sha256: sha(html),
      originalCssSha256: sha(css),
      sourceFiles: Object.fromEntries(['index.html', 'increment.js', 'replay.js', 'replay-data.js'].map(file => [file, sha(fs.readFileSync(path.join(parent, file)))])),
    }, null, 2));
    console.log(JSON.stringify({ file: 'static-html/index.html', views: snapshots.length, bytes: Buffer.byteLength(html) }));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
