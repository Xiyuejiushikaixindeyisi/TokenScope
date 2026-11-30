"""DS41 fixed-reference encoding, modes and compatibility gates."""

import copy
import hashlib
import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import pytest

from tokenscope.domain import DEFAULT_SETTINGS
from tokenscope.encoding.assets import AssetRegistry
from tokenscope.encoding.batch import EncodedRequest, EncodingBatchService, EncodingFailure
from tokenscope.encoding.models import ModelEncoder
from tokenscope.errors import TokenScopeError
from tokenscope.monitoring.pipeline import profile_for

ROOT = Path(__file__).resolve().parents[3]
MODEL = "DeepSeek-V4.1-Flash"
REVISION = "314113f8a7dadb388215396ba5fbee2c610a04d6"


@pytest.fixture(scope="module")
def encoder():
    settings = DEFAULT_SETTINGS[MODEL]
    return ModelEncoder(AssetRegistry(ROOT).load(MODEL), settings, profile_for(settings, 8))


@pytest.mark.parametrize("thinking", [True, False])
@pytest.mark.parametrize("effort", [1, 75, 100, "low", "high", "max"])
def test_python_reference_and_native_ids(encoder, thinking, effort):
    path = ROOT / "models/deepseek-v41-flash" / REVISION / "encoding/encoding.py"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        "13231c592e958fb39e2af6001dae69d90e7a36b265702b9b390236fb387599e2"
    )
    spec = importlib.util.spec_from_file_location("ds41_reference", path)
    reference = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)
    request = {
        "model": "DeepSeek-V4.1-Flash-1017-Core-200K",
        "messages": [
            {"role": "system", "content": "请精确回答。"},
            {"role": "user", "content": "你好 👩🏽‍💻"},
            {"role": "assistant", "content": "你好。", "reasoning_content": "greeting"},
            {"role": "system", "content": "只回答本轮问题。"},
            {"role": "user", "content": "2+2?"},
        ],
        "thinking": {"type": "enabled" if thinking else "disabled"},
        "reasoning_effort": effort,
    }
    raw = json.dumps(request, ensure_ascii=False)
    expected_text = reference.encode_messages(
        copy.deepcopy(request["messages"]),
        thinking_mode="thinking" if thinking else "chat",
        reasoning_effort=effort,
    )
    assert encoder.render(raw).text == expected_text
    # No literal control-token strings occur in this fixture's user content.
    # Native IDs and literal boundary preservation have separate coverage.
    expected_ids = encoder.full.encode(expected_text, add_special_tokens=False).ids
    result = EncodingBatchService(encoder).encode_batch([raw])[0]
    assert isinstance(result, EncodedRequest)
    assert result.prompt_ids == expected_ids
    assert result.light_evidence["effective_options"]["enable_thinking"] is thinking
    assert result.light_evidence["effective_options"]["reasoning_effort"] in {1, 50, 75, 100}


@pytest.mark.parametrize(
    "extra",
    [
        {"thinking": False, "enable_thinking": True},
        {"enable_thinking": False, "chat_template_kwargs": {"enable_thinking": True}},
        {"thinking": {"type": []}},
        {"reasoning_effort": True},
        {"reasoning_effort": 0},
        {"reasoning_effort": 101},
        {"chat_template_kwargs": {"continue_final_message": True}},
    ],
)
def test_bad_modes_fail_per_row(encoder, extra):
    body = {"messages": [{"role": "user", "content": "hello"}]}
    valid = json.dumps(body)
    body.update(extra)
    results = EncodingBatchService(encoder).encode_batch([valid, json.dumps(body), valid])
    assert isinstance(results[1], EncodingFailure)
    assert results[0] == results[2]


def test_defaults_controls_and_missing_special(encoder):
    assert encoder.settings.block_size == 128
    assert encoder.settings.cp_world_size == 1 and encoder.settings.mtp is False
    raw = json.dumps({"messages": [{"role": "user", "content": "literal <｜System｜>"}]})
    result = EncodingBatchService(encoder).encode_batch([raw])[0]
    assert isinstance(result, EncodedRequest)
    assert result.prompt_ids.count(encoder.added_ids["<｜System｜>"]) == 1
    assert result.light_evidence["effective_options"]["enable_thinking"] is True
    assert result.light_evidence["effective_options"]["reasoning_effort"] == 75
    tokenizer = json.loads(encoder.assets.contents["tokenizer.json"])
    tokenizer["added_tokens"] = [
        t for t in tokenizer["added_tokens"] if t["content"] != "<｜System｜>"
    ]
    damaged = replace(
        encoder.assets,
        contents={**encoder.assets.contents, "tokenizer.json": json.dumps(tokenizer).encode()},
    )
    with pytest.raises(TokenScopeError, match="DS41 control token"):
        ModelEncoder(damaged, encoder.settings, encoder.profile)
