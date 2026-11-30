# -*- coding: utf-8 -*-
"""Extend the approved three-page visual baseline into six review pages."""
from pathlib import Path
from bs4 import BeautifulSoup
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[6]
OUT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'docs/tasks/product-v4/promotion/huawei-report-r2/dist/index.html'
original = SOURCE.read_text(encoding='utf-8')
raw_svg = re.search(r'<svg[^>]*class="quad-chart".*?</svg>', original, re.S)[0]
soup = BeautifulSoup(original.replace(raw_svg, '<div id="scatter-slot"></div>'), 'html.parser')

def frag(markup):
    return BeautifulSoup(markup, 'html.parser')

def put(node, markup):
    node.clear()
    for child in list(frag(markup).contents):
        node.append(child)

def page(title, body):
    return frag(f'''<section class="slide" hidden><header class="slide-head"><div><h1>{title}</h1></div><div class="location" aria-hidden="true"></div></header><div class="slide-body">{body}</div><footer class="slide-footer"><span class="wordmark">TokenScope</span><span></span></footer></section>''').section

old = soup.select('.slide')
old_notes = soup.select('[data-note]')
p1, p6 = old[0], old[2]
p1.h1.string = '现网流量分析与优化机会'
panel = p1.select_one('.quadrants-panel')
panel.select_one('.coverage-side').decompose()
panel.select_one('.panel-heading').insert_before(frag('''<div class="traffic-observation"><span class="observation-label">现网观察</span><p>平均命中率约 <b>30%</b><br>典型用户与理想命中率的GAP最大约 <b>50%</b></p></div>'''))
panel.select_one('.panel-heading').insert_after(frag('''<p class="coverage-caption">用户侧：150,698条请求 · 67个appid；MA侧：86个模型实例</p>'''))

p2 = page('ICSL：业务现状与优化目标', '''
<div class="business-overview"><div class="business-name"><strong>ICSL <span>GLM-V5.1</span></strong><p>典型长输入、低命中业务</p></div><div class="overview-number"><span>平均输入长度</span><strong>28,450<small> Token</small></strong></div><div class="overview-number"><span>现网前缀缓存命中率</span><strong>11<small>%</small></strong></div></div>
<p class="business-conclusion">输入长、复用低，重复计算负担突出；优化缓存复用，服务于响应体验与业务任务完成。</p>
<div class="composition-band"><h2>请求中包含什么？</h2><div class="composition-items"><div><strong>系统指令</strong><span>Agent行为与任务约定</span></div><div><strong>工具定义</strong><span>可用工具、参数与调用规范</span></div><div><strong>项目上下文</strong><span>项目记忆、工作区与历史内容</span></div><div><strong>当前任务</strong><span>用户问题与本轮新增信息</span></div></div></div>
<div class="mandate-band"><h2>业务任务令</h2><div class="mandate-items"><div><h3>模型调用稳定性</h3><div class="mandate-value"><span class="goal-label">目标</span><strong>99.9<small>%</small></strong></div></div><div><h3>端到端成功率</h3><div class="mandate-value"><span>90<small>%</small></span><i>→</i><strong>99<small>%</small></strong></div></div><div><h3>P90端到端时延</h3><div class="mandate-value"><span>100<small>秒</small></span><i>→</i><strong>40<small>秒</small></strong></div></div><div><h3>前缀缓存命中率</h3><div class="mandate-value"><span>11<small>%</small></span><i>→</i><strong>40<small>%</small></strong></div></div></div></div>
<div class="business-questions"><strong>有了目标，还需要：</strong><span>如何识别影响复用的问题？</span><i>→</i><span>如何给出可执行的优化方案？</span></div>
<p class="quiet-caption business-scope">本次输入画像：1,378条请求 · 约2小时</p>''')

