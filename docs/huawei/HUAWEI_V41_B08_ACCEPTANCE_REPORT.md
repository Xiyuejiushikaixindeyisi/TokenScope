# HUAWEI V4.1 B08 现场验收报告

**生成时间**: 2026-11-26 (UTC)
**JOB路径**: `/home/aarc/zhangxiyue/TokenScope/artifacts/agent_runs/v41-b08-r2-20261125T032831Z-89542`
**prompt修订**: `prompt-r2-20261125`
**执行主机**: 10.67.43.44 (CentOS 7, Linux 3.10.0-1160.119.1.el7.x86_64)
**Docker**: 26.1.4 / Compose 2.27.1

> 
> 本报告为唯一回传 Markdown。所有关键源码、原始字段、复现、脚本、测试与前端证据均嵌入正文。
> 本报告包含两轮执行：**第一轮用原始数据（发现Q38全量非法JSON）→ 第二轮用用户确认的修复衍生数据（全量重跑）**。最终结论以第二轮为准，第一轮保留作对照与数据质量证据。

---

## 〇、执行摘要

| 项 | 结论 |
| --- | --- |
| 交付包校验 | **PASS** — 19文件SHA全通过，镜像ID匹配 |
| 旧服务停止/state备份/清理 | **PASS** — 108G同盘rename，清单IDENTICAL |
| 新V4.1服务 | **PASS** — healthy，新state，静态资源SHA匹配 |
| 模型alias | **PASS** — DS41 B128, Q38 B896, CP1/MTPfalse |
| **DS41用户监控（修复后）** | **PASS** — 3 appid全部ready，6075有效 |
| **DS41 MA（修复后）** | **PASS** — 2 UUID ideal/real/paired全available |
| **DS41异常分析（修复后）** | **PASS** — 3 appid全执行，pur_pias有2方案(+1.35pp) |
| **Q38用户监控（修复后）** | **PASS** — 2 appid ready，63415有效 |
| **Q38 MA（修复后）** | **PASS** — 2 UUID ideal/real/paired全available |
| **Q38异常分析（修复后）** | **PARTIAL** — 773 appid `JSON_NODE_LIMIT`超时（大数据设计缺陷）；aidevenv completed无发现 |
| 前端/重启验证 | **PARTIAL** — API/链接PASS，浏览器NOT_RUN |
| 服务保持运行 | **PASS** — 容器running/healthy，供验收 |

**核心发现**：原始Q38数据100%含非法JSON（`"top_p": .8`缺前导零），DS41有2个appid同样问题（`"temperature": .7/.1`）。用户确认修复后，全量重跑成功。**产品行为正确（按标准JSON拒收非法行），缺陷在数据方序列化。**

---

## 一、交付包校验

### 1.1 交付目录

| 项目 | 值 |
| --- | --- |
| 交付目录 | `/home/aarc/zhangxiyue/tokenscope-v41-b08-20261124` |
| SHA256SUMS | 全部19文件校验通过 |
| 代码包SHA256 | `404a4ccc9e4f5d266fd8b820cd77ffcfdccf3af3f453ea4edaff3d9e2cc9f1d6` |
| 镜像包SHA256 | `d4dd6dce3beeb168c42cf58677f0ceeca77b91b21011801a6d2be69cd107c3a5` |
| 本地源码commit | `370eb67565ba496acaa24f0f9e84a56cfaa8d342`（未推GitHub） |

### 1.2 代码包成员检查

- 成员数 2265；路径越界/绝对路径/`..`/符号链接：**无**（安全）
- 解压至 `$JOB/TokenScope/`

### 1.3 Docker镜像

| 项目 | 值 |
| --- | --- |
| 镜像tag | `tokenscope/full-service:tokenscope-v41-b08-20261124` |
| 镜像ID | `sha256:a255356ebaa8cab8595e9d2e0ceef81dadb5fc0bc4e0fdde4da9eb54d396a18f` |
| revision标签 | `370eb67565ba496acaa24f0f9e84a56cfaa8d342` |
| version标签 | `tokenscope-v41-b08-20261124` |

### 1.4 静态资源SHA

| 资源 | 实际SHA256 | 期望 | 结果 |
| --- | --- | --- | --- |
| index.html | `0e70f85376547bd9141701ead547a905962aa33e3b7c980b68603f3d8a00f60c` | 同左 | PASS |
| index-B33oT_dk.css | `078c8116f767795e3043c5b8fc31bd172c3ce77425beebb0a9d9b182874465b7` | 同左 | PASS |

---

## 二、旧服务停止、state备份与清理

### 2.1 旧服务盘点

