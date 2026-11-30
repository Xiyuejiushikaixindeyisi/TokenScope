# HUAWEI_V4_P3_2_ENDPOINT_METRICS_PROBE_OFFLINE.md（外网自包含版）

> 
> **文档性质**：本文档为离线自包含证据包，供外网机阅读，不依赖任何内网文件系统。所有关键证据（脱敏请求报文、三条完整SSE流原文、逐网络读单调时钟时间戳、响应头、分析结果、完整探查脚本、SHA256）均已嵌入正文。
> **脱敏声明**：全文不含 Authorization/Cookie/密钥/个人凭据；线上报文中 Authorization 一律以 `<redacted>` 呈现。
> **探查时间**：2026-11-15 10:25–10:31 UTC；**源证据目录**（内网）：`/mnt/esfs/zhangxiyue/DSK_11.15/artifacts/maas_pilot/p3-2-20261115T102500Z/`。
> **目标接口**：`[http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions](http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions)`

---

## 0. 结论速览

1. **接口可调用，完成有效模型调用**：3 次串行 POST（并发1、零重试、预算6次中仅用3次）全部 `HTTP 200` + `text/event-stream`，生成 `1 2 3 4 5 6 7 8 9 10`，`finish_reason="stop"`，均读至 `[DONE]` 与 EOF，流完整。
2. **必需参数（已验证）**：Bearer 鉴权 + `Content-Type: application/json` + `model="DeepSeek-V4-Flash"`（基础名，不带方案名的 `-0731` 后缀）+ `messages` + `stream=true`。
3. **cached token / TTFT / TPOT 可取得，但必须显式传 `stream_options:{"include_usage":true}`**：
   - 不传则**整条流没有任何 usage**（r1 全部 13 个事件核对无果）；
   - 传了则在**倒数第二个数据事件**返回：finish_reason 事件之后、`data: [DONE]` 之前，一个 `choices:[]` 的独立统计事件，含 `usage.prompt_tokens_details.cached_tokens`、`usage.ttft`、`usage.tpot` 及三个 token 计数。
4. **同事线索"可能在最后一个chunk返回"——属实但需精确化**：统计既不在 finish_reason 事件内、也不是 `[DONE]`；实测协议顺序为 `内容事件… → finish_reason 事件 → choices=[] 统计事件 → [DONE] → chunked终止块 → EOF`。**采集端见到 finish_reason 必须继续读完，否则丢全部统计**。
5. `ttft/tpot` 单位未在任何可见文档中写明（809/848、25/25）；客户端三种独立口径交叉验证与"毫秒"解释吻合（§6.3），但仍按"接口上报，含义/单位待核"报告。
6. 本探查为 3 次合成短请求，仅证明**协议与指标可观测性**；不构成生产命中率/容量/收益证据，不宣称可承载 0.43 或 1.2 req/s，不宣称集中路由收益已通过。

---

## 1. 探查设计与执行边界

- 并发 1，串行；每次调用零重试；模型请求预算 6 次，**实际用 3 次**（r1/r2/r3），已得明确结果即停；单次等待上限 120s（实测最长 6.007s）。
- 输出上限 `max_tokens=64`（探查开销限制，非业务参数）；`temperature=0`；短合成提示词（数数）。
- 客户端为**纯 Python 3.12.13 stdlib socket 裸 HTTP/1.1**（不用 requests/openai SDK，避免封装丢弃末尾 `choices:[]` 统计事件）；逐网络 `recv` 记录 `time.monotonic()`；响应按 `Transfer-Encoding: chunked` 解帧后按 SSE 空行分界解析。
- 运行环境：`devserver-bms-2bd54a17-5`（aarch64, Linux 5.10.0-136.12.0.86.hce2, root, 系统时钟UTC）。DNS：`aigateway.huawei.com → 7.192.202.115`。
- 鉴权来源：同网关历史已批准调用配置（GLM-V5 / GLM-V5.1 共用同一 Bearer key），经环境变量注入，从不落盘。`model` 取值依据：同网关既有调用均用基础名（`GLM-V5`、`GLM-V5.1`），故对方案名 `DeepSeek-V4-Flash-0731` 取基础名首试即被接受。

### 请求清单

| # | 标签 | 差异（目的） | 发送(UTC) | 状态 | X-Ma-Request-Id | 流完整性 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | r1_base | 基础流式（可达性/协议/model） | 10:26:12 | 200 OK | `df3c9955-36d7-424d-b6d0-96330796c710` | 完整（[DONE]+EOF，**无usage**） |
| 2 | r2_include_usage | +`stream_options.include_usage=true`（统计开关） | 10:29:52 | 200 OK | `5681abbb-4432-4aea-a6ad-84622e3716bd` | 完整（含usage事件） |
| 3 | r3_repeat | 与 r2 **逐字节相同**（请求体文件同SHA256；复核稳定性/cached） | 10:30:35 | 200 OK | `2b2a7c5e-bdea-4efa-92e1-03d72b44b06e` | 完整（含usage事件） |

成功 3 / 失败 0 / 超时 0。观察注（单样本，不下结论）：r1 首字节 5.493s 明显慢于 r2/r3 的 0.886s/0.919s，疑似 MA 冷态/预热。

---

## 2. 已验证的请求报文（脱敏）

### 2.1 r1 请求（基础流式）

```
POST /d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions HTTP/1.1
Host: aigateway.huawei.com
Authorization: Bearer <redacted>
Content-Type: application/json
Accept: text/event-stream
Content-Length: 213
Connection: close

{"model": "DeepSeek-V4-Flash", "messages": [{"role": "user", "content": "请从1数到10，只输出阿拉伯数字，用空格分隔，不要解释。"}], "stream": true, "temperature": 0, "max_tokens": 64}
```

