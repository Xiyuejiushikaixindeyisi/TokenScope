
# P3-3 回传报告｜DeepSeek-V4-Flash 独占旧MA 历史请求黑盒重放（一轮，提前停止）

> 
> 运行目录 `artifacts/maas_pilot/p3-3-20261115T113800Z/`（执行机 devserver-bms-2bd54a17-5，生成与执行同机）。
> 本报告自包含：脚本全文、SHA、关键原证据均嵌正文；源请求正文与凭据未嵌入、未落盘。
> 状态：**提前停止（c2 保护规则触发）**。发出 154/2,911，未进入 measurement 阶段。按规格§5.3未重启、未重置t0、未发第二次。

---

## 1. 一页结论

| 项 | 结果 |
| --- | --- |
| 执行进度 | t0=2026-11-15T11:57:46.697Z（北京 19:57:46）。**warmup 前 354.8 秒**（占 2 小时发送窗口 4.9%）后触发 c2 停止规则；在途请求全部自然排空（11 条在途 → 0，0 条取消）；进程 t0+470.8s 正常退出 |
| 发出 / 计划 | **154 / 2,911**（5.3%）；每 record_id 至多一次已核验（唯一、计划序号连续 0–153） |
| 终态 | completed **134**（87.0%）、http_error **20**（全部 HTTP 400、无错误正文）、其余终态 0 |
| 接口缓存复用 | **观察到**。有效配对 134/134（100%）：Σcached/Σprompt = **57.2%**（A 59.3%、B 52.0%）；66/134 条 cached_tokens>0；单条最大 90,112/93,821=**96.0%** |
| 客户端TTFT（首生成增量） | P50 **3.73s** / P90 **32.8s** / P99 **42.7s** / max 45.1s（n=134）；A P50 15.0s、B P50 2.4s |
| 服务端原值 | usage.ttft P50 3457 / P90 32568 / P99 42463 / max 44866；usage.tpot P50 38.5 / P90 364.4——**接口上报原值，单位未在文档写明，不换算** |
| 输出负担 | completion_tokens 中位 124 / max 11,164；finish: stop 75 / **tool_calls 59**（计模型请求完成，未执行任何工具）；length 0；empty_output 0 |
| 20 个 400 | 全部 src_model=128K 别名、请求体 257,633–471,821 字节、首字节 1.8–27.8s 后返回 400 且**响应体为空**；均带 X-Ma-Request-Id（已到达 MA 层）。完成侧最大 prompt_tokens=97,688 → 与"prompt 超部署上下文上限（量级 ~128K token）"假设一致（**待验证**，400 无 usage 无法确证） |
| 两个执行事实（必须知晓） | ① 停止由 c2 触发，但客户端 c2 滑窗实现有缺陷：只追加失败、从不追加完成，"最近20个**终态**中失败≥5"退化为"第20个**失败**出现才停"→ 实际停止（第154个终态）**晚于**规格语义；用同一终态序列离线复算，**按规格应在第 20 个终态即停止**（前20个终态中已有5个失败：第1、2、3、8、10个终态）。即：本数据下无论实现正确与否都会早停，正确实现停得更早；本报告所有已发数据仍有效（一次性、按序、有终态）。② 详见§7/§8 |
| 未证明的事 | 无容量结论、无对比收益、无 measurement 阶段数据；不能外推 MaaS 整体承载 |

---

## 2. 实验身份与边界

| 项 | 值 |
| --- | --- |
| session | ae3f7d17-f069-4bfc-aaab-d764d1b48187（Claude Code；无现场 AGENTS.md，2026-11-15 检查） |
| 执行主机 | devserver-bms-2bd54a17-5（aarch64 Linux hce2，UTC 钟；os.cpu_count()=192，客户端单线程 asyncio） |
| 项目根 | /mnt/esfs/zhangxiyue/DSK_11.15 |
| 运行起止 | t0=2026-11-15T11:57:46.697Z（北京 19:57:46+08:00）；结束 2026-11-15T12:05:37.541Z（北京 20:05:37）；t0 单调钟锚点 run_start.json |
| 目标 URL | `[http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions](http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions)`（P3-2 探查过的同一独占 MA 入口；唯一调用入口，未扫其他接口） |
| 鉴权 | Bearer key 仅经环境变量 `AIGW_API_KEY` 在 execve 时注入；脚本/日志/报告零凭据（grep 复核）；key 为现场已批准的同网关密钥（P3-2 已验证可用） |
| MA 前提 | 用户确认：按现网 `DeepSeek-V4-Flash-0731` 方案部署的独占 MA、未优化旧部署；接口 model 值 `DeepSeek-V4-Flash`；后台落点/缓存配置不可读，记未知 |
| 响应身份 | 154/154 已发请求全部取得 `X-Ma-Request-Id`（含 20 个 400）；完成请求 `X-Modelarts-Instance-Group-Id` 均 `cdffa000-828f-4092-b0ae-14221bfacd4d`（P3-2 一致）；system_fingerprint `vllm-0.23.0-tp8-ep-7c874ed7` |
| 保护配置（非SLO） | 连接 15s / 首生成 180s / 读空闲 120s / 绝对总时限 1800s；在途上限 64（实际峰值 33）；落后计划>5s 停；无重试；[DONE] 即协议终态。运行中未放宽任何值 |
| 停止触发 | c2（连续/集中失败）t0+354.786s；证据 record `p3-1-5600c009ee10505d-L1809`（第 20 个失败）。c1/c3/c4/c5/c6 均未触发 |
| 非MA信息 | V3 历史身份 tokenscope-v3-c04-20261112（源码 57fe9f64d78f6363ee18a12ff97693e00ae1fe3d）是数据管线版本，**不是** MA 引擎版本，不冒充 MA 配置 |

## 3. 数据与集合

数据 = P3-1 tarball（`tokenscope-v3-p3-1-replay-dataset-20261115.tar.gz`，SHA256 `246884d6e83f34345544213f9e66d70b5ee8b707dc67823f9d92ba45c2a259ca`）解包至运行目录 `data/`，执行侧复验三文件 SHA 与规格一致（verification.json）：requests.jsonl `3ae777c4…3e6f8`、request_manifest.jsonl `64ca8a2c…9615bb`、dataset_manifest.json `3c2085a3…f9dbba`（manifest 内部自引用 SHA 为生成器占位，以文件实哈希为准）。

选择：`ready_for_endpoint_mapping` 且 parsed_time_utc∈[07:00Z,09:00Z) 共 **2,911**（warmup A743/B816、measurement A654/B698），排序 parsed_time_utc ASC→appid ASC→csv_logical_line ASC，offset 3.85–7198.681s，record_id 唯一。发送前实测核对通过（计数/单调/字节偏移抽验，§6 preflight）。

适配（仅一项差异）：`model` → `DeepSeek-V4-Flash`（源别名 128K/64K/32K/8K 留索引）；`stream=true` 与 `stream_options.include_usage=true` 源已全有，无差异 no-op；其余字段（tools/tool_choice/temperature/max_tokens/…，含 promptCacheKey/w3Account/isExternal/store）**照原值**；不新增任何字段；1,190 条无输出上限字段 → 接口默认（历史默认未知）。

