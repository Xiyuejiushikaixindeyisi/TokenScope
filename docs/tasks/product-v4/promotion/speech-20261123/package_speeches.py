# -*- coding: utf-8 -*-
"""Package only the two Markdown speech copies authorized on 2026-11-23."""
from pathlib import Path
import hashlib, json, re, shutil

base = Path(__file__).resolve().parent
root = base.parents[4]
source = json.loads((base/'original-source.json').read_text(encoding='utf-8'))
manifest_path=base/'delivery-manifest.json'
prior=json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {}
prior_outputs={x['name']:x['sha256'] for x in prior.get('outputs',[])}
original_name = 'TokenScope_V4_演讲稿_优化前_重点断句版_20261123.md'
optimized_name = 'TokenScope_V4_演讲稿_优化后_重点断句版_20261123.md'
desktop = Path('C:/Users/ALIENWARE/Desktop/TokenScope_V4_讲稿对照_20261123')
previous_desktop = Path('C:/Users/ALIENWARE/Desktop/TokenScope_V4_六页汇报_审批版_20261120')
protected = [
    base.parent/'huawei-report-r3/dist/index.html',
    base.parent/'huawei-report-r3/pptx/output/TokenScope_V4_六页汇报_可编辑.pptx',
    base.parent/'huawei-report-r3/speech/TOKENSCOPE_V4_SPEECH_15MIN_20261120.md',
    previous_desktop/'TokenScope_V4_六页汇报_审批版.html',
    previous_desktop/'TokenScope_V4_六页汇报_可编辑.pptx',
    previous_desktop/'TokenScope_V4_15分钟演讲稿.md',
]
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
before = {str(p): digest(p) for p in protected}

bold = {
 1:['30%','不同业务需要不同的优化方法','问题证据和可行动的改进方向'],
 2:['28K Token','11%','1、缺乏识别问题的工具','2、缺乏可执行的优化方案'],
 3:['成本更低、效率更高','CPU 上仿真前缀缓存的命中链','“哪里可以复用”','“需要优化到什么水平”'],
 4:['动态字段前置','大工具返回','具体位置','一项可以推进的业务优化工作'],
 6:['一套可以反复使用的工作方法','提升单位算力的有效任务产出'],
 7:['80%以上','几乎为 0%','资源池隔离','提升了 15倍','提升了 3 倍']
}
short = {
 1:['业务场景复杂，','单次输入不长，但请求量大，','总而言之，不同业务需要不同的优化方法。'],
 2:['缓存命中率只有 11%。','在同一个appid内'],
 3:['或者占用推理卡重放请求。','只是后面的任务不同。','输入业务特征，','通过 XGBoost 拟合与目标估算，'],
 4:['一类分析复用为什么受损，','比如把大量日志、文档或表格直接送入模型，','从问题位置、处理建议到前后评估，'],
 6:['产品有四个核心功能：','业务团队：','平台团队：'],
 7:['员工助手存在任务混杂问题，','长输入任务是“工具规划”任务，','短输入任务是“分类、提取、总结”任务，','效果非常明显（如图）：','提升了 15倍；']
}
timing={1:('2分钟','00:00—02:00'),2:('1分30秒','02:00—03:30'),3:('2分30秒','03:30—06:00'),4:('3分钟','06:00—09:00'),6:('1分钟','09:00—10:00'),7:('1分30秒','10:00—11:30')}
tips={1:'30%落重音；四象限分类保持平稳节奏。',2:'两项问题各短停，后续能力介绍不要抢速。',3:'编码、分块、匹配依次指图；左右图切换时停顿。',4:'动态字段、大工具返回放慢；其余分析器略快带过。',6:'功能列表连贯讲述，业务与平台分工分别短停。',7:'80%、0%、15倍、3倍分别留停顿；结果句放慢。'}