### 2.2 r2 / r3 请求（二者逐字节相同，SHA256 `98f8eb57da33ae061f45fed44f4ec57ca175379dd011952bba281e5736bce263`）

```
POST /d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions HTTP/1.1
Host: aigateway.huawei.com
Authorization: Bearer <redacted>
Content-Type: application/json
Accept: text/event-stream
Content-Length: 250
Connection: close

{"model": "DeepSeek-V4-Flash", "messages": [{"role": "user", "content": "请从1数到10，只输出阿拉伯数字，用空格分隔，不要解释。"}], "stream": true, "temperature": 0, "max_tokens": 64, "stream_options": {"include_usage": true}}
```

---

## 3. r1 完整证据（基础流式：无 usage）

### 3.1 响应头（逐字）

```
HTTP/1.1 200 OK
Date: Sun, 15 Nov 2026 10:26:17 GMT
Content-Type: text/event-stream; charset=utf-8
Transfer-Encoding: chunked
Connection: close
X-AIGateway-TraceId: 7909a99831514593816181373e8441b5
Cache-Control: no-cache
X-Ma-Request-Id: df3c9955-36d7-424d-b6d0-96330796c710
X-Modelarts-Instance-Group-Id: cdffa000-828f-4092-b0ae-14221bfacd4d
X-Traceid: 9e50ac34-fa23-43c1-85e0-780d0c117ee6
```

注：`X-Ma-Request-Id` 与响应体每事件 `id`（`chatcmpl-df3c9955-…`）一致——响应级请求关联ID可直接取用。

### 3.2 逐网络读（自发送前的 time.monotonic 秒；一次 recv ≠ 一个SSE事件）

| read# | t(s) | bytes |  | read# | t(s) | bytes |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 5.492849 | 585(含首2事件) |  | 7 | 5.847455 | 273 |
| 1 | 5.537542 | 273 |  | 8 | 5.899225 | 273 |
| 2 | 5.588943 | 273 |  | 9 | 5.951251 | 274 |
| 3 | 5.640854 | 273 |  | 10 | 6.005832 | 334 |
| 4 | 5.692340 | 273 |  | 11 | 6.006051 | 18 |
| 5 | 5.743937 | 273 |  | 12 | 6.006721 | 5 |
| 6 | 5.795723 | 273 |  | — | 6.006733 | EOF |

原始响应体 3400B（chunked，12个HTTP chunk承载13个SSE事件：首个chunk含角色事件+首内容事件两个）；解帧后 3313B。

### 3.3 完整SSE流（解chunked后逐字，13个事件）

```
data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "logprobs": null, "finish_reason": null}], "prompt_token_ids": null, "prompt_text": null}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": "1"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 2"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 3"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 4"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 5"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 6"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 7"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 8"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 9"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 10"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-df3c9955-36d7-424d-b6d0-96330796c710", "object": "chat.completion.chunk", "created": 1794738377, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {}, "logprobs": null, "finish_reason": "stop", "stop_reason": null, "token_ids": null}], "system_fingerprint": "vllm-0.23.0-tp8-ep-7c874ed7"}

data: [DONE]
```

**r1 关键结论：无 `stream_options` 时，finish_reason 事件之后直接就是 `[DONE]`，整条流无任何 usage/性能字段。**

---

## 4. r2 完整证据（include_usage=true：末尾统计事件出现）

### 4.1 响应头（逐字）

```
HTTP/1.1 200 OK
Date: Sun, 15 Nov 2026 10:29:53 GMT
Content-Type: text/event-stream; charset=utf-8
Transfer-Encoding: chunked
Connection: close
X-AIGateway-TraceId: c98320afb1994c1480381ebe0715c6b0
Cache-Control: no-cache
X-Ma-Request-Id: 5681abbb-4432-4aea-a6ad-84622e3716bd
X-Modelarts-Instance-Group-Id: cdffa000-828f-4092-b0ae-14221bfacd4d
X-Traceid: 7ad9821d-7ac8-46e9-a238-6e5fa04a4f0c
```

### 4.2 逐网络读

| read# | t(s) | bytes |  | read# | t(s) | bytes |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0.885847 | 585 |  | 8 | 1.289943 | 273 |
| 1 | 0.933113 | 273 |  | 9 | 1.340638 | 274 |
| 2 | 0.983828 | 273 |  | 10 | 1.392998 | 281 |
| 3 | 1.035000 | 273 |  | 11 | 1.393222 | 375 |
| 4 | 1.086019 | 273 |  | 12 | 1.393379 | 18 |
| 5 | 1.143093 | 273 |  | 13 | 1.394063 | 5 |
| 6 | 1.188199 | 273 |  | — | 1.394075 | EOF |
| 7 | 1.239502 | 273 |  |  |  |  |

原始体 3722B（13个HTTP chunk）→ 解帧 3628B、14个SSE事件。read 10=finish事件、read 11=**usage统计事件**、read 12=`[DONE]`——三个各自独立的网络读，统计事件确在 finish 之后、`[DONE]` 之前。

### 4.3 完整SSE流（解chunked后逐字，14个事件；⭐=统计事件）

