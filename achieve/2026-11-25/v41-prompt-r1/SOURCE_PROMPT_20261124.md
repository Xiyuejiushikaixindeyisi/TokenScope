# TokenScope V4.1 B08 华为原生编码与完整业务链验收

你负责华为实验机上的 TokenScope V4.1 隔离验收。先完整阅读本文件，再执行。项目现场根目录通常为 `/home/aarc/zhangxiyue/TokenScope`，交付目录名为 `tokenscope-v41-b08-20261124`；请以实际找到的交付文件路径为准，不在旧 V2/V3 目录执行新命令。

## 1. 授权与目标

用户已授权本次端到端验证、打包和 prompt 准备；本次现场任务是**新隔离 state 中的真实数据离线验收**，不是切换正式展示服务。保护现有容器、用户监控、搜索、MA、异常成果和全部旧 state；不停止、重启或改挂正式服务，不覆盖旧包。不把历史“新版本停旧服务”规则扩大成此次正式服务停机许可。若发现属于本次 JOB 的失败候选，先正常停止它，再以新空 state 重试，不能重复启动同一候选。

采用交付的 V4.1 镜像及原生模型编码，检查用户监控→搜索/分布→MA→低命中小样本方案与收益链。当前重点是已提供真实数据的 Qwen3.8 与 DeepSeek V4.1；其余模型仅在已有相应真实数据、身份明确时验证，不生成合成数据补数量。Token 异常新执行继续休眠，不启动 V5 或扩大探测器开发。

**本轮不修改产品代码、接口、前端、仿真算法或导入规则。** 发现问题先复现、定位、保存证据，交回本机开发修复。可以修正本 JOB 中的命令、路径和验收脚本，并把原命令、错误、修改和复测写入唯一回传文档；不可把这种修正冒称产品修复。不要调用任何真实模型推理接口。

最终只回传 **`HUAWEI_V41_B08_ACCEPTANCE_REPORT.md` 一份 Markdown**。关键源码、脚本、参数、原始字段、复现与测试证据必须嵌入正文；不能用“见现场某 JSON/日志/附件”替代，也不额外回传压缩包。现场中间文件留在本 JOB，供后续复核。

## 2. 固定版本与边界

- 发布：`tokenscope-v41-b08-20261124`。
- 源码本地备份 commit：`370eb67565ba496acaa24f0f9e84a56cfaa8d342`；不是 GitHub main，也不需要 git pull。源自 main `5f9d4f3` 加固定 V4.1 候选。
- 镜像：`tokenscope/full-service:tokenscope-v41-b08-20261124`。
- 镜像 ID：`sha256:a255356ebaa8cab8595e9d2e0ceef81dadb5fc0bc4e0fdde4da9eb54d396a18f`。
- B07 335 文件交接清单 SHA256：`90639bfd92b28cafc8d6c534b12459f1180e99ab0e47cd9f509e87fa0ebb469e`。
- 文件校验以交付目录 `SHA256SUMS` 和 `release-manifest.json` 为准；`candidate.json` 固定源码、锁、模型资产和前端资源。后端/viewer 的旧版本字符串不能单独用来判断版本。

新 state 默认 CP=1、MTP=false：GLM5.2/GLM5.3/DS41 B128，Qwen3.6 B1536，旧 DeepSeek V4 B4096，GLM5.3Flash B640，Qwen3.8/FlashNext B896。旧 state 和历史快照不会自动迁移。

用户已通过部署日志确认 **Qwen3.8-27B B896**；不要再要求 B128 对照、不要将“重新证明896”设为关卡。B896 已确认不等于完整编码和缓存恢复机制已验证。MTP 关闭与 thinking 关闭无关：记录原生模板实际 thinking/effort，不擅自将请求设成非思考模式。GLM5.3 模板不支持关闭 thinking；DS41 使用其原生数字 effort 适配；新模型 τ 未配置时 TTFT 应显示不可计算，不借用旧模型参数。

