"""Acquire only fixed small text assets for the four approved V4.1 additions."""

import hashlib
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPECS = [
    ("GLM-5.3", "zai-org/GLM-5.3", "ba32f8c19c8738e2c57c71798c601d477a7bf844", "glm53"),
    (
        "GLM-5.3-Flash",
        "zai-org/GLM-5.3-Flash",
        "46a050bec13002ad29ee795c16e61cf4fa3c4a9c",
        "glm53-flash",
    ),
    ("Qwen3.8-27B", "Qwen/Qwen3.8-27B", "37561816e66b5b9153b1b64c10968c18c1e6f4a0", "qwen38-27b"),
    (
        "Qwen3.8-Flash-Next",
        "Qwen/Qwen3.8-Flash-Next",
        "812d96e10a0dd82b69d749e68693698cf6c36daa",
        "qwen38-flash-next",
    ),
]


def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=45) as response:
                data = response.read(32 * 1024 * 1024 + 1)
            assert len(data) <= 32 * 1024 * 1024
            return data
        except OSError:
            if attempt == 2:
                raise
            time.sleep(1)
    raise AssertionError("unreachable")


def main():
    lock = json.loads((ROOT / "env/encoding-assets.lock.json").read_text())
    sources = json.loads((ROOT / "env/sources.lock.json").read_text())
    for model, repo, revision, directory in SPECS:
        metadata = json.loads(
            fetch(f"https://huggingface.co/api/models/{repo}/revision/{revision}")
        )
        assert metadata["sha"] == revision
        folder = ROOT / "models" / directory / revision
        folder.mkdir(parents=True, exist_ok=True)
        cached = (
            json.loads((folder / "manifest.json").read_text())
            if (folder / "manifest.json").exists()
            else {}
        )
        files = []
        for name in (
            "tokenizer.json",
            "tokenizer_config.json",
            "chat_template.jinja",
            "LICENSE",
            "README.md",
            "config.json",
        ):
            url = f"https://huggingface.co/{repo}/resolve/{revision}/{name}"
            target = folder / name
            saved = next(
                (
                    item
                    for item in cached.get("files", [])
                    if item["role"] == name and item["source_url"] == url
                ),
                None,
            )
            data = target.read_bytes() if saved else fetch(url)
            if saved:
                assert hashlib.sha256(data).hexdigest() == saved["sha256"]
            if target.exists():
                assert target.read_bytes() == data, f"Changed fixed asset: {target}"
            else:
                target.write_bytes(data)
            files.append(
                dict(
                    path=str(target.relative_to(ROOT)),
                    role=name,
                    sha256=hashlib.sha256(data).hexdigest(),
                    source_url=url,
                )
            )
            print(model, name, len(data), flush=True)
        spec = dict(
            model_id=model,
            source="https://huggingface.co/" + repo,
            revision=revision,
            license=metadata.get("cardData", {}).get("license", "see LICENSE"),
            files=files[:3],
        )
        if not any(item["model_id"] == model for item in lock["models"]):
            lock["models"].append(spec)
        manifest = {
            **spec,
            "files": files,
            "status": "downloaded_pending_reference_validation",
            "scope": "text-only; no model weights; deployment identity unverified",
        }
        (folder / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
        )
        entry = {
            "id": directory + "-encoding-reference",
            "source": spec["source"],
            "revision": revision,
            "path": str(folder.relative_to(ROOT)),
            "license": spec["license"],
            "purpose": "V4.1 fixed text encoding assets and conditions reference; no weights",
            "files": files,
        }
        if not any(item["id"] == entry["id"] for item in sources["repositories"]):
            sources["repositories"].append(entry)
        print(model, revision, [(f["role"], f["sha256"][:12]) for f in files[:3]], flush=True)
    (ROOT / "env/encoding-assets.lock.json").write_text(
        json.dumps(lock, ensure_ascii=False, indent=2) + "\n"
    )
    (ROOT / "env/sources.lock.json").write_text(
        json.dumps(sources, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