p3 = page('缺乏识别问题的工具', '''
<div class="two-column tool-grid">
 <article class="challenge"><div class="challenge-head"><span class="no">01</span>CPU仿真 prefix cache 命中链</div><div class="challenge-content tool-content">
  <div class="compare"><div class="compare-box"><div class="compare-label">BEFORE</div>参考外部通用经验<br>或占用推理卡重放数据</div><div class="compare-arrow">→</div><div class="compare-box now"><div class="compare-label">NOW</div>直接分析现网请求<br><b>CPU完成前缀复用评估</b></div></div>
  <h2 class="mechanism-title">仿真器如何工作</h2>
  <div class="simulator-flow"><div><strong>统一编码</strong><small>Template / Tokenizer</small></div><span>→</span><div><strong>分块与索引</strong><small>建立前缀链</small></div><span>→</span><div><strong>按序匹配</strong><small>寻找可复用块</small></div></div>
  <div class="prefix-demo"><div class="diagram-caption">相同的前缀，可以沿命中链复用</div>
    <div class="prefix-row"><span>请求A</span><i class="block shared">A</i><i class="block shared">B</i><i class="block shared">C</i><i class="block task">任务1</i></div>
    <div class="prefix-row"><span>请求B</span><i class="block hit">A</i><i class="block hit">B</i><i class="block hit">C</i><i class="block task">任务2</i></div>
    <div class="prefix-legend"><span><i class="key hit"></i>复用已有前缀</span><span><i class="key task"></i>计算新增内容</span></div>
  </div>
  <div class="simulator-outputs"><span>理想命中率</span><span>需计算Token</span><span>命中链与断点</span></div>
  <div class="sub-value">CPU完成复用评估，降低问题定位成本。</div>
 </div></article>
 <article class="challenge"><div class="challenge-head"><span class="no">02</span>建立P90 TTFT与命中率的关系</div><div class="challenge-content tool-content slo-detail">
  <div class="compare"><div class="compare-box"><div class="compare-label">BEFORE</div>沿用上一版本指标<br>缺少实际负载依据</div><div class="compare-arrow">→</div><div class="compare-box now"><div class="compare-label">NOW</div>结合现网负载与时延预算<br><b>确定参考命中率目标</b></div></div>
  <h2 class="mechanism-title">从业务特征得到目标命中率</h2>
  <div class="simple-predictor" aria-label="输入特征经过XGBoost，得到KV Cache Hit参考目标。概念示意。">
   <div class="feature-input"><h3>输入特征</h3><span>输入长度</span><span>请求负载</span><span>P90 TTFT要求</span></div>
   <span class="predict-arrow">→</span><div class="predict-engine"><strong>XGBoost</strong><small>拟合与目标估算</small></div>
   <span class="predict-arrow">→</span><div class="predict-result"><strong>KV Cache Hit</strong><span>参考目标</span></div>
  </div>
  <div class="sub-value">把业务时延诉求转成参考命中率目标。</div>
 </div></article>
</div>''')

low_rows = [
 ('L1','动态字段前置','时间、路径、计费标识出现在稳定前缀前部','定位动态内容，清理或调整位置'),
 ('L2','工具顺序不稳定','相同工具集合，以不同顺序进入请求','固定工具排列，稳定输入构造'),
 ('L3','工具定义漂移','工具描述、Schema或集合发生变化','找出变化项，核对定义与版本'),
 ('L4','历史前缀变化','可比请求中，已有历史内容被改变','核对更新方式，稳定可保留的历史'),
 ('L5','序列化差异','相同结构化内容，采用不同顺序或格式','统一确定性的序列化规则'),
]
token_rows = [
 ('T2','大工具返回','文档、表格、日志等大段内容直接进入模型','过滤字段与范围，按需返回详情'),
 ('T3','同请求内容重复','相同载荷在工具结果、参数或消息中多次出现','识别重复位置，讨论引用传递'),
 ('T4','历史工具结果负担','旧工具结果持续占据输入上下文','按业务保留策略管理历史内容'),
]
def detector_rows(rows):
    return ''.join(f'<div class="detector-row"><span class="detector-id">{i}</span><div><h3>{title}</h3><p>{problem}</p><div class="detector-action">→ {action}</div></div></div>' for i,title,problem,action in rows)
p4 = page('缺乏可执行的优化方案', f'''
<div class="two-column analyzer-grid">
 <article class="challenge"><div class="challenge-head"><span class="no">01</span>低命中率分析链 <small>5类分析</small></div><div class="detector-list low-hit-list">{detector_rows(low_rows)}</div></article>
 <article class="challenge"><div class="challenge-head"><span class="no">02</span>Token异常分析链 <small>3类分析</small></div><div class="detector-list token-list">{detector_rows(token_rows)}</div></article>
</div>
<div class="analysis-delivery"><div><strong>问题定位</strong><small>找到字段与差异</small></div><span>→</span><div><strong>修改建议</strong><small>给出具体处理方向</small></div><span>→</span><div><strong>前后评估</strong><small>比较命中与计算量</small></div><span>→</span><div><strong>业务协同</strong><small>确认语义与采用方式</small></div></div>''')

p5 = page('ICSL：动态字段治理与优化效果', '''
<div class="case-story">
 <div class="case-issue"><div class="story-label"><span>01</span> 定位问题</div><h2>顶部CCH变化，打断稳定前缀</h2>
  <div class="prompt-example"><span>对话A</span><code>cch=38d4d</code><div>系统指令 · 工具定义 · 项目上下文</div></div>
  <div class="prompt-example"><span>对话B</span><code>cch=f9bfe</code><div>系统指令 · 工具定义 · 项目上下文</div></div>
  <p class="story-evidence">TokenScope定位：system顶部billing行 · 涉及807条请求</p>
 </div>
 <div class="case-remedy"><div class="story-label"><span>02</span> 业务治理</div><h2>清理无关动态元数据</h2><p>保留业务指令和项目上下文，<br>恢复稳定前缀的复用。</p><div class="stable-result"><span>稳定前缀</span><i>→</i><strong>复用已有KV</strong></div></div>
</div>
<div class="impact-section"><div class="impact-heading"><span>优化成果</span><a class="monitor-demo-link" href="http://localhost:18002/#/users?run=ur-104155b7b5e947d6ac4504e5e5637fd8&amp;appid=com.huawei.icsl.base&amp;revision=66f89935ddcae6efdf5eea6786765ff112c21005f3e9b04c5883c6d75630dc82" target="_blank" rel="noopener">打开用户监控 ↗</a></div><div class="impact-grid">
 <div class="impact-item"><h2>理想命中率</h2><div class="impact-values"><span class="baseline">约35<small>%</small></span><i>→</i><strong>90<small>%+</small></strong></div><p>提升输入内容的可复用空间</p></div>
 <div class="impact-item"><h2>现网命中率</h2><div class="impact-values"><span class="baseline">11<small>%</small></span><i>→</i><strong>70<small>%+</small></strong></div><p class="goal-exceeded">高于任务目标40%</p></div>
 <div class="impact-item"><h2>P90 TTFT</h2><div class="impact-values"><span class="decrease-label">降低</span><strong>35<small>秒以上</small></strong></div><p>缩短首Token等待时间</p></div>
</div></div>''')