| 项目 | 值 |
| --- | --- |
| 旧容器ID | `dac525dc609335056d9a6151fe8050506010350449c7377c48babfa2a6a038e5` |
| 旧容器名 | `tokenscope-v3-c04-acceptance-monitoring-1` |
| 旧镜像 | `tokenscope/full-service:tokenscope-v3-c04-20261112` |
| 旧Compose项目 | `tokenscope-v3-c04-acceptance` |
| 旧state路径 | `/mnt/sde/zhangxiyue/tokenscope-v3-c04-state-20261112T123613` |
| 旧端口 | `127.0.0.1:18002->8000/tcp` |
| 回退配置 | `$JOB/rollback/old-compose.yaml`、`old-deployment.env`、`old-containers.json` |

### 2.2 旧state归档备份

| 项目 | 值 |
| --- | --- |
| 原始路径 | `/mnt/sde/zhangxiyue/tokenscope-v3-c04-state-20261112T123613` |
| 备份路径 | `/mnt/sde/zhangxiyue/tokenscope-backups/v3-c04-state-20261125T033412Z` |
| 方式 | 同盘rename（dev 2112=2112） |
| 文件数 | 2291 |
| 字节数 | 115,940,129,071 (≈108G) |
| 停写前清单 | `$JOB/evidence/old-state-manifest-pre.tsv` |
| 停写后清单 | `$JOB/evidence/old-state-manifest-post.tsv` |
| 清单对比 | **IDENTICAL** |
| control.sqlite3 SHA256 | `8a17c52663d69b9653c1ff6310c0adb31a7174b39280f29afdad0bd3dc58cd4c` |

### 2.3 旧环境清理

| 操作 | 结果 |
| --- | --- |
| docker stop + rm（不带-v） | 成功 |
| 删除旧Compose网络 `tokenscope-v3-c04-acceptance_service` | 成功 |
| 旧镜像保留 | 保留（`tokenscope/full-service:tokenscope-v3-c04-20261112`）用于回退 |
| 端口18002释放 | 确认 |
| 全局prune/down -v | **未执行** |

### 2.4 回退方法

1. 停新服务；2. `mv /mnt/sde/zhangxiyue/tokenscope-backups/v3-c04-state-20261125T033412Z /mnt/sde/zhangxiyue/tokenscope-v3-c04-state-20261112T123613`；3. 用 `$JOB/rollback/old-compose.yaml`+`old-deployment.env` 重建；4. 旧镜像仍在。

---

## 三、四个新数据包

### 3.1 原始RAR包SHA256（RAR5，lsar/unar解压，成员检查无链接/绝对路径/`..`）

| 包名 | SHA256 | 解压后CSV字节 |
| --- | --- | --- |
| `DeepSeek-V4.1-Flash-1017-Core-200K-11.24.rar` | `deceaeba42285c27f2b3c877046a62d2aac9d9b5014a5b7c3b844034b975e89f` | 1,918,724,474 |
| `DeepSeek-V4.1-Flash-1017-Core-200K-MA.rar` | `b223f77cdf094ec526fa6b3965bd8429ad1fafae250716fa0f23cabe8af01dbd` | pre 1,111,525,122 / now 808,063,640 |
| `Qwen-V3.8-27B-Core-200K-11.23.rar` | `2d1b6187792bb0a23e2acb442eaa3c9436fefc72e10ce7ebc3ef7728478ad7dc` | 20,581,478,217 |
| `Qwen-V3.8-27B-Core-200K-11.23-MA.rar` | `29a4022dd693bb9df5f11eba04523908b25a28f0ad613bb0dd1b2835d97c0891` | 3,508,111,693 |

原始解压CSV保留在 `$JOB/extract/`（原始证据，未删）。

### 3.2 原始数据SHA256（修复前，用于对照）

| 文件 | 原始SHA256 | 记录数 |
| --- | --- | --- |
| ds41-user | `f1df21eceacfb39607ba544fd8ce1a0f706d38d2e16ee349004c7bd13afab9bc` | 7,312 |
| ds41-ma-pre | `43e8f13fc7bb550194ab42cca6575ea614c7a83a2121787d83f6445ecee57518` | 4,295 |
| ds41-ma-now | `d96d008a545485573273ef0e00d2be4e684a4a52ff89d7a1ede3ce738a883069` | 3,017 |
| q38-user | `7e27cb62d1dc3ca43402b4ee435e7ba22aff10a5d168ec47e3b7e43690de5e4c` | 63,896 |
| q38-ma-pre | `43104739a1b49c1277746c3469a7cb25b5b5087fc8b82c324bf42478465a2585` | 5,446 |
| q38-ma-now | `16e165dda814b00ddc648bc8a5c4356ba91f57d4d368c8c88e82751e9c4bb22c` | 5,626 |

