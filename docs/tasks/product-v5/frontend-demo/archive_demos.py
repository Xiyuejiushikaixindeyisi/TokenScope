"""Retire byte-verified old demo working copies into project achieve.
Run once, after the unified HTML passes QA. Historical paths become redirect stubs.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
ARCHIVE=ROOT/'achieve/2026-11-26/v5-demo-consolidation'
rels=[
 'docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r1',
 'docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r2',
 'docs/tasks/product-v5/kv-cache/demo-r1',
 'docs/tasks/product-v5/kv-cache/demo-r2',
]
assert (HERE/'qa/result.json').exists()
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
records=[]
for rel in rels:
    source=(ROOT/rel).resolve()
    archived=(ARCHIVE/rel).resolve()
    # Confirm exact resolved paths remain inside this workspace before recursion.
    source.relative_to(ROOT.resolve()); archived.relative_to(ARCHIVE.resolve())
    assert source.is_dir() and archived.is_dir()
    assert not (source/'ARCHIVED.json').exists(), 'Already retired; do not rerun'
    files=sorted(p for p in source.rglob('*') if p.is_file())
    for p in files:
        saved=archived/p.relative_to(source)
        assert saved.is_file() and digest(saved)==digest(p), f'Changed since snapshot: {p}'
        records.append({'original':p.relative_to(ROOT).as_posix(),'archived':saved.relative_to(ROOT).as_posix(),'sha256':digest(p),'bytes':p.stat().st_size})
    print('Verified recursive target:',source)

# Only after all four snapshots match do we retire their working copies.
for rel in rels:
    source=(ROOT/rel).resolve()
    archived=(ARCHIVE/rel).resolve()
    source.relative_to(ROOT.resolve()); archived.relative_to(ARCHIVE.resolve())
    shutil.rmtree(source)
    source.mkdir(parents=True)
    latest=os.path.relpath(HERE/'index.html',source).replace(os.sep,'/')
    old=os.path.relpath(archived/'README.md',source).replace(os.sep,'/')
    readme=f'# 旧DEMO已归档\n\n2026-11-26按用户决定统一展示入口。\n\n**后续设计与开发参考：[TokenScope V5最终整合HTML]({latest})。**\n\n[原稿与证据]({old})完整归档，原文件摘要见归档清单。本目录仅保留旧链接跳转，不继续维护第二套DEMO。原1–5展示审批保持；新增KV部分继续评审。\n'
    (source/'README.md').write_text(readme,encoding='utf-8')
    def redirect(folder):
        folder.mkdir(exist_ok=True)
        target=os.path.relpath(HERE/'index.html',folder).replace(os.sep,'/')
        is_kv='/kv-cache/' in rel
        route='#/kv/data' if is_kv else '#/users'
        page=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>TokenScope V5 · 入口已合并</title><body><p>旧稿已归档，请打开<a id="latest" href="{target}">TokenScope V5 最终整合 HTML DEMO</a>。</p><script>const base=location.protocol==='file:'?{json.dumps(target)}:'http://127.0.0.1:65345/';const route=location.hash||{json.dumps(route)};document.getElementById('latest').href=base+route;location.replace(base+route);</script></body></html>'''
        (folder/'index.html').write_text(page,encoding='utf-8')
        return page
    page=redirect(source)
    if rel.endswith('kv-cache/demo-r1'):(source/'kv-workbench.html').write_text(page,encoding='utf-8')
    if rel.endswith('optimization-demo-r2'):
        redirect(source/'static-html')
        (source/'static-html/README.md').write_text(readme.replace(latest,'../'+latest).replace(old,'../'+old),encoding='utf-8')
    (source/'ARCHIVED.json').write_text(json.dumps({'date':'2026-11-26','archive':archived.relative_to(ROOT).as_posix(),'current':'docs/tasks/product-v5/frontend-demo/index.html'},ensure_ascii=False,indent=2),encoding='utf-8')

(ARCHIVE/'manifest.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
(ARCHIVE/'README.md').write_text('''# V5旧DEMO归档

2026-11-26按用户指令归档，后续仅维护[TokenScope V5最终整合稿](../../../docs/tasks/product-v5/frontend-demo/README.md)。

原1–5优化R1/R2（含单文件版）与KV R1/R2的全部源码、HTML、截图、说明及核验原样保存，目录结构沿项目相对路径。归档前逐文件比对SHA256一致后才移除旧工作副本；[逐文件清单](manifest.json)保留原路径、归档路径、字节数和摘要。

原路径仅保留README与HTML跳转，不再维护。未终止原18766进程；旧URL入口会转至当前65345预览。正式产品服务、源码、镜像和现场材料未改变。历史文件中的相对链接保留原字节，如需追溯归档外材料请按清单的原路径定位。

## 原稿入口

- [监控优化R1](docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r1/README.md)
- [监控优化R2](docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r2/README.md)
- [监控优化单文件](docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r2/static-html/index.html)
- [KV R1](docs/tasks/product-v5/kv-cache/demo-r1/README.md)
- [KV R2单文件](docs/tasks/product-v5/kv-cache/demo-r2/index.html)

归档是展示参考收拢，不撤销监控优化R2既有审批，不代表KV展示已获批准或正式开发已启动。
''',encoding='utf-8')
print(json.dumps({'archived_files':len(records),'bytes':sum(r['bytes'] for r in records)}))