put(p6.h1, 'TokenScope:面向KV Cache优化<em>Token吞吐效率与业务体验</em>')
slides = [p1, p2, p3, p4, p5, p6]
titles = ['现网机会','ICSL目标','识别工具','优化方案','ICSL效果','产品与协作']
frame = soup.select_one('.frame')
frame.clear()
for i, slide in enumerate(slides):
    slide['id'] = f'page-{i+1}'
    slide['aria-label'] = f'第{i+1}页：{titles[i]}'
    slide.attrs.pop('hidden', None)
    if i:
        slide['hidden'] = ''
    active = 0 if i == 0 else 2 if i == 5 else 1
    put(slide.select_one('.location'), ''.join(f'<span{chr(32)+"class=on" if j == active else ""}>{t}</span>' for j,t in enumerate(['机会','案例','产品'])))
    slide.select_one('.slide-footer').find_all('span',recursive=False)[-1].string = f'{i+1:02d} / 06'
    frame.append(slide)

# Preserve the inherited evidence tables for the traffic page.
traffic_note = frag(str(old_notes[0])).div
traffic_note.insert(0, frag('''<p><b>R3开场口径：</b>“现网平均命中约30%、典型用户GAP最大约50%”沿用户2026-11-20提供的现网概括。GAP的原始统计范围及百分比／百分点单位仍待对应统计核实；本版保留用户原写法，不将它登记为本机重算结论。散点纵轴为理想命中，不能读成实际命中。本页仍保留三项业务治理和一项平台方向，平台试点不是资源池方案已部署的证明。</p><p><b>过渡：</b>不同业务的复用障碍不同，需要不同的优化方法。下面以长输入、低命中业务ICSL为例，介绍TokenScope如何识别问题、形成改法并验证效果。</p>'''))
new_notes = [traffic_note]
note_contents = [
 '''<p><b>建议讲解2分钟。</b>本页用业务任务令引出分析工具，而非提前宣告所有目标已经完成。调用稳定性99.9%与端到端成功率90%→99%分开；调用稳定性基线未给出，横线不是零。</p><p>GLM-V5.1、11%现网命中、任务令来自用户本轮说明。平均输入28,450 Token、1,378请求、1h58m34s来自真实分析附件，appid为com.huawei.icsl.peict.ipa。图中请求构成是依据附件呈现的系统指令、工具与项目内容所作概括，不声称已完整还原业务流程。</p><p>附件优化前理想命中为36.25%，与用户概括约35%分别保留。它不是GLM-5.2／com.huawei.icsl.base的旧102条合成演示。P90端到端100→40秒是目标，不可当作TTFT前后值。</p>''',
 '''<p><b>建议讲解3分钟。</b>左图是命中链机制示意，字母块不是本案例逐Token可视化；CPU仿真衡量请求组织的理想复用，不等于设备缓存驻留和真实推理时延。</p><p><b>按用户本轮评审简化：</b>右图只表达“输入特征→XGBoost→KV Cache Hit参考目标”。输入长度、请求负载和P90 TTFT要求为代表条件；XGBoost框概括拟合与目标估算，不是完整训练／反算结构。主画面不再展示预测执行耗时、等待预算扣减等中间步骤。</p><p>工程口径仍为耗时拟合配合预算反算；P90分量不可直接相加，等待不采用未核定默认秒数。XGBoost为拟合方案，不冒称TokenScope已训练校准。当前已有参数化参考能力；FGJSQ参考使用LightGBM预测批执行代理，不能据此宣称本产品校准完成。</p>''',
 '''<p><b>建议讲解3分钟。</b>每类只讲它检查什么，以及业务可能怎样处理。L1—L5为低命中方向；Token方向当前为T2—T4，已退出的T1不加回。</p><p>没有可靠关联时，L4只说明可比请求内容差异，不能认定同session历史改写。T3的重复文本不证明工具重复执行；T4的历史负担不等于Agent循环。合法模板、权限与业务内容不能为提高命中而盲目删除。</p><p>候选修改依赖具体字段与业务规则，前后量化沿统一编码与计算；独立方案收益不能求和。L4分组受限的stopped不表示已发布方案没算完。</p>''',
 '''<p><b>建议讲解2分钟，随后演示约3分钟。</b>本页三个成果来自用户2026-11-20明确确认：理想35%→90%+、现网11%→70%+、P90 TTFT降低35秒以上；按原口径呈现。现网70%+高于40%的任务目标，不据此宣布端到端时延或成功率目标已经完成。</p><p>真实附件提供优化前原因：system/tools前缀不稳定893条，占未命中块93.34%；其中CCH变化807条。807是原因涉及请求数，不是已核对的生产修改数；93.34%不是请求占比或可恢复命中率。CCH例值直接取自附件。图示解释前缀中断，不把它等同每次从头排队。</p><p>附件精确基线36.25%与用户约35%结果口径分别记录，不擅自拼成同集合的精确前后对。现网结果的直接依据是用户确认，附件自身没有优化后表。本轮尚无每请求平均节省计算Token的同集合前后总量，因此不按28,450×概略命中差值填实测值，不借用旧102条样本。</p><p><b>现场演示：</b>业务画像→诊断证据→修改建议→同集合前后评估。讲解人自行打开产品界面；本HTML不启动服务。如果本机仍用GLM-5.2的102条合成样本演示，明确它仅用于展示操作流程，与本页GLM-V5.1真实成果分开。</p>'''
]
for text in note_contents:
    new_notes.append(frag('<div class="note-content">'+text+'</div>').div)