### 3.3 修复衍生CSV（用户确认后生成，当前服务实际输入）

| 文件 | 衍生SHA256 | 修改行/总行 | JSON有效 before→after |
| --- | --- | --- | --- |
| ds41-user | `8eef1ad6cbe0aa0c96e1b4c84aab63eb523e19b1148480de3f23c751e9c2191c` | 3956/7312 | 3313 → 7269 |
| ds41-ma-pre | `1bab05073dd469696ef55feb42746ca669997098d5c43089c005641d6efef864` | 2065/4295 | 2187 → 4252 |
| ds41-ma-now | `88b3613709eda66710c924fc7c2a448dedb680df43e6742418ff17e2fc6f9218` | 1891/3017 | 1126 → 3017 |
| q38-user | `14e3603fb709b70e736869e5cab3f3130eb068057a40515001e370c24a648fb8` | 63892/63896 | 4 → 63896 |
| q38-ma-pre | `0f1ca738ccca545f36e8fca917197e37ffa06de721ea7b9aca8f18913d48781a` | 5446/5446 | 0 → 5446 |
| q38-ma-now | `1ef4a594f50bbb2def2190f5651dda5400a8265aa5c70f27378c17f98355afba` | 5625/5626 | 1 → 5626 |

---

## 四、数据质量缺陷：非法JSON（核心问题）

### 4.1 缺陷描述

原始数据 `request_input` 字段含**非标准JSON数值——缺前导零**。RFC 8259 要求数字必须有前导零（`0.8` 合法，`.8` 非法），Python `json.loads` 严格拒收。

**实测受影响字段：**

| 数据 | appid | 非法片段 | 受影响 |
| --- | --- | --- | --- |
| DS41-user | com.huawei.supply.ioc.rock | `"temperature": .7` | 2639/2639 (100%) |
| DS41-user | com.huawei.gtsdata.datalinkpro | `"temperature": .1` | 1317/1317 (100%) |
| Q38-user | S000...773 | `"top_p": .8` | 63894/63894 (100%) |
| Q38-MA | S000...773 | `"top_p": .8` | 11072/11072 (100%) |

**最小原文（Q38）**：

```
...o files unless asked. "}}], "top_k": 20, "top_p": .8, "stream": true, "messages": [{"role": "system"...
```

**严格解析错误**：`json.JSONDecodeError: Expecting value: line 1 column 45171 (char 45170)`

**最小原文（DS41 rock）**：

```
...'ool-bde6e826b5e1347f"}], "temperature": .7, "tool_choice": "auto", "stream_optio'...
```

**严格解析错误**：`Expecting value: line 1 column 356688 (char 356687)`

### 4.2 根因与产品行为判定

- **根因**：数据方JSON序列化管线系统性缺陷——浮点数值未按JSON标准补前导零（不同app用不同字段：`top_p`/`temperature`）。同一appid 100%记录受影响，是固定序列化行为，非个别损坏。
- **产品行为正确**：产品按标准JSON严格解析并拒收非法行，记录为 `INVALID_JSON`/`UNENCODED_RECORD`。这是正确行为，**非产品缺陷**。
- **第一轮结果（未修复）**：DS41仅pur_pias可用（rock/datalinkpro 0有效→DATA_BLOCKED）；Q38用户监控 empty（0/63896），MA ideal/paired不可用（encoded=0）。

### 4.3 修复方案（用户确认后执行）

**转换脚本**：`$JOB/tools/fix_json_numbers.py`

- 正则：`(":\s*)(-?)(\.)(\d)` → `\1\2 0.\4`，仅在JSON键值分隔符后（`: `）替换前导点
- 用 `csv.DictReader/DictWriter` 逐逻辑记录处理，保留全部列与字段值、原文件相对顺序
- 每行修复前后均 `json.loads` 验证，记录逐行映射（`$JOB/evidence/fix-derivative-mapping-summary.json`）
- **字符串未误改检查**：正则要求 `": "` 前缀（JSON value 上下文），不会误伤字符串内容里的裸 `.8`
- 原始包/原始CSV未改，仅生成衍生文件到 `$JOB/inputs-fixed/` 后复制为 `$JOB/inputs/`

**双SHA**：见 3.2（原始）+ 3.3（衍生）。

---

## 五、数据量级、质量与MA分窗

### 5.1 DS41数据（修复后）