本机已完成八模型真实 worker/API 和浏览器合成验收；不能因此签署华为真实数据通过。本轮是 CPU 离线回放，不依赖 V100 GPU，也不能声称复现了 NPU/vLLM-Ascend 的真实状态恢复或吞吐。

## 3. 目录、校验、环境与旧服务保护

下列为 Bash 命令。先进入实际收到的完整交付目录，再执行；不要把说明中的路径占位符原样粘贴。路径包含空格时保持引号。

```bash
set -euo pipefail
export RELEASE_DIR="$(pwd -P)"
test "$(basename "$RELEASE_DIR")" = tokenscope-v41-b08-20261124
test -f "$RELEASE_DIR/HUAWEI_AGENT_PROMPT.md"
test -f "$RELEASE_DIR/SHA256SUMS"
sha256sum -c "$RELEASE_DIR/SHA256SUMS"

export PROJECT_ROOT=/home/aarc/zhangxiyue/TokenScope
test -d "$PROJECT_ROOT"
export JOB="$PROJECT_ROOT/artifacts/agent_runs/v41-b08-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p "$JOB"/inputs "$JOB"/state "$JOB"/tools "$JOB"/evidence
printf '%s\n' "$JOB" | tee "$JOB/JOB_PATH.txt"
date -u > "$JOB/evidence/started.txt"
id > "$JOB/evidence/id.txt"
uname -a > "$JOB/evidence/kernel.txt"
uname -m > "$JOB/evidence/arch.txt"
free -h > "$JOB/evidence/memory.txt"
df -h "$JOB" > "$JOB/evidence/disk.txt"
docker version > "$JOB/evidence/docker-version.txt"
docker compose version > "$JOB/evidence/compose-version.txt"
docker ps --no-trunc > "$JOB/evidence/services-before.txt"
ss -lntp > "$JOB/evidence/ports-before.txt"
```

通过工具确认本人真实 session ID，无法取得写“未知”，不要用本机作者 ID、PID 或 service_instance_id 代替。核实 Docker endpoint 是本机；记录现有 TokenScope 容器 ID、image ID、StartedAt、RestartCount、health、Mounts（避免导出凭据）。之后不对这些容器执行 exec/stop/restart。

历史环境报告为 CentOS7/x86_64、Docker26.1.4、Compose2.27.1，宿主约376GiB、GPU32GB/卡；与容器32GiB上限是不同层次，全部重新核实。旧 GPU 驱动不匹配不阻断 CPU 验收，不为本任务修改驱动或系统 Python。

核验归档成员没有绝对路径、`..`、链接和重复路径后，在 JOB 解压代码；镜像只 load，不联网 pull/build：

```bash
tar -tzf "$RELEASE_DIR/tokenscope-v41-b08-20261124-code.tar.gz" > "$JOB/evidence/archive-members.txt"
# 由 agent 检查上述清单及 tar 类型，确认安全后执行：
tar -xzf "$RELEASE_DIR/tokenscope-v41-b08-20261124-code.tar.gz" -C "$JOB"
gzip -dc "$RELEASE_DIR/tokenscope-v41-b08-20261124-image.tar.gz" | docker load | tee "$JOB/evidence/image-load.txt"
export IMAGE=tokenscope/full-service:tokenscope-v41-b08-20261124
test "$(docker image inspect --format '{{.Id}}' "$IMAGE")" = sha256:a255356ebaa8cab8595e9d2e0ceef81dadb5fc0bc4e0fdde4da9eb54d396a18f
docker image inspect --format '{{json .Config.Labels}}' "$IMAGE" > "$JOB/evidence/image-labels.json"
```

## 4. 先查数据量级与预算，再决定覆盖范围

优先只读查既有探索 JOB 和解压文件，不重复解压大文件：

