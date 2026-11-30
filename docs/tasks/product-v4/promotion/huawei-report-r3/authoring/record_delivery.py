"""Update the reporting session's scoped records; preserve other sessions' text."""
from pathlib import Path
import json

root = Path(__file__).resolve().parents[6]
base = Path(__file__).resolve().parents[1]
def replace_once(path, old, new):
    p=root/path
    s=p.read_text(encoding='utf-8')
    assert s.count(old)==1, (path,old[:60],s.count(old))
    p.write_text(s.replace(old,new,1),encoding='utf-8')
def prepend_section(path, content):
    p=root/path
    s=p.read_text(encoding='utf-8')
    title,rest=s.split('\n',1)
    assert content not in s
    p.write_text(title+'\n\n'+content+'\n'+rest,encoding='utf-8')

p=root/'memory/CURRENT.md'
s=p.read_text(encoding='utf-8')
old=next(x for x in s.split('\n\n') if x.startswith('**2026-11-20最新：领导汇报六页方案'))
new='**2026-11-20最新交付：六页华为风HTML R3.1及可编辑PPT已放Windows桌面。** 用户逐页评审后要求重排第2／5页、简化第3页为“输入特征→XGBoost→KV Cache Hit”，第5页增加“打开用户监控”，并明确“修改完成后可以开始制作PPT”。主会话已完成，成品待评审；[HTML与文件](../docs/tasks/product-v4/promotion/huawei-report-r3/README.md) · [PPT与核对](../docs/tasks/product-v4/promotion/huawei-report-r3/pptx/README.md) · [审核记录](../docs/tasks/product-v4/reviews/V4_HUAWEI_REPORT_R3_20261120.md)。ICSL任务目标与用户确认三项成果分开，演示沿原本机入口，旧102条样本仅演示操作。原R2及R3初稿保留；无产品修改、服务、现场执行、commit或push。'
replace_once('memory/CURRENT.md',old,new)

replace_once('memory/SESSIONS.md','三页PPT／HTML已交桌面；11-20追加用户六页安排，核对仿真参考及5＋3分析器，记录供方案专线接续。保留统筹／审核／交付；当前仅方案，不改HTML/PPT、不commit/push','11-20按用户六页安排和逐页评审完成HTML R3.1，补第5页演示链接；用户明确授权后完成六页可编辑PPT，均已交桌面，待成品评审。保留统筹／审核／交付；无产品修改、服务、commit/push')
replace_once('docs/README.md','| V4领导汇报逐页方案（11-20最新） | [六页最新安排](tasks/product-v4/reviews/SIX_PAGE_REPORT_ALIGNMENT_20261120.md) · [独立方案session入口](tasks/product-v4/report-planning/ENTRY.md)；华为风扩展微调，现网一页＋ICSL四页＋产品协作一页；当前只讨论方案，不修改HTML/PPT |','| V4六页领导汇报（11-20最新交付） | [HTML R3.1与桌面文件](tasks/product-v4/promotion/huawei-report-r3/README.md) · [六页可编辑PPT](tasks/product-v4/promotion/huawei-report-r3/pptx/README.md) · [审核记录](tasks/product-v4/reviews/V4_HUAWEI_REPORT_R3_20261120.md)；现网一页＋ICSL四页＋产品协作一页，按用户评审修改并获准转PPT，成品待评审 |')

entry=root/'docs/tasks/product-v4/ENTRY.md'
s=entry.read_text(encoding='utf-8')
start=s.index('**2026-11-20案例补充：')
end=s.index('**2026-11-19桌面交付：')
s=s[:start]+'''**2026-11-20最新交付：六页HTML R3.1和对应可编辑PPT已完成并交Windows桌面，待用户评审。** [打开HTML](promotion/huawei-report-r3/dist/index.html) · [文件与内容](promotion/huawei-report-r3/README.md) · [PPT与检查](promotion/huawei-report-r3/pptx/README.md) · [审核记录](reviews/V4_HUAWEI_REPORT_R3_20261120.md)。桌面目录 `TokenScope_V4_六页汇报_审批版_20261120`。用户先启动HTML，再逐页要求重排第2／5页、简化第3页，第5页新增“打开用户监控”；最新明确“修改完成后可以开始制作PPT”，主会话已执行。批准制作不等于成品评审通过。

六页为现网机会→ICSL业务目标→识别工具→5＋3分析器→ICSL效果与演示→产品协作，保留华为风。依据[六页安排](reviews/SIX_PAGE_REPORT_ALIGNMENT_20261120.md)及[ICSL底稿](reviews/ICSL_REAL_CASE_EVIDENCE_20261120.md)，真实任务目标与用户确认的理想约35%→90%+、现网11%→70%+、P90 TTFT降低35秒以上分开。旧102条样本仅演示操作。原R2／R3初稿及研究原件保持，未改产品、启动服务、现场运行、commit或push。方案专线职责保持，通过共享文档接续，未发送消息。

'''+s[end:]
entry.write_text(s,encoding='utf-8')

