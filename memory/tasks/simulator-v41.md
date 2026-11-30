# V4.1仿真架构讨论记忆

更新：2026-11-24。本人角色“V4.1仿真架构讨论”；Windows CODEX_SESSION_ID/CODEX_THREAD_ID均再次实测为 `01a1f7b1-dedb-7791-aa6d-e37ecbd505d4`。不沿用镜像/父会话身份，不接管其他V4线。

## 11-24最新决定与执行状态

- 用户明确“前端展示审批通过”，授权先交DS41契约，再batch实施和本机E2E；DS41闭环后扩四新模型。已完成，当前LOCAL_TECHNICAL_PASS，用户人工验收待确认。[最终报告/交接](../../docs/tasks/v4/simulator-v41/V41_LOCAL_ACCEPTANCE_AND_V5_HANDOFF_20261124.md)。
- 八模型新环境B：GLM5.2/5.3/DS41=128，旧DSV4=4096，Qwen3.6=1536，GLM5.3Flash=640暂定，Qwen3.8及Qwen3.8-Flash-Next=896暂定；新五CP1/MTP=true。旧32/人工覆写不自动覆盖；冻结旧结果和编码身份保留。
- [DS41全流程契约](../../docs/tasks/v4/simulator-v41/DS41_FULL_FLOW_CONTRACT_20261124.md)先行给出；ds41-r1和eight-models-r2独立机器包已验证冻结。前端types/AJV/握手同包生成。npm run generate已路由eight-models-r2；历史契约不改。
- 固定官方小资产已落models，来源/sha锁定。GLM新两型号词表/config同GLM5.2，Template不同；Qwen3.8两型号三文件相同、与旧Qwen不同；DS41词表/协议独立。DS41局部数字effort桥接与官方Python/recipe参考通过；无库升级。GLM5.3两模板不能关闭thinking，已拒绝无效模式。MTP与thinking不同。
- B00批准；B01–B05闭环；B06八模型真实用户/低命中诊断/MA＋Chrome27组通过。前端364通过；监控307项首轮304通过3旧fixture失败，修复后相关23全通过；补充L4/L5/Token规则27通过。mypy143、ruff/format/ts/eslint/build通过；原仿真/MAreplay/evaluation及四入口/L4L5呈现核心源码摘要不变。
- 实际产品Token新执行原本休眠，契约已勘误；不恢复legacy_diagnostics，不声称实现新的Token执行。新五时间参数未配置，无旧耗时借用。合成数据结果不是华为收益，也不证明真实KV恢复/吞吐/时延。
- 旧结果兼容使用B03合成state副本。诊断WorkerSpec绑定绝对路径，搬迁复制会409；测试仅原路径隔离副本，finally恢复原件且全文件SHA不变。旧三个重编码/读报告通过，旧V4 B32重新诊断前后窗口精确重现；队列冻结、版本冲突、幂等工作流、覆写/回退通过。原用户真实state未访问。
- 当前唯一候选 http://127.0.0.1:18002 ，WSL PID862975；输入/state/dist在artifacts/validation/simulator-v41/V41-B06/，重启命令与身份在e2e-01/server-restart.json。DS41 URL含run=ur-00fddf729354456b84da307ebbd533cc。B00静态18141、DS41中间候选均已停。最终服务重启后八模型读取及新浏览器无写请求通过，9基础运行数与封存文件不变。
- 仅本机源码/前端dist构建，无镜像/包/华为/commit/push/子Agent/新会话/跨会话消息。其他会话并行更新V5文档由其负责，保留其改动；本线不阻塞或接管V5。

## 11-23历史决定与核查