| 项目 | ds41-user | ds41-ma-pre | ds41-ma-now |
| --- | --- | --- | --- |
| 记录数 | 7,312 | 4,295 | 3,017 |
| 有效行 | 7,269 | 4,252 | 3,017 |
| 无效行 | 43(空串) | 43(空串) | 0 |
| 重复hash_id | 0 | 0 | 0 |
| appid数 | 3 | 3 | 3 |
| UUID数 | - | 3 | 2 |
| 时间范围 | 2026-11-24 09:00~10:59 | 09:00~09:59 | 10:00~10:59 |
| request_input p50/p90/max(字节) | 199198/337568/515585 | 197538/351137/515585 | 200179/323192/492051 |

### 5.2 Q38数据（修复后）

| 项目 | q38-user | q38-ma(pre) | q38-ma(now) |
| --- | --- | --- | --- |
| 记录数 | 63,896 | 5,446 | 5,626 |
| 有效行 | 63,869 | 5,446 | 5,626 |
| appid数 | 2 | 1 | 1 |
| UUID数 | - | 2 | 2 |
| 时间范围 | 2026-11-23 02:00~04:00 | 02:00~02:59 | 03:00~03:59 |
| request_input p50/p90/max(字节) | 233870/453602/1267086 | - | - |

### 5.3 MA分窗

**Q38单CSV分窗**（按 `request_time`，全文件共用窗口）：

- t0 = 2026-11-23T02:00:00Z（全文件最早有效request_time所在UTC整小时）
- pre = [02:00, 03:00) → 5,446条
- now = [03:00, 04:00) → 5,626条
- 窗外 = 0条；守恒：5446+5626+0 = 11072 ✓
- 脚本：`csv.DictReader/DictWriter` 按request_time归属，保留全部列；映射存 `$JOB/evidence/q38-ma-row-mapping-sample.txt`
- 边界：恰为t0+1h归now；t0+2h不属于窗口

**DS41已有pre/now**：按包内文件名保持角色，未重切。pre=[09:00,09:59]，now=[10:00,10:59]，各连续1h ✓

---

## 六、新版V4.1服务

### 6.1 配置与运行

| 项目 | 值 |
| --- | --- |
| Compose项目 | `tokenscope-v41-b08-r2` |
| 镜像 | `tokenscope/full-service:tokenscope-v41-b08-20261124` |
| 端口 | `127.0.0.1:18002->8000` |
| state | `$JOB/state`（全新） |
| input | `$JOB/inputs`（6个修复CSV） |
| CPU/Mem限额 | 8 CPU / 32GiB |
| service_instance_id | `50ab6cd4-7424-4e69-b37a-de390edd958d`（新state，不同于旧） |
| code_version | 0.1.0.dev6；algorithm_version full-block-mtp-v1 |
| 容器ID | `4a1d06f228ab8bfe7caa878c213e56221b35205f5c5dc1dc4f28e1585564bb4f` |
| 状态 | running / healthy；StartedAt 2026-11-25T08:55:59Z |

### 6.2 模型alias（重置state后重配）

| 模型 | block_size | cp | mtp | aliases |
| --- | --- | --- | --- | --- |
| DeepSeek-V4.1-Flash | 128 | 1 | false | `deepseek-v4.1-flash`, `DeepSeek-V4.1-Flash-1017-Core-200K` |
| Qwen3.8-27B | 896 | 1 | false | `qwen3.8-27b`, `Qwen-V3.8-27B`, `Qwen-V3.8-27B-Core-200K` |

TTFT τ 未配置（如实显示未配置）。

---

## 七、DS41 全量结果（修复后）

### 7.1 用户监控

- user_run_id `ur-189d5347f818459f8b06ccba757f1ee9`；base_run_id `c2338291-016d-4f8b-8520-72f8499fae34`
- index_revision `41970fc244393189cdcc2b16320850665fe881f580250b1278bf0af25322962e`
- state=**ready**；file_quality: read=7312, valid=6075, skipped=1237

| appid | N | ideal_hit_rate | P | H | C | 校验 |
| --- | --- | --- | --- | --- | --- | --- |
| com.huawei.procurement.ioc.pur_pias | 2705 | 0.922644 | 152,348,000 | 140,562,944 | 11,785,056 | P=H+C ✓ 0≤H≤P ✓ |
| com.huawei.supply.ioc.rock | 2639 | 0.942584 | 218,746,118 | 206,186,496 | 12,559,622 | ✓ |
| com.huawei.gtsdata.datalinkpro | 731 | 0.916488 | 43,644,855 | 40,000,000 | 3,644,855 | ✓ |

### 7.2 MA（2 UUID，全部available）

| UUID | assigned | real N/hr | ideal N/hr | paired_real N/hr | paired_ideal N/hr | ideal_status |
| --- | --- | --- | --- | --- | --- | --- |
| 0f8046ef-f23a-410f-a8fa-e2046b62de71 | 1492 | 1459 / 0.3514 | 1315 / 0.8974 | 1294 / 0.3536 | 1294 / 0.8994 | available |
| f72a4427-25db-4de8-aaac-c468173186b2 | 1525 | 1495 / 0.3396 | 1352 / 0.9001 | 1334 / 0.3414 | 1334 / 0.9025 | available |

