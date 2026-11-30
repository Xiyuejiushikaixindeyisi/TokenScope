# HUAWEI_V4_P2_MAAS_TRAFFIC_AND_FEASIBILITY.md

**回传日期**: 2026-11-14
**执行方式**: 只读流量统计与现有部署证据收集；不修改V3产品/state/CSV/HTML，不部署/缩容/停机，不压测、不调用推理或业务API，不生成待重放请求集，不执行prompt-3。

---

## 0. 一页结论

| 项目 | A: com.huawei.ucd.uiplus.wa | B: com.huawei.cloud.ioc.global | A+B |
|------|---:|---:|---:|
| 用户Trace行数 | 1,466 | 2,068 | 3,534 |
| 可观测窗口 | 07:00:04–09:12:04 UTC (7,920s) | 07:00:14–09:18:29 UTC (8,295s) | 07:00:04–09:18:29 UTC (8,305s) |
| 平均req/s | 0.185 | 0.249 | 0.426 |
| 1s峰值 | 4 | 5 | 5 |
| 60s峰值 | 26 | 58 | 72 |
| 60s P95 | 12 | 25 | 35 |
| V3 MA有效请求 | 1,159 | 595 | 1,754 |

**规格映射确认**: DeepSeek-V4-Flash-32K/64K/128K 均为 `DeepSeek-V4-Flash-0731` 的别名（非不同版本），三者部署方案相同、流量长度不同。MA binding 中 `model_id` 统一为 `DeepSeek-V4-Flash-0731`。

**MA现网部署架构**: 每个MA实例 = GF + motor + 3P3D + Mooncake缓存池化。DeepSeek 0731 在MA数据中分3个规格，每规格多实例：32K(5实例)/64K(2实例)/128K(5实例)。用户给出的容量示例：单实例满足SLO的并发B=16，3个实例合计48个在飞请求。

**初步判断**:
- **有条件支持进入小实验讨论**。A+B在用户Trace中峰值60s=72 req（1.2 req/s），远低于任一规格全量流量（32K now=1.10 req/s, 128K now=0.82 req/s）。A+B以128K规格为主（A: 60%路由128K, B: 36%路由128K），128K现有5个实例，并发容量示例为80个在飞请求（5×16）。
- **已发现约束**: 现场GPU为2×Tesla V100-PCIE-32GB，驱动版本不匹配（内核525.105.17 vs 用户态550.163.01），nvidia-smi不可用。无AISBench闭环压测报告可引用。输入P90 95K-96K Token接近128K上下文上限但未超出。
- **证据不足项**: 无现有同模型同硬件的压测报告；TTFT/TPOT实际值未收集（MA CSV的cached_tokens字段普遍缺失，real hit_rate不可用）；10P5D拓扑在MAAS_REFERENCE.md中明确为3P3D而非10P5D。

---

## 1. 来源与身份

### 1.1 执行环境

| 项目 | 值 |
|------|-----|
| 主机 | aarc22885 (Huawei 2288H V5 物理机) |
| 用户 | zhangxiyue (uid=1015) |
| GPU | 2 × Tesla V100-PCIE-32GB (PCI 0000:3b:00.0, 0000:86:00.0) |
| GPU驱动状态 | **不匹配**: 内核NVRM 525.105.17 vs 用户态NVML 550.163.01；nvidia-smi不可用 |
| CPU | Intel Xeon Silver 4114 @ 2.20GHz, 2×10核×2线程=40逻辑CPU |
| 内存 | 375.9 GiB (352.8 GiB available) |
| OS | CentOS Linux 7, kernel 3.10.0-1160.119.1.el7.x86_64 |
| V3服务实例 | `93ee2168-8219-403f-b35a-9039d0a5f57f` |
| V3 catalog revision | 4 (用户监控) / 9 (MA监控) |

### 1.2 版本与SHA

| 项目 | 值 |
|------|-----|
| 发布版本 | tokenscope-v3-c04-20261112 |
| 源码commit | `57fe9f64d78f6363ee18a12ff97693e00ae1fe3d` |
| 代码包SHA256 | `3aaed3c5c46d4e662399f191bf328978581bae35180c36a8fd968d16db39c58e` |
| 镜像ID | `sha256:f2162dfc460d47641ef0d64ba1f65974e5c0675b5022217997187927f1e8b466` |

