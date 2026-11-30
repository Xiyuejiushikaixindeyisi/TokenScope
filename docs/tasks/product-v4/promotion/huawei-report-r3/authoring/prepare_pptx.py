"""Reuse the verified R2 native-slide pipeline for the revised six-page HTML."""
from pathlib import Path
import json

base = Path(__file__).resolve().parents[1]
source = base.parent/'huawei-report-r2/pptx/authoring'
dest = base/'pptx/authoring'
dest.mkdir(parents=True, exist_ok=True)
(dest.parent/'build').mkdir(exist_ok=True)
(dest.parent/'package.json').write_text('{"private":true,"type":"module"}\n', encoding='utf-8')

s = (source/'extract_scene.cjs').read_text(encoding='utf-8')
s = s.replace('n<=3','n<=6')
s = s.replace("name:el.className||el.tagName});\n     }", "name:el.className||el.tagName,href:el.closest('a')?.href});\n     }")
s = s.replace("href:a.getAttribute('href')", "href:a.href")
(dest/'extract_scene.cjs').write_text(s, encoding='utf-8')

s = (source/'build.mjs').read_text(encoding='utf-8')
s = s.replace("const runtime='C:/Users/ALIENWARE/.cache/codex-runtimes/codex-primary-runtime/dependencies';", "const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies';")
s = s.replace('shape.text=o.text;', "shape.text=o.text;\n   if(o.href) shape.hyperlink={uri:o.href,isExternal:true};")
s = s.replace('资料链接（相对HTML源文件）', '资料链接')
(dest/'build.mjs').write_text(s, encoding='utf-8')

s = (source/'apply_character_spacing.py').read_text(encoding='utf-8')
s = s.replace("['ppt/slides/slide1.xml','ppt/slides/slide2.xml','ppt/slides/slide3.xml']", "['ppt/slides/slide{}.xml'.format(n) for n in range(1,7)]")
(dest/'apply_character_spacing.py').write_text(s, encoding='utf-8')

s = (source/'finalize.mjs').read_text(encoding='utf-8')
s = s.replace('TokenScope_V4_三页汇报_20261119','TokenScope_V4_六页汇报_审批版_20261120').replace('.TokenScope_V4_PPT_validation_20261119','.TokenScope_V4_R3_PPT_validation_20261120').replace('TokenScope_V4_三页汇报_可编辑.pptx','TokenScope_V4_六页汇报_可编辑.pptx').replace('26.1111.10934','26.1119.11507').replace('explicitTotalSlideCount:3','explicitTotalSlideCount:6')
s = s.replace('C:/Users/ALIENWARE/.cache/codex-runtimes/codex-primary-runtime/dependencies','C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies')
(dest/'finalize.mjs').write_text(s, encoding='utf-8')
print('Six-slide native PPT authoring scripts prepared')
