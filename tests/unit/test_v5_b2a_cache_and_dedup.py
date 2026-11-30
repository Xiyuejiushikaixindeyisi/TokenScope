"""B2a tests: InputContentStore deduplication and L1/L2 selective shared encoding cache."""

import os
from pathlib import Path

from tokenscope.domain import DEFAULT_SETTINGS, RunSubmission
from tokenscope.encoding.assets import AssetRegistry
from tokenscope.encoding.batch import EncodingBatchService
from tokenscope.encoding.cache import EncodingCacheStore, new_cache_stats
from tokenscope.encoding.models import ModelEncoder
from tokenscope.monitoring.ma.contracts import Submit as MaSubmit
from tokenscope.monitoring.ma.service import MaService
from tokenscope.monitoring.pipeline import profile_for
from tokenscope.monitoring.service import MonitoringService
from tokenscope.storage.content_store import InputContentStore


def test_input_content_store_hardlinks_same_csv_across_runs(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    (inputs / "shared.csv").write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        'h1,app1,2026-11-25T08:00:00Z,5,"{""model"":""GLM-5.2"",""messages"":[{""role"":""user"",""content"":""hello dedup""}]}"\n',
        encoding="utf-8",
    )
    svc = MonitoringService(inputs, state)
    r1 = svc.submit(RunSubmission(file_ref="shared.csv", model_id="GLM-5.2"))
    assert svc.processor.process_next().status == "completed"
    r2 = svc.submit(RunSubmission(file_ref="shared.csv", model_id="GLM-5.2"))
    assert svc.processor.process_next().status == "completed"

    p1 = state / "runs" / r1.run_id / "input.csv"
    p2 = state / "runs" / r2.run_id / "input.csv"
    assert os.stat(p1).st_ino == os.stat(p2).st_ino
    assert svc.control.result(r1.run_id)["resource_telemetry"]["disk"]["input_snapshot_mode"] == "hardlink"

    # Second run must hit L1 encoding cache with 0 new misses!
    ec2 = svc.control.result(r2.run_id)["resource_telemetry"]["encoding_cache"]
    assert ec2["l1_hits"] == "1"
    assert ec2["misses"] == "0"
    assert InputContentStore(state).ref_count(svc.control.result(r1.run_id)["input_sha256"]) == 2


