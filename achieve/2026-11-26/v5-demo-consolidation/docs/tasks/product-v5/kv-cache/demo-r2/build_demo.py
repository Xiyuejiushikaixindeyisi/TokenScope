"""Build one offline HTML review page, leaving the accepted frontend unchanged."""
import hashlib
import json
import re
from pathlib import Path

here = Path(__file__).resolve().parent
project = here.parents[4]
baseline_source = project / "docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r2/baseline/assets/index-B33oT_dk.css"
baseline = here / "accepted-baseline.css"
r1 = (here.parent / "demo-r1/kv-workbench.html").read_text(encoding="utf-8")
configs = {}
for name in ("hot", "reuse", "life", "eviction", "retention"):
    match = re.search(r'<script type="application/json" data-viz-chart id="ts-config-' + name + r'">([\s\S]*?)</script>', r1)
    if not match:
        raise ValueError("Missing chart config: " + name)
    configs[name] = json.loads(match.group(1))
hot = json.loads(re.search(r'<script type="application/json" id="ts-hot-data">([\s\S]*?)</script>', r1).group(1))
css = baseline.read_text(encoding="utf-8")
template = (here / "page.template.html").read_text(encoding="utf-8")
js = (here / "demo.js").read_text(encoding="utf-8")
demo_css = (here / "demo.css").read_text(encoding="utf-8")
payload = json.dumps({"configs": configs, "hot": hot}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
html = template.replace("/* ACCEPTED_BASELINE_CSS */", css).replace("/* DEMO_CSS */", demo_css).replace("/* DEMO_JS */", js).replace('{"placeholder":"DEMO_DATA"}', payload)
if "placeholder" in html or "/* DEMO_" in html:
    raise ValueError("Unexpanded template")
(here / "index.html").write_text(html, encoding="utf-8")
metadata = {
    "reference_url": "http://127.0.0.1:18766/",
    "baseline_css": str(baseline.relative_to(project)),
    "baseline_original_source": str(baseline_source.relative_to(project)),
    "baseline_css_sha256": hashlib.sha256(baseline.read_bytes()).hexdigest(),
    "output_sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
    "output_bytes": len(html.encode("utf-8")),
    "chart_configs": len(configs),
    "data_kind": "synthetic-ui-demo",
    "external_runtime_dependencies": 0,
}
(here / "build-info.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(metadata, ensure_ascii=False))