```
data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "logprobs": null, "finish_reason": null}], "prompt_token_ids": null, "prompt_text": null}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": "1"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 2"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 3"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 4"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 5"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 6"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 7"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 8"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 9"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 10"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {}, "logprobs": null, "finish_reason": "stop", "stop_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-5681abbb-4432-4aea-a6ad-84622e3716bd", "object": "chat.completion.chunk", "created": 1794738593, "model": "DeepSeek-V4-Flash", "choices": [], "usage": {"prompt_tokens": 23, "total_tokens": 43, "completion_tokens": 20, "prompt_tokens_details": {"cached_tokens": 0}, "ttft": 809, "tpot": 25}, "system_fingerprint": "vllm-0.23.0-tp8-ep-7c874ed7"}   ⭐ 统计事件（choices=[]）

data: [DONE]
```

---

## 5. r3 完整证据（与 r2 逐字节相同请求体的复核）

### 5.1 响应头（逐字；落点与 r1/r2 同一实例组）

```
HTTP/1.1 200 OK
Date: Sun, 15 Nov 2026 10:30:36 GMT
Content-Type: text/event-stream; charset=utf-8
Transfer-Encoding: chunked
Connection: close
X-AIGateway-TraceId: 1e340c851b834cdaa9d807b1809f7422
Cache-Control: no-cache
X-Ma-Request-Id: 2b2a7c5e-bdea-4efa-92e1-03d72b44b06e
X-Modelarts-Instance-Group-Id: cdffa000-828f-4092-b0ae-14221bfacd4d
X-Traceid: 0c5888d6-7620-4639-91ff-357b26321466
```

### 5.2 逐网络读

| read# | t(s) | bytes |  | read# | t(s) | bytes |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0.919434 | 585 |  | 8 | 1.328393 | 273 |
| 1 | 0.967789 | 273 |  | 9 | 1.380470 | 274 |
| 2 | 1.018884 | 273 |  | 10 | 1.433960 | 281 |
| 3 | 1.071297 | 273 |  | 11 | 1.434153 | 375 |
| 4 | 1.122403 | 273 |  | 12 | 1.434186 | 18 |
| 5 | 1.172862 | 273 |  | 13 | 1.435102 | 5 |
| 6 | 1.224194 | 273 |  | — | 1.435142 | EOF |
| 7 | 1.276009 | 273 |  |  |  |  |

### 5.3 完整SSE流（解chunked后逐字，14个事件；与 r2 结构逐事件一致，仅 id/created/ttft 不同）

```
data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "logprobs": null, "finish_reason": null}], "prompt_token_ids": null, "prompt_text": null}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": "1"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 2"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 3"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 4"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 5"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 6"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 7"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 8"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 9"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {"content": " 10"}, "logprobs": null, "finish_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [{"index": 0, "delta": {}, "logprobs": null, "finish_reason": "stop", "stop_reason": null, "token_ids": null}]}

data: {"id": "chatcmpl-2b2a7c5e-bdea-4efa-92e1-03d72b44b06e", "object": "chat.completion.chunk", "created": 1794738636, "model": "DeepSeek-V4-Flash", "choices": [], "usage": {"prompt_tokens": 23, "total_tokens": 43, "completion_tokens": 20, "prompt_tokens_details": {"cached_tokens": 0}, "ttft": 848, "tpot": 25}, "system_fingerprint": "vllm-0.23.0-tp8-ep-7c874ed7"}   ⭐ 统计事件

data: [DONE]
```

### 5.4 r2 vs r3 统计复核

| 字段 | r2 | r3 | 稳定性 |
| --- | --- | --- | --- |
| `usage.prompt_tokens` | 23 | 23 | 一致 |
| `usage.completion_tokens` | 20 | 20 | 一致 |
| `usage.total_tokens` | 43 | 43 | 一致（=23+20 自洽） |
| `usage.prompt_tokens_details.cached_tokens` | **0** | **0** | 一致（重复请求仍0，见§6.2解释） |
| `usage.ttft` | 809 | 848 | 波动 +39（单位待核） |
| `usage.tpot` | 25 | 25 | 一致 |
| `system_fingerprint` | `vllm-0.23.0-tp8-ep-7c874ed7` | 同 | 同一后端指纹 |
| 末尾统计事件是否出现 | 是（倒数第2数据事件） | 是 | 稳定复现 |

---

## 6. 指标分析

### 6.1 观测到的字段路径全集（原名/类型/样例）

| 字段路径 | 类型 | 样例值 | 出现位置 |
| --- | --- | --- | --- |
| `choices[0].delta.content` | string | `"1"`、`" 2"` … `" 10"` | 每个生成内容事件 |
| `choices[0].delta.role` | string | `"assistant"` | 仅首事件 |
| `choices[0].finish_reason` | string | `"stop"` | finish 事件 |
| `choices[0].stop_reason` | null | `null` | 各事件（恒空槽位） |
| `choices[0].token_ids` | null | `null` | 各内容事件（恒空槽位） |
| `prompt_token_ids`（顶层） | null | `null` | 仅首事件（恒空槽位，r1/r2/r3 皆然） |
| `prompt_text`（顶层） | null | `null` | 仅首事件（恒空槽位） |
| `usage.prompt_tokens` | int | 23 | 统计事件（需 include_usage） |
| `usage.completion_tokens` | int | 20 | 同上 |
| `usage.total_tokens` | int | 43 | 同上 |
| `usage.prompt_tokens_details.cached_tokens` | int | 0、0 | 同上 |
| `usage.ttft` | int | 809、848（单位未写明） | 同上 |
| `usage.tpot` | int | 25、25（单位未写明） | 同上 |
| `system_fingerprint` | string | `vllm-0.23.0-tp8-ep-7c874ed7` | finish/统计事件 |
| `id` / `created` / `model` / `object` | string/int | `chatcmpl-…` / 1794738593 / `DeepSeek-V4-Flash` / `chat.completion.chunk` | 每事件 |
| 响应头 `X-Ma-Request-Id`、`X-Modelarts-Instance-Group-Id`、`X-AIGateway-TraceId`、`X-Traceid` | string | 见 §3.1/§4.1/§5.1 | 响应头 |