**对账（互斥、全覆盖）**：

|  | 计划 | 已发 | completed | http_error | 未发 |
| --- | --- | --- | --- | --- | --- |
| 合计 | 2,911 | 154 | 134 | 20 | 2,757 |
| warmup A（com.huawei.ucd.uiplus.wa） | 743 | 81 | 61 | 20 | — |
| warmup B（com.huawei.cloud.ioc.global） | 816 | 73 | 73 | 0 | — |
| measurement A/B | 654+698 | 0 | 0 | 0 | 全部 |

A/B 拆分来自 results.jsonl 每条 `ab` 字段（按 appid）。**全部 20 个 400 都来自 appid A**（大体量 128K 别名请求集中在 A）；B 组 73/73 全部完成。未发 2,757 条原因唯一：c2 停止（stop_event.json 记录 not_sent=2,757）。measurement 阶段未开始。

## 4. 指标主表与走势（仅 warmup 前 354.8s；measurement 无数据）

**主表（完成请求，n=134；全部在 warmup 阶段）**

| 指标 | A（n=61） | B（n=73） | A+B（n=134） |
| --- | --- | --- | --- |
| Σprompt_tokens / Σcached_tokens | 2,701,929 / 1,601,536 | 1,101,995 / 573,440 | 3,803,924 / 2,174,976 |
| **Σcached/Σprompt** | **59.27%** | **52.04%** | **57.18%** |
| cached_tokens>0 条数 | 36/61 | 30/73 | 66/134 |
| 有效配对覆盖 | 61/61 | 73/73 | 134/134（0 缺失、0 非法） |
| 客户端TTFT首生成 P50/P90/P99 (ms) | 15,008/34,130/44,242 | 2,413/29,575/35,855 | 3,733/32,767/42,713 |
| 首可见正文 P50 (ms) | 15,008 | 2,413 | 3,733（与首生成同——全部首增量为 content，无纯思考/纯工具输出） |
| 协议结束 P50/P90/P99 (ms) | — | — | 11,033/98,108/296,717（max 422,085） |
| prompt_tokens 中位/max | — | — | 16,957 / 97,688 |
| completion_tokens 中位/max | — | — | 124 / 11,164 |

**服务端上报原值（独立列，单位未文档化，不做换算、不等同客户端口径）**：usage.ttft n=134 P50 3,457 / P90 32,568 / P99 42,463 / max 44,866；usage.tpot n=134 P50 38.5 / P90 364.4。与客户端 TTFT 同量级同序（P50 3,733 vs 3,457）。

**按计划历史时间 5 分钟桶**（仅 2 桶有数据）

| 桶 | 发出 | 完成 | 400 | ΣP | ΣC | 命中率 | TTFT P50 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0–5min | 117 | 102 | 15 | 3,279,951 | 1,908,736 | 58.19% | 7,549ms |
| 5–10min | 37 | 32 | 5 | 523,973 | 266,240 | 50.81% | 2,353ms |

**实际时间走势（每约60s采样，来自 inflight.jsonl 每10s落盘）**

| t (s) | 已发 | 完成 | 400 | 在途 |
| --- | --- | --- | --- | --- |
| 50 | 21 | 0 | 2 | 19 |
| 110 | 46 | 16 | 5 | 25 |
| 170 | 67 | 45 | 10 | 12 |
| 230 | 85 | 62 | 12 | 11 |
| 290 | 109 | 86 | 15 | 8 |
| 350 | 152 | 120 | 19 | 13 |
| 354.8 | 154（停止新发） | — | — | 11 |
| 410 | 154 | 130 | 20 | 4 |
| 470.8 | 154 | 134 | 20 | 0（进程退出） |

调度偏差：max **2.21ms**（P50 亚毫秒级）；在途峰值 33（<64 上限）；前 50s 完成 0 是大 prompt 预填充耗时（最大 done 422s），非调度停顿。TTFT 与 prompt_tokens 强相关（A 组 15s P50 对应大体量），早晚桶差异不作因果解释。

## 5. 关键原证据（正文不嵌源请求/响应内容，只嵌身份、指标与事件时间线）

**A 组缓存命中样例** `p3-1-5600c009ee10505d-L2036`（A，src 别名 128K，body 321,061B）：
事件时间线（自发送起，ms）：首生成增量 content **3,834.6** → 工具名增量 4,256.6 → 工具参数增量 4,587.4 → …末生成 7,700.4 → finish_reason=**tool_calls** 8,432.0 → usage 事件 8,432.4：`{"prompt_tokens":93821,"completion_tokens":120,"total_tokens":93941,"prompt_tokens_details":{"cached_tokens":90112},"ttft":3547,"tpot":38}` → `data: [DONE]` 8,433.4 → 连接关闭。**cached 90,112/93,821=96.0%**。

**B 组缓存命中样例** `p3-1-5600c009ee10505d-L1607`（B）：usage `{"prompt_tokens":78983,"completion_tokens":104,"total_tokens":79087,"prompt_tokens_details":{"cached_tokens":73728},"ttft":3709,"tpot":21}`（cached 93.3%）。

**400 样例** `p3-1-5600c009ee10505d-L100`（A，128K，257,633B）：发送→首字节 27,815ms → `HTTP/1.1 400 Bad Request`，**响应体空**，头含 X-Ma-Request-Id `f2869874-061b-449d-a65b-d9314528e27d`、X-Modelarts-Instance-Group-Id 同上 → 计 http_error。20 个 400 全部同形。

**停止触发样例** `p3-1-5600c009ee10505d-L1809`（第 152 个计划请求、第 20 个失败终态）：2,530ms 首字节 → 400 空 body → record_terminal 判定 c2 → stop_event.json（t0+354.786s，inflight=11）→ 停止后 11 条在途全部自然终态（10 完成+1 400），116s 排空，0 取消。

**最早兼容性信号**：按终态顺序，第 1、2、3 个终态即 400（计划 idx 3、17、23，均大请求体）；同期正常请求从第 4 个终态起持续完成。warmup 开头请求即充当了真实兼容性检查（§4 规格）。

**对账复核输出**（analyze_p3_3.py）：`plan_total 2911 = sent 154 + not_sent 2757`；`154 = completed 134 + http_error 20`；record_id 唯一 ✓；计划序号连续 0–153 ✓。

## 6. 方法可复核

**运行命令**（凭据仅环境注入；key 从现场已授权配置文件运行时读出、经 `os.execve` 注入子进程，不出现在命令行参数/文件/日志）：

```
cd /mnt/esfs/zhangxiyue/DSK_11.15/artifacts/maas_pilot/p3-3-20261115T113800Z
python3 -c "
import re, os, sys
k = re.findall(r'sk-[A-Za-z0-9]{20,}', open('/mnt/esfs/zhangxiyue/.claude/settings.local.json').read())[0]
env = dict(os.environ, P3_DIR='<run dir>',
           P3_URL='[http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions](http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions)',
           P3_RUN_ID='p3-3-20261115T113800Z', AIGW_API_KEY=k)
os.execve(sys.executable, [sys.executable, 'replay_client.py'], env)"
```