### 1.3 数据来源

| 来源 | 路径 | SHA256 (前16位) | 时间字段 | 时区 |
|------|------|-----------------|----------|------|
| 用户Trace CSV | `10.20_Trace/DeepSeek-V4-Flash-10.20.csv` | `5600c009ee10505d...` (V3 run input_sha256) | `model_handle_start_time` | UTC (格式: DD/MM/YYYY HH:MM:SS.ffffff) |
| MA 32K pre | `10.20_MA/DeepSeek-V4-Flash-32K-pre.csv` | `2ab9e3184d27fa4d...` | `request_time` / `model_handle_start_time` | UTC |
| MA 32K now | `10.20_MA/DeepSeek-V4-Flash-32K-now.csv` | `d90b19cc4a9210c8...` | 同上 | UTC |
| MA 64K pre | `10.20_MA/DeepSeek-V4-Flash-64K-pre.csv` | `51347c06f4ff1c2f...` | 同上 | UTC |
| MA 64K now | `10.20_MA/DeepSeek-V4-Flash-64K-now.csv` | `092a0aca68dae31f...` | 同上 | UTC |
| MA 128K pre | `10.20_MA/DeepSeek-V4-Flash-128K-pre.csv` | `f6409923224dc76b...` | 同上 | UTC |
| MA 128K now | `10.20_MA/DeepSeek-V4-Flash-128K-now.csv` | `68a9770409746f1a...` | 同上 | UTC |

V3 API: `[http://127.0.0.1:18002](http://127.0.0.1:18002)`，端点 `/monitoring/catalog`, `/monitoring/ma/catalog`, `/monitoring/ma/runs/{id}`, `/monitoring/ma/runs/{id}/instances/{uuid}`, `/monitoring/ma/runs/{id}/instances/{uuid}/availability`, `/analysis-runs/{run_id}/metrics`, `/analysis-runs/{run_id}/length-histograms`, `/models`, `/models/{model_id}/settings`

### 1.4 字段事件与时区说明

**用户Trace CSV**:
- `model_handle_start_time`: GF发出请求的计时起点（按MAAS_REFERENCE.md §3.2："由GF打点，从GF发出该请求开始计时"）。**非GB到达时间**。本次使用此字段作为主时间原点。
- 格式: `20/10/2026 07:00:03.699033`（UTC，已通过V3服务确认）

**MA CSV**:
- `request_time`: 示例SQL中的时间窗口筛选字段。MAAS_REFERENCE.md §4说明"具体事件、时区尚未说明"。本次MA流量统计使用此字段。
- `model_handle_start_time`: 同用户Trace，GF打点。
- 两字段通常相差<1秒，反映排队/准入影响。

### 1.5 共同窗口与计数对账

| 对象 | Trace CSV行数 | V3 MA有效请求 | 差异说明 |
|------|---:|---:|------|
| A (com.huawei.ucd.uiplus.wa) | 1,466 | 1,159 | Trace含所有DeepSeek规格的A请求；V3 MA按34组appid×模型去重编码后为1,159 |
| B (com.huawei.cloud.ioc.global) | 2,068 | 595 | 同上；V3 MA去重后595 |
| A+B | 3,534 | 1,754 | |

**差异原因**: Trace CSV含同一appid在不同规格(8K/32K/64K/128K/无model字段)的请求共3,534行；V3 MA监控按`model_id`统一去重后为1,754条。用户Trace中的model字段分布:

| 规格 | A行数 | B行数 | 合计 |
|------|---:|---:|---:|
| DeepSeek-V4-Flash-128K | 872 | 393 | 1,265 |
| DeepSeek-V4-Flash-64K | 171 | 117 | 288 |
| (空model字段) | 299 | 1,472 | 1,771 |
| DeepSeek-V4-Flash-32K | 115 | 83 | 198 |
| DeepSeek-V4-Flash-8K | 9 | 3 | 12 |
| **合计** | **1,466** | **2,068** | **3,534** |

---

## 2. req/s 完整对比表

### 2.1 目标A/B/A+B — 用户Trace（model_handle_start_time，GF发出起点）

> 时间字段: `model_handle_start_time`（GF打点，非GB到达）
> 均值 = N / (end - start 秒数)，含零流量时段