- Q38 旧探索 JOB：`/home/aarc/zhangxiyue/TokenScope/artifacts/agent_runs/qwen38-proxy-20261124T073343Z-112909`。原包名 `Qwen-V3.8-27B-Core-200K-11.23.rar` 与 `Qwen-V3.8-27B-Core-200K-11.23-MA.rar`。报告只给 CSV 摘要前缀，不能当完整校验；自行读取实际完整 SHA256。原用户 CSV 约20.58GB，MA约3.51GB。
- DS41 解压文件：`/home/aarc/zhangxiyue/10.20_Trace_extract/DeepSeek-V4.1-Flash-1017-Core-200K-11.23-extracted-20261123T091721Z-164207/input.csv`；原 CSV SHA256 `4f4c529d60541a4e3e0cf826c66c252a99a5deb6ca7cbeb3fc4657020b7aa1ad`。旧 JOB `.../artifacts/agent_runs/ds41-explore-20261123T091721Z-164207`。

这些是定位线索，文件不存在时只在用户工作目录和已知数据目录定向查找；不扫描整机，不下载业务数据。只用正式镜像资产，禁止沿用旧代理 tokenizer 或伪造控制 token。

先用 CSV 流式解析统计：真实逻辑记录数、字节数、appid/模型/UUID、时间范围、缺失/重复/JSON非法/模板不支持、request_input 字节分位和最大值。设置 field_size_limit，不用物理行数代替请求数，不将20GB文件整体载入内存。若旧索引/分片可复用，先核源SHA和行键，避免重复全量扫描；统计缺失必须披露。

必须明确：Q38用户约63,894条、主要appid63,890；旧“665条”只是16,259条候选窗口中的预算截断部分，并未覆盖整个30分钟。旧MA11,072条中成功10,977、失败95；失败不能丢掉分母。旧代理合计915,095,017个输入Token、2CPU/6GiB约4,894秒只是特定阶段证据，不保证新原生模板耗时。先对合法真实小样本计时/测RSS，再估算用户/MA与异常三类开销、state/分片磁盘放大。记录采集/编码/回放/建视图/诊断阶段分别的耗时与累计值。

默认顺序运行，2CPU、6GiB容器起步。先完成小规模完整链，若预算和数据质量足够再扩固定 MA pre/now 两小时范围。不要自动把用户6万条全量重算当最低通过要求。覆盖不足写 PARTIAL 和实际数量；若需要超出资源/运行窗口，先向用户提供具体预算，不默默提高并行度或耗尽磁盘。超时/资源停止不等于已完成；不得删除原始失败证据或压低验收标准。

## 5. 非法 JSON 与输入准备

用户已排除本轮产品导入改动。Q38报告说所有行 `top_p: .8` 非标准；DS41有2,883行 `temperature: .1`。先用未经修改的代表行走产品校验并记录明确拒收原因。不要把非法JSON计为有效无收益，也不要偷偷正则替换后声称产品可直接处理。

如现场**已有**经过核验的修复衍生 CSV，可用于后续原生链：记录原始/衍生完整 SHA、实际转换脚本和规则、改变的字段/行数、原字符串未被误改的检查及源行映射。不能仅凭旧报告“内存修复”推定已有合法衍生文件。如果只有非法原始数据，本轮记录 DATA_BLOCKED；可继续合法的 DS41 子集，不能临时扩展产品或伪造合法数据补通过。新增数据修复方案交用户/数据方决定。

把经过批准的真实原文选取结果放 `$JOB/inputs`。允许按确定行键/时间窗复制原行组成小样本、MA pre/now输入；不改 request_input、模型名、时间、Token上报值。记录每个新CSV的SHA与原文件行键映射。不要使用symlink绕过受控输入目录。用户CSV和MA CSV表头不同；以 `$JOB/TokenScope/src/tokenscope/ingestion/csv_reader.py` 与 `monitoring/ma/ingest.py` 核对，不互相套表头。

Q38优先appid `S00000000000000000000000000000773`；DS41为 `com.huawei.gtsdata.datalinkpro`、`com.huawei.procurement.ioc.pur_pias`。样本按时间/原始行号确定，不能按收益挑选。先32–64条校准资源，正式有界用户样本优先使用旧665条的精确源键（若能复核），否则记录新的连续范围、实际首尾时间与预算；DS41每组初始上限128条/32MiB原文/4M输入Token。低命中诊断由产品自己的有界采样执行，不能将父来源N充作真正评估N。

