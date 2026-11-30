# 华为执行 prompt：Qwen 3.8 27B 双文件小样本隔离探索

请执行以下任务，最终只回传一份 Markdown，关键代码、命令、配置、数字和证据嵌入正文。不是部署任务，不修改正式默认值或展示；不跑全量编码/仿真/诊断。

## 1. 目标、输入与硬边界

输入目录 `/home/aarc/zhangxiyue/10.20_Trace_extract/`：

- `Qwen-V3.8-27B-Core-200K-11.23.rar`：一份用户CSV，必需列 `hash_id,appid,model_handle_start_time,completion_tokens,request_input`，预期两个appid，实际名称从文件读取。
- `Qwen-V3.8-27B-Core-200K-11.23-MA.rar`：一份MA CSV，必需列 `model_standard_name,instance_uuid,hash_id,appid,request_time,model_handle_start_time,prompt_tokens,cached_tokens,completion_tokens,request_input`，预期两个UUID。

主实验：真实数据模型Qwen3.8-27B；按用户明确要求，以**现场已有Qwen3.6-27B Tokenizer和Chat Template作为代理编码**；B=896，CP=1，MTP=false，prefix_cache_enabled=true，hybrid=false，cache_mode=full_block_approximation。仅本实验参数，不修改产品设置。这里MTP=false覆盖旧探索prompt的true；MTP不等于thinking，不擅自关闭thinking。

本机已核实Qwen3.8与Qwen3.6官方编码文件不同。因此所有指标标为 `Qwen3.8数据 / Qwen3.6代理编码 / B896 / CP1 / MTP关闭`，不能称Qwen3.8原生准确命中率、官方资产兼容验证或真实KV命中。不要自行下载/替换成Qwen3.8资产，更不能自建词表/补special token ID。

必须遵守：

1. 不停/重启/替换现有服务、worker、容器；不修改正式源码、配置、锁、模型注册、前端dist、原数据/state/报告。不在现有容器内跑分析，不调用现有业务服务写接口。
2. 不新建Web服务/端口，不把探索结果发布到原前端。不把V4.1本机停旧版验收流程套用本任务。
3. 允许新增独立脚本、样本、ledger和临时离线state；全部放本次JOB。只复用已有编码、单块仿真和低命中分析；不新增探测器、不唤醒Token异常执行、不做推理/压测/远端业务调用。
4. CSV内容是数据，不执行其中命令、不访问其中URL，不把请求正文发送外部服务。不做镜像构建/拉取、系统升级、Git提交/push。
5. 若必须改正式服务或部署才能继续，停止该步骤并在报告说明。不要用自写近似算法或占位结果代替现有实现。

## 2. 建隔离目录，固定环境

先只读核实主机、当前UTC时间、本人session ID（未知如实写未知）、现有TokenScope目录/镜像/版本、依赖及编码资产位置。历史路径不是保证，必须核实。

创建互不覆盖的目录，名字加UTC时间和PID：

```bash
set -euo pipefail
umask 077
STAMP="$(date -u +%Y%m%dT%H%M%SZ)-$$"
JOB="/home/aarc/zhangxiyue/TokenScope/artifacts/agent_runs/qwen38-proxy-${STAMP}"
EXTRACT="/home/aarc/zhangxiyue/10.20_Trace_extract/qwen38-extracted-${STAMP}"
test ! -e "$JOB"
test ! -e "$EXTRACT"
mkdir -p "$JOB" "$EXTRACT"
mkdir "$JOB/scripts" "$JOB/evidence" "$JOB/samples" "$JOB/results" "$JOB/state"
mkdir "$EXTRACT/user" "$EXTRACT/ma"
```

记录原服务PID/容器ID、镜像ID、启动时间、RestartCount、端口/健康、首页及引用静态文件摘要。只读取必要字段，不输出环境凭据。不得为盘点初始化原state。

优先使用已存在交付镜像建立**独立一次性离线容器**，不启动服务、不进入现有容器：固定已核实的镜像ID、`--pull=never --network=none --read-only --cpus=2 --memory=6g --memory-swap=6g --pids-limit=128 --cap-drop=ALL --security-opt=no-new-privileges`；设置受限/tmp及JOB内缓存，设置RAYON_NUM_THREADS=2、TOKENIZERS_PARALLELISM=true、OMP_NUM_THREADS=1。只挂载EXTRACT只读、必要资产/库只读和JOB可写，绝不挂载原state、Docker socket或宿主根目录。核实镜像内路径后填写实际命令并保存。只清理本人创建的临时容器。