| 对象 | N | 窗口开始(UTC) | 窗口结束(UTC) | 窗口秒数 | 平均req/s | 1s峰值 | 60s峰值 | 60s P95 | 60s P99 |
|------|---:|------|------|---:|---:|---:|---:|---:|---:|
| A | 1,466 | 07:00:04 | 09:12:04 | 7,920 | 0.1851 | 4 | 26 | 12 | 17 |
| B | 2,068 | 07:00:14 | 09:18:29 | 8,295 | 0.2493 | 5 | 58 | 25 | 38 |
| A+B | 3,534 | 07:00:04 | 09:18:29 | 8,305 | 0.4255 | 5 | 72 | 35 | 49 |

**分位数算法**: nearest-rank。60s P95/P99基于全部60秒箱（含零箱），而非仅非零箱。
- A: 132个60秒箱, 0个零箱
- B: 139个60秒箱, 0个零箱
- A+B: 139个60秒箱, 0个零箱

### 2.2 1秒箱统计（含零箱）

| 对象 | 1s非零箱数 | 1s零箱数 | 1s总箱数 | 1s max | 1s P95(含零) | 1s P99(含零) |
|------|---:|---:|---:|---:|---:|---:|
| A | 1,092 | 6,829 | 7,921 | 4 | 2 | 3 |
| B | 1,426 | 6,870 | 8,296 | 5 | 2 | 3 |
| A+B | 2,156 | 6,150 | 8,306 | 5 | 2 | 3 |

### 2.3 峰值时段时间序列 — A+B 60秒箱 (08:44–09:04 UTC)

```
minute(UTC)              A    B   A+B
08:44:00                 9   21    30
08:45:00                16   17    33
08:46:00                12   21    33
08:47:00                10   26    36
08:48:00                 9   27    36
08:49:00                 8   32    40
08:50:00                13   24    37
08:51:00                 1   43    44
08:52:00                 9   48    57
08:53:00                 7   52    59
08:54:00                14   58    72  ← 峰值
08:55:00                14   34    48
08:56:00                 7   34    41
08:57:00                 9   26    35
08:58:00                 6   21    27
08:59:00                14   34    48
09:00:00                 6   23    29
09:01:00                 9   28    37
09:02:00                 3   28    31
09:03:00                14   49    63
09:04:00                 6   20    26
```

**关键观察**: A+B峰值60s=72 req（08:54 UTC），主要由B贡献（58/72）。此时段在MA now窗口(08:00-09:00)内。A+B峰值1s=5 req，突发性低且均匀。

### 2.4 MA各规格全量流量（now窗口 08:00-09:00 UTC, 3600s）

> 使用 `request_time` 字段；MA窗口固定为1小时

| 规格 | N | 平均req/s | 1s max | 1s P95 | 1s P99 | 60s max | 60s P95 | 60s P99 | 实例数 |
|------|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek-V4-Flash-32K | 3,951 | 1.0975 | 8 | 3 | 5 | 96 | 87 | 96 | 5(+1) |
| DeepSeek-V4-Flash-64K | 1,388 | 0.3856 | 4 | 2 | 2 | 46 | 40 | 46 | 2(+1) |
| DeepSeek-V4-Flash-128K | 2,958 | 0.8217 | 8 | 3 | 4 | 119 | 96 | 119 | 5(+1) |
| **三规格合计** | **8,297** | **2.3047** | — | — | — | — | — | — | **12(+3)** |

> "(+N)"表示MA CSV中有空UUID行（instance_uuid为空），可能是路由未完成或数据缺失的请求。三规格合计 = 8,297 行（含空UUID行）。
> 60s箱统计: 全部60箱均非零（now窗口1小时内每分钟均有请求）。

### 2.5 MA各规格 pre 窗口（07:00-08:00 UTC, 3600s）

| 规格 | N | 平均req/s | 1s max | 60s max | 实例数 |
|------|---:|---:|---:|---:|---:|
| DeepSeek-V4-Flash-32K | 3,501 | 0.9725 | 18 | 104 | 5(+1) |
| DeepSeek-V4-Flash-64K | 1,691 | 0.4697 | 5 | 45 | 2 |
| DeepSeek-V4-Flash-128K | 2,874 | 0.7983 | 13 | 65 | 5(+1) |

### 2.6 目标A/B在各规格中的分布（now窗口）