new_notes.append(frag(str(old_notes[2])).div)
for node in soup.select('[data-note]'):
    node.decompose()
source_note = soup.select_one('.notes > .source')
for i, note in enumerate(new_notes):
    note['data-note'] = str(i)
    note.attrs.pop('hidden',None)
    if i:
        note['hidden'] = ''
    source_note.insert_before(note)

source_links = {
  '六页内容方案':'../../../reviews/SIX_PAGE_REPORT_ALIGNMENT_20261120.md',
  'ICSL任务令、证据与结果':'../../../reviews/ICSL_REAL_CASE_EVIDENCE_20261120.md',
  'ICSL分析原始附件':'../../../../../../evidence/huawei/2026-11-20/ICSL_PEICT_IPA_IDEAL_KV_ANALYSIS_ORIGINAL.md',
  'TTFT参考能力说明':'../../../../monitoring/v2-user/TTFT_FRONTEND_HANDOFF.md',
}
for note in new_notes:
    note.append(frag('<div class="v4-source-links">'+''.join(f'<a href="{href}" target="_blank" rel="noopener">{label} ↗</a>' for label,href in source_links.items())+'</div>'))
new_notes[2].append(frag('<p>参考：<a href="../../../../../../../llm-slo-scheduler/docs/reports/FGJSQ_COLLEAGUE_BRIEF_20261118.html" target="_blank" rel="noopener">FGJSQ同事技术说明 ↗</a></p>'))
source_note.string = 'V4 R3.1 · 六页汇报评审版 · 2026-11-20。沿用三页R2华为风；按最新评审重排第二页、简化第三页XGBoost示意、重排第五页并补用户监控链接。原版及R3初稿保留；用户已授权制作对应PPT，成品待评审。'

put(soup.select_one('.tabs'), ''.join(f'<button type="button" data-goto="{i}"'+(' aria-current="page"' if i==0 else '')+f'>{i+1:02d} {title}</button>' for i,title in enumerate(titles)))
soup.title.string = 'TokenScope V4 · 六页领导汇报（R3.1审批版）'
soup.select_one('.toolbar-sub').string = 'V4 · 六页审批版'
soup.select_one('.stage')['aria-label'] = 'TokenScope六页领导汇报'
soup.select_one('.keyboard-hint').string = '← → 翻页 · 1–6 直达 · F 全屏 · N 讲解说明'
soup.select_one('.review-hint').string = 'V4 R3.1 · 2026-11-20 · 审批版'
soup.select_one('#counter').string = '01 / 06'