未观测到：`reasoning_content`/`reasoning` 增量、`tool_calls` 增量（本探查未发工具请求）、排队/队列时长字段、GF/GB 级指标、SSE 注释/心跳行。r1 的 13 事件与 r2/r3 的 14 事件均逐一归类核对，无遗漏。

### 6.2 观测能力表

| 指标 | 字段路径 | 来源 | 原值与单位 | 含义确认 | 有效请求数 | 重放可采集 |
| --- | --- | --- | --- | --- | --- | --- |
| 输入/输出/总Token | `usage.{prompt,completion,total}_tokens` | 接口（末尾统计事件） | 23/20/43，int，token | 确认（自洽） | 2 | 可（需 include_usage） |
| 实际缓存Token | `usage.prompt_tokens_details.cached_tokens` | 接口 | 0、0，int，token | 路径/类型确认；"实际复用"语义按命名与OpenAI兼容惯例推定，现场无文档明示 | 2 | 可 |
| 服务端TTFT | `usage.ttft` | 接口 | 809、848，int，**单位未写明** | 接口上报；计时起止（是否含网关排队）未知 | 2 | 可 |
| 服务端TPOT | `usage.tpot` | 接口 | 25、25，int，**单位未写明** | 接口上报；口径（均值/每token）未知 | 2 | 可 |
| 客户端TTFT等 | 客户端单调时钟 | 客户端计算 | 见 §6.3 | 确认（自定义口径） | 3 | 可（同法） |
| 客户端平均TPOT估计 | (末生成事件−首生成事件)/(N−1) | 客户端计算 | 23.94 / 24.27 ms | 估计值（条件与误差见 §6.3） | 2 | 可 |
| 模型/请求ID/落点 | `model`、`id`、`X-Ma-Request-Id`、`X-Modelarts-Instance-Group-Id` | 接口（头+体） | 见上 | 确认 | 3 | 可 |
| 排队/GB-GF耗时 | 无对应字段 | — | — | — | — | 需日志侧另核 |

**0/缺失/null 严格区分**：`cached_tokens` 是**显式 0**（字段存在、值0），非缺失、非null。两次逐字节相同请求后仍为0：23 token 小提示可能未达缓存条件；**cached=0 不构成"系统无缓存"的证据，字段存在也不证明生产命中率**。约束检验：`0 ≤ cached(0) ≤ prompt(23)` 成立；样例比值 cached/prompt = 0/23 = 0（探查样例，非生产命中率）。

### 6.3 客户端计时（单调时钟，自发送前起算，ms；"首个生成内容"=首个 `delta.content` 非空事件；本例无推理/工具增量，用户可见首字同此口径）

| 请求 | 首字节 | 首个生成内容 | 末个生成内容 | finish | usage事件 | [DONE] | EOF/全程 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| r1 | 5492.8 | 5492.8（与首字节同读） | 5951.3 | 6005.8 | —（无usage） | 6006.1 | 6006.7 |
| r2 | 885.8 | 885.8 | 1340.6 | 1393.0 | 1393.2 | 1393.4 | 1394.1 |
| r3 | 919.4 | 919.4 | 1380.5 | 1434.0 | 1434.2 | 1434.2 | 1435.1 |

- 客户端"发送→首个生成内容"：r2=885.8ms、r3=919.4ms；完整响应耗时（发送→EOF）：r2=1394.1ms、r3=1435.1ms。**均为客户端观测**，含网关转发与网络，不等同 GF/引擎计时。
- **客户端平均TPOT估计**（条件满足：流完整、N=usage.completion_tokens=20>1、首末生成事件明确、无隐藏推理）：
  - r2 = (1340.638−885.847)/(20−1) = **23.94ms**
  - r3 = (1380.470−919.434)/19 = **24.27ms**
  - 误差说明：20 token 分布在 10 个内容事件（多 token 合并事件），网络缓冲使估计趋于平滑；相邻 chunk 间隔（实测 45.2–57.1ms，均值≈50.5ms）**不是**每 token 耗时。
- **ttft/tpot 单位交叉验证**（仅示量级一致，不据此定单位）：①客户端"发送→首内容"885.8/919.4ms vs `ttft` 809/848，差 72–77ms（合理网关+网络开销）；②客户端平均TPOT估计 23.94/24.27 vs `tpot` 25；③相邻内容事件间隔≈50ms ≈ 2 token/事件 × 25ms/-token。三口径吻合——**与毫秒解释一致，正式换算前仍需网关侧文档/日志确认**。

---

## 7. 落点核对（已核/未核分列）

**已核（响应头+响应体，三次一致）**：

- `X-Modelarts-Instance-Group-Id: cdffa000-828f-4092-b0ae-14221bfacd4d`（r1/r2/r3 相同）；
- `X-Ma-Request-Id` == 响应体 `id` 中的 uuid（逐请求相等）；
- `system_fingerprint` 恒为 `vllm-0.23.0-tp8-ep-7c874ed7`（后端 vLLM 0.23.0，tp8+ep）；
- `X-AIGateway-TraceId` / `X-Traceid` 可作网关侧日志关联。

**未核（响应不证明，需另行安排）**：该 Instance-Group 是否即"独占MA"；URL 路径 UUID 与 MA/部署清单的正式映射；GB/GF 拓扑与排队构成；部署方案名 `DeepSeek-V4-Flash-0731` 与本实例的对应关系。本探查未改任何生产配置、未扫描其他接口。