text='''# TokenScope V4 演讲稿｜优化前重点断句版

2026年11月23日 · 用户原稿标注副本 · **正文排练预算约11分30秒，另留30秒弹性，约12分钟，不含P5演示。**

## 使用与计时

- 保留用户原稿页标题、正文措辞、数据及顺序，仅增加重点、停顿和用时标记；聊天转义、空行和缩进作排版处理。
- **加粗**为重读；`/`为短停约0.3—0.5秒；`//`为观点或看图停顿约1—2秒。
- 普通叙述按约220—250汉字／分钟排练，数字和结论适当放慢。标记、标题、时间表和引用框提示不朗读。
- 各页用时包含标注停顿，另留30秒弹性；下表是排练预算，最终以试讲计时校准。
- P5演示单独计时，本稿不添加演示内容。演示结束后从P6继续正文计时。

| 页面 | 本页用时 | 正文累计时间 |
| --- | --- | --- |
| P1 现网流量分析 | 2分钟 | 00:00—02:00 |
| P2 ICSL与工具需求 | 1分30秒 | 02:00—03:30 |
| P3 仿真与目标 | 2分30秒 | 03:30—06:00 |
| P4 可执行方案 | 3分钟 | 06:00—09:00 |
| P5 现场演示 | 单独计时 | 正文计时暂停在09:00 |
| P6 产品与协作 | 1分钟 | 09:00—10:00 |
| P7 员工助手成果 | 1分30秒 | 10:00—11:30 |
| 额外弹性 | 30秒 | 约12:00完成正文 |

'''
page_stats=[]
for page in source['pages']:
    n=page['page']; text+='## '+page['title']+'\n\n'
    if n==5:
        text+='> 暂停正文计时，演示单独计时。原稿未提供演示正文，本副本不添加。演示结束后从P6继续，正文累计仍为09:00。\n\n'
        continue
    duration,span=timing[n]
    text+=f'> 本页{duration}｜正文累计{span}。{tips[n]}\n\n'
    annotated=[]
    for raw in page['paragraphs']:
        a=raw
        for phrase in short.get(n,[]):
            if phrase in a: a=a.replace(phrase,phrase+' / ',1)
        for phrase in bold.get(n,[]):
            if phrase in a: a=a.replace(phrase,'**'+phrase+'**',1)
        a=a.replace('\n',' /\n')
        a=re.sub(r' /\s+/', ' /', a)
        a=re.sub(r' /\s*$', '', a)
        a+=' //'
        # Assert annotation removes cleanly without altering even punctuation.
        stripped=re.sub(r'\s+','',a.replace('**','').replace('/',''))
        assert stripped==re.sub(r'\s+','',raw), (n,raw)
        annotated.append(a)
    text+='\n\n'.join(annotated)+'\n\n'
    body='\n'.join(page['paragraphs'])
    page_stats.append({'page':n,'han':len(re.findall(r'[\u4e00-\u9fff]',body)),'source_text_match_after_removing_annotations':True})
(base/original_name).write_bytes(text.encode('utf-8'))

optimized=(base/optimized_name).read_text(encoding='utf-8')
optimized_stats=[]
for chunk in re.split(r'(?m)^## P',optimized)[1:]:
    n=int(chunk[0])
    body='\n'.join(line for line in chunk.splitlines()[1:] if not line.startswith('>'))
    if n!=5:
        optimized_stats.append({'page':n,'han':len(re.findall(r'[\u4e00-\u9fff]',body)),'short_pauses':len(re.findall(r'(?<!/)/(?!/)',body)),'long_pauses':body.count('//')})
assert len(optimized_stats)==6
assert sum(s['han'] for s in optimized_stats)<3200
assert '单位算力tokens提升了15倍' in optimized.replace('**','')
assert '缓存命中率提升了3倍' in optimized.replace('**','')
assert '80%以上' in optimized and '几乎为0%' in optimized

desktop.mkdir(parents=True,exist_ok=True)
deliveries=[]
for name in [optimized_name,original_name]:
    src=base/name; dst=desktop/name
    if dst.exists(): assert digest(dst) in [digest(src),prior_outputs.get(name)], 'Desktop copy changed externally; do not overwrite.'
    shutil.copy2(src,dst)
    assert src.read_bytes()==dst.read_bytes()
    deliveries.append({'name':name,'desktop':str(dst),'sha256':digest(src)})
assert before=={str(p):digest(p) for p in protected}
manifest={'date':'2026-11-23','session_id':'01a1d3e3-0c34-7320-bf6f-14438c120aed',
 'authorization':'用户认可优化方案；两份独立Markdown；P7保留原数据口径；原稿及HTML/PPT不改',
 'original_body_han':sum(s['han'] for s in page_stats),'original_page_checks':page_stats,
 'optimized_body_han':sum(s['han'] for s in optimized_stats),'optimized_page_counts':optimized_stats,
 'timing':'原稿11:30+00:30弹性；优化稿14:00+01:00弹性；均不含演示。按文字和标记估算，非实人口播。',
 'p7_metric_definition':'沿用户原单位算力tokens及提升了15倍／3倍，不改为Token/s/卡、达到倍数或新增前后绝对值',
 'protected_files_unchanged':before,'outputs':deliveries}
(base/'delivery-manifest.json').write_bytes((json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
print(json.dumps({'original_pages':page_stats,'optimized_pages':optimized_stats,'totals':[manifest['original_body_han'],manifest['optimized_body_han']],'outputs':deliveries},ensure_ascii=False,indent=2))