css = '''
/* R3: retain R2 theme, 1600x900 canvas, diagram, controls and opening/closing layout. */
.toolbar{gap:12px}.tabs{gap:0}.tabs button{padding:10px 11px}.toolbar-sub{white-space:nowrap}
.two-column{display:grid;grid-template-columns:1fr 1fr;gap:22px;flex:1;min-height:0}
.slide-head{align-items:center}.slide-body{min-height:0}
.challenge-head{font-size:24px;padding:15px 17px}.challenge-head small{margin-left:auto;font-size:15px;color:var(--muted);font-weight:400}
.challenge-content{padding:22px;gap:18px}.challenge-content h2{font-size:21px;margin:0}.sub-value span{font-size:17px;font-weight:400}
.quiet-caption{font-size:14px;color:var(--muted);margin:0;line-height:1.5}
#page-1 .chart-layout{grid-template-columns:1.18fr 1fr}
.traffic-observation{border-left:4px solid var(--red);background:var(--red-wash);padding:11px 14px;display:flex;gap:15px;align-items:center;margin-bottom:14px;flex:none}
.observation-label{font-size:15px;color:var(--red);font-weight:700;white-space:nowrap}.traffic-observation p{font-size:20px;line-height:1.6;margin:0}.traffic-observation b{color:var(--red);font-size:26px}
.coverage-caption{font-size:13px;color:var(--muted);margin:6px 0 0;line-height:1.4}.plot-and-coverage{gap:0}.plot-and-coverage .quad-chart{width:100%;flex:1;min-height:0}.quadrants-panel .panel-heading{flex:none}
.business-grid{grid-template-columns:.97fr 1.03fr}.business-content{gap:18px}
.business-identity{display:flex;align-items:center;gap:16px}.business-identity strong{font-size:29px}.business-identity span{font-size:19px;color:var(--muted)}
.business-metrics{display:grid;grid-template-columns:1.1fr 1fr;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:19px 0;gap:20px}
.business-metrics>div+div{border-left:1px solid var(--line);padding-left:25px}.business-metrics span{display:block;color:var(--muted);font-size:17px;margin-bottom:10px}.business-metrics strong{display:block;font-size:46px;line-height:1.1;color:var(--red)}.business-metrics small{font-size:21px;font-weight:400}
.request-composition{flex:1;display:flex;flex-direction:column;gap:14px}.request-stack{display:flex;flex-direction:column;gap:8px}.request-stack>div{display:grid;grid-template-columns:120px 1fr;gap:12px;background:var(--pale);padding:12px 15px;font-size:17px}.request-stack b{color:var(--blue)}.request-stack span{color:#515b68}
.business-content .sub-value{margin-top:auto}.target-content{padding:20px 24px;gap:22px}.target-table{width:100%;border-collapse:collapse}.target-table th{font-size:16px;color:var(--muted);font-weight:400;padding:12px 5px;border-bottom:1px solid var(--line)}.target-table th:first-child{text-align:left}.target-table td{padding:25px 5px;border-bottom:1px solid var(--line);text-align:center;font-size:29px}.target-table td:first-child{text-align:left;font-size:21px;font-weight:700}.target-table small{font-size:18px}.target-table .target-number{font-size:34px;font-weight:700;color:var(--red)}.target-table .target-arrow{color:#9ba3af;font-size:24px}.target-table .not-given{color:#aeb4bc}
.target-question{margin-top:auto;background:var(--pale);padding:19px 22px}.target-question strong{font-size:21px}.target-question p{font-size:20px;margin:13px 0 0;display:flex;align-items:center;gap:12px}.target-question p span{color:var(--red);font-weight:700;font-size:24px}
.tool-content{gap:17px}.tool-content .compare{min-height:112px;flex:none}.tool-content .compare-box{font-size:18px;line-height:1.6;padding:12px 15px}.tool-content .compare-box.now{padding-top:10px}.tool-content .compare-label{font-size:13px;line-height:1.2}.tool-content .mechanism-title{font-size:20px;margin-top:6px}
.simulator-flow{display:grid;grid-template-columns:1.1fr 24px 1fr 24px 1fr;align-items:center;gap:4px}.simulator-flow>div{background:var(--blue-wash);border:1px solid #c8d5df;text-align:center;padding:14px 8px}.simulator-flow strong{font-size:20px;display:block}.simulator-flow small{display:block;color:var(--muted);font-size:14px;margin-top:7px}.simulator-flow>span{color:#9aa3ad;font-size:24px;text-align:center}
.prefix-demo{border:1px solid var(--line);padding:17px 20px}.diagram-caption{font-size:16px;color:#5c6571;line-height:1.5;margin-bottom:15px}.prefix-row{display:flex;gap:10px;align-items:center;margin-top:12px}.prefix-row>span{width:70px;font-size:17px;flex:none}.block{display:block;border:1px solid #b6c6d2;background:var(--blue-wash);padding:12px 10px;text-align:center;font-style:normal;font-size:20px;flex:1}.block.task{flex:1.6}.block.hit,.key.hit{background:var(--green-wash);border-color:#9cb8a9;color:var(--green)}.block.task,.key.task{background:var(--red-wash);border-color:#e3b4af;color:var(--red)}.prefix-legend{display:flex;justify-content:center;gap:25px;font-size:14px;color:var(--muted);margin-top:17px}.prefix-legend>span{display:flex;align-items:center;gap:7px}.key{display:inline-block;width:13px;height:13px;border:1px solid}
.simulator-outputs{display:flex;gap:12px;justify-content:center}.simulator-outputs span{font-size:18px;font-weight:700;color:var(--blue);padding:4px 13px;border-right:1px solid var(--line)}.simulator-outputs span:last-child{border:0}.tool-content .sub-value{margin-top:auto;font-size:20px}
.fit-features{padding:13px 16px;border:1px solid var(--line);background:var(--pale);display:flex;align-items:center;gap:16px;font-size:17px}.fit-features b{font-size:18px;white-space:nowrap}.fit-flow{display:flex;justify-content:center;align-items:center;gap:20px}.fit-model{padding:12px 25px;border:1px solid #cfac65;background:var(--amber-wash);color:var(--amber);font-weight:700;font-size:24px}.fit-flow>span{font-size:24px;color:#9aa3ad}.fit-output{font-size:20px;font-weight:700}.budget-diagram{border-top:1px solid var(--line);padding-top:17px;text-align:center}.budget-line{display:flex;align-items:center;justify-content:center;gap:22px;font-size:19px}.budget-line>span{font-size:26px;color:#9aa3ad}.budget-line small{display:block;font-size:13px;color:var(--muted);margin-top:4px}.budget-down{color:#a0a7b1;font-size:23px;line-height:1;margin:5px 0}.execution-budget{font-size:20px;font-weight:700;color:var(--amber)}.reference-result{text-align:center;background:#fff6e9;border:1px solid #dfc697;padding:12px 20px;line-height:1.45;font-size:17px}.reference-result strong{font-size:23px;color:var(--red)}
.analyzer-grid{grid-template-columns:1.06fr 1fr}.detector-list{padding:9px 22px;display:flex;flex-direction:column;flex:1;min-height:0}.detector-row{display:flex;gap:17px;padding:15px 0;border-bottom:1px solid var(--line);flex:1;align-items:center}.detector-row:last-child{border-bottom:0}.detector-id{font-size:19px;font-weight:700;color:var(--blue);width:43px;flex:none;align-self:flex-start;margin-top:5px;border-right:2px solid #c5d3df}.detector-row h3{font-size:22px;margin:0 0 5px}.detector-row p{font-size:17px;line-height:1.5;color:#5f6875;margin:0}.detector-action{font-size:17px;color:var(--green);line-height:1.5;margin-top:6px}.token-list .detector-id{color:var(--green);border-color:#abc7b7}.token-list .detector-row{padding:25px 0}.token-list .detector-row h3{font-size:24px;margin-bottom:12px}.token-list .detector-row p{font-size:19px;line-height:1.6}.token-list .detector-action{font-size:18px;margin-top:14px}
.analysis-delivery{flex:none;display:flex;justify-content:space-between;align-items:center;padding:15px 23px;background:var(--pale);border-left:4px solid var(--red)}.analysis-delivery>div{flex:1;text-align:center}.analysis-delivery strong{display:block;font-size:21px}.analysis-delivery small{display:block;margin-top:5px;font-size:15px;color:var(--muted)}.analysis-delivery>span{font-size:27px;color:#939eaa}
.outcome-grid{grid-template-columns:1.04fr 1fr}.problem-content{gap:18px}.problem-intro{font-size:24px;line-height:1.55;margin:0}.problem-intro b{color:var(--red)}.real-code{padding:14px 14px;border:1px solid var(--line);display:flex;align-items:center;gap:14px}.real-code>span{font-size:17px;flex:none;color:var(--muted)}.real-code code{font:16px Consolas,monospace;white-space:nowrap}.real-code mark{background:#ffe1dc;color:#ae0000;padding:2px}.break-diagram{padding:17px 0}.break-row{display:flex;align-items:stretch;gap:13px}.break-point{padding:13px 17px;background:var(--red-wash);border:1px solid #e5b5ad;flex:none;text-align:center;font-size:16px;line-height:1.5}.break-point b{font-size:21px;color:var(--red)}.break-arrow{align-self:center;font-size:32px;color:var(--red)}.stable-content{padding:15px;background:var(--pale);border:1px solid var(--line);display:flex;align-items:center;font-size:18px;line-height:1.6}.treatment{border-top:1px solid var(--line);padding-top:19px}.treatment h2{font-size:22px}.treatment p{font-size:20px;line-height:1.7;margin:12px 0 0}.problem-content .sub-value{margin-top:auto}
.outcomes-content{gap:0;padding:7px 25px 22px}.outcome-row{padding:23px 4px;border-bottom:1px solid var(--line)}.outcome-row h2{font-size:22px;margin:0 0 14px}.large-comparison{display:grid;grid-template-columns:1fr 70px 1fr;align-items:center;gap:14px}.large-comparison small{display:block;font-size:14px;color:var(--muted);margin-bottom:5px}.large-comparison strong{font-size:53px;line-height:1.15;font-weight:700;white-space:nowrap}.large-comparison strong span{font-size:29px}.large-comparison .after strong{color:var(--red)}.large-comparison i{font-style:normal;font-size:34px;color:#9aa3ad;text-align:center}.target-achieved{font-size:16px;color:var(--green);margin-top:12px}.ttft-outcome{border:0}.ttft-outcome>div{display:flex;gap:18px;align-items:baseline;font-size:22px}.ttft-outcome strong{font-size:57px;line-height:1.1;color:var(--red)}.ttft-outcome strong span{font-size:29px;margin-left:10px}.outcomes-content .sub-value{margin-top:auto;font-size:21px}
#page-6 h1{font-size:33px;white-space:nowrap}#page-6 .responsibilities{flex:none;margin:4px 0}
/* Fit added explanations within the inherited canvas; retain readable typography. */
.traffic-observation{padding:8px 12px;margin-bottom:9px}.traffic-observation p{line-height:1.35;font-size:20px}.traffic-observation b{font-size:24px}
#page-1 .scenario-guide>div{padding:7px 10px}
.tool-content{padding:18px 22px;gap:13px}.tool-content .sub-value{font-size:18px;padding:12px 13px;line-height:1.5}
.low-hit-list{padding:5px 22px}.low-hit-list .detector-row{padding:8px 0}.low-hit-list h3{line-height:1.25;margin-bottom:3px}.low-hit-list p,.low-hit-list .detector-action{line-height:1.4}.low-hit-list .detector-action{margin-top:3px}
.problem-content{gap:14px;padding:18px 22px}.break-diagram{padding:8px 0}.treatment{padding-top:14px}.problem-content .sub-value{font-size:17px;padding:12px 10px;line-height:1.5}
.outcome-row{padding:18px 4px}.large-comparison strong{display:block;line-height:1.2}.target-table td{padding:22px 5px}
/* User review: one conceptual predictor and a flat, results-led case page. */
.simple-predictor{display:grid;grid-template-columns:1fr 25px 1.05fr 25px 1.2fr;gap:9px;align-items:center;flex:1;min-height:285px;padding:15px 0 22px}
.feature-input{border-left:3px solid var(--blue);padding:12px 14px;background:var(--blue-wash)}.feature-input h3{font-size:20px;margin:0 0 16px}.feature-input>span{display:block;font-size:17px;margin:13px 0;white-space:nowrap;color:#526171}.predict-arrow{font-size:29px;text-align:center;color:#8b96a3}.predict-engine{background:var(--amber-wash);border:1px solid #cfac65;text-align:center;padding:28px 8px}.predict-engine strong{font-size:27px;color:var(--amber)}.predict-engine small{display:block;margin-top:10px;font-size:14px;color:#7e6b47}.predict-result{text-align:center;padding:20px 0}.predict-result strong{display:block;font-size:23px;white-space:nowrap;color:var(--red)}.predict-result>span{display:block;font-size:27px;font-weight:700;color:var(--red);margin-top:14px}
.case-story{display:grid;grid-template-columns:1.22fr 1fr;gap:56px;padding:24px 16px 24px;flex:1;min-height:0}.story-label{font-size:18px;color:var(--muted);margin-bottom:14px}.story-label>span{font-size:20px;font-weight:700;color:var(--red);margin-right:8px}.case-story h2{font-size:28px;margin:0 0 25px;line-height:1.4}.prompt-example{display:grid;grid-template-columns:66px 139px 1fr;gap:10px;align-items:stretch;margin-bottom:13px}.prompt-example>span{font-size:17px;color:var(--muted);align-self:center}.prompt-example code{font:18px Consolas,monospace;background:var(--red-wash);color:var(--red);padding:17px 12px;text-align:center;border-bottom:2px solid #dfaaa4}.prompt-example>div{background:var(--pale);padding:17px 15px;color:#53606c;font-size:17px;white-space:nowrap}.story-evidence{margin:17px 0 0 76px;font-size:14px;line-height:1.5;color:var(--muted)}.case-remedy{border-left:1px solid var(--line);padding-left:45px}.case-remedy p{font-size:23px;line-height:1.8;margin:0 0 24px;color:#55616d}.stable-result{display:flex;align-items:center;gap:20px;border-left:3px solid var(--green);background:var(--green-wash);padding:18px 21px;font-size:23px;color:var(--green)}.stable-result i{font-style:normal;color:#8ba295}.stable-result strong{font-size:24px}
.impact-section{border-top:1px solid var(--line);padding:28px 16px 32px;flex:none}.impact-heading{font-size:19px;color:var(--muted);margin-bottom:30px}.impact-grid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:36px}.impact-item{padding-right:26px}.impact-item+.impact-item{border-left:1px solid var(--line);padding-left:34px}.impact-item h2{font-size:23px;margin:0 0 25px}.impact-values{display:flex;align-items:baseline;gap:17px;white-space:nowrap;min-height:88px}.impact-values .baseline{font-size:31px;color:#646d79}.impact-values .baseline small{font-size:21px}.impact-values i{font-style:normal;font-size:28px;color:#9aa3ad}.impact-values strong{font-size:67px;line-height:1.15;color:var(--red);letter-spacing:-1px}.impact-values strong small{font-size:29px;letter-spacing:0}.decrease-label{font-size:25px;color:#5e6874}.impact-item p{font-size:17px;color:var(--muted);margin:18px 0 0}.impact-item p.goal-exceeded{color:var(--green)}
/* ICSL introduction: vertical narrative, no two-panel split. */
#page-2 .slide-body{gap:0;padding-top:23px}
.business-overview{display:grid;grid-template-columns:1.08fr 1fr 1fr;gap:38px;align-items:center;padding:6px 16px 20px;flex:none}.business-name>strong{font-size:32px;display:block}.business-name>strong>span{font-size:21px;font-weight:400;color:var(--muted);margin-left:12px}.business-name p{font-size:21px;margin:15px 0 0;color:#56616e}.overview-number{padding-left:34px;border-left:1px solid var(--line)}.overview-number>span{font-size:18px;color:var(--muted);display:block;margin-bottom:7px}.overview-number strong{font-size:47px;line-height:1.2;color:var(--red);display:block}.overview-number small{font-size:22px;font-weight:400}
.business-conclusion{margin:5px 16px 22px;font-size:18px;color:#5c6672;line-height:1.6}
.composition-band{padding:18px 16px 25px;border-top:1px solid var(--line);flex:none}.composition-band h2,.mandate-band h2{font-size:22px;margin:0 0 23px}.composition-items{display:grid;grid-template-columns:repeat(4,1fr);gap:22px}.composition-items>div{padding:11px 15px 13px;background:var(--pale);border-top:2px solid #b6c8d6}.composition-items strong{font-size:21px;display:block;color:var(--blue);margin-bottom:10px}.composition-items span{display:block;font-size:16px;color:#63707d;line-height:1.5}
.mandate-band{padding:20px 16px 24px;border-top:1px solid var(--line);flex:1;min-height:0}.mandate-items{display:grid;grid-template-columns:repeat(4,1fr);gap:25px}.mandate-items>div+div{border-left:1px solid var(--line);padding-left:26px}.mandate-items h3{font-size:20px;margin:0 0 19px}.mandate-value{display:flex;gap:14px;align-items:baseline;white-space:nowrap}.mandate-value>span{font-size:28px;color:#69727d}.mandate-value>span.goal-label{font-size:18px}.mandate-value i{font-style:normal;font-size:23px;color:#9ca6b1}.mandate-value strong{font-size:44px;line-height:1.2;color:var(--red)}.mandate-value small{font-size:21px}
.business-questions{display:flex;align-items:center;gap:25px;background:var(--pale);border-left:4px solid var(--red);padding:18px 21px;font-size:20px;flex:none}.business-questions strong{font-size:21px}.business-questions i{font-style:normal;color:#929dac;font-size:26px}.business-scope{padding:12px 16px 0;font-size:13px;flex:none}
@media(max-width:1350px){.toolbar-sub{display:none}.toolbar{padding:0 12px;gap:8px}.tabs button{padding:10px 9px}.toolbar-actions{gap:5px}.tool{padding:7px 8px}.brand{font-size:19px}}
@media(max-width:950px){.toolbar{flex-wrap:wrap;height:88px;justify-content:space-between}.tabs{order:3;width:100%;justify-content:center}.tabs button{padding:7px 9px}.stage{height:calc(100dvh - 138px)}.keyboard-hint,.review-hint{display:none}}
@media print{.slide{position:relative;transform:none}.traffic-observation,.target-question,.prefix-demo,.detector-row,.outcome-row{break-inside:avoid}}
'''
css += '''
.impact-heading{display:flex;align-items:center;justify-content:space-between}
.monitor-demo-link{font-size:18px;font-weight:600;color:var(--red);text-decoration:none;border-bottom:1px solid currentColor;padding:4px 0;line-height:1.4}
.monitor-demo-link:hover{color:#7b1d13}
.monitor-demo-link:focus-visible{outline:2px solid var(--red);outline-offset:5px}
'''
for note in new_notes:
    for node in list(note.find_all(string=True)):
        text = str(node).replace('调用稳定性基线未给出，横线不是零。', '调用稳定性基线未给出，因此仅列目标99.9%。').replace('讲解人自行打开产品界面；本HTML不启动服务。', '点击“打开用户监控”进入原汇报已有演示地址，在新标签页打开；本HTML不启动服务。')
        if text != str(node):
            node.replace_with(text)