---

## 8. 完整探查脚本（与内网证据文件逐字节一致，SHA256 见 §9）

### 8.1 probe_stream.py — 单请求裸socket采集（一次运行=一次请求，零重试，凭据仅从环境变量读）

```
#!/usr/bin/env python3
"""P3-2 endpoint metrics probe.

One invocation == exactly one model request (no retry). Reads the whole
stream at the raw-byte level, timestamps every network read with a monotonic
clock, then re-parses the concatenated bytes as SSE offline.

Credentials: read ONLY from env AIGW_API_KEY. Nothing secret is written to
disk or stdout.
"""
import json
import os
import socket
import ssl
import sys
import time

URL = os.environ["PROBE_URL"]
MODEL = os.environ["PROBE_MODEL"]
LABEL = os.environ.get("PROBE_LABEL", "probe")
OUTDIR = os.environ["PROBE_OUT"]
API_KEY = os.environ["AIGW_API_KEY"]
TIMEOUT = float(os.environ.get("PROBE_TIMEOUT", "120"))
EXTRA = json.loads(os.environ.get("PROBE_EXTRA_BODY", "{}"))
MAX_TOKENS = int(os.environ.get("PROBE_MAX_TOKENS", "64"))

BODY = {
    "model": MODEL,
    "messages": [
        {"role": "user", "content": "请从1数到10，只输出阿拉伯数字，用空格分隔，不要解释。"}
    ],
    "stream": True,
    "temperature": 0,
    "max_tokens": MAX_TOKENS,
}
BODY.update(EXTRA)

PROMPT_TOK_BOUNDARY = None  # boundary string cache not needed for probe

def now_pair():
    return time.monotonic(), time.time()

def main():
    os.makedirs(OUTDIR, exist_ok=True)
    # ---- build exact wire request (no library beyond stdlib) ----
    from urllib.parse import urlparse
    p = urlparse(URL)
    host, port, path = p.hostname, p.port or (443 if p.scheme == "https" else 80), p.path + ("?" + p.query if p.query else "")
    payload = json.dumps(BODY, ensure_ascii=False).encode("utf-8")
    wire_headers = [
        f"POST {path} HTTP/1.1",
        f"Host: {host}",
        "Authorization: Bearer <redacted>",
        "Content-Type: application/json",
        "Accept: text/event-stream",
        f"Content-Length: {len(payload)}",
        "Connection: close",
    ]
    with open(os.path.join(OUTDIR, f"{LABEL}_request_wire.txt"), "w") as f:
        f.write("\r\n".join(wire_headers) + "\r\n\r\n" + payload.decode("utf-8") + "\n")
    with open(os.path.join(OUTDIR, f"{LABEL}_request_body.json"), "w") as f:
        json.dump(BODY, f, ensure_ascii=False, indent=2)

    raw = socket.create_connection((host, port), timeout=TIMEOUT)
    if p.scheme == "https":
        ctx = ssl.create_default_context()
        raw = ctx.wrap_socket(raw, server_hostname=host)
    req = (
        f"POST {path} HTTP/1.1\r\n"
        f"Host: {host}\r\n"
        f"Authorization: Bearer {API_KEY}\r\n"
        "Content-Type: application/json\r\n"
        "Accept: text/event-stream\r\n"
        f"Content-Length: {len(payload)}\r\n"
        "Connection: close\r\n\r\n"
    ).encode("utf-8") + payload

    t_send_m, t_send_w = now_pair()
    raw.sendall(req)

    reads = []  # {i, mono, wall, n_bytes}
    chunks = []
    status_line = None
    headers_blob = []
    body_started = False
    header_buf = b""
    total = 0
    first_byte = None
    while True:
        try:
            data = raw.recv(65536)
        except socket.timeout:
            reads.append({"i": len(reads), "mono": round(time.monotonic() - t_send_m, 6),
                          "wall": time.time(), "n_bytes": -1, "note": "recv timeout"})
            break
        if not data:
            reads.append({"i": len(reads), "mono": round(time.monotonic() - t_send_m, 6),
                          "wall": time.time(), "n_bytes": 0, "note": "EOF"})
            break
        m, w = now_pair()
        if first_byte is None:
            first_byte = {"mono_since_send": round(m - t_send_m, 6), "wall": w}
        if not body_started:
            header_buf += data
            if b"\r\n\r\n" in header_buf:
                head, _, rest = header_buf.partition(b"\r\n\r\n")
                body_started = True
                lines = head.decode("utf-8", "replace").split("\r\n")
                status_line = lines[0]
                headers_blob = lines[1:]
                data = rest
                if not data:
                    reads.append({"i": len(reads), "mono": round(m - t_send_m, 6), "wall": w,
                                  "n_bytes": 0, "note": "headers only"})
                    continue
            else:
                reads.append({"i": len(reads), "mono": round(m - t_send_m, 6), "wall": w,
                              "n_bytes": len(data), "note": "header fragment"})
                continue
        chunks.append(data)
        reads.append({"i": len(reads), "mono": round(m - t_send_m, 6), "wall": w,
                      "n_bytes": len(data), "note": ""})
        total += len(data)
    t_end_m, t_end_w = now_pair()
    raw.close()

    body = b"".join(chunks)
    with open(os.path.join(OUTDIR, f"{LABEL}_response_raw.bin"), "wb") as f:
        f.write(body)
    meta = {
        "label": LABEL,
        "url_host": f"{host}:{port}",
        "url_path": path,
        "model_field": MODEL,
        "send_wall_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t_send_w)),
        "timeout_s": TIMEOUT,
        "status_line": status_line,
        "response_headers": headers_blob,
        "first_byte": first_byte,
        "end_mono_since_send": round(t_end_m - t_send_m, 6),
        "end_wall_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t_end_w)),
        "total_body_bytes": total,
        "reads": reads,
    }
    with open(os.path.join(OUTDIR, f"{LABEL}_net_reads.json"), "w") as f:
        json.dump(meta, f, indent=2)
    # console digest
    print("== PROBE", LABEL, "==")
    print("status:", status_line)
    print("body bytes:", total, " reads:", len(reads))
    print("first_byte_s:", None if first_byte is None else first_byte["mono_since_send"],
          " end_s:", round(t_end_m - t_send_m, 3))
    tail = body[-600:].decode("utf-8", "replace")
    print("---- body tail (last 600 chars) ----")
    print(tail)

if __name__ == "__main__":
    sys.exit(main())
```

