# -*- coding: utf-8 -*-
"""Create the approved V4 reporting copy; never write to the V3 source."""
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[6]
OUT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'docs/tasks/product-v3/promotion/huawei-demo-r2/dist/index.html'
html = SOURCE.read_text(encoding='utf-8')
original = html

def replace(old, new, count=1):
    global html
    assert html.count(old) == count, (old[:100], html.count(old), count)
    html = html.replace(old, new)

def section(n, transform):
    global html
    pattern = rf'(<section class="slide" id="page-{n}".*?</section>)'
    m = re.search(pattern, html, re.S)
    assert m
    html = html[:m.start()] + transform(m[0]) + html[m.end():]

replace('<title>TokenScope · 业务汇报（现场数据版）</title>', '<title>TokenScope V4 · 业务汇报（评审版）</title>')
replace('业务汇报 · 现场数据版', '业务汇报 · V4 评审版')
replace('11月9日回传已填入 · 长度10K暂作观察线', 'V4 · 2026-11-16 · 评审版')

# Keep the original four modules, two-party collaboration and flow positions.
replace('TokenScope：让业务查问题有依据，让平台<em>优化有方向</em>', 'TokenScope：以KV Cache优化连接<em>业务效果与算力效率</em>')
replace('TOKEN SCOPE / 产品与业务逻辑', 'TOKEN SCOPE / 企业MaaS流量洞察与缓存复用优化')
replace('识别异常用户 / 实例', '识别复用与效率问题')
replace('命中率 · 请求分布 · 流量', '调用需求 · 命中率 · 工作量')
replace('业务修复 · 平台调优 · 结果复核', '业务效果 · 服务效率 · 结果复核')
replace('逐 <b>appid × 模型</b> 了解用户行为<br>依据问题证据与修改方案，改进应用请求组织', '提供<b>任务目标、Prompt与工具语义</b><br>优化请求与工作流，反馈准确率和任务效果')
replace('逐 <b>实例 UUID</b> 找到负载与命中差距<br>验证路由、压测、并发配置，改善吞吐与时延', 'MaaS连接业务需求与<b>AI Infra承载能力</b><br>结合缓存与负载，改善命中、TTFT和吞吐')
replace('现网负载 → 可复用空间 → 可执行改进', 'TokenScope提供证据与评估，业务与平台共同优化')
replace('企业 MaaS · Token监控与运营分析', 'MaaS信息中枢：连接业务需求、调用行为与模型服务能力')
replace('<strong>业务价值</strong><span>用同一份现网证据，减少反复排查、跨团队沟通与优化试错</span>', '<strong>共同目标</strong><span>改善KV Cache复用与服务效率，提升单位算力的有效任务产出</span>')

# Keep the ICSL two-column story and every existing product link.
replace('从“命中率低”到“改哪里、提升多少”，<em>让优化可执行</em>', '从发现问题到验证改善，<em>让优化可执行</em>')
replace('得到当前请求组织的复用上限', '评估当前请求组织的理想复用')
replace('【重放耗时待核】', '需要模型推理资源')
replace('资源配置与重放范围待补', '适用于真实推理表现验证')
replace('【全量耗时待核】', 'CPU完成复用评估')
replace('历史业务闭环周期：【优化前待核】 → 【优化后待核】', 'TokenScope定位与评估 · 业务方确认语义和改法')
replace('102条完整评估', '102条合成样本', count=1)
replace('案例来源：ICSL场景构造样本的本机完整链路验证，GLM-5.2 / 102条；35.95%→90.16%为仿真结果。线上时延、吞吐、历史排障周期及全量性能数据待补。链接指向本机已有成果。', '案例来源：ICSL合成场景，GLM-5.2，完整102条同集合实算；35.95% → 90.16%为理想命中率。监控 → L1证据 → 改法 → 前后评估，链接沿用本机已有成果。')

