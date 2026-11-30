const fs = require('node:fs'), path = require('node:path'), os = require('node:os'), assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');

function resolvePlaywright() {
  const candidates = [
    path.resolve(__dirname, '../../../../apps/viewer/node_modules/playwright'),
    'playwright',
    'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright',
  ];
  for (const c of candidates) {
    try { return require(c); } catch (_) {}
  }
  throw new Error('Playwright not found');
}

function resolveExecutable() {
  const home = os.homedir();
  const candidates = [
    process.env.CHROME_PATH,
    path.join(home, '.cache/puppeteer/chrome/linux-146.0.7680.153/chrome-linux64/chrome'),
    path.join(home, '.cache/puppeteer/chrome-headless-shell/linux-146.0.7680.153/chrome-headless-shell-linux64/chrome-headless-shell'),
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
  ].filter(Boolean);
  for (const p of candidates) {
    if (fs.existsSync(p)) return p;
  }
  // Search puppeteer chrome cache dynamically
  const pupChrome = path.join(home, '.cache/puppeteer/chrome');
  if (fs.existsSync(pupChrome)) {
    for (const ver of fs.readdirSync(pupChrome)) {
      const bin = path.join(pupChrome, ver, 'chrome-linux64/chrome');
      if (fs.existsSync(bin)) return bin;
    }
  }
  return undefined;
}

const { chromium } = resolvePlaywright();
const out = path.join(__dirname, 'qa');
fs.mkdirSync(out, { recursive: true });
const checks = [], errors = [], requests = [];
const check = (name, value) => { assert.ok(value, name); checks.push(name); };