### 8.2 analyze_stream.py — 离线解chunked+SSE事件化+归类+时点归因（不联网）

```
#!/usr/bin/env python3
"""Offline SSE/event analysis for a captured raw response body.

Usage: analyze_stream.py <label> <outdir>

Reads <label>_response_raw.bin + <label>_net_reads.json, parses the byte
stream into SSE events (handling split reads / comment lines / data: lines),
attributes each event to the network read in which its last byte arrived,
classifies it, and writes <label>_events.json + <label>_summary.json.
Purely offline: no network access.
"""
import json
import sys

LABEL, OUTDIR = sys.argv[1], sys.argv[2]
P = lambda n: f"{OUTDIR}/{LABEL}_{n}"

raw_body = open(P("response_raw.bin"), "rb").read()
meta = json.load(open(P("net_reads.json")))

# cumulative byte offsets of body reads (only reads with n_bytes>0 after headers)
body_reads = [r for r in meta["reads"] if r["n_bytes"] > 0]
offsets = []  # (start,end,mono_since_send)
cur = 0
for r in body_reads:
    offsets.append((cur, cur + r["n_bytes"], r["mono"]))
    cur += r["n_bytes"]
assert cur == len(raw_body), f"read bytes {cur} != body {len(raw_body)}"

def _mono_at_raw(off):
    for s, e, m in offsets:
        if s <= off < e:
            return m
    return offsets[-1][2] if offsets else None

hdr = [h for h in meta.get("response_headers", []) if h.lower().startswith("transfer-encoding")]
if hdr and "chunked" in hdr[0].lower():
    # de-chunk, keeping map dechunked_offset -> raw_offset
    seg = []  # (dc_start, dc_end, raw_start)
    dc = []   # de-chunked byte chunks
    dc_total = 0
    i = 0
    n = len(raw_body)
    while i < n:
        j = raw_body.find(b"\r\n", i)
        if j < 0:
            break
        try:
            size = int(raw_body[i:j].split(b";")[0].strip(), 16)
        except ValueError:
            break
        if size == 0:
            break
        data_start = j + 2
        data_end = min(data_start + size, n)
        seg.append((dc_total, dc_total + (data_end - data_start), data_start))
        dc_total += data_end - data_start
        dc.append(raw_body[data_start:data_end])
        i = data_end + 2  # skip trailing CRLF
    body = b"".join(dc)
    dc2raw = seg
    open(P("dechunk_note.txt"), "w").write(
        f"chunked: raw={len(raw_body)}B dechunked={len(body)}B segments={len(seg)}\n")
else:
    body = raw_body
    dc2raw = None

def mono_at(dc_off):
    """monotonic time (since send) at which de-chunked byte offset arrived."""
    if dc2raw is not None:
        for s, e, rs in dc2raw:
            if s <= dc_off < e:
                return _mono_at_raw(rs + (dc_off - s))
        return _mono_at_raw(raw_body.__len__() - 1) if raw_body else None
    return _mono_at_raw(dc_off)

# ---- tokenize SSE: events separated by blank line; lines split by \n ----
events = []  # {byte_start, byte_end, lines:[(off, str)], kind}
i = 0
n = len(body)
ev_start = 0
line_start = 0
lines = []
def flush(final=False):
    global lines, ev_start, line_start, i
    # an event ends at a blank line (or EOF); blank line byte is consumed by caller
    if lines or body[ev_start:i].strip():
        events.append({"byte_start": ev_start, "byte_end": i, "lines": list(lines)})
    lines = []
    ev_start = i

while i < n:
    ch = body[i]
    if ch == 0x0A:  # \n
        lines.append((line_start, body[line_start:i].decode("utf-8", "replace")))
        line_start = i + 1
        # blank line = event boundary (line was empty)
        if lines[-1][1] == "" or lines[-1][1].rstrip("\r") == "":
            # event boundary; drop the empty line marker
            lines.pop()
            flush()
            # skip a following \n from \r\n handled naturally
        i += 1
    else:
        i += 1
# trailing partial line / event at EOF
if line_start < n:
    lines.append((line_start, body[line_start:n].decode("utf-8", "replace")))
flush(final=True)

# ---- classify events ----
out_events = []
agg = {
    "content_text": "", "reasoning_text": "", "tool_names": [], "tool_args": "",
    "finish_reason": None, "usage": None, "role": None, "unknown_top_keys": set(),
    "error_obj": None,
}
first = {"content": None, "reasoning": None, "tool": None, "finish": None,
         "usage": None, "done": None, "role": None}
last = {"content": None, "reasoning": None, "tool": None}

for ev in events:
    data_lines = [l[1] for l in ev["lines"] if l[1].startswith("data:")]
    comment = any(l[1].startswith(":") for l in ev["lines"])
    payload = "".join(dl[5:].lstrip(" ") for dl in data_lines)
    rec = {
        "arrive_mono_s": mono_at(ev["byte_end"] - 1),
        "byte_span": [ev["byte_start"], ev["byte_end"]],
        "raw": "\n".join(l[1] for l in ev["lines"]),
        "comment": comment,
    }
    if payload == "[DONE]":
        rec["kind"] = "done_marker"
        if first["done"] is None:
            first["done"] = rec["arrive_mono_s"]
    elif data_lines:
        try:
            obj = json.loads(payload)
        except Exception as e:
            rec["kind"] = "data_unparseable"
            rec["json_error"] = str(e)
        else:
            rec["kind"] = "json"
            rec["json"] = obj
            keys = set(obj.keys())
            rec["top_keys"] = sorted(keys)
            for k in sorted(keys):
                if k not in ("id", "object", "created", "model", "choices", "usage", "system_fingerprint", "service_tier"):
                    agg["unknown_top_keys"].add(k)
            if isinstance(obj.get("error"), (dict, str)):
                rec["kind"] = "json_error"
                agg["error_obj"] = obj["error"]
            ch = obj.get("choices")
            if isinstance(ch, list):
                if len(ch) == 0:
                    rec["choices_empty"] = True
                for c in ch:
                    d = c.get("delta") or {}
                    if d.get("role"):
                        agg["role"] = d["role"]
                        if first["role"] is None:
                            first["role"] = rec["arrive_mono_s"]
                    ct = d.get("content")
                    if isinstance(ct, str) and ct:
                        agg["content_text"] += ct
                        if first["content"] is None:
                            first["content"] = rec["arrive_mono_s"]
                        last["content"] = rec["arrive_mono_s"]
                    rc = d.get("reasoning_content", d.get("reasoning"))
                    if isinstance(rc, str) and rc:
                        agg["reasoning_text"] += rc
                        if first["reasoning"] is None:
                            first["reasoning"] = rec["arrive_mono_s"]
                        last["reasoning"] = rec["arrive_mono_s"]
                    tc = d.get("tool_calls")
                    if tc:
                        if first["tool"] is None:
                            first["tool"] = rec["arrive_mono_s"]
                        last["tool"] = rec["arrive_mono_s"]
                        for t in tc:
                            fn = (t.get("function") or {})
                            if fn.get("name"):
                                agg["tool_names"].append(fn["name"])
                            if fn.get("arguments"):
                                agg["tool_args"] += fn["arguments"]
                    fr = c.get("finish_reason")
                    if fr:
                        agg["finish_reason"] = fr
                        if first["finish"] is None:
                            first["finish"] = rec["arrive_mono_s"]
                        rec["finish_reason"] = fr
            if "usage" in obj and obj["usage"] is not None:
                if first["usage"] is None:
                    first["usage"] = rec["arrive_mono_s"]
                rec["has_usage"] = True
                agg["usage"] = obj["usage"]
    elif comment:
        rec["kind"] = "comment"
    elif ev["lines"]:
        rec["kind"] = "non_data_line"
    else:
        rec["kind"] = "empty"
    out_events.append(rec)

agg["unknown_top_keys"] = sorted(agg["unknown_top_keys"])
content_chars = len(agg["content_text"])
summary = {
    "label": LABEL,
    "status_line": meta.get("status_line"),
    "content_type": next((h for h in meta.get("response_headers", []) if h.lower().startswith("content-type")), None),
    "total_events": len(out_events),
    "first": first, "last": last,
    "duration_end_s": meta.get("end_mono_since_send"),
    "first_byte_s": (meta.get("first_byte") or {}).get("mono_since_send"),
    "content_preview": agg["content_text"][:120],
    "content_chars": content_chars,
    "reasoning_chars": len(agg["reasoning_text"]),
    "role": agg["role"], "finish_reason": agg["finish_reason"],
    "tool_names": agg["tool_names"],
    "usage": agg["usage"],
    "error": agg["error_obj"],
    "unknown_top_keys": agg["unknown_top_keys"],
    "complete_stream": first["done"] is not None or out_events and out_events[-1].get("kind") in ("done_marker",),
    "ended_by": out_events[-1]["kind"] if out_events else None,
}
json.dump(out_events, open(P("events.json"), "w"), indent=2, ensure_ascii=False)
open(P("dechunked_body.txt"), "wb").write(body)
json.dump(summary, open(P("summary.json"), "w"), indent=2, ensure_ascii=False)
print(json.dumps(summary, indent=2, ensure_ascii=False)[:3500])
```