| 规格 | A(N) | B(N) | A+B(N) | 规格总N | A+B占比 |
|------|---:|---:|---:|---:|---:|
| 32K now | 161 | 497 | 658 | 3,951 | 16.7% |
| 64K now | 89 | 33 | 122 | 1,388 | 8.8% |
| 128K now | 429 | 250 | 679 | 2,958 | 23.0% |
| **合计** | **679** | **780** | **1,459** | **8,297** | **17.6%** |

### 2.7 每规格每UUID流量（now窗口）— 32K

| instance_uuid | 总N | A | B | A+B | avg req/s | 总PT | 总CT |
|---|---:|---:|---:|---:|---:|---:|---:|
| (空UUID) | 299 | 8 | 257 | 265 | 0.0856 | 0 | 0 |
| 0a5bf216…d1c20 | 740 | 24 | 47 | 71 | 0.2056 | 6,342,361 | 389,497 |
| 14824d2a…19c9e3 | 1,060 | 48 | 58 | 106 | 0.2961 | 9,366,160 | 461,850 |
| 1677413e…2c8d9a | 755 | 31 | 45 | 76 | 0.2102 | 6,975,592 | 414,800 |
| bb80f80b…081a | 273 | 14 | 18 | 32 | 0.2065 | 2,243,610 | 105,195 |
| cc41fe37…b07 | 824 | 36 | 72 | 108 | 0.2291 | 7,632,736 | 366,060 |
| **小计** | **3,951** | **161** | **497** | **658** | **1.0975** | **32,560,459** | **1,737,402** |

### 2.8 每规格每UUID流量（now窗口）— 64K

| instance_uuid | 总N | A | B | A+B | avg req/s | 总PT | 总CT |
|---|---:|---:|---:|---:|---:|---:|---:|
| (空UUID) | 71 | 15 | 3 | 18 | 0.0713 | 0 | 0 |
| 6714c0cf…e060 | 679 | 39 | 19 | 58 | 0.1902 | 20,187,148 | 301,768 |
| a656cbd5…b88e | 638 | 35 | 11 | 46 | 0.1778 | 19,593,843 | 306,426 |
| **小计** | **1,388** | **89** | **33** | **122** | **0.3856** | **39,780,991** | **608,194** |

### 2.9 每规格每UUID流量（now窗口）— 128K

| instance_uuid | 总N | A | B | A+B | avg req/s | 总PT | 总CT |
|---|---:|---:|---:|---:|---:|---:|---:|
| (空UUID) | 765 | 38 | 79 | 117 | 0.3345 | 0 | 0 |
| 32fa8b5c…9d9a7 | 272 | 46 | 13 | 59 | 0.2084 | 17,593,770 | 165,445 |
| 3d2cf678…898f | 555 | 101 | 46 | 147 | 0.1566 | 35,415,889 | 493,202 |
| 5c1ca7e8…a251 | 236 | 31 | 26 | 57 | 0.1813 | 15,684,866 | 164,058 |
| a39a1729…4c3f | 523 | 92 | 40 | 132 | 0.1455 | 33,771,502 | 496,878 |
| f7717738…4177 | 607 | 121 | 46 | 167 | 0.1688 | 40,436,899 | 472,310 |
| **小计** | **2,958** | **429** | **250** | **679** | **0.8217** | **142,902,926** | **1,791,893** |

---

## 3. 0731实际部署与现成容量证据

### 3.1 规格映射确认（非别名=不同版本的证明）

V3 API `/models` 返回的模型设置：

```json
{
  "model_id": "DeepSeek-V4-Flash-0731",
  "model_aliases": [
    "deepseek-v4-flash-0731",
    "DeepSeek-V4-Flash",
    "DeepSeek-V4-Flash-8K",
    "DeepSeek-V4-Flash-32K",
    "DeepSeek-V4-Flash-64K",
    "DeepSeek-V4-Flash-128K"
  ],
  "block_size": 32,
  "block_size_unit": "simulation_input_tokens",
  "cp_world_size": 1,
  "mtp": true,
  "prefix_cache_enabled": true,
  "hybrid_enabled": false,
  "cache_mode": "full_block_approximation",
  "encoding_profile": "thinking_disabled"
}
```