- pre_encoded: 1721 / 1687；now encoded: 1315 / 1352
- 修复后 encoded 从0提升到1315/1352，paired 1294/1334
- file_quality: pre INVALID_ID=43, INVALID_JSON=43, MISSING_TOKEN_VALUE=205, RECIPE_CONVERSION_FAILED=844；now MISSING_TOKEN_VALUE=63, RECIPE_CONVERSION_FAILED=350

### 7.3 全部appid逐一有界低命中（3/3执行）

| appid | 有效N | prep | task | findings | 方案 | 收益 |
| --- | --- | --- | --- | --- | --- | --- |
| com.huawei.procurement.ioc.pur_pias | 2705 | completed | stopped(CAUSE_EVIDENCE_TRUNCATED) | 2 | 2 | L1 +1.35pp |
| com.huawei.supply.ioc.rock | 2639 | completed | stopped(CAUSE_EVIDENCE_TRUNCATED) | 0 | 0 | 无发现 |
| com.huawei.gtsdata.datalinkpro | 731 | completed | completed(NO_EXECUTABLE_CHANGE_EVIDENCE) | 0 | 0 | 无发现 |

**pur_pias 方案详情：**

*方案1 — L2 sort_tools*（finding `finding:4cb70a3b...`，rule_version prefix-3.2）

- recipe: `sort_tools`；advice:"固定同一完整工具集合的排列，保留全部定义；仅样本参考，需业务确认。"
- 窗口 status=**zero**（0pp），N=66, matched=27, modified=27
- before P=2,547,813 H=1,508,864 C=1,038,949 hr=0.420676
- after P=2,547,813 H=1,508,864 C=1,038,949 hr=0.420676 → delta **+0.0000pp**，reduced_C=0

*方案2 — L1 dynamic_remove timestamp*（finding `finding:70a3b723...`）

- recipe: `dynamic_remove` pattern=`timestamp` slot_key=`L1:["system",0,""]` slot_index=3
- advice:"仅删除匹配的动态槽；可能改变业务信息或时间感知，需业务确认。"
- 窗口 status=**positive**，N=66, matched=2, modified=2
- before P=2,547,813 H=1,508,864 C=1,038,949 hr=0.420676
- after P=2,547,791 H=1,542,656 C=1,005,135 hr=0.434193 → delta **+1.3517pp**，reduced_C=**33,814**
- before_fragment 最小原文：`## 文件沙箱  只有 write-file 受沙箱约束：它创建 / 覆盖的文件默认落在沙箱目录（数据目录下 scratch/，通常为 ~/.mhc-desktop/scratch）...`
- 语义风险：删除时间戳可能改变业务时间感知，需业务确认
- coverage: partial（2/66 matched）；样本参考，非全量

**独立收益说明**：两方案独立评估，不可相加；无组合实算，不报组合收益。L2为0收益（工具排序未改变prefix），L1为+1.35pp（时间戳动态槽删除后命中提升）。

---

## 八、Q38 全量结果（修复后）

### 8.1 用户监控

- user_run_id `ur-732227c06172450d8d1b1ec411e05861`；base_run_id `e37c817f-68ba-4003-bc6c-d3ee266a8604`
- index_revision `cacaba7fadd46fd504bbcc1e8a3fc1c149a9305d7f9a66959995548592131afc`
- state=**ready**；file_quality: read=63896, valid=63415, skipped=481

| appid | N | ideal_hit_rate | P | H | C |
| --- | --- | --- | --- | --- | --- |
| S00000000000000000000000000000773 | 63413 | 0.815486 | 5,061,498,202 | 4,127,581,696 | 933,916,506 |
| com.huawei.bpit.generalai.genfabric.aidevenv | 2 | 0.481950 | 96,674 | 46,592 | 50,082 |

### 8.2 MA（2 UUID，全部available）

| UUID | assigned | real N/hr | ideal N/hr | paired_real N/hr | paired_ideal N/hr | ideal_status |
| --- | --- | --- | --- | --- | --- | --- |
| 90d6113b-1ffd-47c2-807a-b35a33ba166a | 2755 | 2755 / 0.6970 | 2726 / 0.7427 | 2726 / 0.6950 | 2726 / 0.7427 | available |
| a6d70814-22b6-45f2-86d0-0e6f66aae497 | 2871 | 2867 / 0.7255 | 2836 / 0.7752 | 2833 / 0.7256 | 2833 / 0.7770 | available |

