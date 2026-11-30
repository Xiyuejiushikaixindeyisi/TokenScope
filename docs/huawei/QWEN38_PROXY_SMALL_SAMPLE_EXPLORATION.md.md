# Qwen3.8数据 / Qwen3.6代理编码 / B896 全量探索报告

- 生成时间（UTC）：2026-11-24T07:33Z 起，全量运行完成于 2026-11-24T19:42Z
- 主机：aarc22885；用户：zhangxiyue（uid=1015, gid=2006）
- session ID：**未知**
- JOB：`/home/aarc/zhangxiyue/TokenScope/artifacts/agent_runs/qwen38-proxy-20261124T073343Z-112909`

> **隔离代理计算链验证，不是正式前端/新增模型端到端验收。** 所有指标标为 **Qwen3.8数据 / Qwen3.6代理编码 / B896 / CP1 / MTP关闭**。

---

## 0. 结论表

| 项目 | 用户 S...773（前30min） | MA 90d6113b（全量） | MA a6d70814（全量） |
|---|---|---|---|
| 样本数 N | 665 | 5,591（全量编码） | 5,386（全量编码） |
| 代理编码 B896 ΣP | 50,049,231 | 438,287,711 | 426,758,075 |
| 代理 ΣH | 20,160,000 | 2,375,296 | 1,765,120 |
| 代理 ΣC | 29,889,231 | 435,912,415 | 424,992,955 |
| **代理理想命中率 ΣH/ΣP** | **40.28%** | **0.54%**（冷缓存全量） | **0.41%**（冷缓存全量） |
| 代理预热 now H/P | — | 0.48% | 0.57% |
| **现网上报 H/P** | — | **70.67%** | **69.57%** |
| 代理与现网prompt匹配 | — | 0/2,726 | 0/2,836 |
| 预热状态 | 冷缓存 | warmup=True（pre=2,865, now=2,726） | warmup=True（pre=2,550, now=2,836） |
| 结论 | **PARTIAL** | **PARTIAL** | **PARTIAL** |

**关键发现**：
1. **用户代理H/P=40.28%**（665条，前30min）——远高于55条小样本的0.02%。前30min内存在大量前缀复用。
2. **MA代理H/P≈0.5%**（全量5,591/5,386条），但**现网上报H/P=70.67%/69.57%**。差距巨大。
3. **matched_P=0/5,562**：代理编码与现网编码完全不等价，Token IDs系统性偏移。
4. 代理编码不适合作为现网命中率的替代指标——需Qwen3.8原生tokenizer才能得到可靠结果。

---

## 1. 身份与范围

### 输入文件

| 文件 | RAR SHA256 | CSV SHA256 | CSV字节 |
|---|---|---|---|
| Qwen-V3.8-27B-Core-200K-11.23.rar | `2d1b6187…478ad7dc` | `7e27cb62…de5e4c` | 20,581,478,217 |
| Qwen-V3.8-27B-Core-200K-11.23-MA.rar | `29a4022d…d97c0891` | `92953287…ced567` | 3,508,111,693 |

### 全量元数据

| 文件 | 组ID | 逻辑记录 | 有效 | 时间范围（UTC） |
|---|---|---|---|---|
| 用户CSV | S00000000000000000000000000000773 | 63,894 | 63,890 | 2026-11-23T02:00→04:00 |
| | com.huawei.bpit.generalai.genfabric.aidevenv | 2 | 2 | 2026-11-23T02:00:44→02:08:33 |
| MA CSV | Qwen-V3.8-27B-Core-200K / 90d6113b… | 5,633 | 5,633 | 2026-11-23T02:00:02→03:59:55 |
| | Qwen-V3.8-27B-Core-200K / a6d70814… | 5,439 | 5,438 | 2026-11-23T02:00:00→03:59:59 |

### 数据质量缺陷

两CSV全部记录含非标准JSON `"top_p": .8`（缺前导0），内存修复 `: .(\d) → : 0.\1`，不改原文件。

---

## 2. 采样

### 用户CSV

- appid=S...773：按`(handle_time, sri)`排序，取前30min（2026-11-23T02:00→02:30 UTC），编码预算50M prompt tokens。
- 结果：16,259条可用，编码665条即达50M token预算停止（平均~75k token/条）。

### MA CSV

- 全量编码：11,072条中成功编码10,977条（失败95条），按UUID分组。
- 每UUID找最早相邻UTC整小时窗 `[t,t+1h)` pre / `[t+1h,t+2h)` now，pre仅预热、now计指标。
- 共同窗口：2026-11-23T02:00→04:00 UTC，两UUID均有合法pre/now。