## 6. 启动隔离候选（不绑定宿主端口）

```bash
export CANDIDATE_CONTAINER="tokenscope-v41-b08-$(date -u +%Y%m%dT%H%M%SZ)-$$"
printf '%s\n' "$CANDIDATE_CONTAINER" > "$JOB/CANDIDATE_CONTAINER.txt"
docker run -d --name "$CANDIDATE_CONTAINER" --pull=never --network=none \
  --user "$(id -u):$(id -g)" --read-only --cpus=2 --memory=6g --memory-swap=6g \
  --pids-limit=256 --init --cap-drop=ALL --security-opt=no-new-privileges \
  --tmpfs /tmp:rw,size=536870912,mode=1777 \
  -e RAYON_NUM_THREADS=2 -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
  --mount "type=bind,src=$JOB/inputs,dst=/inputs,readonly" \
  --mount "type=bind,src=$JOB/state,dst=/state" \
  --mount "type=bind,src=$JOB/tools,dst=/job/tools,readonly" \
  --mount "type=bind,src=$JOB/evidence,dst=/job/evidence" \
  "$IMAGE" --input-root /inputs --state-root /state --asset-root /app --cpu-budget 2 \
  serve --host 127.0.0.1 --port 8000 --viewer-root /app/apps/viewer/dist
docker logs "$CANDIDATE_CONTAINER" > "$JOB/evidence/startup.log" 2>&1
docker exec "$CANDIDATE_CONTAINER" python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8000/healthz").read().decode())'
```

服务需要短暂启动等待，若第一次连接拒绝，先看容器状态和日志，有限重试，不把连接拒绝改成成功。无宿主端口是此次保护正式服务的设计。用 `docker exec` 访问候选内部 HTTP；不要把旧宿主18002页面当新版。正式页面/远程展示如需切换，另向用户说明范围后获得授权；本轮不能宣称已经完成新版现场浏览器视觉验收。

在 `$JOB/tools/api.py` 保存以下标准库客户端，实际脚本也嵌入报告；它只访问候选内部 localhost。输出重定向到 JOB/evidence，每次显式写操作保存请求体与回执，不反复提交“重试新任务”。

```python
import json, sys, urllib.request
BASE = 'http://127.0.0.1:8000'
def api(method, path, body=None):
    with urllib.request.urlopen(BASE + '/diagnostics/v3/capabilities', timeout=30) as r:
        instance = json.load(r)['service_instance_id']
    request = urllib.request.Request(BASE + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={'Content-Type':'application/json',
                 'X-TokenScope-Instance-Id':instance,
                 'X-TokenScope-Service-Instance':instance})
    with urllib.request.urlopen(request, timeout=60) as r:
        return json.load(r)
if __name__ == '__main__':
    print(json.dumps(api(sys.argv[1], sys.argv[2],
        json.loads(sys.argv[3]) if len(sys.argv)>3 else None), ensure_ascii=False, indent=2))
```

```bash
docker exec "$CANDIDATE_CONTAINER" python /job/tools/api.py GET /diagnostics/v3/capabilities > "$JOB/evidence/capabilities.json"
docker exec "$CANDIDATE_CONTAINER" python /job/tools/api.py GET /version > "$JOB/evidence/version.json"
docker exec "$CANDIDATE_CONTAINER" python /job/tools/api.py GET /monitoring/models/Qwen3.8-27B/settings > "$JOB/evidence/q38-settings-before.json"
```

Q38原始服务别名 `Qwen-V3.8-27B-Core-200K` 不在缺省alias中。仅在本次新state，用既有API加入精确alias；不要改CSV或用旧Qwen3.6代理：