**发送前离线自检（零模型请求）**，全部通过：

1. P3-2 三条真实原始流回放解析器：usage（含 cached_tokens/ttft/tpot）、finish、[DONE] 与 P3-2 分析逐项一致。**期间发现并修复关键 wire 事实**：该接口末个 `data: [DONE]` 事件不以空行结尾、由 HTTP 终止 chunk 界定——解析器已按终止chunk/EOF 冲刷处理（否则全部成功会被误判 stream_incomplete）。
2. 计划核对：2,911 计数（743/816/654/698）、offset 单调 3.85–7198.681s、阶段边界 <3600s、字节偏移抽验 7 条可解析且 stream/include_usage 断言通过、record_id 唯一。
3. Loopback 16 用例（TEST 模式仅回环、缩减时限）：normal（心跳/双事件同chunk/跨读UTF-8分片/头部分片）、usage_missing、eof_no_done→stream_incomplete、http500、http401→c3、协议内公共错误→c3、无响应头→first_output_timeout、头后静默→read_idle_timeout、中途空闲→read_idle_timeout、持续滴流→total_timeout、连接拒绝→transport_error、c1 在途上限、c1 占用致延迟、c2 连败5、c4 连续10无usage、c3后排水截止取消（cancelled+后端完成未知）。产物在 `_preflight/<case>/`。

**脚本全文**（SHA256 见下表；`replay_client.py` 为实际执行进程源码）：

### replay_client.py