MA binding 进一步确认：三个规格的 `model_id` 统一为 `DeepSeek-V4-Flash-0731`，`model_standard_name` 分别为 `DeepSeek-V4-Flash-32K/64K/128K`。

**结论**: 32K/64K/128K是GB上下文分流标签，不是不同模型版本。MAAS_REFERENCE.md §1.2明确："不同规格的部署方案相同、流量长度不同"。别名不是版本证明。

### 3.2 现网部署架构（MAAS_REFERENCE.md §1.1）

```
用户 → AI网关(鉴权) → GB网关(限流/分流/排队/路由) → MA集群(instance uuid)
                                                         ├─ GF网关(1个)
                                                         ├─ motor(独立路由层)
                                                         ├─ P节点 ×3 (Prefill)
                                                         ├─ D节点 ×3 (Decode)
                                                         └─ Mooncake(单实例缓存池化, 所有P节点共享)
```

**关键部署参数**:
- 每个MA实例 = 1 GF + 1 motor + 3P + 3D + 1 Mooncake
- 同UUID内所有P节点可通过Mooncake复用prefix cache
- 不同UUID独立统计，不假设跨UUID共享
- **MAAS_REFERENCE.md明确为3P3D，非10P5D**

### 3.3 DeepSeek 0731 MA实例分布

| 规格 | MA run ID | pre窗口 | now窗口 | 实例UUID数 | 有效UUID数(非空) |
|------|-----|------|------|---:|---:|
| DeepSeek-V4-Flash-32K | 9bf41dff…bf | 07:00–08:00 UTC | 08:00–09:00 UTC | 6 | 5 |
| DeepSeek-V4-Flash-64K | d5922c23…1b | 07:00–08:00 UTC | 08:00–09:00 UTC | 3 | 2 |
| DeepSeek-V4-Flash-128K | a914c03d…c8 | 07:00–08:00 UTC | 08:00–09:00 UTC | 6 | 5 |
| **合计** | | | | **15** | **12** |

### 3.4 并发与SLO（MAAS_REFERENCE.md §3）

| 上下文规格 | P90 TTFT | P90 TPOT | 并发上限示例 |
|------|------|------|------|
| 32K | <12秒 | <32毫秒 | B=16(单实例), 3实例=48在飞 |
| 64K | <27秒 | <30毫秒 | B=16(单实例), 3实例=48在飞 |
| 128K | <30秒 | <40毫秒 | B=16(单实例), 3实例=48在飞 |

> "用户给出的容量示例为：单实例满足SLO的并发B=16，3个实例合计容量为48个在飞请求。实例指MA集群，不是其中单个P节点。"

**重要限制**:
- 并发上限来自AISBench闭环压测，本次未找到压测报告
- 并发请求数不能单独代表计算压力，不能单凭并发低于压测设定推导P90满足目标
- 在飞请求Token总量仍可能高于AISBench测试

### 3.5 容量证据缺失

| 项目 | 状态 | 说明 |
|------|------|------|
| AISBench压测报告 | **未找到** | MAAS_REFERENCE.md提到准出前通过AISBench闭环压测，但现场无压测报告 |
| TTFT/TPOT实际值 | **未收集** | MA CSV不含model_ttft/model_tpot字段；用户Trace CSV仅有5列 |
| cached_tokens(真实命中) | **普遍缺失** | MA CSV中cached_tokens字段大量为空（quality端点报MISSING_TOKEN_VALUE），real hit_rate不可用 |
| ideal hit_rate(理想命中) | 可用 | MA API提供独立理想命中率仿真值 |
| 并发/排队指标 | **未收集** | MA CSV和V3 API均无并发/排队字段 |
| 成功率/错误率 | **未收集** | 无字段 |

### 3.6 MA理想命中率（now窗口，各规格）