| UUID | 总编码 | pre(now预热) | now(计指标) | warmup |
|---|---|---|---|---|
| 90d6113b… | 5,591 | 2,865 | 2,726 | True |
| a6d70814… | 5,386 | 2,550 | 2,836 | True |

---

## 3. 代理编码

### Qwen3.6资产（已核实SHA）

| 文件 | SHA256 |
|---|---|
| tokenizer.json | `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42` |
| tokenizer_config.json | `5186f0defcd7f232382c7f0aebcd2252d073bb921ab240e407b7ae8745d2b29b` |
| chat_template.jinja | `e84f32a23fdda27689f868aa4a1a5621f41133e51a48d7f3efcbea2839574259` |
| revision | `6a9e13bd6fc8f0983b9b99948120bc37f49c13e9` |
| asset_identity | `7527c8934262e7d1091b603846535d73910a8bfb592a2f8b94c399a711d5a523` |

### 代理settings

```python
proxy_settings = ModelSettings(
    model_id="Qwen3.6-27B", revision=1, block_size=896,
    block_size_unit="simulation_input_tokens", cp_world_size=1, mtp=False,
    prefix_cache_enabled=True, hybrid_enabled=False,
    cache_mode="full_block_approximation",
    model_aliases=("Qwen-V3.8-27B-Core-200K",), encoding_profile="default")
```

encoder_identity=`0e70e54b017205ccfda1…`

---

## 4. 合成校验

| 用例 | B896 | B1536 |
|---|---|---|
| 首次H=0 | ✅ | ✅ |
| P=B → 第二次H=0 | ✅ | ✅ |
| P=B+1 → 第二次H=B | ✅ (896) | ✅ (1536) |
| P=2B → 第二次H=B | ✅ (896) | ✅ (1536) |
| P=2B+1 → 第二次H=2B | ✅ (1792) | ✅ (3072) |

`ALL_SYNTHETIC_ASSERTIONS_PASS`。

---

## 5. 用户仿真结果

| 指标 | 值 |
|---|---|
| appid | S00000000000000000000000000000773 |
| N | 665 |
| ΣP | 50,049,231 |
| ΣH | 20,160,000 |
| ΣC | 29,889,231 |
| **H/P** | **40.28%** |
| avg P/N | 75,259 |
| 时间窗 | 2026-11-23T02:00→02:30 UTC（前30min） |

> 与55条小样本（H/P=0.02%）对比：665条覆盖30min，命中率从0.02%升至40.28%，说明前2min的55条请求恰好缺乏前缀复用，不代表整体。30min窗口内有大量同会话/同模板请求共享前缀。

---

## 6. MA仿真结果（全量）

### 6.1 代理编码仿真

| UUID | 口径 | N | ΣP | ΣH | ΣC | H/P |
|---|---|---|---|---|---|---|
| 90d6113b… | 预热now (B896) | 2,726 | 212,904,478 | 1,012,480 | 211,891,998 | **0.48%** |
| 90d6113b… | 冷缓存全量 (B896) | 5,591 | 438,287,711 | 2,375,296 | 435,912,415 | **0.54%** |
| a6d70814… | 预热now (B896) | 2,836 | 235,273,698 | 1,345,792 | 233,927,906 | **0.57%** |
| a6d70814… | 冷缓存全量 (B896) | 5,386 | 426,758,075 | 1,765,120 | 424,992,955 | **0.41%** |

### 6.2 现网上报（全量）

| UUID | 有效N | Σreported_prompt | Σreported_cached | **reported H/P** |
|---|---|---|---|---|
| 90d6113b… | 5,591 | 448,864,107 | 317,202,432 | **70.67%** |
| a6d70814… | 5,386 | 434,482,954 | 302,281,728 | **69.57%** |

### 6.3 代理 vs 现网对比

| UUID | 代理H/P | 现网H/P | 差距 | matched_P |
|---|---|---|---|---|
| 90d6113b… | 0.48% | 70.67% | 70.19pp | **0/2,726** |
| a6d70814… | 0.57% | 69.57% | 69.00pp | **0/2,836** |

- **matched_P=0**：全部5,562条now请求中无一条的reported prompt_tokens与代理编码prompt_tokens相等。
- 代理编码Token IDs与现网部署系统不同，前缀哈希不匹配，导致代理H/P被严重低估。
- **现网上报H/P 70.67%/69.57%为可信的实例级真实命中率**，与MA看板~70%一致。