# Keep all four business columns and model bands. Add outcomes inside the existing strip.
replace('已分析<em>67个业务appid</em>，覆盖三大主流模型系列', '<em>67个业务appid</em>：调用需求不同，优化路径不同')
replace('已关联业务产品<small>15个appid已关联名称；52个待关联</small></div><div class="big-placeholder verified">15<small>个', 'appid × 模型分组<small>同一业务可使用不同模型</small></div><div class="big-placeholder verified">77<small>组')
replace('<span class="section-label">业务产品矩阵</span><span class="tag">8个产品按名称初分至四领域 · 7个已知产品跨域 / 归属待确认</span>', '<span class="section-label">企业多业务共用MaaS</span><span class="minor">问答 · 分类 · 信息提取 · 工具规划 · 多轮Agent：同一appid也可能混合调用</span>')
replace('<strong>推广价值</strong><span>同一套分析方法，跨业务找问题、给证据、推动协同改进</span>', '<strong>已有效果</strong><span class="v4-results"><span>模板优化：理想命中 <b>+20.57个百分点</b><small>newalliance · 72条样本 · 最高单项方案</small></span><span>员工助手：现网命中改善 <b>30%</b><small>工具规划任务单独迁移至Qwen 3.8 · 用户确认</small></span></span>')
replace('来源：11月9日只读回传 + appid产品对照表；已排除ICSL构造样本。领域按产品名称初分，非组织归属确认；未关联对象仍计入67个appid及请求总数。此为已分析范围，不代表企业全量覆盖率。', '覆盖：2026-10-20约2小时Trace；15个appid已关联产品名，四领域按名称初分。效果：C04真实业务样本实算、11月16日用户确认；详细证据见讲解说明。')
replace('真实结果 → 关联产品 → 汇总领域；完整明细见讲解与数据说明', '四象限发现问题，调用类型解释需求，appid索引证据')

# Keep the scatterplot byte-for-byte and the existing left/right geometry.
replace('按场景选择优化策略，优先协同改善<em>长输入、低命中</em>业务', '从流量洞察走向协同治理：<em>三项业务优化、一项平台方向</em>')
replace('真实负载 / 场景分类与优化机会', '真实负载 / 治理方案、协作对象与已有成果')
old_column = re.search(r' <div class="case-column">.*?\n </div>\n</div><div class="value-strip">', html, re.S)
assert old_column
employee = re.search(r'  <div class="employee-panel">.*?</div></div>\n </div>', old_column[0], re.S)[0].rsplit('\n </div>', 1)[0]
new_column = ''' <div class="case-column v4-actions">
  <article class="candidate-panel v4-action"><div class="candidate-title">01 长输入、低命中 <span class="tag">模板治理</span></div><p><b>做法：</b>调整session clock等动态字段，稳定可复用前缀。</p><p class="v4-object">对象：员工助手、S010320、ilegal、newalliance、aidp_dg06</p><p><b>协作：</b>业务负责人、Prompt维护者、TokenScope</p><div class="v4-outcome">理想命中最高单项 <b>+20.57个百分点</b><small>员工助手clock最高单项 +11.34个百分点</small></div></article>
  <article class="candidate-panel v4-action"><div class="candidate-title">02 短输入、低命中 <span class="tag">按调用任务治理</span></div><p><b>做法：</b>员工助手工具规划任务单独迁移至Qwen 3.8。</p><p class="v4-object">对象：员工助手重点；合同业务同步研究任务分类</p><p><b>协作：</b>业务负责人、工作流／Agent开发者、MaaS</p><div class="v4-outcome">员工助手现网KV Cache命中改善 <b>30%</b><small>11月16日用户确认的现网结果</small></div></article>
  <article class="employee-panel v4-action"><div class="candidate-title">03 长输入、高命中、长尾 <span class="tag">工具与上下文治理</span></div><p><b>做法：</b>收窄工具返回、按需取详情、整理必要历史。</p><p class="v4-object">对象：天舟重点；datalinkpro、notify_message</p><p><b>协作：</b>业务负责人、Agent开发者、工具维护者</p><div class="v4-outcome">已定位：单次grep返回 <b>202,071字符</b><small>datalinkpro真实样本 · 具体治理依据</small></div></article>
  <article class="employee-panel v4-action"><div class="candidate-title">04 MaaS平台架构方向 <span class="tag">方向评审</span></div><p><b>方向：</b>场景表达服务需求，缓存位置与实时工作量参与承载。</p><p class="v4-object">试点：DeepSeek · uiplus.wa / ioc.global</p><p><b>协作：</b>MaaS、GB／GF、AI Infra、架构同事</p><div class="v4-outcome">实际命中 <b>79.18%</b> · TTFT P50 <b>3.092秒</b><small>成功集合；2,814/2,911完成 · 85服务失败，见说明</small></div></article>
 </div>
</div><div class="value-strip">'''
html = html[:old_column.start()] + new_column + html[old_column.end():]
replace('<strong>下一步</strong><span>从真实负载找到关键对象，让业务协同和平台优化各有重点</span>', '<strong>AI治理</strong><span>MaaS牵引适合的Chatbot向Agent演进，共同改善业务效果与服务效率</span>')
replace('<b>长高 / 编码与工具Agent等</b><span>关注剩余计算、路由与并发</span>', '<b>长高 · 31组 / 14.08%请求</b><span>识别必要长任务与工具、历史负担</span>')
replace('<b>短低 / 问答、搜索、提取等</b><span>关注负载适配、SLO与排队</span>', '<b>短低 · 23组 / 82.89%请求</b><span>识别混合任务，按调用需求治理</span>')
replace('<b>短高 / 固定模板等</b><span>关注高频调用与执行效率</span>', '<b>短高 · 9组 / 0.85%请求</b><span>保持有效复用，关注服务效率</span>')
replace('<b>长低 / 业务协同重点</b><span>核查动态前缀、工具与消息问题</span>', '<b>长低 · 14组 / 2.19%请求</b><span>调整动态前缀与模板组织</span>')
replace('命中分界50%；10K为临时长度观察线，正式分界待定。场景举例不等于任务识别；长低不代表一定可修复。重叠点不偏移，完整明细见说明。', '四象限是发现入口：50%理想命中、10K平均输入观察线；占比按150,698条请求。任务语义结合抽样和业务确认，明细见说明。')

