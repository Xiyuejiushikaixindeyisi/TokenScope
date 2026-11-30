# -*- coding: utf-8 -*-
"""Apply the 2026-11-19 three-page review to a copy of V4 R1."""
from pathlib import Path
from bs4 import BeautifulSoup
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[6]
OUT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'docs/tasks/product-v4/promotion/huawei-report-r1/dist/index.html'
original = SOURCE.read_text(encoding='utf-8')
raw_svg = re.search(r'<svg class="quad-chart".*?</svg>', original, re.S)[0]
soup = BeautifulSoup(original.replace(raw_svg, '<div id="scatter-placeholder"></div>'), 'html.parser')

def fragment(markup):
    return BeautifulSoup(markup, 'html.parser')

def content(node, markup):
    node.clear()
    for child in list(fragment(markup).contents):
        node.append(child)

names = {
    'S00000000000000000000000000000773': '员工助手',
    'S010320': '终端IT-终端BG',
    'com.huawei.mbs.ilegal.ioc': '知识产权-销服',
    'com.huawei.newalliance': '华为云开发者助手',
    'com.huawei.aidp_dg06': '合规一站式作业平台-安全',
    'com.huawei.officeit.meeting.brain': 'WeLink会议',
    'S00000000000000000000000000001679': '财经合同文档软件退税',
    'com.huawei.ipd.tianzhou.ai': '数存AI辅助项目代码生成',
    'com.huawei.gtsdata.datalinkpro': 'GTS交付智能助手',
    'com.huawei.owls.notify_message': '天舟人工智能平台',
    'com.huawei.ucd.uiplus.wa': '华为UI设计系统',
    'com.huawei.cloud.ioc.global': '云计算销售助手',
}

# Reorder the existing slides and corresponding notes, without replacing layouts.
slides = soup.select('.slide')
notes = soup.select('[data-note]')
frame = soup.select_one('.frame')
for el in slides:
    el.extract()
order = [3, 1, 0]
titles = ['场景与机会', 'ICSL案例', '产品与协作']
for n, old in enumerate(order):
    slide = slides[old]
    slide['id'] = 'page-' + str(n + 1)
    slide['aria-label'] = '第{}页：{}'.format(n + 1, titles[n])
    slide.attrs.pop('hidden', None)
    if n:
        slide['hidden'] = ''
    content(slide.select_one('.location'), ''.join('<span{}>{}</span>'.format(' class="on"' if i == n else '', label) for i, label in enumerate(['机会', '案例', '产品'])))
    slide.select_one('.slide-footer').find_all('span', recursive=False)[-1].string = '{:02d} / 03'.format(n + 1)
    frame.append(slide)
    frame.append('\n')
note_source = soup.select_one('.notes > .source')
for el in notes:
    el.extract()
for n, old in enumerate(order):
    note = notes[old]
    note['data-note'] = str(n)
    note.attrs.pop('hidden', None)
    if n:
        note['hidden'] = ''
    note_source.insert_before(note)
    note_source.insert_before('\n')
content(soup.select_one('.tabs'), ''.join('<button type="button" data-goto="{}"{}>{:02d} {}</button>'.format(i, ' aria-current="page"' if i == 0 else '', i+1, label) for i, label in enumerate(titles)))
soup.select_one('.stage')['aria-label'] = 'TokenScope三页业务汇报'
soup.title.string = 'TokenScope V4 · 三页业务汇报（R2评审版）'
soup.select_one('.toolbar-sub').string = '业务汇报 · V4 三页评审版'
soup.select_one('.keyboard-hint').string = '← → 翻页 · 1–3 直达 · F 全屏 · N 讲解说明'
soup.select_one('#counter').string = '01 / 03'
soup.select_one('.review-hint').string = 'V4 R2 · 2026-11-19 · 评审版'

# Page 1: keep the chart and four opportunities, remove requested surface text.
p1 = slides[3]
p1.select_one('.eyebrow').decompose()
p1.h1.string = '现网流量分析'
p1.select_one('.panel-heading').string = '业务负载四象限图'
p1.select_one('.chart-note').decompose()
p1.select_one('.value-strip').decompose()
p1.select_one('.slide-footer').find_all('span', recursive=False)[1].decompose()

business_lines = [
    '员工助手、终端BG、知识产权—销服PDU、华为云开发者助手、合规一站式作业平台—安全PDU',
    '员工助手、WeLink会议、财经合同文档软件退税',
    '天舟人工智能平台、数存AI辅助项目代码生成、GTS交付智能助手',
    '华为UI设计系统／云计算销售助手',
]
actions = p1.select('.v4-action')
for action, label in zip(actions, business_lines):
    content(action.select_one('.v4-object'), '<b>业务：</b>' + label)
    for small in action.select('.v4-outcome small'):
        small.decompose()