(async () => {
  const execPath = resolveExecutable();
  console.log('Using Chrome:', execPath || 'playwright-default');
  const browser = await chromium.launch({ executablePath: execPath, headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1500, height: 1000 } });
    const p = await context.newPage();
    p.setDefaultTimeout(7000);
    p.on('pageerror', e => { errors.push(e.message); console.log('PAGE ERROR', e.message); });
    p.on('request', r => requests.push(r.url()));

    const url = pathToFileURL(path.join(__dirname, 'index.html')).href;
    await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 15000 });
    console.log('Loaded:', await p.title());

    // 1. Monitoring & Ranking regression checks
    check('default six approved metric cards', await p.locator('#users-page .metric-grid .metric').count() === 6);
    check('three approved distributions', await p.locator('#users-page .chart-grid .chart svg').count() === 3);
    check('no iframe or external assets', await p.locator('iframe,script[src],link[rel="stylesheet"],script[type="module"]').count() === 0);
    await p.screenshot({ path: path.join(out, '01-users.png'), fullPage: true });

    await p.locator('aside a[href="#/users/ranking"]').click();
    const visibleRows = p.locator('#ranking-page tbody tr:visible');
    check('all 16 completed model-service/appid groups', await visibleRows.count() === 16);
    await p.getByLabel('排行顺序', { exact: true }).selectOption('asc');
    const means = await visibleRows.evaluateAll(rows => rows.map(r => Number(r.cells[4].textContent.replace(/[^\d.]/g, ''))));
    check('mean numeric ascending sort', means.every((v, i) => !i || v >= means[i - 1]));
    await p.getByLabel('搜索APPID', { exact: true }).fill('synthetic.v41.a');
    check('cross-service appid search', await visibleRows.count() === 8);
    await p.getByLabel('搜索APPID', { exact: true }).fill('');
    await p.locator('#ranking-page details summary').click();
    await p.getByLabel('平均输入长度下限', { exact: true }).fill('10000');
    await p.getByRole('button', { name: '应用条件', exact: true }).click();
    check('numeric mean range', await visibleRows.count() === 2);
    await visibleRows.first().locator('.r2-open').click();
    check('rank links to selected user', await p.locator('#users-page').isVisible());
    await p.locator('.r2-confirm').click();
    check('confirmation required', await p.locator('[data-confirm-analysis]').isVisible());
    await p.locator('[data-confirm-analysis]').click();
    check('demo confirmation remains local', (await p.locator('#demo-dialog').innerText()).includes('未调用后端'));
    await p.getByLabel('关闭弹窗').click();
    await p.locator('.r2-confirm').click();
    check('repeat confirmation reuses task', (await p.locator('[data-confirm-analysis]').innerText()).includes('查看已有'));
    await p.getByLabel('关闭弹窗').click();
    await p.locator('aside a[href="#/users/ranking"]').click();
    await p.getByRole('button', { name: '清空数值条件', exact: true }).click();
    await p.locator('#ranking-page details summary').click();
    await p.screenshot({ path: path.join(out, '02-ranking.png'), fullPage: true });

    // 2. KV Data Analysis (2h window, onboarding, tooltips, APPID profile + drilldown, C2C ref)
    await p.locator('aside a[href="#/kv/data"]').click();
    await p.locator('#kv-workbench').waitFor({ state: 'visible' });
    check('KV route hides monitoring', !await p.locator('#users-page').isVisible() && !await p.locator('#ranking-page').isVisible());
    await p.locator('#chart-reuse svg').waitFor();
    check('two CDF charts rendered', await p.locator('#page-data .kv-plot svg').count() === 2);
    check('full 2h window displayed', (await p.locator('#kv-workbench .kv-window').innerText()).includes('10:00:00 — 2026/11/24 12:00:00'));
    check('7,200 requests 2h total', (await p.locator('#page-data .kv-metrics').innerText()).includes('7,200'));
    check('onboarding guide visible by default', await p.locator('#kv-onboarding-guide .kv-guide-grid').isVisible());
    check('no abnormal UUID required', (await p.locator('#kv-workbench .filter-meta').innerText()).includes('不追加异常 UUID'));
    check('no warmup', (await p.locator('#kv-workbench .filter-meta').innerText()).includes('无预热'));

    // Hover tooltip check
    await p.locator('[data-term="reuse_cdf"]').hover();
    await p.locator('#kv-term-popover').waitFor({ state: 'visible' });
    const popText = await p.locator('#kv-term-popover').innerText();
    check('tooltip shows meaning/how/use', popText.includes('一句话含义') && popText.includes('怎么算出来的') && popText.includes('拿它做什么决策'));
    const popBox = await p.locator('#kv-term-popover').boundingBox();
    check('tooltip stays inside viewport', popBox.x >= 0 && popBox.x + popBox.width <= 1500);
    await p.screenshot({ path: path.join(out, '06-data-tooltip.png'), fullPage: true });
    await p.keyboard.press('Escape');

    // APPID profile table & drilldown
    check('five APPID profiles rendered', await p.locator('#appid-profile-rows tr').count() === 5);
    check('all nine hot prefix chains rendered initially', await p.locator('#hot-rows tr').count() === 9);
    await p.locator('#appid-profile-rows tr').first().locator('button').click();
    check('APPID drilldown filters hot chains to 2', await p.locator('#hot-rows tr').count() === 2);
    check('APPID filter chip shown', (await p.locator('#hot-filter-chip-wrap').innerText()).includes('demo-agent-01'));
    await p.locator('#hot-filter-chip-wrap button').click();
    check('clearing filter chip restores all 9 chains', await p.locator('#hot-rows tr').count() === 9);

    // Hotspot detail modal + C2C reference
    await p.locator('#hot-rows button').first().click();
    check('hot prefix content visible', await p.locator('#modal .kv-content').isVisible());
    await p.getByRole('button', { name: '原始请求 JSON 节选', exact: true }).click();
    check('valid JSON excerpt', JSON.parse(await p.locator('#modal .kv-content').innerText()).temperature === 0.1);
    await p.screenshot({ path: path.join(out, '07-hotspot.png'), fullPage: true });
    await p.locator('#modal-close').click();

    await p.locator('#sources-button').click();
    check('C2C paper included in data references with boundary', (await p.locator('#modal-body').innerText()).includes('Cache-to-Cache'));
    await p.locator('#modal-close').click();

    // 3. KV Eviction page
    await p.locator('aside a[href="#/kv/eviction"]').click();
    await p.locator('#chart-eviction svg').waitFor();
    check('GB axis on eviction chart', (await p.locator('#chart-eviction').innerText()).includes('容量（GB）'));
    check('default GB budget 32', await p.locator('#page-eviction [data-capacity]').inputValue() === '32');
    check('default fp16 sample hit 54.0%', (await p.locator('#policy-summary').innerText()).includes('54.0%'));
    check('V6 L1/L2/L3 roadmap note visible', (await p.locator('#page-eviction .kv-roadmap-note').innerText()).includes('TokenScope V6'));
    await p.screenshot({ path: path.join(out, '03-eviction.png'), fullPage: true });

    const expected = { fp16: 244096, fp8: 488256, int8: 488256, int4: 976512 };
    for (const [precision, tokens] of Object.entries(expected)) {
      await p.locator('#page-eviction [data-precision]').selectOption(precision);
      check(precision + ' fixed GB budget', await p.locator('#page-eviction [data-capacity]').inputValue() === '32');
      check(precision + ' byte/block capacity', (await p.locator('#page-eviction [data-budget-note]').innerText()).includes(tokens.toLocaleString('zh-CN')));
    }
    await p.locator('#capacity-method-button').click();
    check('capacity details four precision rows', await p.locator('#modal-body tbody tr').count() === 4);
    check('GB explicitly decimal', (await p.locator('#modal-body').innerText()).includes('1,000,000,000'));
    await p.screenshot({ path: path.join(out, '04-capacity-method.png'), fullPage: true });
    await p.locator('#modal-close').click();

    // 4. KV Retention page (3 modes)
    await p.locator('aside a[href="#/kv/retention"]').click();
    check('precision shared across pages', await p.locator('#page-retention [data-precision]').inputValue() === 'int4');
    await p.locator('#page-retention [data-precision]').selectOption('fp16');
    await p.locator('#page-retention [data-capacity]').selectOption('32');

    // Mode 1: Auto anti-scan
    check('mode 1 auto active by default', await p.locator('[data-retention-mode="auto"]').getAttribute('aria-selected') === 'true');
    check('mode 1 S3-FIFO positive uplift over LRU', (await p.locator('#retention-summary').innerText()).includes('+7.2 pp'));
    await p.screenshot({ path: path.join(out, '05-retention-auto.png'), fullPage: true });

    // Mode 2: Per-APPID differentiated protection
    await p.locator('[data-retention-mode="appid"]').click();
    check('mode 2 APPID rule editor visible with 5 rows', await p.locator('#appid-rule-rows tr').count() === 5);
    check('mode 2 APPID breakdown table visible with 5 rows', await p.locator('#retention-breakdown-rows tr').count() === 5);
    const onlineSummary = await p.locator('#retention-summary').innerText();
    check('mode 2 online 1h->1h validation default', onlineSummary.includes('在线 1h→1h 验证'));
    await p.screenshot({ path: path.join(out, '08-retention-appid.png'), fullPage: true });

    // Toggle offline validation & edit a rule dynamically
    await p.locator('#retention-validation').selectOption('offline');
    check('mode 2 offline upper bound switch works', (await p.locator('#retention-summary').innerText()).includes('离线 2h 上界'));
    const beforeRuleChange = await p.locator('#retention-summary').innerText();
    await p.locator('#appid-rule-rows tr').last().locator('select').first().selectOption('high');
    const afterRuleChange = await p.locator('#retention-summary').innerText();
    check('editing APPID rule dynamically updates summary', beforeRuleChange !== afterRuleChange);
    await p.locator('#reset-appid-rules').click();
    check('reset APPID rules restores bypass for oneshot', await p.locator('#appid-rule-rows tr').last().locator('select').first().inputValue() === 'bypass');

    // Mode 3: Hard TTL cost comparison
    await p.locator('[data-retention-mode="ttl"]').click();
    check('mode 3 warning banner visible', await p.locator('#retention-ttl-banner').isVisible());
    await p.locator('#ttl').selectOption('600 秒');
    await p.locator('#page-retention [data-capacity]').selectOption('128');
    check('mode 3 TTL same-capacity comparison -1.0 pp', (await p.locator('#retention-summary').innerText()).includes('-1.0 pp'));
    await p.locator('#retention-table-btn').click();
    check('mode 3 GB table rows 24', await p.locator('#modal-body tbody tr').count() === 24);
    await p.locator('#modal-close').click();
    await p.screenshot({ path: path.join(out, '09-retention-ttl.png'), fullPage: true });

    // Return to monitoring & Mobile 390px overflow checks
    await p.locator('aside a[href="#/users"]').click();
    check('return to user hides KV', !await p.locator('#kv-workbench').isVisible());
    await p.setViewportSize({ width: 390, height: 844 });
    for (const route of ['#/users', '#/users/ranking', '#/kv/data', '#/kv/eviction', '#/kv/retention']) {
      await p.evaluate(hash => { location.hash = hash; }, route);
      await p.waitForTimeout(140);
      check('mobile no document overflow ' + route, await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    }
    await p.screenshot({ path: path.join(out, '10-mobile.png'), fullPage: true });

    // JS disabled static fallback
    const plain = await browser.newPage({ javaScriptEnabled: false });
    await plain.goto(url);
    check('static default works without JS', await plain.locator('#users-page .metric-grid .metric').count() === 6);
    await plain.close();

    check('one file request only', requests.length === 1 && requests[0].startsWith('file:'));
    check('zero script errors', errors.length === 0);

    const summary = {
      date: '2026-11-30',
      revision: 'V5-R2',
      scope: 'static synthetic HTML only',
      count: checks.length,
      checks,
      errors,
      requests,
    };
    fs.writeFileSync(path.join(out, 'result.json'), JSON.stringify(summary, null, 2));
    console.log(JSON.stringify({ checks: checks.length, errors, requests: requests.length }));
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