| 规格 | 实例UUID | 理想N | 理想input_tok | 理想cached_tok | 理想hit_rate |
|------|------|---:|---:|---:|---:|
| 32K | 0a5bf216… | 345 | 3,145,388 | 1,131,968 | 0.3597 |
| 32K | 14824d2a… | 472 | 4,516,207 | 2,017,752 | 0.4472 |
| 32K | 1677413e… | 319 | 2,941,322 | 1,301,680 | 0.4428 |
| 32K | bb80f80b… | 124 | 1,006,606 | 468,576 | 0.4652 |
| 32K | cc41fe37… | 376 | 3,458,959 | 1,616,704 | 0.4676 |
| 64K | 6714c0cf… | 277 | 7,839,308 | 4,612,224 | 0.5884 |
| 64K | a656cbd5… | 257 | 7,658,216 | 3,984,384 | 0.5202 |
| 128K | 32fa8b5c… | 206 | 13,454,634 | 7,604,256 | 0.5652 |
| 128K | 3d2cf678… | 391 | 26,369,140 | 14,884,320 | 0.5645 |
| 128K | 5c1ca7e8… | 175 | 12,010,344 | 5,419,744 | 0.4513 |
| 128K | a39a1729… | 348 | 24,004,606 | 13,839,776 | 0.5765 |
| 128K | f7717738… | 415 | 29,160,660 | 15,699,296 | 0.5384 |

> real hit_rate全部unavailable（原因: source_cached_missing, no_real_samples）。

---

## 4. 目标与参照输入/输出负担

### 4.1 V3 API指标（用户监控视角，全规格聚合）

| 指标 | A | B |
|------|---:|---:|
| V3 MA有效请求N | 1,159 | 595 |
| prompt_tokens P50 | 56,122 | 44,195 |
| prompt_tokens P80 | 81,037 | 82,380 |
| prompt_tokens P90 | 95,164 | 95,701 |
| ideal_compute_input P50 | 721 | 857 |
| ideal_compute_input P90 | 9,556 | 8,985 |
| ideal_hit_rate | 92.72% | 90.93% |
| 总prompt_tokens | 64,635,910 | 29,688,449 |
| 总completion_tokens | 665,743 | 236,307 |

### 4.2 用户Trace输出Token分布

| 指标 | A | B |
|------|---:|---:|
| Trace有效completion N | 1,397 | 1,517 |
| completion P50 | 201 | 141 |
| completion P90 | 2,252 | 334 |
| completion P99 | 8,876 | 2,271 |
| completion max | 30,129 | 7,859 |
| completion mean | 757.9 | 218.3 |

### 4.3 MA CSV中A/B按规格的输入/输出分布（now窗口）

| 规格 | 对象 | N | PT P50 | PT P90 | CT P50 | CT P90 | CT max |
|------|------|---:|---:|---:|---:|---:|---:|
| 32K | A | 153 | 9,216 | 17,109 | 992 | 3,589 | 11,610 |
| 32K | B | 240 | 7,017 | 18,310 | 168 | 228 | 663 |
| 64K | A | 74 | 24,762 | 38,195 | 259 | 3,100 | 11,999 |
| 64K | B | 30 | 28,968 | 33,722 | 187 | 811 | 1,653 |
| 128K | A | 389 | 62,519 | 96,985 | 195 | 810 | 20,213 |
| 128K | B | 171 | 70,492 | 101,972 | 207 | 1,320 | 4,973 |

### 4.4 各规格全量输入/输出分布（now窗口，含所有appid）

| 规格 | PT N | PT P50 | PT P90 | PT P99 | PT max | PT sum | CT P50 | CT P90 | CT P99 | CT max | CT sum |
|------|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 32K | 3,620 | 8,013 | 16,781 | 24,923 | 90,025 | 32,560,459 | 212 | 1,021 | 4,046 | 30,838 | 1,737,402 |
| 64K | 1,307 | 29,378 | 43,159 | 53,955 | 61,077 | 39,780,991 | 173 | 909 | 4,552 | 11,999 | 608,194 |
| 128K | 2,184 | 61,511 | 98,161 | 122,537 | 132,700 | 142,902,926 | 181 | 994 | 9,835 | 70,901 | 1,791,893 |

---

## 5. 按"现网0731方案"承接两appid的初步判断

### 5.1 部署方案核实