- **最新任务**：华为已回传，用户要求基于报告给V4.1小幅优化方案（资产、默认B、前后端模型名贯通）。已完成[最小方案](../../docs/tasks/v4/simulator-v41/V41_MINIMAL_PLAN_20261123.md)及[回传审核](../../docs/tasks/v4/simulator-v41/HUAWEI_REPORT_REVIEW_20261123.md)，仍仅方案/文档，无编码授权。先DS41纵向验证、再同版扩其余四新模型；原仿真与L1-L5/Token规则保留，Schema/枚举/握手配套升级，旧冻结契约及旧结果保留。正式上线需新版本/重启，不因本轮方案授权执行。
- 回传原件SHA `c54aee4daf781e3fd92bcf7a1ccb67f43104c0bcb35bae10aa5243c926af9d17`。179样本（81/98），自建旧V4词表+System special ID应降为exploration_only；92%左右命中和采购C减少24406（7.6489%）算术成立但非正式校准。全量/样本时间窗矛盾，JSON正则修复可能改字符串，源键/模式分组与关键脚本嵌入不全；原件不改，不自动补采或重跑。
- 当前 `.venv` recipe0.2.0确有V41类/枚举，可做局部路由；产品目前只让旧V4走recipe，新增ID/锁不足以接入。用户/MA另有三模型枚举；前端AJV及OpenAPI签名握手也须同步。默认初始化INSERT OR IGNORE，DS V4新4096须通过设置revision迁移，保留人工覆写及历史值。
- 新五模型CP1、MTP=false（不额外退块）是**新增方案建议待确认**，不是用户已批准的参数变更；保留旧算法、末尾限制和旧模型CP/MTP。DS41验收双MTP口径；缺真实资产/默认模式不伪造可用，新模型chunk_seconds不继承旧值。
- 前序隔离探索：已完成[可转交prompt](../../docs/tasks/v4/simulator-v41/HUAWEI_DS41_EXPLORATION_PROMPT_20261123.md)和[准备记录](../../docs/tasks/v4/simulator-v41/PROMPT_REVIEW_20261123.md)，本机未派发/现场执行。输入为`DeepSeek-V4.1-Flash-1017-Core-200K-11.23.rar`，目标datalinkpro与pur_pias；每用户最多128条/400万输入Token，B128/CP1，主MTP=true沿用旧规则＋false敏感性。准确编码先核；直接导入原FullBlockStrategy，独立参数对象保留V4.1 ID，不注册到产品。最多4单项＋1可选联合方案，单Markdown嵌代码/证据。Python片段与Bash语法已在本机做合成检查，未验证V4.1真实资产/数据。
- 用户确定目标：GLM5.2/5.3=128、DeepSeek V4=4096（原32）、V4.1=128、Qwen3.6=1536；GLM5.3Flash=640、Qwen3.8/FlashNext=896先定为暂定值，收到部署信息后核修。覆盖下方11-20候选待决状态，不证明现场参数已经实测。
- 前一任务（正式模型接入）：用户只要“仅配置、不影响现有服务/前端”的华为执行prompt；若必须停服重部署，直接说明并停止产出。新增五型号不能仅配置，故该任务不产出prompt，也不擅自只改旧DeepSeek设置。后续隔离探索按上方最新任务独立授权。
- [11-23核查](../../docs/tasks/v4/simulator-v41/CONFIG_ONLY_CHECK_20261123.md)：已有模型设置支持在线revision更新，claim时生效；ModelId/DEFAULT_SETTINGS/资产校验和前端枚举均仅三模型。核心文件与交付57fe9f6无差异，Docker源码/资产/前端内置且只读，无模型注册热加载。新增需更新程序并重启/替换服务；未远端核实11-23状态。
- 核心单块算法可以复用，不代表模型接入无需代码变化。未改变CP/MTP/末尾规则，未操作服务/运行配置/数据库/锁/源码/前端，未构建/提交/push。只更新本线记录及共享入口自身条目。

## 11-20首轮历史记录

- 阶段：用户共同确定范围、口径、最小方案。只读研究、讨论文档和本人记忆；无编码、配置、锁/契约/参数、前端、分析运行、构建/交付、现场或Git变更授权。
- 入口：[simulator-v41/ENTRY](../../docs/tasks/v4/simulator-v41/ENTRY.md)；权威首轮结论：[DISCUSSION_20261120](../../docs/tasks/v4/simulator-v41/DISCUSSION_20261120.md)。
- 首轮已按序读AGENTS/CURRENT/SESSIONS/docs入口、前轮全文（含第二轮范围澄清），完成指定代码/锁/文档定向核查；HEAD 40e5301，兄弟材料SHA a56bf591a9fcbd226de740af15fe5bfa3b6660be3e24b219e1cba574e33c0785。
- 独立判断：继续单B链式近似合适。B为包含模板/特殊Token的最终输入序列的原始Token有效复用粒度；不是压缩记录数或永久模型常数，不能统称保守下界。P−H是近似未复用输入量，不含逐层replay等执行量。
- 当前代码事实：三模型128/1536/32，CP统一倍乘，MTP默认退一块；末尾floor((P−1)/B)另行叠加；无容量ledger，顺序发布；hybrid未支持。MA与异常V3均复用make_strategy，无需新收益算法。
- 建议新五模型候选128/896/896/128/640须带材料条件，未批准产品参数。旧GLM128/Qwen1536建议保留；DeepSeek V4旧32原样保留历史，4096仅相应源码路径的原始Token候选，优先核部署映射。
- 建议新条件基线CP=1、无额外MTP退块，保留并说明末尾限制；旧策略按原身份重现。仅参数修订与算法语义变更分开。当前异常编码桥有全局算法版本相等检查，未来不能简单改常量绕过旧来源校验。
- 当前资产只有三旧型号，本轮只读核验8个文件均存在且摘要匹配旧锁；不证明新型号兼容或现场同一。DeepSeek另有recipe编码分支，新版本不能仅凭Tokenizer相近复用。文件可共用而模型/来源/结果身份独立，新chunk_seconds不继承。
- 验证尚未启动：边界前缀B±1、整段重复与MTP/CP分离；真实小窗口固定输入/编码/顺序/预热/规则，分别算修改前后P/H/C及命中率。V3收益符号当前基于命中率，不能忽略绝对C。
- 待用户决定：五新型号以带条件默认候选推进方案与覆写；旧V4单位校准是否纳入本版。未向现场/其他会话发消息、未委派。
- 本轮仅新增本线讨论/记忆，SESSIONS登记本人，并对docs/README、CURRENT增量加入口。其他会话已有未提交修改保持。