# Only local styling for the newly filled content areas; original CSS and JS retained.
css = '''
/* V4: fill existing content areas; preserve slide, navigation and chart geometry. */
.v4-results{display:flex;flex:1;justify-content:space-between;gap:24px;font-size:20px;line-height:1.4}
.v4-results b{color:var(--red)}.v4-results small{display:block;font-size:13px;color:var(--muted);font-weight:400;margin-top:4px}
#page-3 .business-list{padding:12px 18px;gap:9px}
.case-column.v4-actions{grid-template-rows:repeat(4,1fr);gap:10px}
.v4-action{padding:11px 14px;gap:4px;justify-content:center;min-height:0}
.v4-action .candidate-title{font-size:18px;line-height:1.3;display:flex;align-items:center;justify-content:space-between;gap:5px}
.v4-action p{margin:0;font-size:14px;line-height:1.4}.v4-action p.v4-object{font-size:12px;color:var(--muted)}
.v4-outcome{font-size:15px;line-height:1.35;color:var(--ink);margin-top:2px}.v4-outcome b{color:var(--red);font-size:19px}
.v4-outcome small{display:block;font-size:11px;color:var(--muted);margin-top:2px}
.notes .employee-panel{max-width:680px;margin:12px 0}.notes .employee-hist{min-height:170px}
.notes .v4-source-links{display:flex;gap:10px 22px;flex-wrap:wrap}.notes a{color:var(--blue)}
'''
replace('</style>', css + '</style>')

def note(n, inner):
    global html
    # Use the following note boundary rather than nested divs.
    pattern = rf'(<div class="note-content" data-note="{n}"[^>]*>).*?(?=\n <div class="note-content" data-note="{n+1}")'
    html, count = re.subn(pattern, lambda m: m[1]+inner+'</div>', html, flags=re.S)
    assert count == 1