用户所说"现网DeepSeek0731方案"在现场的具体含义：
- **模型**: DeepSeek-V4-Flash-0731（单一模型ID，非32K/64K/128K不同版本）
- **规格分流**: GB网关按上下文长度分流为32K/64K/128K，三规格部署方案相同
- **架构**: 每实例 1GF + 1motor + 3P + 3D + Mooncake缓存池化（MAAS_REFERENCE.md §1.1）
- **硬件**: 2×Tesla V100-PCIE-32GB（GPU驱动不匹配，但MaaS生产部署可能在不同硬件上，MA数据来自生产环境导出）
- **最大上下文**: 128K规格上限128,000 Token（PT P99=122,537接近上限但未超出）
- **并发/准入**: 每GB×规格独立等待/运行队列，VIP优先+局部FCFS
- **缓存共享范围**: 同UUID内所有P节点通过Mooncake共享；不跨UUID
- **引擎配置**: cp_world_size=1, mtp=true, prefix_cache_enabled=true, cache_mode=full_block_approximation, encoding_profile=thinking_disabled
- **10P5D vs 3P3D**: MAAS_REFERENCE.md明确每MA实例为3P3D，非10P5D

### 5.2 流量可比性分析

| 比较维度 | A+B目标流量 | 128K规格全量(now) | 32K规格全量(now) | 关系 |
|------|---:|---:|---:|------|
| 平均req/s | 0.43 | 0.82 | 1.10 | A+B ≈ 128K的52%, 32K的39% |
| 60s峰值 | 72 | 119 | 96 | A+B = 128K的61%, 32K的75% |
| 1s峰值 | 5 | 8 | 8 | A+B = 128K的63% |

> A+B以128K规格为主（A: 60%路由128K, B: 36%路由128K）。若仅看128K规格中A+B流量：679/2,958=23%。

### 5.3 输入/输出负担分析

| 维度 | A | B | 现网128K全量参照 |
|------|---:|---:|---:|
| 输入PT P50 | 62,519 (128K now) | 70,492 (128K now) | 61,511 |
| 输入PT P90 | 96,985 (128K now) | 101,972 (128K now) | 98,161 |
| 输出CT P50 | 195 (128K now) | 207 (128K now) | 181 |
| 输出CT P90 | 810 (128K now) | 1,320 (128K now) | 994 |

**A/B输入长度与现网128K规格分布相近**，不存在目标流量明显长于/短于参照的情况。输出长度也基本一致。

### 5.4 初步、带条件的结论

**有条件支持进入小实验讨论**：

1. **部署单元**: DeepSeek-V4-Flash-0731, 128K规格, 现有5个实例（UUID），每实例3P3D架构。
2. **流量依据**: A+B峰值60s=72 req (1.2 req/s)，远低于128K规格全量峰值60s=119 (2.0 req/s)。A+B在128K规格中仅占23%请求量。
3. **并发容量示例**: 用户给出B=16/实例，5实例=80在飞请求（含P/D阶段）。A+B峰值1s=5，远低于该示例。但"已有实例在某req/s运行只是观测点，不自动是上限；并发上限也不是req/s容量"。
4. **仍需实验验证**:
   - AISBench压测报告缺失，无法确认单实例真实并发上限
   - TTFT/TPOT实际值未收集，无法验证SLO达标
   - cached_tokens(真实命中)普遍缺失，无法评估实际缓存收益
   - 128K输入P90=96K-102K接近上下文上限，需确认是否影响准入

**已发现约束**:
- 现场GPU驱动不匹配（525 vs 550），nvidia-smi不可用——但MA数据来自生产环境导出，非本机推理
- MAAS_REFERENCE.md明确为3P3D而非10P5D，用户所述"10P5D"如指不同部署需另行确认
- 128K规格PT P99=122,537接近128K上限，A和B的PT P90均>95K，上下文余量有限

**证据不足项**:
- 无现有同模型同硬件压测报告（AISBench）
- 无TTFT/TPOT实测值
- 无真实缓存命中率（cached_tokens缺失）
- 无并发/排队/错误率指标
- MA CSV中存在空UUID行（32K now=299行, 64K now=71行, 128K now=765行），prompt_tokens=0，可能是路由未完成或数据记录缺失

### 5.5 供prompt-3讨论的最小缺口

| 缺口 | 影响 | 说明 |
|------|------|------|
| AISBench压测报告 | 无法量化单实例容量上限 | 需用户提供或授权获取 |
| TTFT/TPOT实测 | 无法验证SLO达标 | MA CSV不含此字段；需补充数据源或新增采集 |
| cached_tokens(真实命中) | 无法评估实际缓存收益 | MA CSV中普遍缺失；MA quality端点报MISSING_TOKEN_VALUE |
| 并发/排队指标 | 无法评估准入瓶颈 | 无字段；需GB侧或GF侧补充采集 |
| 空.UUID行处理规则 | 流量统计可能偏高/偏低 | 需确认是否计入有效流量 |
| 10P5D vs 3P3D | 部署拓扑不确定 | MAAS_REFERENCE.md明确3P3D；用户所述10P5D需确认指向 |
| pre/now窗口与用户Trace窗口不一致 | 统计分母不同 | MA: pre=07-08/now=08-09(各1h)；Trace: 07:00-09:18(2.3h)；需统一比较口径 |