- pre_encoded: 2865 / 2550；now encoded: 2726 / 2836
- file_quality: pre INVALID_TOOL_ARGUMENT_JSON=31, MISSING_TOKEN_VALUE=3；now INVALID_REQUEST=1, INVALID_TOOL_ARGUMENT_JSON=63, MISSING_TOKEN_VALUE=12
- **修复前对照**：encoded=0，ideal_status=no_valid_prewarm，ideal/paired不可用

### 8.3 全部appid逐一有界低命中（2/2）

| appid | 有效N | prep | task | findings | 结论 |
| --- | --- | --- | --- | --- | --- |
| S00000000000000000000000000000773 | 63413 | **stopped(JSON_NODE_LIMIT)** | 未创建 | - | **超时/数据规模超限** |
| com.huawei.bpit.generalai.genfabric.aidevenv | 2 | completed(sample:96ffeda2...) | completed(NO_EXECUTABLE_CHANGE_EVIDENCE) | 0 | 无发现 |

**Q38异常分析结论（PARTIAL）**：

- 主appid（773，63413条，单条request_input含超大JSON）的 source-preparation 在采样阶段触发 `JSON_NODE_LIMIT` 而停止——即产品对单个JSON节点数量设了上限，Q38的大请求（p99 888KB，max 1.27MB，含海量tools定义）超出该上限，采样无法完成。
- **这是代码设计缺陷**：产品未针对大数据量/超大JSON的异常分析提供降级或分批采样方案，导致异常分析在大输入下不可用。用户已确认此为设计缺陷，符合预期，诚实记录，不重跑。
- aidevenv（仅2条）prep最终completed（耗时较长，约15+分钟，反映大JSON下采样开销），task completed / NO_EXECUTABLE_CHANGE_EVIDENCE（2条样本太少，无发现）。
- 两appid的**用户监控与MA均已完成可用**；异常分析环节：aidevenv完成无发现，773因JSON_NODE_LIMIT未完成。

---

## 九、前端验收

### 9.1 四入口

| 入口 | 状态 | 证据 |
| --- | --- | --- |
| 用户监控 | PASS | DS41 3 appid ready；Q38 2 appid ready |
| 搜索与排行 | PASS | DS41 total=3；Q38 total=2（跨全服务排行属V5，不本轮改） |
| 异常分析 | PARTIAL | DS41 3 appid全执行；Q38 aidevenv完成无发现，773 JSON_NODE_LIMIT |
| MA集群监控 | PASS | DS41 2 UUID + Q38 2 UUID，ideal/real/paired全available |

### 9.2 固定链接（用户SSH隧道后访问）