content(actions[3].find('p'), '<b>方向：</b>资源池隔离，不同负载形态的用户适用不同资源池，分别优化chat bot和agent。')

plot = fragment('''<div class="plot-and-coverage"><div id="scatter-slot"></div><aside class="coverage-side" aria-label="已分析数据覆盖"><div class="coverage-stat"><strong>150,698</strong><span>条请求</span></div><div class="coverage-stat"><strong>86</strong><span>个模型实例</span></div><div class="coverage-stat"><strong>67</strong><span>个业务 appid</span></div></aside></div>''').div
p1.select_one('#scatter-placeholder').replace_with(plot)

# Static scatter chart: preserve every numeric coordinate, remove hover behaviour.
svg = re.sub(r'<text[^>]*>10K · 临时观察线</text>', '', raw_svg)
svg = re.sub(r'<title>.*?</title>', '', svg, flags=re.S)
svg = svg.replace(' tabindex="0"', '')
for appid, name in names.items():
    svg = re.sub(r'aria-label="[^"｜]*｜' + re.escape(appid) + r'\n', lambda m: 'aria-label="' + name + '｜' + appid + '\n', svg)

# Page 2: concise titles and result, remove the demonstration link row.
p2 = slides[1]
p2.select_one('.eyebrow').decompose()
p2.h1.string = 'ICSL：发现问题到优化'
for node, label in zip(p2.select('.challenge-head'), ['缺乏识别问题的工具', '缺乏可执行的优化方案']):
    number = node.select_one('.no').extract()
    node.clear()
    node.append(number)
    node.append(label)
for node in p2.select('.compare-label'):
    if node.get_text(strip=True) == '目标能力':
        node.string = 'NOW'
for node in p2.select('.tag.future'):
    node.decompose()
content(p2.select_one('.result-gain'), '<strong>+54.21%</strong><span class="gain-label">命中率差值</span>')
p2.select_one('.demo-row').decompose()
p2.select_one('.case-footnote').decompose()

# Page 3: present product first, then the existing collaboration row and goal.
p3 = slides[0]
p3.select_one('.arch-note').decompose()
for node in p3.select('.tag.future'):
    node.decompose()
p3.select_one('.slo-module .module-head br').decompose()
collaboration = p3.select_one('.responsibilities').extract()
p3.select_one('.value-strip').insert_before(collaboration)

# Keep the evidence available in notes; update cross-page references and user mappings.
case_note = notes[1]
for node in case_note.find_all('p'):
    if '六clock真实业务方案' in node.get_text():
        node.string = node.get_text().replace('第四页', '第一页')
    if '两个按钮保留' in node.get_text():
        node.string = '本版按用户评审移除页内演示按钮。演示由讲解人自行打开产品界面；本HTML不启动服务或分析。'
case_note.append(fragment('<p>页上按评审显示“+54.21%”，指命中率差值90.16%−35.95%，即54.21个百分点，不是相对增长54.21%。</p>'))
traffic_note = notes[3]
intro = fragment('''<p><b>2026-11-19评审更新：</b>本页为三页汇报的第一页。86个模型实例取自C04验收报告MA 18CSV的9规格UUID计数：DeepSeek 5+2+5，GLM 6+9+11，Qwen 26+9+13，合计86。150,698条请求及67个独立appid来自11月9日宣传只读回传A.2；用户分析和MA监控为各自统计口径，不推断150,698条请求全部在这86实例之间一一对应。“67个业务appid”不等于已确认67个独立产品。</p><p>平台表述按用户评审改为资源池隔离、按不同负载形态分别优化chat bot和agent，仍为方向评审，不表示资源池已实现。主画布移除试验说明，原始P3-5成功集合与失败情况保留在下方。</p>''')
for child in reversed(list(intro.contents)):
    traffic_note.insert(0, child)
mapping = '<details><summary>2026-11-19用户确认的业务名称与appid</summary><div class="data-table-wrap"><table class="detail-table"><thead><tr><th>业务名称</th><th>appid</th></tr></thead><tbody>' + ''.join('<tr><td>{}</td><td>{}</td></tr>'.format(name, appid) for appid, name in names.items()) + '</tbody></table></div></details>'
traffic_note.append(fragment(mapping))
traffic_note.select_one('.v4-source-links').append(fragment('<a href="../../../../../huawei/HUAWEI_V3_C04_ACCEPTANCE_REPORT.md" target="_blank" rel="noopener">86实例计数：C04验收报告 ↗</a><a href="../../../../../huawei/TOKENSCOPE_PROMOTION_READONLY_20261109.md" target="_blank" rel="noopener">请求与appid覆盖原始统计 ↗</a>'))
for table in traffic_note.select('.detail-table')[:2]:
    for cell in table.select('td:first-child'):
        small = cell.find('small')
        if small and small.get_text() in names:
            appid = small.get_text()
            content(cell, names[appid] + '<small>' + appid + '</small>')