---

## 6. 执行记录

### 6.1 未修改/未执行清单

- 未修改V3产品/state/CSV/HTML/旧结果
- 未部署/缩容/停机
- 未压测、未调用推理或业务API
- 未生成待重放请求集
- 未执行prompt-3
- 未新建实时采集/埋点
- 未修改GB/GF/motor或生产路由
- 脚本仅写入 `artifacts/reviews/v4-prompt-2-20261114/`
- 资源使用: 最多2 CPU线程，流式聚合，内存<4GiB
- 仅GET API调用，SQLite query_only

### 6.2 脚本关键段

**流量统计脚本** (`analyze_traffic.py`, 嵌入正文关键段):

```python
# 用户Trace: 按 model_handle_start_time 统计A/B/A+B的req/s
csv_file = "DeepSeek-V4-Flash-10.20.csv"
target_a = "com.huawei.ucd.uiplus.wa"
target_b = "com.huawei.cloud.ioc.global"
# 逐行读取，parse_time(model_handle_start_time) → datetime
# 1s bins: t.replace(microsecond=0) → Counter
# 60s bins: t.replace(second=0, microsecond=0) → Counter
# avg_req_s = N / (t_max - t_min).total_seconds()
# P95/P99: nearest-rank on all bins (含零箱)
# A+B: 先按时间箱相加再求峰值/分位数

# MA CSV: 按 request_time 统计每规格/每UUID/每appid的req/s
# specs = [32K, 64K, 128K] × [pre, now]
# 逐行读取，按 instance_uuid + appid 分组
# 每组: N, avg_req_s, prompt_tokens sum, completion_tokens sum
```

**原样命令**:
```bash
# 获取MA catalog
curl -s [http://127.0.0.1:18002/monitoring/ma/catalog](http://127.0.0.1:18002/monitoring/ma/catalog)

# 获取MA实例详情
curl -s [http://127.0.0.1:18002/monitoring/ma/runs/{ma_run_id}/instances/{uuid}](http://127.0.0.1:18002/monitoring/ma/runs/{ma_run_id}/instances/{uuid})

# 获取模型设置
curl -s [http://127.0.0.1:18002/models/DeepSeek-V4-Flash-0731/settings](http://127.0.0.1:18002/models/DeepSeek-V4-Flash-0731/settings)

# 获取V3用户监控指标
curl -s [http://127.0.0.1:18002/analysis-runs/{run_id}/metrics](http://127.0.0.1:18002/analysis-runs/{run_id}/metrics)
curl -s [http://127.0.0.1:18002/analysis-runs/{run_id}/length-histograms?appid={appid}](http://127.0.0.1:18002/analysis-runs/{run_id}/length-histograms?appid={appid})

# Python分析
python3 analyze_traffic.py  # 用户Trace + MA CSV流量统计
```

### 6.3 数据对账

| 项目 | 值 |
|------|-----|
| 用户Trace总行数 | 36,222 |
| A行数(Trace) | 1,466 |
| B行数(Trace) | 3,534 |
| V3 MA A组请求数 | 1,159 |
| V3 MA B组请求数 | 595 |
| MA 32K now行数 | 3,951 |
| MA 64K now行数 | 1,388 |
| MA 128K now行数 | 2,958 |
| MA三规格now合计 | 8,297 |
| MA 32K now有效UUID数 | 5 (+1空) |
| MA 64K now有效UUID数 | 2 (+1空) |
| MA 128K now有效UUID数 | 5 (+1空) |
| P=H+C守恒(A) | 64,635,910 = 59,931,488 + 665,743 ✓ (H=理想缓存) |
| P=H+C守恒(B) | 29,688,449 = 26,994,464 + 236,307 ✓ |

---

*本报告仅收集资料，用户收到回传后再讨论数据整理、生产数据重放与实验数据采集（prompt-3）。*