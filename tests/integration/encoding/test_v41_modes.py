import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from transformers import AutoTokenizer

from tokenscope.domain import DEFAULT_SETTINGS, ModelSettings
from tokenscope.encoding.assets import AssetRegistry
from tokenscope.encoding.batch import EncodedRequest, EncodingBatchService
from tokenscope.encoding.models import ModelEncoder
from tokenscope.ingestion.csv_reader import InvalidRow

ROOT = Path(__file__).resolve().parents[3]
MODELS = ("GLM-5.3", "GLM-5.3-Flash", "Qwen3.8-27B", "Qwen3.8-Flash-Next")


@pytest.fixture(scope="module", params=MODELS)
def pair(request):
    model = request.param
    assets = AssetRegistry(ROOT).load(model)
    return (
        model,
        ModelEncoder(assets, DEFAULT_SETTINGS[model]),
        AutoTokenizer.from_pretrained(
            str((ROOT / assets.spec.files[0].path).parent), local_files_only=True
        ),
    )


def test_explicit_modes_against_fixed_official_template(pair):
    model, encoder, reference = pair
    messages = [
        {"role": "user", "content": "first"},
        {"role": "assistant", "reasoning_content": "private reasoning", "content": "answer"},
        {"role": "user", "content": "中文 next"},
    ]
    variants = (
        [
            {},
            {"clear_thinking": True},
            {"reasoning_effort": "low"},
            {"reasoning_effort": "high"},
            {"reasoning_effort": "max"},
        ]
        if model.startswith("GLM")
        else [
            {},
            {"enable_thinking": False},
            {"enable_thinking": True},
            {"reasoning_effort": "low"},
            {"reasoning_effort": "medium"},
            {"reasoning_effort": "xhigh"},
        ]
    )
    service = EncodingBatchService(encoder)
    for options in variants:
        raw = json.dumps(dict(model=model, messages=messages, chat_template_kwargs=options))
        result = service.encode_batch([raw])[0]
        assert isinstance(result, EncodedRequest), result
        expected = reference.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True, return_dict=False, **options
        )
        assert result.prompt_ids == expected
    if model.startswith("GLM"):
        rendered = encoder.render(json.dumps(dict(messages=messages)))
        assert rendered.effective_options["reasoning_effort"] == "max"
        assert rendered.effective_options["clear_thinking"] is False
        with pytest.raises(InvalidRow):
            encoder.render(json.dumps(dict(messages=messages, enable_thinking=False)))
        with pytest.raises(ValidationError):
            ModelSettings.model_validate(
                {**DEFAULT_SETTINGS[model].model_dump(), "encoding_profile": "thinking_disabled"}
            )