prepend_section('memory/tasks/product-v4.md','''## 11月20日最新：六页HTML R3.1与可编辑PPT已交桌面

本人Windows SESSION／THREAD再次核实为01a1d3e3-0c34-7320-bf6f-14438c120aed，仍负责主会话汇报统筹／审核／交付。用户依次授权HTML制作、提出三处版式修改、要求第5页“打开用户监控”，最后明确“修改完成后可以开始制作PPT”。已完成六页HTML与PPT，成品待用户评审，不记录为最终通过。

第2页改上下分层：画像、请求构成、任务令、两个问题；第3页按用户意图仅展示输入特征→XGBoost→KV Cache Hit参考目标，工程口径留备注；第5页上部问题与治理、下部三项成果，并在成果标题右侧放演示链接。其余页保持，原R2与R3初稿保留。演示链接沿R1既有localhost:18002的com.huawei.icsl.base样本，不冒充GLM-V5.1真实结果，不启动服务。

Windows桌面目录 `C:\\Users\\ALIENWARE\\Desktop\\TokenScope_V4_六页汇报_审批版_20261120` 包含对应HTML及六页可编辑PPT。[HTML与来源](../../docs/tasks/product-v4/promotion/huawei-report-r3/README.md) · [PPT交付](../../docs/tasks/product-v4/promotion/huawei-report-r3/pptx/README.md) · [审核](../../docs/tasks/product-v4/reviews/V4_HUAWEI_REPORT_R3_20261120.md)。885原生形状／380文字对象／77散点，六页备注和第5页超链接保留，未用整页图片。HTML三窗口18页面检查、交互、本地链接检查通过；PPT包结构／字体／重新导入／逐项文字一致，WPS六页放映目视通过。四个文本框相邻告警为数字与单位，实显无重叠。

本轮只改汇报副本及主线记录，不改产品、两研究原件或其他线个人文档；未委派新agent、发送消息、启动服务、执行现场任务、构建、commit或push。后续继续按用户逐页评审修订这一版。''')

replace_once('docs/tasks/product-v4/reviews/SIX_PAGE_REPORT_ALIGNMENT_20261120.md','记录本轮用户安排及主会话建议，供方案专线接续；不是成品审批或实施授权。现有 HTML/PPT 未修改。','记录用户安排及主会话建议，供方案专线接续。最新：用户启动HTML、逐页修改后明确授权制作PPT，已完成[六页R3.1 HTML及PPT](../promotion/huawei-report-r3/README.md)，成品待评审。下文初稿布局以本页最新评审补充为准。')
replace_once('docs/tasks/product-v4/reviews/SIX_PAGE_REPORT_ALIGNMENT_20261120.md','## 1. 本轮用户决定','''## 最新评审补充（覆盖初稿布局）

- 第2页内容保持，取消左右两块，改为画像→请求构成→任务令→两个待解决问题的纵向顺序。
- 第3页右图仅表达“输入特征→XGBoost→KV Cache Hit参考目标”，不展示准确训练／反算结构；工程解释留备注，不宣称已训练校准。
- 第5页改为上部问题与治理、下部三项成果，增加“打开用户监控”超链接，沿既有本机演示地址。原样本与真实成果分开。
- 用户已明确“修改完成后可以开始制作PPT”；六页HTML与PPT均已制作并交桌面，待评审。原三页及R3初稿保留。

## 1. 本轮用户决定''')
replace_once('docs/tasks/product-v4/reviews/SIX_PAGE_REPORT_ALIGNMENT_20261120.md','- 当前继续讨论。后续流程为方案细化→HTML供用户审批→用户最终确认后转PPT。当前不制作HTML/PPT，不重新启动实验或产品开发。','- 先方案、后HTML、再按用户明确授权转PPT的流程已执行；成品见最新交付。未重新启动实验或产品开发。')
replace_once('docs/tasks/product-v4/reviews/ICSL_REAL_CASE_EVIDENCE_20261120.md','当前为方案底稿，未修改HTML/PPT。','本底稿的事实与来源已进入[六页HTML R3.1及PPT](../promotion/huawei-report-r3/README.md)，成品待用户评审；原证据不改。')
replace_once('docs/tasks/product-v4/reviews/ICSL_REAL_CASE_EVIDENCE_20261120.md','已保存唯一附件原件与本底稿，并更新主方案、入口及本人记忆。方案专线可从全局入口读取；本轮不直接覆盖专线D0，不发送跨会话消息，不修改既有HTML/PPT，不commit/push。','已保存唯一附件原件与本底稿，并更新主方案、入口及本人记忆。用户随后授权制作并修改六页HTML，进一步授权转PPT，成品见R3.1入口；原版保留。方案专线可从全局入口读取，不直接覆盖专线D0，不发送跨会话消息，不commit/push。')

print('Scoped reporting entries and memory updated')
