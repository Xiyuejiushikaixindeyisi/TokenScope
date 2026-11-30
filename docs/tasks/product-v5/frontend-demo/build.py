"""Build the unified offline V5 R2 design reference from immutable archived monitoring baseline
and modular KV R2 source files (kv-workbench.html, kv-data.json, kv-extra.css, kv-interactions.js).
No product application files or analysis services are read or changed.
"""
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
ARCHIVE = ROOT / 'achieve/2026-11-26/v5-demo-consolidation'
OPT = ARCHIVE / 'docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r2/static-html'
KV_BASE = ARCHIVE / 'docs/tasks/product-v5/kv-cache/demo-r2'

baseline = (OPT / 'index.html').read_text(encoding='utf-8')
kv_archive_html = (KV_BASE / 'index.html').read_text(encoding='utf-8')
kv_base_css = (KV_BASE / 'demo.css').read_text(encoding='utf-8')

kv_body = (HERE / 'kv-workbench.html').read_text(encoding='utf-8')
kv_data = json.loads((HERE / 'kv-data.json').read_text(encoding='utf-8'))
kv_extra_css = (HERE / 'kv-extra.css').read_text(encoding='utf-8')
kv_js = (HERE / 'kv-interactions.js').read_text(encoding='utf-8')

# Reuse the approved monitoring DOM, CSS, all 16 fixtures, and interaction semantics untouched.
html = baseline.replace('TokenScope · 已确认展示方案 · 静态 HTML', 'TokenScope V5 R2 · 最终整合 HTML DEMO')
html = re.sub(r'<div class="reference-toolbar"[\s\S]*?</div>', '', html, count=1)

nav = re.search(
    r'(<a class="nav-item" href="#/kv/data"[\s\S]*?</a>\s*<a class="nav-item" href="#/kv/eviction"[\s\S]*?</a>\s*<a class="nav-item" href="#/kv/retention"[\s\S]*?</a>)',
    kv_archive_html,
).group(1)
nav = nav.replace(' aria-current="page"', '')
html = re.sub(r'(<nav aria-label="同事工作台">[\s\S]*?)(</div>\s*</nav>)', lambda m: m[1] + nav + m[2], html, count=1)
html = re.sub(r'(<nav class="unified-mobile"[\s\S]*?)(</nav>)', lambda m: m[1] + nav + m[2], html, count=1)
html = html.replace('<div class="top-right">', '<div class="top-right"><span class="badge demo">V5 R2 · 最终整合 DEMO</span>', 1)
html = html.replace('<b>TokenScope · 工作台</b>', '<b>TokenScope · 工作台</b><button class="v5-example" id="threshold-example">长低提示样例</button>', 1)

html = html.replace('</main>', '<section id="kv-workbench" class="kv-demo" hidden>\n' + kv_body + '\n</section></main>', 1)

dialogs = re.search(r'(<dialog id="modal"[\s\S]*?<script id="demo-data")', kv_archive_html).group(1).split('<script id="demo-data"')[0]
data_script = '<script id="demo-data" type="application/json">' + json.dumps(kv_data, ensure_ascii=False).replace('<', '\\u003c') + '</script>'
html = html.replace('</body>', dialogs + '\n' + data_script + '\n</body>')
html = html.replace('</head>', '<style id="kv-workbench-styles">' + kv_base_css + '\n' + kv_extra_css + '</style></head>')

optjs = (OPT / 'interactions.js').read_text(encoding='utf-8')
optjs = optjs.replace(
    "const isRanking = view === 'ranking';",
    "if (location.hash.startsWith('#/kv/')) return;\n    document.getElementById('kv-workbench').hidden = true;\n    document.querySelector('.crumb span').textContent = '用户工作台';\n    document.title = 'TokenScope V5 R2 · 最终整合 HTML DEMO';\n    const isRanking = view === 'ranking';",
)
optjs = optjs.replace(
    "const button = event.target.closest('button');",
    "if (event.target.closest('#kv-workbench,#modal,#toast')) return;\n    if (event.target.closest('a[href^=\"#/kv/\"]')) return;\n    const button = event.target.closest('button');",
)
optjs = optjs.replace(
    "const label = event.target.getAttribute('aria-label');",
    "if (event.target.closest('#kv-workbench,#modal')) return;\n    const label = event.target.getAttribute('aria-label');",
)
optjs = optjs.replace(
    '本轮静态参考只覆盖用户监控与搜索排行。',
    '本次整合稿包含已确认的用户监控／搜索排行和升级后的 KV R2 三页；本入口继续沿用 V4.1 页面，不在 V5 重设计。',
)
html, replaced = re.subn(r'<script>[\s\S]*?</script>', lambda m: '<script id="monitoring-interactions">' + optjs + '</script>', html, count=1)
assert replaced == 1, 'Expected the approved monitoring interaction script'
(HERE / 'monitoring-interactions.js').write_text(optjs, encoding='utf-8')

html = html.replace('</body>', '<script id="kv-interactions">\n' + kv_js + '\n</script></body>')
encoded = html.encode('utf-8')
(HERE / 'index.html').write_bytes(encoded)

source_files = [
    OPT / 'index.html',
    KV_BASE / 'demo.css',
    HERE / 'kv-workbench.html',
    HERE / 'kv-data.json',
    HERE / 'kv-extra.css',
    HERE / 'kv-interactions.js',
]
manifest = {
    'date': '2026-11-30',
    'revision': 'V5-R2',
    'owner_session': 'c30e5efd-91b6-4f58-a1eb-8d4c88ec056e',
    'kind': 'single-file synthetic HTML product design demo',
    'window_hours': 2,
    'output_bytes': len(encoded),
    'output_sha256': hashlib.sha256(encoded).hexdigest(),
    'sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files},
    'capacity_unit': 'GB=10^9 bytes',
    'precision_bytes_per_element': {'fp16': 2, 'fp8': 1, 'int8': 1, 'int4': 0.5},
    'formal_development_started': False,
}
(HERE / 'build-info.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(manifest, ensure_ascii=False, indent=2))