def test_l1_l2_zero_overlap_ma_skip_json_tokens_and_corrupt_fallback(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    assets = AssetRegistry(root).load("GLM-5.2")
    settings = DEFAULT_SETTINGS["GLM-5.2"]
    cpu_budget = int(os.environ.get("RAYON_NUM_THREADS", "8"))
    batch_svc = EncodingBatchService(ModelEncoder(assets, settings, profile_for(settings, cpu_budget)))
    cache = EncodingCacheStore(tmp_path, mode="auto")

    body_user = '{"model":"GLM-5.2","messages":[{"role":"user","content":"shared prompt body"}]}'
    # Extra non-template JSON fields (stream, max_tokens, temperature) -> L1 miss, L2 HIT!
    body_ma_extra = (
        '{"model":"GLM-5.2","stream":true,"max_tokens":512,"temperature":0.2,'
        '"messages":[{"role":"user","content":"shared prompt body"}]}'
    )
    body_unique_ma = '{"model":"GLM-5.2","messages":[{"role":"user","content":"completely different MA traffic"}]}'

    # 1. Cold User run (with intra-batch duplicate): empty partition short-circuit + 1 miss + 1 intra-run dedup
    st1 = new_cache_stats("auto")
    res_user = cache.encode_batch_with_cache(
        batch_svc, [body_user, body_user], compute_json_tokens=True, compact_evidence=True, stats=st1
    )
    assert st1["empty_partition_short_circuit"] is True
    assert st1["misses"] == 1
    assert st1["intra_run_dedup_hits"] == 1
    assert res_user[0].prompt_ids == res_user[1].prompt_ids
    assert res_user[0].json_tokens is not None and res_user[0].json_tokens > 0

    # 2. MA run with: exact L1 hit, extra-field L2 hit, and 0%-overlap unique miss (skipping json_tokens!)
    st2 = new_cache_stats("auto")
    res_ma = cache.encode_batch_with_cache(
        batch_svc,
        [body_user, body_ma_extra, body_unique_ma],
        compute_json_tokens=False,
        compact_evidence=True,
        stats=st2,
    )
    assert st2["l1_hits"] == 1
    assert st2["l2_hits"] == 1
    assert st2["misses"] == 1
    assert st2["json_tokens_skipped_for_ma"] == 3
    assert res_ma[0].prompt_ids == res_user[0].prompt_ids
    assert res_ma[1].prompt_ids == res_user[0].prompt_ids
    assert res_ma[2].json_tokens is None

    # 3. User run hits the MA-populated entry (body_unique_ma): L1 hit with json_tokens backfill!
    st3 = new_cache_stats("auto")
    res_user_bf = cache.encode_batch_with_cache(
        batch_svc, [body_unique_ma], compute_json_tokens=True, compact_evidence=True, stats=st3
    )
    assert st3["l1_hits"] == 1
    assert st3["l1_hits_backfilled_json_tokens"] == 1
    assert st3["misses"] == 0
    assert res_user_bf[0].prompt_ids == res_ma[2].prompt_ids
    assert res_user_bf[0].json_tokens is not None and res_user_bf[0].json_tokens > 0

    # 4. Corrupt token shard -> safe fallback & bit-exact recomputation
    for shard in (tmp_path / "encoding-cache" / "v1" / "tokens").glob("tokens-*.bin"):
        shard.write_bytes(b"\x00" * shard.stat().st_size)
    st4 = new_cache_stats("auto")
    res_recover = cache.encode_batch_with_cache(
        batch_svc, [body_user], compute_json_tokens=True, compact_evidence=True, stats=st4
    )
    assert st4["corrupt_fallbacks"] >= 1
    assert res_recover[0].prompt_ids == res_user[0].prompt_ids


def test_user_and_ma_share_encoding_but_isolate_replay(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    body = '{""model"":""GLM-5.2"",""messages"":[{""role"":""user"",""content"":""same payload across user and ma""}]}'
    (inputs / "user.csv").write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        f'h1,app1,2026-11-25T08:00:00Z,5,"{body}"\n',
        encoding="utf-8",
    )
    (inputs / "ma_pre.csv").write_text(
        "instance_uuid,hash_id,appid,request_time,model_handle_start_time,prompt_tokens,cached_tokens,completion_tokens,request_input\n"
        f'u1,h1,app1,2026-11-25T08:00:00Z,2026-11-25T08:00:01Z,20,0,5,"{body}"\n',
        encoding="utf-8",
    )
    (inputs / "ma_now.csv").write_text(
        "instance_uuid,hash_id,appid,request_time,model_handle_start_time,prompt_tokens,cached_tokens,completion_tokens,request_input\n"
        f'u1,h2,app1,2026-11-25T09:00:00Z,2026-11-25T09:00:01Z,20,0,5,"{body}"\n',
        encoding="utf-8",
    )
    svc = MonitoringService(inputs, state)
    svc.submit(RunSubmission(file_ref="user.csv", model_id="GLM-5.2"))
    assert svc.processor.process_next().status == "completed"

    ma = MaService(svc)
    rec = ma.submit(
        MaSubmit(
            submission_key="ma-k1",
            pre_file_ref="ma_pre.csv",
            now_file_ref="ma_now.csv",
            model_standard_name="GLM-5.2",
            model_id="GLM-5.2",
            pre_start="2026-11-25T08:00:00Z",
            now_start="2026-11-25T09:00:00Z",
            now_end="2026-11-25T10:00:00Z",
        )
    )
    done = ma.processor.process_next()
    assert done is not None and done.state == "completed"
    snap = ma.snapshot(rec.ma_run_id, "u1")
    ec = snap.runtime["resource_telemetry"]["encoding_cache"]
    assert ec["l1_hits"] == "2"
    assert ec["misses"] == "0"
    assert ec["json_tokens_skipped_for_ma"] == "2"