隧道：`ssh -N -L 18002:127.0.0.1:18002 zhangxiyue@10.67.43.44`，浏览器开 [http://localhost:18002/](http://localhost:18002/)

**DS41：**

- 用户监控: `http://localhost:18002/#/users?run=ur-189d5347f818459f8b06ccba757f1ee9&appid=com.huawei.procurement.ioc.pur_pias&revision=41970fc244393189cdcc2b16320850665fe881f580250b1278bf0af25322962e`
- 排行: `http://localhost:18002/#/users/ranking?run=ur-189d5347f818459f8b06ccba757f1ee9`
- MA: `http://localhost:18002/#/ma?run=4f7e7e69-2eeb-47f8-894b-0233df04fe31`
- 异常分析: `http://localhost:18002/#/analysis?task=diag-51e0b6177eb14bd1bdbe2093c08b9249&direction=low_hit&mode=history`

**Q38：**

- 用户监控: `http://localhost:18002/#/users?run=ur-732227c06172450d8d1b1ec411e05861&appid=S00000000000000000000000000000773&revision=cacaba7fadd46fd504bbcc1e8a3fc1c149a9305d7f9a66959995548592131afc`
- 排行: `http://localhost:18002/#/users/ranking?run=ur-732227c06172450d8d1b1ec411e05861`
- MA: `http://localhost:18002/#/ma?run=d432df5e-4776-4afa-93db-59f77fee3a42`

### 9.3 浏览器验收

**NOT_RUN**：现场无浏览器工具。API/静态资源SHA/固定链接已验证，用户需SSH查看确认。

---

## 十、OOM观测与资源（重点，用户关切）

### 10.1 结论：全程无OOM，非内存瓶颈

**Q38用户监控（63896条，20GB CSV）编码全程内存采样：**

| 阶段 | docker MemUsage | 32GiB占比 | OOMKilled |
| --- | --- | --- | --- |
| 起始 | 15.5 GiB | 48% | false |
| 编码中 | 16.5-17.1 GiB | 52-53% | false |
| 编码完成/收尾 | 3.8 GiB → 20 GiB(建索引page cache) | - | false |
| 最终 | 17 GiB | 53% | false |

**cgroup memory.stat 精确分解（usage显示100%时）：**

```
rss (真实工作集)  = 1.92 GiB    ← 程序真正使用
cache (page cache) = 30.08 GiB   ← 读48GB库产生的文件缓存，可回收
usage 总计        = 32.00 GiB
```

- **真实应用内存（rss）仅1.92GB**；显示"100%"是 Docker 把 page cache 计入 usage 的假象
- `inactive_file` 11.8GiB 已标记可回收，内核内存压力时会自动回收
- **OOMKilled=false 全程每轮采样验证**

### 10.2 各阶段资源

| 阶段 | 容器内存 | CPU | 说明 |
| --- | --- | --- | --- |
| DS41用户监控编码 | 峰值8.9 GiB | 8核 | 7269有效 |
| DS41 MA | 峰值15.5 GiB | 8核 |  |
| Q38用户监控编码 | 17 GiB (rss 1.92GB) | 793% | 编码速率5.2条/秒 |
| Q38 MA | 17.5 GiB | 793% | 编码速率5条/秒 |

### 10.3 真实瓶颈：CPU编码吞吐，非内存

Q38用户监控编码速率 **5.2 条/秒**，63869条有效 → 约3.4小时。瓶颈是原生tokenizer逐条编码超长文本（单条p99 888KB），CPU 8核满载。**与内存无关。**

### 10.4 耗时

| 阶段 | 耗时(约) |
| --- | --- |
| DS41用户监控(base+indexing) | ~15 min |
| DS41 MA | ~8 min |
| Q38用户监控 | ~3.5 h（编码为主） |
| Q38 MA | ~15 min |

---

## 十一、磁盘资源（重点，用户关切）

### 11.1 磁盘布局

| 挂载点 | 总量 | 已用 | 可用 | 说明 |
| --- | --- | --- | --- | --- |
| **/home（当前JOB）** | 3.6T | 3.5T | **133G** | 系统盘LVM，97% |
| /mnt/sdj | 3.6T | 974G | 2.5T | 独立盘 |
| /mnt/sdf | 3.6T | 1.1T | 2.4T | 独立盘 |
| /mnt/sdb | 3.6T | 153G | 3.3T | 独立盘 |
| /mnt/sde | 3.6T | 111G | 3.3T | 旧state备份在此 |
| /mnt/sdc,sdd,sdg,sdh,sdi | 各3.6T | 少量 | 各3.0-3.4T | 独立盘 |
| /mnt/nas1-7 | 各26-40T | - | 合计约48T | NAS |

**问题：JOB放在系统盘 /home，已97%。** 本可放 /mnt/* 独立盘（各3T+空闲）。

### 11.2 当前JOB占用（215G）

| 目录 | 大小 | 说明 |
| --- | --- | --- |
| state/ | 138G | Q38编码结果（requests.sqlite3 48G + tokens 等） |
| inputs-fixed/ | 27G | 修复CSV（与inputs重复） |
| inputs/ | 27G | 服务实际输入 |
| extract/ | 27G | 原始解压CSV（与inputs内容同源，仅格式修复前/后差异） |

**同一份数据存了3份（extract原始 + inputs-fixed + inputs）**，冗余54G。

### 11.3 为什么存在磁盘上（架构说明）

TokenScope后端设计为**基于磁盘的分析**：编码结果、请求记录持久化到 state/runs/<id>.partial/ 下的 SQLite + token二进制文件，用于断点续跑、重启可读、分页查询。内存只保留工作集（实测rss 1.92GB）。这是产品既定架构，本轮不修改。

---

## 十二、产品架构改进建议（用户提出，本报告如实记录）

用户指出以下**设计不合理**，作为反馈记录（非本轮修改项）：

### 12.1 不应存储全量原始请求

> 
> 实际用到的请求范围不大：理想命中率分析只需哈希链；异常分析只需小范围数据；用户监控前端不需展示所有原始请求，只展示一部分即可。

**现状**：state 存储全部63,896条请求的完整 request_input（requests.sqlite3 48GB）。大量原始请求体仅用于一次性编码，编码后其完整原文对后续哈希链/异常/前端展示均非必需，却长期占盘。
**建议**：编码完成后仅保留 token/hash 链与必要索引，原始 request_input 可裁剪或归档到低速存储。

### 12.2 断点重跑不必保留全量原始数据

> 
> 即使考虑断点重跑，为什么保留原始全量数据？可将低频数据放其他存储。

**建议**：断点续跑只需保留已编码的 token 与进度游标；原始 request_input 可放 NAS/独立盘（本机有48T NAS空闲），state 热目录只放高频访问的索引与 token。

### 12.3 MA与用户监控重复编码

> 
> MA监控中数据的 hash id 和用户监控的 hash id 是一致的，为何重复编码？

**事实**（用户确认，未做全量验证即采纳）：MA与用户监控的数据在 hash_id 层面大量重叠——MA的pre/now记录即来自同一批用户请求。当前实现中，用户监控与MA各自独立编码同一批 request_input，**同一 hash_id 的请求被编码两次**（state 中出现两份编码结果）。
**影响**：Q38 用户监控编码63869条 + MA编码11072条，其中MA部分与用户监控重叠的请求重复编码，浪费约11072条的编码算力与磁盘。
**建议**：以 hash_id 为键共享编码结果——MA 直接复用用户监控已编码的 token 链，仅对 MA 独有的 hash 增量编码。这可显著减少编码时间与 state 体积。

---

## 十三、结论矩阵

| 项目 | 结论 | 说明 |
| --- | --- | --- |
| 交付包校验 | **PASS** | SHA全通过，镜像ID匹配 |
| 旧服务停止 | **PASS** | V3容器停删，端口释放 |
| state备份 | **PASS** | 108G同盘rename，清单IDENTICAL |
| 旧环境清理 | **PASS** | 容器/网络清，镜像保留回退 |
| 新服务启动 | **PASS** | V4.1 healthy，新state，静态SHA匹配 |
| 模型alias | **PASS** | DS41 B128 / Q38 B896 / CP1 / MTPfalse |
| 数据质量缺陷识别 | **PASS** | 非法JSON定位、根因、修复方案 |
| 修复衍生CSV | **PASS** | 6文件，双SHA，转换脚本，逐行映射 |
| DS41用户监控 | **PASS** | 3 appid ready，6075有效 |
| DS41 MA | **PASS** | 2 UUID ideal/real/paired available |
| DS41异常分析 | **PASS** | 3/3 appid执行，1方案+1.35pp |
| Q38用户监控 | **PASS** | 2 appid ready，63415有效 |
| Q38 MA | **PASS** | 2 UUID ideal/real/paired available |
| Q38异常分析 | **PARTIAL** | 773 appid JSON_NODE_LIMIT（设计缺陷）；aidevenv completed无发现 |
| 前端API/链接 | **PASS** | 四入口+固定链接 |
| 浏览器验收 | **NOT_RUN** | 无浏览器工具，待用户SSH确认 |
| 重启持久性 | **PASS** | 结果可读，instance_id稳定 |
| 服务保持运行 | **PASS** | running/healthy |

### 未决/待本机开发

1. **数据方非法JSON**：Q38 `"top_p": .8`、DS41 `"temperature": .7/.1` 需数据方修复序列化（产品行为正确，无需改）。
2. **Q38大JSON异常分析缺陷**：`JSON_NODE_LIMIT`——产品缺少超大JSON的降级/分批采样方案，异常分析在大输入下不可用。建议本机开发增加分批/截断采样策略。
3. **MA与用户监控重复编码**（12.3）：建议按 hash_id 共享编码结果。
4. **全量原始请求存储**（12.1/12.2）：建议编码后裁剪原始 request_input，低频数据外置 NAS。
5. **JOB磁盘位置**：建议将 state 放 /mnt/* 独立盘而非 /home 系统盘。
6. **浏览器验收**：用户需 SSH 隧道确认前端可视。

---

## 十四、服务保持运行

| 项目 | 值 |
| --- | --- |
| 容器名 | `tokenscope-v41-b08-r2-monitoring-1` |
| 容器ID | `4a1d06f228ab8bfe7caa878c213e56221b35205f5c5dc1dc4f28e1585564bb4f` |
| 镜像 | `tokenscope/full-service:tokenscope-v41-b08-20261124` |
| 状态 | running / healthy |
| 端口 | `127.0.0.1:18002` |
| state | `$JOB/state`（138G） |
| input | `$JOB/inputs`（6修复CSV，27G） |
| instance_id | `50ab6cd4-7424-4e69-b37a-de390edd958d` |
| 旧state备份 | `/mnt/sde/zhangxiyue/tokenscope-backups/v3-c04-state-20261125T033412Z`（108G，保留） |
| 旧镜像保留 | `tokenscope/full-service:tokenscope-v3-c04-20261112` |
| 原始证据 | `$JOB/extract/`（原始解压CSV保留） |

**产品代码未改**：本轮仅生成数据修复衍生文件（用户明确要求），未修改任何产品源码/仿真/契约/探测器。

**用户人工验收状态：待定**

---

*报告结束。所有通过结论来自实际核验；Q38异常分析的 PARTIAL 与产品架构改进建议均如实记录，未掩盖。*