### 8.3 run_commands.sh — 无凭据复现命令

```
#!/bin/sh
# P3-2 endpoint probe — exact run commands (credential-free).
# The API key is supplied ONLY via env var AIGW_API_KEY, sourced from the
# on-site approved invocation config; it must never appear in any file.
# Concurrency 1, one request per invocation, no retry. Max 6 model requests.
set -e
cd "$(dirname "$0")"

export AIGW_API_KEY="${AIGW_API_KEY:?set AIGW_API_KEY from on-site approved config, do not hardcode}"
export PROBE_URL='[http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions](http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions)'
export PROBE_MODEL='DeepSeek-V4-Flash'
export PROBE_OUT="$(pwd)"
export PROBE_TIMEOUT='120'

# request 1: basic streaming, no stream_options
PROBE_LABEL='r1_base' python3 probe_stream.py
python3 analyze_stream.py r1_base "$PROBE_OUT"

# request 2: same body + stream_options.include_usage
PROBE_LABEL='r2_include_usage' PROBE_EXTRA_BODY='{"stream_options":{"include_usage":true}}' python3 probe_stream.py
python3 analyze_stream.py r2_include_usage "$PROBE_OUT"

# request 3: byte-identical repeat of request 2
PROBE_LABEL='r3_repeat' PROBE_EXTRA_BODY='{"stream_options":{"include_usage":true}}' python3 probe_stream.py
python3 analyze_stream.py r3_repeat "$PROBE_OUT"
```