```
#!/usr/bin/env python3
"""P3-3 blackbox replay client (single authorized round).

Streams 2,911 historical GF-dispatched requests to the designated dedicated
MA endpoint at 1x historical pacing: warmup hour + measurement hour, one
connection per request, NO retry, inflight budget 64, per-request timeouts
(connect 15s / first-generated 180s / read-idle 120s / absolute 1800s).

Single asyncio thread; bodies are read from requests.jsonl on demand via
prebuilt byte offsets. All artifacts under P3_DIR. Credentials ONLY via env
AIGW_API_KEY; never written to disk.

Test mode (P3_TEST_MODE=1) shrinks deadlines and refuses non-loopback hosts;
used only for offline preflight, never against production.
"""
import asyncio, json, os, re, signal, sys, time
from urllib.parse import urlparse

P3_DIR = os.environ["P3_DIR"]
URL = os.environ.get("P3_URL", "[http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions](http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions)")
API_KEY = os.environ["AIGW_API_KEY"]
MODEL_TARGET = "DeepSeek-V4-Flash"
TEST = os.environ.get("P3_TEST_MODE") == "1"

# --- protection constants (client protection rules, NOT SLOs) ---
T_CONNECT, T_FIRST, T_IDLE, T_TOTAL = 15.0, 180.0, 120.0, 1800.0
MAX_INFLIGHT, LATE_STOP_S, T_SEND_WINDOW, DRAIN_MAX = 64, 5.0, 7200.0, 1800.0
FAIL_STREAK, WINDOW_N, WINDOW_FAIL = 5, 20, 5
STATS_MISS_STOP = 10
if TEST:
    T_CONNECT, T_FIRST, T_IDLE, T_TOTAL = 2.0, 2.0, 2.0, 8.0

PUBLIC_ERR_RE = re.compile(r"(not\s*exist|invalid.*api\s*key|unauthorized|forbidden|permission\s*denied|no\s*route|route.*invalid|model.*not\s*found|unsupported.*param|unknown\s*parameter|extra_forbidden)", re.I)
CTX_ERR_RE = re.compile(r"(context|maximum.*length|too\s*long|token\s*limit|exceed)", re.I)

_u = urlparse(URL)
HOST, PORT, PATH = _u.hostname, _u.port or 80, _u.path
if TEST and not HOST.startswith("127."): sys.exit("test mode refuses non-loopback host")

def mono(): return time.monotonic()
def wall(): return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + (".%03dZ" % (int(time.time() * 1000) % 1000))
def bj(): return time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.gmtime(time.time() + 8 * 3600))

F_RES = open(os.path.join(P3_DIR, "results.jsonl"), "a", buffering=1)
F_EVT = open(os.path.join(P3_DIR, "events.jsonl"), "a", buffering=1024 * 1024)
F_INF = open(os.path.join(P3_DIR, "inflight.jsonl"), "a", buffering=1)

RUN_ID = os.environ.get("P3_RUN_ID", "p3-3-" + time.strftime("%Y%m%dT%H%M%S", time.gmtime()))
REQFILE = os.path.join(P3_DIR, "data", "requests.jsonl")
_mem0 = int(open("/proc/meminfo").read().split("MemAvailable:")[1].split("kB")[0]) * 1024
try: _cg = int(open("/sys/fs/cgroup/memory.max").read())
except Exception: _cg = 2 ** 62
MEM_BUDGET = min(4 << 30, 0.25 * min(_mem0, _cg))

def disk_free_b(path):
    st = os.statvfs(path); return st.f_bavail * st.f_frsize
def rss():
    for l in open("/proc/self/status"):
        if l.startswith("VmRSS:"): return int(l.split()[1]) * 1024

# ---------------------------------------------------------------- stream parser
class SSEChunker:
    """Incremental chunked-transfer decoder + SSE event splitter (bytes->events).

    P3-2 wire fact: the final `data: [DONE]` event is terminated by the HTTP
    chunk boundary (terminal chunk 0), NOT by a trailing blank line — so when
    the terminal chunk is seen, pending body bytes are flushed as one last
    event (flush() does the same at EOF as a fallback).
    """
    def __init__(self):
        self.raw = b""; self.state = 0  # 0=size line, 1=payload, 2=trailing CRLF
        self.need = 0; self.body = bytearray(); self.done_frame = False
    def _split(self):
        out = []
        while True:
            j = self.body.find(b"\n\n"); k = -1
            if j < 0:
                k = self.body.find(b"\n\r\n")
                if k < 0: break
                ev, self.body = bytes(self.body[:k]), self.body[k + 3:]
            else:
                ev, self.body = bytes(self.body[:j]), self.body[j + 2:]
            if ev.strip(): out.append(ev)
        return out
    def feed(self, data):
        self.raw += data
        while True:
            if self.state == 0:
                i = self.raw.find(b"\r\n")
                if i < 0: break
                line = self.raw[:i]; self.raw = self.raw[i + 2:]
                try: n = int(line.split(b";")[0].strip() or b"0", 16)
                except ValueError: n = 0
                if n == 0:
                    self.done_frame = True; break   # terminal chunk: body complete
                self.need = n; self.state = 1
            elif self.state == 1:
                take = min(self.need, len(self.raw))
                self.body += self.raw[:take]; self.raw = self.raw[take:]; self.need -= take
                if self.need == 0: self.state = 2
                elif not self.raw: break
            else:
                if len(self.raw) < 2: break
                self.raw = self.raw[2:]; self.state = 0
        out = self._split()
        if self.done_frame and self.body:
            rest, self.body = bytes(self.body), bytearray()
            if rest.strip(): out.append(rest)
        return out
    def flush(self):
        if self.body:
            rest, self.body = bytes(self.body), bytearray()
            if rest.strip(): return [rest]
        return []

def classify_event(ev_bytes):
    lines = [l.rstrip("\r") for l in ev_bytes.decode("utf-8", "replace").split("\n") if l.strip()]
    if not lines: return {"kind": "empty"}
    if any(l.startswith(":") for l in lines) and not any(l.startswith("data:") for l in lines):
        return {"kind": "comment"}
    datas = [l[5:].lstrip(" ") for l in lines if l.startswith("data:")]
    if not datas: return {"kind": "non_data", "raw": lines[0][:120]}
    payload = "".join(datas)
    if payload.strip() == "[DONE]": return {"kind": "done"}
    try: obj = json.loads(payload)
    except Exception as e: return {"kind": "unparseable", "err": str(e)[:100], "raw": payload[:160]}
    rec = {"kind": "other"}
    if isinstance(obj.get("error"), (dict, str)):
        rec["kind"] = "error_event"; rec["error"] = obj["error"]; return rec
    gen = []
    for c in obj.get("choices") or []:
        d = c.get("delta") or {}
        if d.get("role"): rec["role"] = d["role"]
        ct = d.get("content")
        if isinstance(ct, str) and ct: gen.append(("content", ct))
        rc = d.get("reasoning_content", d.get("reasoning"))
        if isinstance(rc, str) and rc: gen.append(("reasoning", rc))
        for t in (d.get("tool_calls") or []):
            fn = t.get("function") or {}
            if fn.get("name") or fn.get("arguments"):
                gen.append(("tool", (fn.get("name") or "") + str(fn.get("arguments") or "")[:40]))
        if c.get("finish_reason"): rec["finish_reason"] = c["finish_reason"]
    if gen: rec["generated"] = gen
    if obj.get("usage") is not None: rec["usage"] = obj["usage"]
    if obj.get("system_fingerprint"): rec["sysfp"] = obj["system_fingerprint"]
    if obj.get("id"): rec["resp_id"] = obj["id"]
    if obj.get("model"): rec["resp_model"] = obj["model"]
    if gen: rec["kind"] = "gen"
    elif rec.get("finish_reason"): rec["kind"] = "finish"
    elif rec.get("usage") is not None: rec["kind"] = "usage"
    elif rec.get("role"): rec["kind"] = "role"
    return rec

# ---------------------------------------------------------------- run state
plan = [json.loads(l) for l in open(os.path.join(P3_DIR, "selected_requests.jsonl"))]
REQ_FD = open(REQFILE, "rb")
REG = set()  # live run_one tasks
T0 = None
S = {"run_id": RUN_ID, "next": 0, "inflight": 0, "max_inflight": 0, "sent": 0,
     "term_ok": 0, "term_fail": 0, "cancelled": 0, "fail_streak": 0, "last20": [],
     "stats_miss": 0, "usage_pair_ok": 0, "usage_pair_bad": 0,
     "truncated_len": 0, "empty_out": 0, "max_dev_ms": 0.0,
     "stop_new": False, "stop_reason": None, "stop_t": None, "drain_deadline": None}

def stop_new_requests(reason, evidence):
    if S["stop_new"]: return
    S["stop_new"] = True; S["stop_reason"] = reason; S["stop_t"] = mono() - T0
    S["drain_deadline"] = min(S["stop_t"] + DRAIN_MAX, T_SEND_WINDOW + DRAIN_MAX)
    snap = {"reason": reason, "evidence": evidence, "t_rel_s": round(S["stop_t"], 3),
            "wall_utc": wall(), "sent": S["sent"], "not_sent": len(plan) - S["sent"],
            "inflight": S["inflight"]}
    json.dump(snap, open(os.path.join(P3_DIR, "stop_event.json"), "w"), indent=2, ensure_ascii=False)
    log_evt(None, "stop_new", json.dumps(snap, ensure_ascii=False)[:400])

def log_evt(record_id, kind, raw, t_rel=None):
    F_EVT.write(json.dumps({"t": round(t_rel if t_rel is not None else ((mono() - T0) if T0 else 0), 3),
                            "rid": record_id, "k": kind, "raw": raw}, ensure_ascii=False) + "\n")

def record_terminal(st):
    status = st.get("status", "transport_error")
    if status == "cancelled":
        S["cancelled"] += 1
    elif status == "completed":
        S["term_ok"] += 1
        S["fail_streak"] = 0
        u = st.get("usage_final") or {}
        pt, ct = u.get("prompt_tokens"), (u.get("prompt_tokens_details") or {}).get("cached_tokens")
        if isinstance(pt, int) and pt > 0 and isinstance(ct, int) and 0 <= ct <= pt:
            S["usage_pair_ok"] += 1; S["stats_miss"] = 0
        else:
            S["usage_pair_bad"] += 1; S["stats_miss"] += 1
            if S["stats_miss"] >= STATS_MISS_STOP:
                stop_new_requests("c4_stats_chain", {"consecutive_completed_without_valid_pair": S["stats_miss"], "record_id": st.get("record_id")})
    else:
        S["term_fail"] += 1; S["fail_streak"] += 1
        S["last20"].append(False)
        if len(S["last20"]) > WINDOW_N: S["last20"].pop(0)
        if (S["fail_streak"] >= FAIL_STREAK or
                (len(S["last20"]) >= WINDOW_N and S["last20"].count(False) >= WINDOW_FAIL)):
            stop_new_requests("c2_fail_streak_or_window",
                              {"fail_streak": S["fail_streak"], "last20_fails": S["last20"].count(False),
                               "last_status": status, "record_id": st.get("record_id")})
    if st.get("finish_reason") == "length": S["truncated_len"] += 1
    if st.get("empty_output"): S["empty_out"] += 1
    F_RES.write(json.dumps(st, ensure_ascii=False) + "\n")
    S["inflight"] -= 1

# ---------------------------------------------------------------- per request
def process_events(st, flow, events, t_disp):
    """Handle parsed SSE events for one request; returns 'done'|'error'|None."""
    for ev in events:
        st["events"] += 1
        tr = round((mono() - t_disp) * 1000, 2)
        c = classify_event(ev)
        if c.get("resp_id"): flow["resp_ids"].add(c["resp_id"])
        if c.get("sysfp"): flow["sysfp"].add(c["sysfp"])
        k = c["kind"]
        if k == "done":
            flow["t_done"] = tr; log_evt(st["record_id"], "done", "[DONE]", tr)
            st.update(status="api_error" if flow["err_event"] else "completed")
            return "done"
        if k == "error_event":
            flow["err_event"] = c["error"]
            st.update(status="api_error", error=json.dumps(c["error"], ensure_ascii=False)[:300])
            log_evt(st["record_id"], "error_event", json.dumps(c["error"], ensure_ascii=False)[:300], tr)
            msg = json.dumps(c["error"], ensure_ascii=False)
            if PUBLIC_ERR_RE.search(msg) and not CTX_ERR_RE.search(msg):
                stop_new_requests("c3_public_error", {"error": msg[:200], "record_id": st["record_id"]})
            return "error"
        gen = c.get("generated")
        if gen:
            if flow["seen_gen"] is None: flow["seen_gen"] = (tr, gen[0][0])
            flow["last_gen"] = tr
            for typ, txt in gen:
                if typ == "content":
                    st["content_chars"] += len(txt)
                    if flow["seen_visible"] is None: flow["seen_visible"] = tr
                elif typ == "reasoning": st["reasoning_chars"] += len(txt)
                else: st["tool_calls"] += 1
            log_evt(st["record_id"], "gen:" + "+".join(sorted(set(t for t, _ in gen))),
                    (gen[0][1] if len(gen) == 1 else "")[:120], tr)
        if c.get("finish_reason"):
            flow["t_finish"] = tr; st["finish_reason"] = c["finish_reason"]
            log_evt(st["record_id"], "finish", c["finish_reason"], tr)
        if c.get("usage") is not None:
            flow["t_usage"] = tr; flow["usage_list"].append(c["usage"])
            log_evt(st["record_id"], "usage", json.dumps(c["usage"], ensure_ascii=False)[:400], tr)
        if k in ("unparseable", "non_data"):
            log_evt(st["record_id"], k, c.get("raw", "")[:160], tr)
    return None

async def run_one(i, rec):
    t_disp = mono(); t0w = time.time()
    planned = T0 + rec["offset_s"]
    dev = t_disp - planned
    S["max_dev_ms"] = max(S["max_dev_ms"], abs(dev) * 1000)
    st = {"run_id": RUN_ID, "record_id": rec["record_id"], "hash_id": rec.get("hash_id"),
          "appid": rec["appid"], "ab": "A" if rec["appid"] == "com.huawei.ucd.uiplus.wa" else "B",
          "phase": rec["phase"], "idx": i, "planned_offset_s": rec["offset_s"],
          "planned_send_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t0w + (planned - t_disp))),
          "t_dispatch_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t0w)),
          "dispatch_dev_ms": round(dev * 1000, 2), "spec_alias": rec.get("spec_alias"),
          "decimal_fix_applied": rec.get("decimal_fix_applied"), "source_file": rec.get("source_file"),
          "csv_line": rec.get("csv_logical_line"), "events": 0, "content_chars": 0,
          "reasoning_chars": 0, "tool_calls": 0, "conn_mode": "one connection per request, no reuse"}
    dl_total = t_disp + T_TOTAL; dl_first = t_disp + T_FIRST
    writer = None
    try:
        REQ_FD.seek(rec["req_offset"]); src_body = json.loads(REQ_FD.read(rec["req_len"]))["request_body"]
        body = dict(src_body); body["model"] = MODEL_TARGET
        assert body.get("stream") is True and (body.get("stream_options") or {}).get("include_usage") is True, "adaptation precondition"
        payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        st["req_bytes"] = len(payload); st["src_model"] = src_body.get("model")
        req = (f"POST {PATH} HTTP/1.1\r\nHost: {HOST}\r\nAuthorization: Bearer {API_KEY}\r\n"
               "Content-Type: application/json\r\nAccept: text/event-stream\r\n"
               f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n").encode() + payload
        reader, writer = await asyncio.wait_for(asyncio.open_connection(HOST, PORT), T_CONNECT)
        writer.write(req); await writer.drain()
        chunker = SSEChunker()
        got_byte = False
        flow = {"seen_gen": None, "seen_visible": None, "last_gen": None,
                "t_finish": None, "t_usage": None, "t_done": None,
                "usage_list": [], "resp_ids": set(), "sysfp": set(), "err_event": None}
        while True:
            now = mono()
            if now >= dl_total:
                st.update(status="timeout", timeout_kind="total_timeout"); break
            rto = (min(T_IDLE, max(0.001, dl_total - now)) if got_byte
                   else max(0.001, min(dl_total, dl_first) - now))
            try:
                data = await asyncio.wait_for(reader.read(65536), rto)
            except (asyncio.TimeoutError, TimeoutError):
                if mono() >= dl_total:
                    st.update(status="timeout", timeout_kind="total_timeout")
                else:
                    st.update(status="timeout",
                              timeout_kind="read_idle_timeout" if got_byte else "first_output_timeout")
                break
            except (ConnectionError, OSError) as e:
                st.update(status="transport_error", error="read: " + repr(e)[:200]); break
            if not data:
                # EOF: flush any pending SSE bytes; [DONE] without blank-line
                # terminator can only surface here or at terminal-chunk flush
                process_events(st, flow, chunker.flush(), t_disp)
                if not st.get("status"):
                    st.update(status="stream_incomplete", error="EOF before [DONE]")
                break
            if not got_byte:
                got_byte = True; st["t_first_byte_ms"] = round((mono() - t_disp) * 1000, 2)
            if "http_status" not in st:
                st["_hb"] = st.get("_hb", b"") + data
                head, sep, rest = st["_hb"].partition(b"\r\n\r\n")
                if not sep:
                    continue            # headers split across reads: keep buffering
                del st["_hb"]
                hl = head.decode("latin1").split("\r\n")
                try: st["http_status"] = int(hl[0].split()[1])
                except Exception: st["http_status"] = None
                hdrs = {}
                for h in hl[1:]:
                    if ":" in h: k, v = h.split(":", 1); hdrs[k.strip().lower()] = v.strip()
                st["x_ma_request_id"] = hdrs.get("x-ma-request-id")
                st["x_instance_group"] = hdrs.get("x-modelarts-instance-group-id")
                st["x_gateway_trace"] = hdrs.get("x-aigateway-traceid")
                if st["http_status"] is None or not (200 <= st["http_status"] < 300):
                    try:
                        eb = await asyncio.wait_for(reader.read(65536), 5.0)
                    except Exception: eb = b""
                    st.update(status="http_error", error_body=eb[:600].decode("utf-8", "replace"))
                    log_evt(rec["record_id"], "http_error", f"{hl[0]} | {st['error_body'][:200]}", (mono() - t_disp) * 1000)
                    if st["http_status"] in (401, 403):
                        stop_new_requests("c3_auth_401_403", {"http_status": st["http_status"], "record_id": rec["record_id"]})
                    elif PUBLIC_ERR_RE.search(st.get("error_body", "")) and not CTX_ERR_RE.search(st.get("error_body", "")):
                        stop_new_requests("c3_public_error", {"http_status": st["http_status"], "body": st["error_body"][:200], "record_id": rec["record_id"]})
                    break
                data = rest
                if not data: continue
            if process_events(st, flow, chunker.feed(data), t_disp):
                break
        if flow["seen_gen"] is not None:
            st["t_first_gen_ms"], st["t_first_gen_type"] = flow["seen_gen"]
        if flow["seen_visible"] is not None: st["t_first_visible_ms"] = flow["seen_visible"]
        if flow["last_gen"] is not None: st["t_last_gen_ms"] = flow["last_gen"]
        if flow["t_finish"] is not None: st["t_finish_ms"] = flow["t_finish"]
        if flow["t_usage"] is not None: st["t_usage_ms"] = flow["t_usage"]
        if flow["t_done"] is not None: st["t_done_ms"] = flow["t_done"]
        if flow["usage_list"]:
            st["usage_final"] = flow["usage_list"][-1]; st["usage_events_all"] = flow["usage_list"]
        if flow["resp_ids"]: st["resp_id"] = sorted(flow["resp_ids"])[0]
        if flow["sysfp"]: st["system_fingerprint"] = sorted(flow["sysfp"])[0]
        if st.get("status") == "completed" and flow["seen_gen"] is None:
            st["empty_output"] = True
        st["t_close_ms"] = round((mono() - t_disp) * 1000, 2)
    except (asyncio.TimeoutError, TimeoutError):
        st.update(status="transport_error", timeout_kind="connect_timeout", error="connect timeout")
    except asyncio.CancelledError:
        st.update(status="cancelled", backend_completion="unknown")
    except (ConnectionError, OSError) as e:
        st.update(status="transport_error", error="connect: " + repr(e)[:200])
    except Exception as e:
        st.update(status="transport_error", error="client: " + repr(e)[:200])
        log_evt(rec["record_id"], "client_error", repr(e)[:200])
    finally:
        if writer:
            try: writer.close()
            except Exception: pass
        REG.discard(asyncio.current_task())
        record_terminal(st)

# ---------------------------------------------------------------- scheduler / housekeeping
async def scheduler():
    global T0
    T0 = mono()
    json.dump({"run_id": RUN_ID, "t0_wall_utc": wall(), "t0_wall_beijing": bj(),
               "t0_mono": T0, "url": URL, "endpoint": f"{HOST}:{PORT}", "plan_n": len(plan),
               "mem_budget_bytes": MEM_BUDGET, "mem_avail_at_start": _mem0, "cgroup_max": _cg,
               "timeouts_s": {"connect": T_CONNECT, "first_generated": T_FIRST, "read_idle": T_IDLE, "total": T_TOTAL},
               "max_inflight": MAX_INFLIGHT, "late_stop_s": LATE_STOP_S,
               "client": "python3 asyncio raw-socket, single thread",
               "cpu_cores_visible": os.cpu_count()},
              open(os.path.join(P3_DIR, "run_start.json"), "w"), indent=2, ensure_ascii=False)
    log_evt(None, "t0", wall())
    while S["next"] < len(plan) and not S["stop_new"]:
        now = mono(); rec = plan[S["next"]]; due = T0 + rec["offset_s"]
        if now < due:
            await asyncio.sleep(min(due - now, 0.25)); continue
        if S["inflight"] >= MAX_INFLIGHT:
            stop_new_requests("c1_inflight_cap", {"inflight": S["inflight"], "due_record": rec["record_id"]}); break
        if now - due > LATE_STOP_S:
            stop_new_requests("c1_late_gt5s", {"late_s": round(now - due, 3), "due_record": rec["record_id"]}); break
        S["next"] += 1; S["sent"] += 1; S["inflight"] += 1
        S["max_inflight"] = max(S["max_inflight"], S["inflight"])
        t = asyncio.create_task(run_one(S["next"] - 1, rec)); REG.add(t)
        await asyncio.sleep(0)
    log_evt(None, "scheduler_exit", json.dumps({"sent": S["sent"], "next": S["next"], "stop": S["stop_reason"]})[:200])

async def housekeeping():
    stop_path = os.path.join(P3_DIR, "STOP")
    while True:
        await asyncio.sleep(2 if TEST else 10)
        try:
            if not S["stop_new"] and os.path.exists(stop_path):
                stop_new_requests("c6_user_stop", {"via": "STOP sentinel file"})
            if not S["stop_new"] and disk_free_b(P3_DIR) < (1 << 30):
                stop_new_requests("c5_disk_lt_1gib", {"free_bytes": disk_free_b(P3_DIR)})
            if not S["stop_new"] and rss() > MEM_BUDGET:
                stop_new_requests("c5_mem_budget", {"rss": rss(), "budget": MEM_BUDGET})
            if S["stop_new"] and S["drain_deadline"] is not None and mono() - T0 >= S["drain_deadline"] and S["inflight"] > 0:
                for t in list(REG): t.cancel()
                await asyncio.sleep(0.2)
            if not S["stop_new"] and mono() - T0 > T_SEND_WINDOW + 60:
                stop_new_requests("schedule_window_overrun", {"t_rel_s": round(mono() - T0, 1)})
        except Exception as e:
            if not S["stop_new"]:
                stop_new_requests("c5_housekeeping", {"err": repr(e)[:200]})
        prog = {"t_rel_s": round(mono() - T0, 1), "wall_utc": wall(), "wall_beijing": bj(),
                "phase_now": ("warmup" if mono() - T0 < 3600 else ("measurement" if mono() - T0 < 7200 else "drain")),
                "sent": S["sent"], "next_plan_idx": S["next"], "plan_total": len(plan),
                "completed_ok": S["term_ok"], "failed": S["term_fail"], "cancelled": S["cancelled"],
                "inflight": S["inflight"], "max_inflight": S["max_inflight"],
                "max_dispatch_dev_ms": round(S["max_dev_ms"], 1),
                "usage_pair_ok": S["usage_pair_ok"], "usage_pair_bad": S["usage_pair_bad"],
                "rss_mb": round(rss() / 1048576, 1), "disk_free_gib": round(disk_free_b(P3_DIR) / 2**30, 1),
                "stop": ({"reason": S["stop_reason"], "t_rel_s": S["stop_t"]} if S["stop_new"] else None),
                "drain_deadline_rel_s": round((S["drain_deadline"] - T0) if S["drain_deadline"] else (T_SEND_WINDOW + DRAIN_MAX), 1)}
        tmp = os.path.join(P3_DIR, "progress.json.tmp")
        with open(tmp, "w") as f: json.dump(prog, f)
        os.replace(tmp, os.path.join(P3_DIR, "progress.json"))
        F_INF.write(json.dumps(prog) + "\n")
        if ((S["stop_new"] or S["next"] >= len(plan)) and S["inflight"] == 0):
            break
    fin = {k: v for k, v in S.items() if k not in ("last20",)}
    fin["t_end_rel_s"] = round(mono() - T0, 1); fin["t_end_wall_utc"] = wall()
    json.dump(fin, open(os.path.join(P3_DIR, "run_final_state.json"), "w"), indent=2, ensure_ascii=False)
    F_RES.flush(); F_EVT.flush(); F_INF.flush()

async def main():
    for sig in (signal.SIGTERM, signal.SIGINT):
        try: asyncio.get_running_loop().add_signal_handler(
            sig, lambda: stop_new_requests("c6_user_stop", {"via": "signal"}))
        except Exception: pass
    h = asyncio.create_task(housekeeping())
    await scheduler()
    if REG:
        await asyncio.gather(*list(REG), return_exceptions=True)
    if not h.done():
        await asyncio.gather(h, return_exceptions=True)

if __name__ == "__main__":
    asyncio.run(main())
```