### 6.4 MA预热流水线

- pre/now窗口：2026-11-23T02:00→03:00 pre / 03:00→04:00 now UTC
- warmup_order_conflict：未触发（pre最大handle_time < now最小handle_time）
- MA完整流程在JOB/state独立离线state运行，非正式产品state
- 标记 **MA预热流水线 NOT_VERIFIED**（独立离线state）

---

## 7. 关键代码

### 流式编码（避免OOM）

```python
# 每批32条，编码后写uint32 LE到shard文件，释放raw text内存
batch_raws = []
with open(shard_path, "wb") as shard:
    for row in csv_reader:
        batch_raws.append(row["request_input"])
        if len(batch_raws) >= 32:
            results = batch_svc.encode_batch([fix_json(r) for r in batch_raws])
            for result in results:
                ids = list(result.prompt_ids)
                arr = array('I', ids)
                shard.write(arr.tobytes())  # uint32 LE
            batch_raws = []  # free memory
```

### 用户仿真

```python
ledger = PrefixLedger(Path(ledger_path))
strategy = FullBlockStrategy(S(block_size=896, mtp=False), ENCODER_IDENTITY, ledger)
for m in user_meta:
    ids = read_ids_from_shard(m["offset"], m["P"])
    result = strategy.process(appid, ids)
    p, h, c = m["P"], result.hit_tokens, result.compute_tokens
    assert p == h + c and 0 <= h <= p and h % 896 == 0
```

### MA预热+now回放

```python
# Pre (warmup only)
for i in pre_idx:
    ids = read_ids(meta[i]["offset"], meta[i]["P"])
    strategy.process(f"ma:{uuid}", ids)
# Now (metrics)
for i in now_idx:
    ids = read_ids(meta[i]["offset"], meta[i]["P"])
    result = strategy.process(f"ma:{uuid}", ids)
    P += len(ids); H += result.hit_tokens; C += result.compute_tokens
```

### 执行命令

```bash
docker run --rm --pull=never --network=none --read-only \
  --user "$(id -u):$(id -g)" --cpus=2 --memory=6g --memory-swap=6g --pids-limit=128 \
  --cap-drop=ALL --security-opt=no-new-privileges \
  --tmpfs /tmp:rw,size=1073741824,mode=1777 \
  -e PYTHONPATH=/app/src -e RAYON_NUM_THREADS=2 -e TOKENIZERS_PARALLELISM=true \
  -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
  --mount "type=bind,src=$EXTRACT,dst=/data,readonly" \
  --mount "type=bind,src=$JOB,dst=/job" \
  --workdir /job --entrypoint python \
  "sha256:f2162dfc460d47641ef0d64ba1f65974e5c0675b5022217997187927f1e8b466" \
  -u /job/scripts/run_stream.py
# exit=0, elapsed=4894s (~81min)
```

---

## 8. 自检与保护证据

### 守恒核对

- 合成校验：`ALL_SYNTHETIC_ASSERTIONS_PASS`
- 每真实请求：`P==H+C`、`0≤H≤P`、`H%B==0` 全部通过
- 总运行时间：4,894秒（~81分钟），编码10,977 MA + 665 用户 = 11,642条

### 服务前后保护

| 项 | 开工 | 收尾 | 变化 |
|---|---|---|---|
| 容器ID | dac525dc6093…a038e5 | 同 | 无 |
| StartedAt | 2026-11-12T12:49:58.512Z | 同 | 无 |
| RestartCount | 0 | 0 | 无 |
| Health | healthy | healthy | 无 |

- 未进入现有容器运行分析；离线容器已清理（`--rm`）。
- 旧state未挂载；JOB/state为独立离线state。

### 限制声明

- **不**证明B896是该部署最准确默认。
- **不**将代理编码偏差解释成缓存算法错误。
- 代理编码H/P（0.5%/40%）**不等于**现网真实命中率——MA看板70%是可信的现网值。
- matched_P=0确认代理编码与现网编码不等价。
- 用户H/P=40.28%是代理编码下的理想命中率，可能偏低（代理词表偏移导致部分本应匹配的前缀未命中）。

### 最小后续建议

1. 需获取官方Qwen3.8-27B tokenizer.json + chat_template才能计算原生准确命中率。
2. 需部署确认Qwen3.8的有效thinking默认和block_size。
3. 两CSV的`top_p: .8`缺陷应在数据源侧修复。
4. 用户CSV的63,890条全量编码需~5小时+（665条用4分钟，推算全量需~6.4小时），如需全量用户命中率建议使用原生编码器。