---

## 9. 证据文件 SHA256 清单（内网源目录 `artifacts/maas_pilot/p3-2-20261115T102500Z/`）

| 文件 | SHA256 |
| --- | --- |
| probe_stream.py | c204857b140084f7ec9e7ecedb7a1239f023bcba78ce657c4253b044138a466f |
| analyze_stream.py | 4330980a9198cd07edcb9965e159e1cda827793116e90cf96e4b9dad7ab76b4d |
| run_commands.sh | 4a344059356d3649eeefb4bbbc4ed53ffb72e5dcdc2aa76110af072c0f964dd9 |
| r1_base_request_wire.txt（脱敏）/ _request_body.json | 32f85c479c1cacc818938185ef797c169fd1fd41b00a38fef3df67d00411367f / e02fe6c54b7c443ab16e532ff95b830b4b34899ea6d051d8ecaa3a103eae788f |
| r1_base_response_raw.bin / _net_reads.json / _events.json / _summary.json / _dechunked_body.txt | 3fed15e9d7e624f940a2edb543aae8ee99b8c7106ba21a6fcfb72f71cc78c0c8 / 670ba623a934018c9a9e7261bdba654ce7771d570836cb9a362de6f1ff7a3d12 / 6984bf86456eb15034033f845c0363285026d6b70e399332c3c92528bb2ee4a2 / 987abf63c70a81d9d1ca0e35db175ce8701d03617719c08d28437869981e38ad / 481e9f25733e18bd7d447cddf619b8507a227fa9aa2dcdb4aa4b29f754f8caaf |
| r2_include_usage_request_wire.txt（脱敏）/ _request_body.json | 8e193537f5d612b40068aa541a163ae68888fc32c2d9320d01e803be58453f38 / 98f8eb57da33ae061f45fed44f4ec57ca175379dd011952bba281e5736bce263 |
| r2_include_usage_response_raw.bin / _net_reads.json / _events.json / _summary.json / _dechunked_body.txt | 50c490ff2ace524a667501931ee1bc1c13e8b7858f5bb44cf0905024dc494cfe / c7b56c9f0e02477a99a5e6dea71ee43e9f5d4a839ec2efe120dbfdd6883d2978 / 787dd4aea0cc2dd5e36ae32a683644b0f6a34d3ac576820605d5281de71ce259 / cfbc8696a190615d55a355bfbaf23d729eb7c594c9942f831a4b9de79cbfe181 / 597e8b327b38fc3aae0790760dd42cbcb9dc92ec683f4f783de880cdd0f387e6 |
| r3_repeat_request_wire.txt（脱敏）/ _request_body.json | 8e193537f5d612b40068aa541a163ae68888fc32c2d9320d01e803be58453f38 / 98f8eb57da33ae061f45fed44f4ec57ca175379dd011952bba281e5736bce263 |
| r3_repeat_response_raw.bin / _net_reads.json / _events.json / _summary.json / _dechunked_body.txt | d9e73ca88a7c7bb11be081a511e938e06efbca14f0ad0702213008dcf7861fb6 / 0af753f408b10b3b8f97c53b3d5c087d0b486db869db34559a4112133c5e567c / 0fc3cd88241213f5cff6900aab5f6e687069b8287f5ee2bf02d00eac31da5628 / a097614b4d1cc5fe4ef321d3dfb812a1a02e1bd0ecb138ce16f5085afaee5c28 / ab22e9cde721f23f20e1b94ad79875a3c3e6148cf425208af278cde6a8bee2a6 |

（r2 与 r3 请求体文件哈希相同——逐字节相同的复核请求。）

---

## 10. 对正式重放的最小建议（仅可观测性）

1. **请求字段**：`model="DeepSeek-V4-Flash"`、`stream=true`、`stream_options={"include_usage":true}`（**必带**，否则整流无统计）、`max_tokens` 按业务设定。
2. **采集方式**：读原始响应 → 解 chunked → SSE 空行分界解析；**必须读到 `data: [DONE]`/EOF**（统计事件在 finish_reason 之后）；逐事件记单调时钟；勿用可能丢弃末尾 `choices:[]` 事件的封装库。每请求保留 `X-Ma-Request-Id`（=响应体 `id`）与 `X-AIGateway-TraceId` 供网关/MA 日志对账。
3. **可直接采集**：prompt/completion/total tokens、cached_tokens、接口上报 ttft/tpot、finish_reason、落点实例组ID。
4. **仍缺信息**：① ttft/tpot 官方单位与计时起止（是否含 GB 排队）；② cached_tokens 语义与缓存生效条件的文档确认；③ 独占MA/部署清单正式核对；④ 推理/工具调用形态下（`delta.reasoning_content`/`tool_calls`）的字段与TTFT口径（本探查未触发）。
5. **边界声明**：本探查 3 次合成短请求仅证明协议与指标可观测性；不构成生产命中率、容量或业务收益证据；0.43/1.2 req/s 承载能力与集中路由收益**未验证、不在本文宣称**。生产数据重放另行安排。