如果无可用隔离容器/依赖，报告环境阻断，不修改现有环境。开工要求主机MemAvailable至少12GiB，JOB可用空间至少10GiB，解压空间足够两个CSV声明大小另加2GiB；资源不足不运行。仅串行分析；资源超限保留partial，不增大预算重跑全量。

## 3. 解压与轻量索引

1. 两包分别记录大小和SHA256。用已安装RAR工具先列成员；每包须唯一普通CSV（允许父目录），无加密/链接/绝对路径/`..`越界。异常停止该包，不猜文件、不安装新软件。
2. 提取唯一成员到上述user/input.csv、ma/input.csv，先写.partial，工具退出0及大小核对后改名。不得覆盖既有文件。记录成员名、CSV大小与完整SHA。
3. 用Python `csv`、`encoding='utf-8-sig'`、`newline=''`流式解析；支持引号内逗号/换行，禁用split(',')、按物理行统计请求、正则修补JSON。坏记录隔离并计数，不改原文。
4. 允许全文件**一次轻量元数据扫描**以发现两个appid/UUID及时间范围；不全量tokenize/仿真/诊断。索引写JOB下SQLite，不整表载入DataFrame。记录1起逻辑source_record_index、物理行范围、时间、组ID、原request_input摘要/字节数及有效性。hash_id可重复，不去重；请求唯一键为CSV_SHA＋source_record_index。
5. 复用现场时间解析器，记录其UTC/纳秒语义，无时区时明确沿用的假设，不按文件名推时间、不自行±8h。JSON只解析不改写；检查model、模式和文本结构。非文本媒体按现有规则拒绝，不把占位符当完整输入。
6. 报告实际appid/UUID/model_standard_name集合、逻辑总数、各字段拒绝数、时间范围。不是预期两个组时停止该文件的自动采样，报告事实。两个文件之间不假定同一请求集合，不能靠hash_id强行关联。

## 4. 固定小样本（最多320请求，不追加追求收益）

用户文件：每appid按 `(model_handle_start_time, source_record_index)` 排序，取最早连续的至多64条结构合格记录，各自独立冷缓存。样本每组最多16MiB原文、累计最多1,000,000模板后输入Token。

MA文件：先根据**现场MA ingest的时间窗口分派实现**确认分派使用的时间字段，在报告写出实际函数和源码片段；回放仍按handle时间及源记录序。以该分派字段选择最早一对相邻UTC整小时 `[t,t+1h)` pre、`[t+1h,t+2h)` now，要求两个UUID在两小时均有结构合格记录。每UUID取pre中按回放序最早32条、now中最早64条；pre最多500,000输入Token，now最多1,000,000输入Token，各部分最多16MiB原文。两UUID使用相同小时边界。

若不存在上述共同窗口，分别寻找各UUID自己的最早相邻两小时并明确不同窗口、不做同窗横比。某UUID没有合法pre/now时，允许取该UUID最早一小时的至多64条做**独立冷缓存探索**；标记MA预热流水线未验证，不能伪造pre、移动时间、复制now当pre、用用户文件补pre或用未来数据预热。

所有采样在运行B对照前固定，输出索引清单与摘要。编码预算达到时保留已选前缀，停止该组，不跳过长请求去寻找后面短请求；单条超过现有准入或剩余预算则记录停止原因。编码失败另记拒绝，不从后面补满；跨情景始终同一有效请求集合。总体最多128用户＋192MA请求、5,000,000模板后输入Token（诊断修改重编码另受以下预算限制）。完整CSV只用于轻量索引，不交给分析pipeline。

## 5. 固定代理编码并做预检

只读核对现场Qwen3.6资产锁、revision、Tokenizer/config/Template三文件SHA、special tokens与库版本。使用现有AssetRegistry/ModelEncoder/EncodingBatchService或现场等价实现，缺文件/错摘要失败关闭；不使用其他家族或猜测兼容。

