"""Fresh defaults change without rewriting persisted settings or claimed runs."""

import pytest

from tokenscope.domain import (
    DEFAULT_SETTINGS,
    ModelSettings,
    RunSubmission,
    SettingsUpdate,
    parameter_source,
)
from tokenscope.monitoring.storage import ControlStore


@pytest.mark.parametrize("model", tuple(DEFAULT_SETTINGS))
def test_fresh_defaults_explicit_opt_in_and_history(tmp_path, model):
    path = tmp_path / "control.sqlite3"
    store = ControlStore(path)
    assert store.settings(model).mtp is False
    enabled = store.update_settings(
        model, SettingsUpdate(expected_revision=1, changes={"mtp": True})
    )
    assert enabled.mtp is True
    store.enqueue(RunSubmission(file_ref="historical.csv", model_id=model))
    claimed = store.claim_next()
    assert claimed.settings.mtp is True
    frozen = claimed.settings.model_dump()
    # Reopening must not replace an existing setting with new product defaults.
    reopened = ControlStore(path)
    assert reopened.settings(model).model_dump() == enabled.model_dump()
    disabled = reopened.update_settings(
        model, SettingsUpdate(expected_revision=2, changes={"mtp": False})
    )
    assert disabled.revision == 3 and disabled.mtp is False
    assert reopened.run(claimed.run_id).settings.model_dump() == frozen
    reopened.fail(claimed.run_id, "TEST_HISTORY")
    reopened.enqueue(RunSubmission(file_ref="new.csv", model_id=model))
    assert reopened.claim_next().settings.mtp is False


def test_legacy_omitted_field_keeps_deserialization_semantics():
    payload = DEFAULT_SETTINGS["GLM-5.2"].model_dump(exclude={"mtp"})
    assert ModelSettings.model_validate(payload).mtp is True


def test_parameter_source_reports_current_default_and_override():
    settings = DEFAULT_SETTINGS["Qwen3.8-27B"]
    source = parameter_source(settings)
    assert source["provisional"] is False and source["deployment_verified"] is False
    assert "confirmed by user from deployment logs" in source["condition"]
    assert source["cp_or_mtp_overridden"] is False
    assert "MTP=false" in source["applied_policy"]
    assert parameter_source(settings.model_copy(update={"mtp": True}))["cp_or_mtp_overridden"]