### analyze_p3_3.py

```
#!/usr/bin/env python3
"""P3-3 replay offline analysis: reads results.jsonl/events.jsonl/plan, emits
summary_metrics.json and prints all report tables. No network access."""
import json, statistics, hashlib, os
from collections import Counter, defaultdict

P3 = os.path.dirname(os.path.abspath(__file__))

def pct(v, p):
    s = sorted(v); k = (len(s) - 1) * p / 100; f = int(k); c = min(f + 1, len(s) - 1)
    return round(s[f] + (s[c] - s[f]) * (k - f), 1)

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

rows = [json.loads(l) for l in open(os.path.join(P3, "results.jsonl"))]
plan = {json.loads(l)["record_id"]: json.loads(l) for l in open(os.path.join(P3, "selected_requests.jsonl"))}
run_start = json.load(open(os.path.join(P3, "run_start.json")))
fin = json.load(open(os.path.join(P3, "run_final_state.json")))

out = {"accounting": {}, "latency": {}, "cache": {}, "buckets": [], "failures": {}, "c2_reeval": {}, "shas": {}}
N = len(plan)
sent = len(rows)
# accounting: every plan record exactly one of sent/not_sent; sent -> one terminal status
st = Counter(r["status"] for r in rows)
out["accounting"] = {"plan_total": N, "sent": sent, "not_sent": N - sent,
                     "terminals": dict(st), "sum_check": sum(st.values()) == sent,
                     "unique_record_ids": len({r["record_id"] for r in rows}) == sent,
                     "sent_idx_contiguous": sorted(r["idx"] for r in rows) == list(range(sent))}

ok = [r for r in rows if r["status"] == "completed"]
bad = [r for r in rows if r["status"] != "completed"]

# ---- c2 stop-rule offline re-evaluation (as-implemented vs as-specified) ----
seq = [r["status"] != "completed" for r in rows]  # terminal order = results.jsonl order
spec_stop = next((i for i in range(len(seq)) if i >= 19 and sum(seq[i-19:i+1]) >= 5), None)
spec_consec = next((i for i in range(len(seq)) if i >= 4 and all(seq[i-4:i+1])), None)
out["c2_reeval"] = {
    "as_implemented_stop_terminal": sent, "as_implemented_reason": fin["stop_reason"],
    "as_specified_5of20_terminals_would_trigger_at": (spec_stop + 1) if spec_stop is not None else "never",
    "as_specified_5_consecutive_would_trigger_at": (spec_consec + 1) if spec_consec is not None else "never",
    "note": "client bug: last20 window appended failures only (completed never appended True); "
            "spec rule counts failures among the last 20 terminals of any kind"}

# ---- latency ----
lat = {}
for name, field in (("t_first_gen_ms", "t_first_gen_ms"), ("t_first_visible_ms", "t_first_visible_ms"),
                    ("t_done_ms", "t_done_ms")):
    v = [r[field] for r in ok if r.get(field) is not None]
    lat[name] = {"n": len(v), "P50": pct(v, 50), "P90": pct(v, 90), "P99": pct(v, 99), "max": round(max(v), 1)}
for ab in ("A", "B"):
    v = [r["t_first_gen_ms"] for r in ok if r["ab"] == ab]
    lat["first_gen_" + ab] = {"n": len(v), "P50": pct(v, 50), "P90": pct(v, 90), "P99": pct(v, 99)}
ttft = [r["usage_final"]["ttft"] for r in ok if r["usage_final"].get("ttft") is not None]
tpot = [r["usage_final"]["tpot"] for r in ok if r["usage_final"].get("tpot") is not None]
lat["server_ttft_raw_unit_unknown"] = {"n": len(ttft), "P50": pct(ttft, 50), "P90": pct(ttft, 90), "P99": pct(ttft, 99), "max": max(ttft)}
lat["server_tpot_raw_unit_unknown"] = {"n": len(tpot), "P50": pct(tpot, 50), "P90": pct(tpot, 90)}
out["latency"] = lat

# ---- cache ----
pairs = [r for r in ok if isinstance(r.get("usage_final", {}).get("prompt_tokens"), int)
         and isinstance(r["usage_final"].get("prompt_tokens_details", {}).get("cached_tokens"), int)]
cache = {"valid_pairs": len(pairs), "coverage_of_completed": len(pairs), "pairs_invalid": len(ok) - len(pairs)}
tot = {"all": [0, 0]}
for ab in ("A", "B"):
    g = [r for r in pairs if r["ab"] == ab]
    sp = sum(r["usage_final"]["prompt_tokens"] for r in g)
    sc = sum(r["usage_final"]["prompt_tokens_details"]["cached_tokens"] for r in g)
    cache[ab] = {"n": len(g), "sum_prompt": sp, "sum_cached": sc,
                 "ratio": round(sc / sp, 4) if sp else None,
                 "cached_gt0": sum(1 for r in g if r["usage_final"]["prompt_tokens_details"]["cached_tokens"] > 0)}
    tot["all"] = [tot["all"][0] + sp, tot["all"][1] + sc]
cache["all"] = {"n": len(pairs), "sum_prompt": tot["all"][0], "sum_cached": tot["all"][1],
                "ratio": round(tot["all"][1] / tot["all"][0], 4),
                "cached_gt0": sum(1 for r in pairs if r["usage_final"]["prompt_tokens_details"]["cached_tokens"] > 0)}
out["cache"] = cache

# ---- 5-min buckets (planned historical offsets) ----
b = defaultdict(lambda: {"sent": 0, "ok": 0, "fail": 0, "sumP": 0, "sumC": 0, "ttft": []})
for r in rows:
    k = int(plan[r["record_id"]]["offset_s"] // 300)
    b[k]["sent"] += 1
    if r["status"] == "completed":
        b[k]["ok"] += 1
        b[k]["sumP"] += r["usage_final"]["prompt_tokens"]
        b[k]["sumC"] += r["usage_final"]["prompt_tokens_details"]["cached_tokens"]
        b[k]["ttft"].append(r["t_first_gen_ms"])
    else:
        b[k]["fail"] += 1
out["buckets"] = [{"bucket_min": k * 5, **{kk: vv for kk, vv in d.items() if kk != "ttft"},
                   "cache_ratio": round(d["sumC"] / d["sumP"], 4) if d["sumP"] else None,
                   "ttft_P50_ms": pct(d["ttft"], 50) if d["ttft"] else None} for k, d in sorted(b.items())]

# ---- failures ----
out["failures"] = {
    "statuses": dict(Counter(r["status"] for r in bad)),
    "http_status": dict(Counter(r.get("http_status") for r in bad)),
    "req_bytes_min_med_max": [min(r["req_bytes"] for r in bad),
                              sorted(r["req_bytes"] for r in bad)[len(bad)//2],
                              max(r["req_bytes"] for r in bad)],
    "src_model": dict(Counter(r["src_model"] for r in bad)),
    "error_bodies_all_empty": all(r.get("error_body") == "" for r in bad),
    "x_ma_request_id_present": sum(1 for r in bad if r.get("x_ma_request_id")),
    "first_byte_ms_min_max": [min(r["t_first_byte_ms"] for r in bad), max(r["t_first_byte_ms"] for r in bad)],
    "max_prompt_tokens_among_completed": max(r["usage_final"]["prompt_tokens"] for r in ok),
    "finish_reasons_completed": dict(Counter(r.get("finish_reason") for r in ok)),
    "tool_calls_completed": sum(1 for r in ok if r.get("tool_calls", 0) > 0),
    "empty_output": sum(1 for r in ok if r.get("empty_output")),
}

for f in ("results.jsonl", "events.jsonl", "inflight.jsonl", "run_start.json", "run_final_state.json",
          "stop_event.json", "progress.json", "replay_client.py", "analyze_p3_3.py",
          "selected_requests.jsonl", "verification.json", "preflight_case.py"):
    p = os.path.join(P3, f)
    if os.path.exists(p): out["shas"][f] = sha256(p)

json.dump(out, open(os.path.join(P3, "summary_metrics.json"), "w"), indent=1, ensure_ascii=False)
print(json.dumps(out, indent=1, ensure_ascii=False))
```