note(0, '''<p><b>建议讲解3分钟。</b>TokenScope的核心是帮助企业改善KV cache复用，通过服务效率改善，服务于单位算力的有效任务产出。企业既有问答，也有判断、提取、工具规划和多轮Agent；请求与完整任务分开理解。</p><p>业务方解释任务目标、模板和工具语义，并反馈准确率与任务质量；TokenScope提供流量证据、原因分析、候选改法和效果评估；MaaS与AI Infra负责模型服务和承载策略。MaaS作为信息中枢，牵引适合业务从Chatbot走向Agent，是协作方向。</p><p>理想命中、实际cached、req/s与任务／卡分钟各有口径。准确率及单卡任务产出是共同目标，不用命中率改善替代其实测结果。</p><p>保留原产品架构位置：XGBoost、Hybrid为演进能力；图中的MLA/GDA/CSA名称不表示所有新模型资产和模式均已核验兼容。</p>''')
note(1, '''<p><b>建议讲解与演示6分钟。</b>沿用户监控→L1→证据→改法→前后评估，讲一个完整故事：TokenScope定位复用破坏位置，业务方确认语义和改法，再用同一请求集合比较理想命中。</p><p>ICSL为合成场景、GLM-5.2、完整102条；移除system首行billing内容后，理想命中35.949479%→90.156355%，增加54.21个百分点。它是合成实算，不计入真实业务覆盖。</p><p>六clock真实业务方案见第四页，不能与本案例混成一个收益。L4原因分组受限造成stopped，不表示已发布方案没有算完。</p><p>两个按钮保留原localhost:18002成果链接，仅点击时打开。本HTML不启动服务、不调用分析API；演示时使用对应已有成果环境。</p>''')

replace('<div class="note-content" data-note="2" hidden>', '''<div class="note-content" data-note="2" hidden><p><b>V4讲解重点（约3分钟）：</b>先让领导理解企业业务跨度，再解释同一appid中也有不同调用目的。员工助手抽样已识别分类判断、会议要素提取、工具规划等调用；Agent通常把任务拆成规划、工具调用、结果读取和后续判断，多轮请求携带稳定指令及已有上下文，形成复用机会。</p><p>newalliance父集合104条、分析72条，C04摘要给出最高单项理想命中提升20.57个百分点。员工助手另一真实样本为父1047／样本73，最高单clock31.93%→43.27%，增加11.34个百分点；六种模板方案独立、不求和。</p><p><b>11月16日用户确认：</b>“现网命中改善30%，把工具规划任务单独迁移到Qwen 3.8上，kv cache hit提升。”本稿保留30%原口径，不转换成增加30个百分点，不推算优化前后绝对值；不与旧Qwen3.6样本切分回放合并。该结果来源为业务确认，不冒充本机对新模型的实测。</p>''')
replace('建议讲解约2分钟。', '原覆盖数据说明：')