```bash
docker exec -i "$CANDIDATE_CONTAINER" python - <<'PY'
import sys,json
sys.path.insert(0,'/job/tools')
from api import api
path='/monitoring/models/Qwen3.8-27B/settings'
before=api('GET',path)['settings']
aliases=list(before['model_aliases'])
alias='Qwen-V3.8-27B-Core-200K'
if alias not in aliases:
    aliases.append(alias)
    after=api('PUT',path,{'expected_revision':str(before['revision']),
                        'changes':{'model_aliases':aliases}})
else:
    after=api('GET',path)
assert after['settings']['block_size']=='896'
assert after['settings']['mtp'] is False
print(json.dumps({'before':before,'after':after},ensure_ascii=False,indent=2))
PY
```

将输出保存到 evidence。其余参数不要改；查八模型设置记录，核对ready/资产身份。资产缺失、模板模式不支持要如实记录，不回退到别的模型。

## 7. 用户→MA→低命中完整链

下面请求体示例的 file_ref 必须替换成 **第5节实际准备并核验的文件名**；不是要求生成这些名称的假数据。submissions_key保持本JOB稳定唯一，重试用原key与原body。异步回执必须轮询到终态，HTTP202不算完成。

1. 用户运行：POST `/monitoring/user-v2/runs`。

```json
{"submission_key":"v41-b08-q38-user-01","file_ref":"q38-native-user.csv","common_name":"Qwen-V3.8-27B-Core-200K","model_id":"Qwen3.8-27B"}
```

按回执 `user_run_id` GET `/monitoring/user-v2/runs/{id}`；accepted/base_pending/indexing持续轮询，ready成功，empty/failed/interrupted分别记录原因。保存 `base_run_id`、`index_revision`。GET `/monitoring/user-v2/runs/{id}/rankings`，以及 `/analysis-runs/{base_run_id}/view-snapshot?appid={URL编码后的appid}`。DS41同理，model_id=`DeepSeek-V4.1-Flash`，common_name=`DeepSeek-V4.1-Flash-1017-Core-200K`。

逐组核对N、ΣP/ΣH/ΣC、P=H+C、0≤H≤P、B/CP/MTP、原生资产/encoder身份、实际首尾时间。完整列出原始/模板输入/重算三个直方图的各档计数（可用紧凑表，含零档或明确零档约定），验证总数，不只截图几个高峰。搜索/排序以已完成来源验证，不把V5“跨全部服务排行”需求当本版本缺陷。

2. MA运行：确认CSV列齐全，按同一UUID和时间过滤 pre `[02:00,03:00)`、now `[03:00,04:00)` UTC；原数据窗口为2026-11-23，仅在实际时间核验符合时使用。保留原行，pre只预热、now计算。

```json
{"submission_key":"v41-b08-q38-ma-01","pre_file_ref":"q38-native-pre.csv","now_file_ref":"q38-native-now.csv","model_standard_name":"Qwen-V3.8-27B-Core-200K","model_id":"Qwen3.8-27B","pre_start":"2026-11-23T02:00:00Z","now_start":"2026-11-23T03:00:00Z","now_end":"2026-11-23T04:00:00Z"}
```

POST `/monitoring/ma/runs`，按ma_run_id轮询 GET `/monitoring/ma/runs/{id}` 到completed；GET `/monitoring/ma/runs/{id}/instances/{URL编码的完整UUID}`。原报告UUID只有前缀90d6113b、a6d70814，必须从实际数据取完整值。记录每UUID pre/now accepted/rejected/failed数、warmup状态、Σ原生P/H/C、Σreported_prompt/cached、上报异常。**只做now对now、full对full的同集合比较**；缺失/失败集合分别列明，不能沿用旧报告6.3把now代理值与full上报值相减。

3. 低命中：只对上面明确列出的appid逐组运行，新用户运行ready后调用正常V3接口：

```json
{"submission_key":"v41-b08-q38-prep-01","source":{"source_kind":"user_v2","user_run_id":"从回执取得","appid":"S00000000000000000000000000000773","expected_index_revision":"从ready回执取得"}}
```