**产物 SHA256**（analyze_p3_3.py 尾部自动计算，亦存 summary_metrics.json）：

`8802450e57f6ebb84d05af04c976b9dc7a9eed24a7559ec7c73ae3792c285420` `replay_client.py`
`951bfa0385438063622f6ee6cca43c0243e3ef1ed194d2c982d2e1d2d69949af` `analyze_p3_3.py`
`fd9dcc28049bcb7e13e66389404a9bf225cbc8c76c6dcc7fa18586d1026c4163` `preflight_case.py`
`d99dbc417dda9b4ad84d35ef6121eddb3c2ccad2e33951019e260511d99c6ba0` `selected_requests.jsonl`
`f1b082b889860924d873beccc093ff26955d6871f4b2c8fa45c947d19681437a` `verification.json`
`9d4441ce0009ec9b6bad111144f5ad23bde6d9c342d2541d7be8f406b6c088e0` `results.jsonl`
`152866dbaeca85c0f66359035edca28ea4f4633854fc9091239fbf492ffde9bb` `events.jsonl`
`d8afb94d32c6e57a929c866f0ed9a1f1be387d61221bd5599aecb7fd17bf20ff` `inflight.jsonl`
`bdd3d3b9e32271e447fbb2763230c3b64b157ad5c8754673efb448cd98a1a99b` `progress.json`
`1590ca5bd6883c86f9e341bd2351866aeaf33e4db37b62d83d77fc60a0a55f15` `run_start.json`
`7bbb72e506dab36e4bfa2d416fb34ca7d6b8cae51aa624044437a3534c14bae7` `run_final_state.json`
`ce4183f52212b6b445b9b84c77028798ceca545037ff250339c0ef607c401dee` `stop_event.json`
`9135da2b353fc14e0d920021c801bec5193eee7f01d6aed5874169de4e2368cd` `summary_metrics.json`