## 11-24新增华为Qwen探索prompt

用户认可本机可继续V5规划，另要求华为两Qwen3.8 rar小样本探索；本轮仅准备[可直接转交prompt](../../docs/tasks/v4/simulator-v41/HUAWEI_QWEN38_PROXY_EXPLORATION_PROMPT_20261124.md)，未远端执行。用户明确Qwen3.6代理Tokenizer/Template、B896、CP1、MTP=false，仅本实验覆盖产品默认true；已说明原生资产不同，不能称准确Qwen3.8或正式前端验收。最多320原请求/5M输入Token，用户每组64、MA每UUID pre32/now64；相邻小时不足标冷探索/未验证，不伪造预热。B1536同样本敏感性对照、低命中每用户最多2方案，单Markdown嵌代码/指标/完整直方图/来源和保护证据。原服务/state/前端不动；V5独立，不接管。本机只做prompt文本/命令语法核验。

## 11-24 Qwen回传核查
已读现场QWEN38报告及用户TP4/DP1/PD/MTP关闭部署配置，完成[核查](../../docs/tasks/v4/simulator-v41/QWEN38_EXPLORATION_REVIEW_20261124.md)。关键：代理ID不同不导致同代理请求天然失配；预热最早32与now间缺历史；MA直方图69!=64，已列P14.15M超5M预算；未做方案收益与完整MA链证据。B1536改896仅+0.140/+0.126pp，不能解释约45pp。0.23包不能套新版896布局，需实际dtype/匹配边界及PD cached_tokens含义。用户建议全模型默认MTP关闭登记为后续决策，本轮不修改参数/代码，仅报告核查，无现场执行。

## 11-24 参数与容量研究（最新讨论）
用户不要求继续小样本补验，要求计算B、误差贡献和6万/20GB容量，以及V4.1华为验收必要性。完成[研究](../../docs/tasks/v4/simulator-v41/QWEN38_PARAMETER_AND_CAPACITY_RESEARCH_20261124.md)：联网0.23 hybrid公式TP4/FP32推1536，新布局896，BF16 state分别768/512；128有通用/kernel/细粒度依据但非已证实最终管理块。新增重要资产证据：Q36/Q38基础248044词条ID及247587 merges完全相同，新增仅7音频special token；主要差异是模板默认保留历史thinking/reasoning-effort。B896→128对报告两MA上界+0.913/+1.078pp，MTP本次已false。6万按76K外推4.565B token/18.26GB分片；B128块处理量7倍；监控流式、诊断最多300/4M样本，CPU时长未实测。cgroup v1资源识别缺口进入建议。建议一次正式V4.1现场规模验收，V5规划独立继续；本轮未改代码、参数或执行/打包/远端。


## 11-24 B07最小收口完成，B08交付授权

用户要求执行并主动联系镜像打包与审查；明确排除资源识别/数据导入改动，验收记录由镜像线prompt统一要求。另已核模型日志确认Q38默认896，本线不再要求128对照。已完成[执行计划/交接](../../docs/tasks/v4/simulator-v41/V41_B07_B08_EXECUTION_HANDOFF_20261124.md)：唯一生产文件domain.py显式八模型fresh-state MTPfalse、来源说明同步、Q38取消B provisional；ModelSettings旧省略字段反序列化true保留兼容；历史state/快照不回写。Q38原生资产/模板已接入无需重做。385项用例通过（94+291），B确认后10项复验通过，ruff/mypy/node语法通过。manifest及增量diff在artifacts/validation/simulator-v41/V41-B07。未提交、未构建/启停或远端执行。接收ID经应用核实01a1800e-80b4-7400-a78b-a84f5b6e888d/local；下一步发送B08独立E2E、打包、prompt准备请求。

新版报告已是MA10977条+用户665条、915M Token/4894s，旧32条预热归因不再适用；报告now/full比较混集与词表偏移归因保留为核查项。产品不修JSON，现场如使用既有修复衍生数据必须分身份记录。V5独立继续，华为回传后再按证据修正。

B08消息已发送：应用send_message_to_thread返回01a1800e-80b4-7400-a78b-a84f5b6e888d。已明确用户授权、B896日志确认、排除项、385+10回归、独立冷启动E2E、打包/prompt和现场保护。本线不继续修改候选源码，等待华为回传；未宣称接收方执行已完成。