replace('<div class="note-content" data-note="3" hidden>', '''<div class="note-content" data-note="3" hidden><p><b>V4讲解重点（约5分钟）：</b>按三项业务治理和一项平台方向讲“做什么、找谁、已有何种证据”。本版按用户决定不编排完成日期或验收计划。业务准确率、任务完成质量与平台命中、TTFT、TPOT、吞吐共同观察。</p><p><b>长低：</b>员工助手／S010320／ilegal／newalliance／aidp_dg06五组并列，具体字段改法由业务语义确定；已显示的20.57和11.34为各自样本最高单项理想收益，不能相加。<b>短低：</b>员工助手工具规划任务迁移Qwen 3.8后的30%为用户确认的现网改善；合同业务作为同期研究对象，不分摊这项收益。</p><p><b>长高长尾：</b>天舟、datalinkpro、notify_message已有具体工具与历史内容证据。datalinkpro × Qwen3.6，SRI22095，msg[13]单条grep返回202,071字符（报告称100条匹配行），整请求输入129,088 Token。前者是已定位的内容规模，不是已减少的Token数。治理方向是收窄查询、按需取详情和整理必要历史。</p><p><b>平台方向：</b>场景决定服务策略，长度和实时负载决定承载能力。GB跨MA决策与GF在MA内负载协同；现网独立MA之间没有可用的共享KV条件。三架构研究作为方向评审参考，不作为已实施新架构。</p><p><b>P3-5试点原口径：</b>DeepSeek两个appid为com.huawei.ucd.uiplus.wa和com.huawei.cloud.ioc.global，独占既有MA、历史两小时1×时序重放、输出上限1024。成功集合实际Token加权命中79.18%，客户端TTFT P50/P90 3.092/5.390秒，TPOT P50/P90 32.42/44.93毫秒；成功输出788,583 Token／整轮7213.433秒≈109.32 Token/s。</p><p>协议完成2,814/2,911（96.67%）；12条context 400、85条服务失败，后者集中在末5分钟104条派发中。上述读数不作为相对现网提速、承载验收通过或任务完成率；用户已决定试点收口，不追加实验。</p><div class="v4-source-links"><a href="../../../traffic/PRODUCTION_TRAFFIC_AND_USER_OPTIMIZATION.html" target="_blank" rel="noopener">现网流量与用户协同研究 ↗</a><a href="../../../maas/SCENARIO_ROUTING_MAAS_ARCHITECTURE.html" target="_blank" rel="noopener">MaaS架构与试点研究 ↗</a><a href="../../../../delivery/V3_C04_SUPPLEMENT_REVIEW_AND_CLOSE_20261113.md" target="_blank" rel="noopener">C04补证核对 ↗</a><a href="../../../../../huawei/HUAWEI_V4_TRAFFIC_R2_STAGE2_TOOL_EVIDENCE.md" target="_blank" rel="noopener">工具内容原始证据 ↗</a><a href="../../../../../huawei/HUAWEI_V4_P3_5_TWO_HOUR_REPLAY_RESULTS.md" target="_blank" rel="noopener">P3-5原始回传 ↗</a></div>''' + '<details><summary>原员工助手DeepSeek分布与现场链接</summary>'+employee+'</details>')
replace('建议讲解约4分钟。</b>50%为已确认命中率分界；', '原散点统计口径：</b>50%为理想命中率分界；')
replace('右侧已有5K直方图', '本说明保留原5K直方图')
replace('低命中原因尚未在此报告中诊断，不能认定员工助手具有CCH问题。任务语义、可修复性与SLO承诺需分别确认。', '四象限原报告与后续73条clock样本不是同一统计集合；原34.81%不替代后续样本31.93%的对照基线。')
replace('内容基线：2026-11-09四页方案 + TOKENSCOPE_PROMOTION_READONLY_20261109.md + appid产品对照表。离线静态报告，无自动接口调用。CPU/GPU耗时、历史闭环周期及线上收益仍待补证；演进功能保持标注。', 'V4评审版 · 2026-11-16。沿用V3华为风原稿的四页结构、CSS基线、交互与真实散点；补充两份V4高优先级研究、C04证据及用户确认的Qwen 3.8现网改善。原版保留。来源与数字口径详见本页说明；离线静态报告，无自动接口调用。')

assert re.search(r'<script>(.*?)</script>', original, re.S)[1] == re.search(r'<script>(.*?)</script>', html, re.S)[1]
assert re.search(r'<svg class="quad-chart".*?</svg>', original, re.S)[0] == re.search(r'<svg class="quad-chart".*?</svg>', html, re.S)[0]
(OUT/'dist').mkdir(parents=True, exist_ok=True)
(OUT/'dist/index.html').write_bytes(html.encode('utf-8'))
metadata = {'date':'2026-11-16','session_id':'01a1d3e3-0c34-7320-bf6f-14438c120aed','source':str(SOURCE.relative_to(ROOT)), 'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(), 'v4_sha256':hashlib.sha256((OUT/'dist/index.html').read_bytes()).hexdigest(),'original_script_identical':True,'scatterplot_identical':True,'original_preserved': SOURCE.read_text(encoding='utf-8') == original}
(OUT/'authoring/source-manifest.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(metadata,ensure_ascii=True))