## 7. 结果解释

**统计事实**（全部来自 154 条已发记录，warmup 前 354.8s）：

- 134 完成且 100% 取得有效 usage 配对；接口明确上报 prompt 级缓存复用，合计 57.2%，单条最高 96.0%。
- 客户端 TTFT P50 3.73s、P99 42.7s；A（大体量）P50 15.0s 显著高于 B 2.4s；完成耗时 P99 296.7s（大 prompt 预填充主导）。
- 20/154（13.0%）HTTP 400，**全部 appid A**、全部 128K 别名大体量请求；响应体为空但带 MA 请求 ID。

**解释**（基于证据的推断）：

- 400 与"prompt 超过部署上下文上限"一致：完成侧 prompt_tokens 上限 97,688（body 至 330KB，ASCII 密度高 token 少），400 侧 body 257KB+ 且为高密度文本；但 400 无 usage、无错误正文，token 数不可得，**无法从客户端证实**。
- 缓存复用来自静态重放中相同/共享前缀的自然命中（历史对话延续、系统提示复用），属接口真实上报值；它证明"重放条件下该 MA 的前缀缓存可用且被命中"，**不是** TokenScope 理想命中率，也不构成对生产历史基线的对比（未取得）。
- A/B 差异主要由输入体量分布驱动（A 组 ΣP/条=44.3K token vs B 15.1K），不当作用 appid 级服务差异结论。