POST `/diagnostics/v3/source-preparations`；GET `/diagnostics/v3/source-preparations/{preparation_id}` 等completed；POST `/diagnostics/v3/tasks` body `{"submission_key":"v41-b08-q38-diag-01","preparation_id":"实际ID"}`；GET `/diagnostics/v3/tasks/{task_id}` 到终态，再 GET `/diagnostics/v3/tasks/{task_id}/report`。DS41两组分别用各自来源/任务key，不能跨appid混算。

每条建议记录 finding/recipe/方案ID、JSON pointer/范围、原文最小片段、具体修改后片段、业务语义风险、评估实际N、父来源N、before/after P/H/C、命中率百分点变化、减少的重算Token、实际coverage、状态与stopped原因。多条同名L1可能对应不同模板/样本/位置；**独立单项收益不能相加**，没有组合实算就不报组合收益。无建议或收益0也可是真实结果，不为通过制造clock或强制修改。

任务返回stopped/failed/unsupported时保存完整结构化reason与stderr，分别解释数据/预算/兼容/执行问题；不要只说“完成分析”。记录读页面所需report字段是否齐全、来源与任务ID一致。原V2四入口/L4/L5由本机浏览器验证保留，现场此次没有新版页面访问时明确NOT_RUN。

## 8. 对旧报告的专项勘误与补证

- Q36/Q38固定基础词表ID/merges一致，主要差异模板及额外special tokens。reported prompt长度不相等不能证明Token ID整体偏移，更不能直接解释理想命中差距。使用原生模板后，给同请求实际token数/模式/模板摘要对照，不盲信上报cached。
- 旧665条不代表完整30分钟；补实际源键/首尾时间和覆盖率。
- 对旧MA“扩大历史后累计H反而小于旧小样本H”，只读已有脚本、索引、分片与结果，核请求集合、排序、appid/UUID命名空间、编码身份、ledger是否重置/覆盖。若旧请求真为新请求的同编码同顺序子集，无容量ledger不应因增加历史而减少同一请求命中。给证据，不从两个汇总值直接判仿真器bug。需要复算时仅用已存token分片做最小可复现子集，不重跑旧全量代理编码。
- Q38 B896已确认，本轮不做B128对照。DS41旧探索包含披露的伪造控制token，不能把旧92%样本结果当新版真值；用本次原生身份和同样本解释差异。

## 9. 恢复读取、保护检查与唯一回传文档

候选任务全部终态后，可对**本次候选容器**执行一次restart，验证相同run/report/指标仍能只读读取，不重新POST分析；若任务仍运行，不restart制造中断。核对 GET 不新增分析任务。记录资源峰值、OOMKilled、exitCode、磁盘增量；docker stats为采样值时不得称严格峰值，可补cgroup memory.peak或v1 max_usage_in_bytes（实际支持项为准）。

```bash
docker inspect "$CANDIDATE_CONTAINER" > "$JOB/evidence/candidate-inspect.json"
docker stats --no-stream "$CANDIDATE_CONTAINER" > "$JOB/evidence/stats.txt"
# 完成必要恢复验证后，只停止本次候选；保留容器/state/证据。
docker stop --time 30 "$CANDIDATE_CONTAINER"
docker ps --no-trunc > "$JOB/evidence/services-after.txt"
ss -lntp > "$JOB/evidence/ports-after.txt"
```

复核原正式容器ID/StartedAt/RestartCount/挂载/健康保持。禁止down -v、全局prune、删除旧state或对旧DB执行迁移。本次回退就是停止隔离候选，旧正式服务持续可用。

唯一 Markdown 至少包含：结论矩阵(PASS/PARTIAL/FAIL/DATA_BLOCKED/NOT_RUN)、版本与全部身份、环境与资源预算、输入原始/衍生SHA及质量、实际范围和完整分布、用户与MA同集合对照、每组异常方案/样本收益、旧报告勘误、问题复现及验收脚本修改/前后测试、关键源码与HTTP原始字段、保护和回退、未决项。代码/字段可以裁剪到复现所需，但不能只留路径或省略决定结论的字段。现场真实业务收益最终仍由用户确认，不代用户签字。