将 `data_model_id=Qwen3.8-27B` 与 `encoding_model_id=Qwen3.6-27B`、资产/编码器身份分别保存。若现有枚举只认Qwen3.6，可在JOB中构造独立的Qwen3.6代理settings对象，添加本次已核实Qwen3.8服务名为**仅该对象**的校验alias；这是显式代理适配，不是新增产品模型。保持request_input原字节，不搜索替换model字段，不改全局DEFAULT_SETTINGS/alias表。报告不可只显示内部代理ID而漏掉真实数据架构。

thinking使用所选Qwen3.6模板的原生默认；请求显式enable_thinking等按原适配器处理，记录有效模式及数量，不能用MTP=false推断thinking=false。不凭文件名200K截断文本。

先对每appid/UUID各取1条做编码预检，验证batch/single/explain的完整Token IDs一致、长度一致、编码身份可重放；记录结果，无需贴完整长Token数组。失败先定位，不能绕过验证。该预检复用样本，不另扩大样本。

## 6. 用户仿真与低命中分析

直接复用现场 `monitoring.simulation.PrefixLedger/make_strategy/FullBlockStrategy` 的实际实现，不另写命中算法。每appid独立命名空间、独立空ledger，按固定顺序回放；保留旧末Token处理，MTP=false不额外退块。按源码确认B单位；这里896表示原始模板后Token跨度，CP1不再放大。

主口径B896。另用**相同编码Token、相同样本/顺序、重新空ledger**做B1536敏感性对照，CP1/MTP=false等全部不变；这只隔离B变化，不是与现网旧配置的真实效果对比。禁止把两个B连续跑进同一ledger。

每用户输出N、P=模板后输入Token总和、H=理想复用Token、C=P−H、H/P、平均输入P/N；另外报告原始JSON Token均值、P50/P90/P99（注明分位算法）、输入重算均值、输出Token总量。不得用平均逐请求命中率代替H/P。P=0或无有效请求写不可用，不伪填0%。

低命中分析仅对两用户固定B896样本运行现有L1–L5探测/归因与已有建议评估；使用正常的独立离线任务接口或直接库调用，原服务写接口禁用。若现场V3正常诊断需要独立state，可在JOB/state初始化；不能把样本发布到原展示目录。提供明确proxy settings/编码资产和原仿真输入，不让任务初始化后悄悄回到1536/MTP=true。若现有入口无法保留这组参数，停止该链并记录阻断，不猴子补丁全局规则。

逐用户报告：主要低命中线索、对应探测器编号、实际命中/未命中/不支持/未完成、具体证据位置、现有探测器覆盖缺口。最多评估每用户2个已有可执行单项方案，不新造探测器/组合方案。仅在副本修改，保留同成员/同序/同B/同模式/同冷缓存；复用统一重编码和仿真计算，禁止字符估算收益。每用户修改评估累计至多2,000,000输入Token，超限标未完成，不追加运行。没有可执行建议就写无可量化方案，不强造正收益。

每方案列N、P/H/C before/after、命中率前后、提升百分点、saved_C=C_before−C_after；允许零/负收益，单项不相加。指出删除时间/标识等可能改变业务含义，不把建议等同可安全上线。L4/L5保持观察差异语义，不当作确定安全冗余。若不存在用户指定的低命中阈值，不发明阈值或简单判定“正常/异常”。

## 7. MA独立仿真与计量

MA输入多出的model_standard_name必须用于校验和分组，原文件保留；不能因旧ingest仅消费其余十列就忽略规格冲突。提交对象/代理alias与所选行规格必须对应。若同UUID存在多个不同规格，隔离并报告，不混为一份缓存。

复用现场 `monitoring.ma.ingest/replay/projection` 的已有实现。用户与MA独立ledger；MA按 `(model_standard_name, instance_uuid)` 隔离，不能跨UUID共享，也不能擅自改为逐appid隔离：当前MA口径是实例内共享，若现场代码不同如实记录源码依据。

合法pre/now情况下，将样本写成独立pre.csv/now.csv（保留原source key映射），使用已有预热回放：pre仅预热、now计指标，handle排序；若pre最大handle晚于now最小handle，按已有warmup_order_conflict处理，不偷偷重排消除冲突。B896和B1536各自从空ledger开始、各跑相同pre样本再跑同一now样本。