**待验证假设**：① 400=上下文超限（需 MA 侧日志或一条手工小样本对照——本轮未做、不做）；② 服务端 ttft/tpot 单位为毫秒（量级与客户端吻合，未文档化不换算）；③ 若修复 c2 窗口后重跑，是否在更早的第 20 终态停止（离线复算表明会）——即**本数据形态下任何符合规格的客户端都会在 warmup 极早期停止**，除非 400 根因先解决。

**能力边界**：本轮不能外推 MaaS 整体容量、业务无损、任务/卡分钟；"能跟上节奏"仅在 354.8s/154 条样本内成立（偏差 ≤2.21ms、在途峰值 33<64）；未观察到 c1/c3/c4/c5 触发，不代表不会在更长时间尺度触发。

## 8. 保护与未执行记录

- 原服务/数据未动：未改 TokenScope 产品代码与锁文件、未修 GPU 驱动、未部署/构建/重启/清缓存、未重跑监控、未启动工具业务动作（59 条 tool_calls 响应仅计为模型请求完成，**未执行任何工具**）、未 commit/push。
- 每 record_id 至多发送一次：唯一性核验通过；20 个 400 与 11 条停止时在途请求均未重发；进程退出后未恢复发送。
- 停止后处置：停新发→在途自然排空（116s）→无取消；run_final_state.json 落盘后进程正常退出（exit 0）。
- **客户端缺陷披露**：c2 滑窗只记失败不记完成（record_terminal 的 completed 分支未向 S["last20"] 追加 True），等效把"最近20终态中失败≥5"实现成"累计第20个失败即停"。影响：本应第 20 个终态停止的运行多发了 134 条（其中 129 条完成）——多发的每条仍是一次性、按计划序、完整终态记录，数据有效性不受影响，但**发送范围超出了正确 c2 语义的授权范围**，如实记录。修复属"运行前修正"，按规格不在运行中边改边补发，本轮不修不续。
- 无凭据泄漏：全部运行产物（脚本/日志/JSONL）grep `sk-` 零命中（本报告仅含密钥提取**正则模式**与注入命令，无任何密钥值）；鉴权仅环境变量注入。
- 供用户决定的后续问题（本轮不自动执行）：① 是否先与 MA 侧核对 400 根因（上下文上限/网关限制）再决定重跑；② 是否修复 c2 窗口语义后授权第二轮完整重放（若 400 根因未除，任何正确实现仍将在 warmup 初期停止）；③ 是否需要把 20 条 400 的 record_id 清单单独导出给华为侧核对（清单已在 results.jsonl，可一键导出）；④ measurement 阶段指标在本轮完全缺失，是否接受以"修复后第二轮"补齐。

---

*生成：Claude Code（glm5.3-private 驱动），2026-11-15T12:10Z；全部数字由 analyze_p3_3.py 从运行产物计算，可复算。*