note_source.string = 'V4 R2三页评审版 · 2026-11-19。按用户逐项评审收紧为场景与机会、ICSL案例、产品与协作。四页R1及V3原版保留。详细证据与口径留在讲解说明；离线静态报告，无自动接口调用。'

# Minimal local style changes needed by the requested removals and chart-side metrics.
css = soup.style.string
css = css.replace('.data-point{cursor:help}', '.data-point{cursor:default}')
css = re.sub(r'\.data-point:hover,\.data-point:focus\{[^}]*\}', '', css)
css += '''
/* R2 review: three existing slides, same Huawei theme and navigation. */
#page-1 .slide-head,#page-2 .slide-head{align-items:center}
#page-1 .chart-layout{grid-template-columns:1.18fr 1fr}
.plot-and-coverage{display:flex;align-items:stretch;gap:10px;flex:1;min-height:0}
.plot-and-coverage .quad-chart{flex:1;width:0;min-width:0;min-height:0;align-self:stretch}
.coverage-side{flex:0 0 132px;display:flex;flex-direction:column;justify-content:center;padding-left:13px;border-left:1px solid var(--line);margin:24px 0 44px;gap:30px}
.coverage-stat{display:flex;flex-direction:column;gap:7px}
.coverage-stat strong{font-size:30px;line-height:1.1;color:var(--red);letter-spacing:-.7px}
.coverage-stat:first-child strong{font-size:27px}
.coverage-stat span{font-size:15px;color:var(--ink)}
.case-column.v4-actions{grid-template-rows:1.1fr repeat(3,1fr)}
.v4-action{padding:12px 16px;gap:5px}
.v4-action p,.v4-action p.v4-object{font-size:15px;line-height:1.5;color:var(--ink)}
.v4-action .candidate-title{font-size:19px}
.v4-action .v4-outcome{margin-top:3px}
#page-2 .challenge-content{gap:17px;padding:21px 17px}
#page-2 .result-gain{min-width:128px;white-space:nowrap}
#page-2 .result-row{min-height:88px;flex:none}
.gain-label{display:block;font-size:13px;margin-top:5px;color:var(--muted)}
#page-3 .responsibilities{flex:none;margin:4px 0}
'''
soup.style.string = css

# Keep existing interaction implementation, adjusting only page count/order and static chart.
js = soup.script.string
js = js.replace("const titles=['产品与协作','ICSL案例','业务覆盖','场景与机会']", "const titles=['场景与机会','ICSL案例','产品与协作']")
js = js.replace(' / 04`', ' / 03`').replace('current===3', 'current===2').replace('[1-4]', '[1-3]').replace('show(3)', 'show(2)')
start = js.index('// Report point details are local DOM text')
end = js.index("window.addEventListener('resize'", start)
js = js[:start] + js[end:]
soup.script.string = js
soup.select_one('#plot-tooltip').decompose()
html = str(soup).replace('<div id="scatter-slot"></div>', svg)

# The plot's numbers and 77 point positions are inherited unchanged.
def point_geometry(text):
    return [re.findall(r'(?:data-record|cx|cy|r|fill)="[^"]*"', point) for point in re.findall(r'<circle class="data-point"[^>]*>', text)]
assert point_geometry(raw_svg) == point_geometry(svg)
assert len(soup.select('.slide')) == 3
assert len(soup.select('[data-note]')) == 3
assert 'scatter-slot' not in html
(OUT / 'dist').mkdir(parents=True, exist_ok=True)
(OUT / 'dist/index.html').write_bytes(html.encode('utf-8'))
manifest = {
    'date': '2026-11-19', 'session_id': '01a1d3e3-0c34-7320-bf6f-14438c120aed',
    'source': SOURCE.relative_to(ROOT).as_posix(), 'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
    'v4_sha256': hashlib.sha256(html.encode('utf-8')).hexdigest(), 'slides': 3,
    'point_geometry_preserved': True, 'source_preserved': SOURCE.read_text(encoding='utf-8') == original,
    'model_instances': {'total': 86, 'per_model': {'DeepSeek': [5,2,5], 'GLM': [6,9,11], 'Qwen': [26,9,13]}, 'source': 'docs/huawei/HUAWEI_V3_C04_ACCEPTANCE_REPORT.md'},
    'business_names': names,
}
(OUT / 'authoring/source-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
print(json.dumps({k:v for k,v in manifest.items() if k not in ['business_names','model_instances']}, ensure_ascii=True))