soup.style.string = soup.style.get_text() + css
js = soup.script.string
js = js.replace("const titles=['场景与机会','ICSL案例','产品与协作']", 'const titles='+json.dumps(titles,ensure_ascii=False))
js = js.replace(' / 03`',' / 06`').replace('current===2','current===5').replace('[1-3]','[1-6]').replace('show(2)','show(5)')
soup.script.string = js
html = str(soup).replace('<div id="scatter-slot"></div>',raw_svg)
assert len(soup.select('.slide')) == 6
assert len(soup.select('[data-note]')) == 6
assert html.count('class="data-point"') == 77
assert 'scatter-slot' not in html
(OUT/'dist').mkdir(parents=True,exist_ok=True)
(OUT/'dist/index.html').write_bytes(html.encode('utf-8'))
manifest = {
 'date':'2026-11-20','revision':'R3.1','session_id':'01a1d3e3-0c34-7320-bf6f-14438c120aed','status':'awaiting_user_review',
 'source':SOURCE.relative_to(ROOT).as_posix(),'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
 'output_sha256':hashlib.sha256(html.encode('utf-8')).hexdigest(),'slides':6,
 'original_preserved':SOURCE.read_text(encoding='utf-8')==original,'scatter_svg_preserved':raw_svg in html,
 'icsl':{'appid':'com.huawei.icsl.peict.ipa','model_user_label':'GLM-V5.1','requests':1378,'average_input_tokens':28450,'report_ideal_hit':36.25,'user_confirmed_results':{'ideal_hit':'35%→90%+','actual_hit':'11%→70%+','p90_ttft':'降低35秒以上'},'raw_attachment_sha256':'6a3ca98d352bd80f7982a6fbef570fd4c5f19db42e4dadeb37b71907deb63a69'},
 'opening_claims':{'actual_average':'约30%','maximum_gap':'约50%','provenance':'用户提供的候选现网概括，原始统计与GAP单位待核；说明中保留'},
 'ppt_generated':(OUT/'pptx/output/TokenScope_V4_六页汇报_可编辑.pptx').exists(),
 'ppt_authorized_by_user':'修改完成后可以开始制作PPT',
}
(OUT/'authoring/source-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:manifest[k] for k in ['output_sha256','slides','original_preserved','scatter_svg_preserved']},ensure_ascii=True))