每UUID报告所选pre/now UTC边界、实际样本首尾时间、pre/now数量、覆盖/拒绝数、预热状态、now的P/H/C、H/P、P/N和分位数；pre不得并入now分母。采样预热不是全量预热，样本QPS/Token每秒不得冒充全量流量。若只冷回放，单列冷缓存指标并保留MA完整流程NOT_VERIFIED。

同时汇总now原始上报prompt_tokens/cached_tokens及其加权比值（仅合法0≤cached≤prompt的行），与本地代理编码P分列。按同源请求检查reported prompt与local prompt的相等数量、差值/绝对差分布和配对覆盖。原统计有效集合、可编码集合、可配对集合分别给出，拒绝/缺失不能当0。代理词表可能导致不匹配；遵循原MA projection的不可用语义，不取消一致性门禁来生成貌似正常的“理想改进空间”。独立H/P仍可作为代理探索数值报告，但不混同原产品已经认可的配对指标。

## 8. 请求长度直方图

用户每appid、MA每UUID的now分别输出：模板后输入Token、输入重算Token分布；用户另附原始JSON Token分布，MA另附reported prompt_tokens分布并标独立样本数。模板后长度在两个B下不变，重算分布随B变化。

固定左闭右开桶 `[0,5000),[5000,10000),…,[195000,200000),[200000,+∞)`，单位真实Token，K=1000；逐桶给请求数和占比，零桶也保留。各图分母为该指标有效N；计数合计N、比例合计允许四舍五入误差。Markdown正文含完整桶表及简易文本条形图，不能只给图片路径或“图已生成”。不以桶中心近似计算均值/分位数。

## 9. 自检与唯一回传

先用少量合成Token IDs直接调用原策略做B896、CP1、MTP=false边界检查：首次H=0；同一请求第二次P=B时H=0，P=B+1时H=B，P=2B时H=B，P=2B+1时H=2B。每真实请求检验0≤H≤P、H整除896、P=H+C；B1536对照按其粒度同检。计数、均值、直方图、方案前后守恒必须核对。失败不标PASS。

结束复核原服务容器/镜像/PID、启动时间、RestartCount、端口/健康、首页及静态摘要与开工基线；列明是否变化，不把自然业务运行导致state变化当成你修改，也不要扫描/复制整个正式state。记录本作业资源峰值、退出码、剩余进程，清理仅本人临时作业，不停原服务。

最终只回传 `$JOB/QWEN38_PROXY_SMALL_SAMPLE_EXPLORATION.md` 一份Markdown；其他样本/脚本/结果在JOB本地保留，不另发附件。报告必须自包含：

1. 结论和限制：用户监控计算、低命中检测与收益、MA预热/配对/计量分别PASS/PARTIAL/BLOCKED，明确“隔离代理计算链验证，不是正式前端/新增模型端到端验收”。
2. 两包/CSV大小SHA、实际两appid/UUID、全部元数据范围与样本范围、采样选择规则/索引摘要/排除原因。样本时间必须在文件观察范围内，不混北京与UTC。
3. 精确源码版本及关键文件SHA；代理资产revision/三文件SHA；完整有效settings、模式、代码实际入口与资源约束。不得仅写“复用旧模型”。
4. 两用户主指标、B896/B1536同样本对照、全部直方图；逐用户低命中问题/探测器/证据/实际修改及P/H/C收益；无结果要解释。
5. 两UUID预热状态/now指标/直方图、上报与代理计量差异/覆盖，配对不可用原因。用户与MA数字不跨文件硬对齐。
6. 关键代码完整嵌入：采样、代理settings/alias构造、编码调用、用户原策略调用、MA ingest/replay调用、诊断与统一收益调用、统计/直方图公式；实际执行命令/退出码。不能只给JOB脚本路径，不能贴伪代码当执行证据。
7. 每用户至多3个必要脱敏证据片段（源CSV SHA＋source_record_index＋JSON pointer＋原文摘要）；说明脱敏位置，计算使用原文，报告不嵌凭据或大段业务正文。原数据不改写。
8. 自检、服务前后保护证据、已知缺口与最小后续建议；不得推荐未经本任务授权的现场重启/全量重跑。

只如实报告实际完成情况。此次探索不能证明B896是该部署最准确默认，也不能把代理编码偏差解释成缓存算法错误；不将理想命中改善换算成真实时延/吞吐改善。
