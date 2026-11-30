# TokenScope V4.1 本机技术验收与 V5 交接

2026-11-24；实际 session `01a1f7b1-dedb-7791-aa6d-e37ecbd505d4`。状态：**LOCAL_TECHNICAL_PASS，用户人工验收待确认**。用户已批准B00展示并授权执行；按先DS41闭环、再四模型扩展完成。无镜像/交付包/华为验证/commit/push/自动建会话。

## 可直接验收

- [打开DS41实际结果](http://127.0.0.1:18002/#/users?run=ur-00fddf729354456b84da307ebbd533cc)；[异常分析](http://127.0.0.1:18002/#/analysis?task=diag-9d1a2d6cf415464fad1d86ae38fddc49&direction=low_hit&mode=history)。合成数据，不是华为两个真实APP的业务收益。
- 四入口保持；模型服务中可切换八型号，每型号两个合成APP。设置支持B/CP/MTP覆写；历史结果显示自身冻结参数。
- 正式执行保留现有V3低命中诊断；Token新执行保持休眠、旧报告可读。未恢复旧执行或新增探测器，L4/L5保持。

## 契约与最小改动

先行给出的[DS41前后端全流程契约](DS41_FULL_FLOW_CONTRACT_20261124.md)；独立冻结[DS41机器契约](../../../contracts/simulator-v41/ds41-r1/manifest.json)→[最终八模型机器契约](../../../contracts/simulator-v41/eight-models-r2/manifest.json)。原S0、用户2.0/2.1、MA历史契约文件未改。新revision只扩准确模型枚举及对应cache mode，继续旧接口版本/数据字段；前后端配对使用，旧前端不能靠版本名相同混接新枚举。

产品修改集中于模型注册/默认、固定编码资产与DS41局部适配、用户/MA共享ModelId、参数来源快照，以及从已验证契约生成前端类型/AJV/握手。页面只补模型选项、设置弹窗复用、提交前参数预览和历史参数行；原AppShell与Reports字节不变。生成入口为 `npm run generate`（viewer目录）。没有更改统一simulation、MA replay或异常收益evaluation算法；[源码/资产核验](../../../../artifacts/validation/simulator-v41/V41-B06/identity-audit.json)。

## 模型与参数

| 规范模型 | 新建环境B | CP/MTP默认 | 说明 |
| --- | ---: | --- | --- |
| GLM-5.2 |128|1 / true|原值 |
| GLM-5.3 |128|1 / true|普通路径参考 |
| DeepSeek-V4-Flash-0731 |4096|1 / true|新默认；旧32不自动覆盖 |
| DeepSeek-V4.1-Flash |128|1 / true|原始输入跨度，不乘压缩比 |
| Qwen3.6-27B |1536|1 / true|原值 |
| GLM-5.3-Flash |640|1 / true|暂定，TP8/BF16 KV/FP32 state参考 |
| Qwen3.8-27B |896|1 / true|暂定，新布局/TP1/2/4参考 |
| Qwen3.8-Flash-Next |896|1 / true|暂定，TP4参考；现场服务名未核实 |

B为原始模板后输入Token的有效复用粒度近似。保留CP乘数、末Token限制和MTP退一块；三项暂定参考布局无MTP，本次用户选择MTP=true是独立近似，不能称已验证实际MTP布局或统一保守下界。条件/覆写进入新运行runtime.parameter_source，旧结果不回填。实际部署校准留后续，不阻断本机范围。

[编码资产与模式](../../../../models/README.md)：GLM两新型号词表/config同旧GLM，Template分别不同；Qwen3.8两型号的三份文件相同，独立身份保留；DS41词表与协议独立。GLM5.3两型号不支持关闭thinking，已拒绝该无效模式；默认effort=max/clear_thinking=false。DS41默认thinking=true/effort75；Qwen3.8默认thinking=true/effort=xhigh。新模型不继承旧chunk_seconds。

## 批次与实际证据

| 批次 | 结论 | 关键证据 |
| --- | --- | --- |
| B00 | 用户展示已批准 | 原型19项；本轮按用户明确授权实施 |
| B01 | CLOSED | 固定DS41资产/官方参考；76项编码/边界检查通过 |
| B02 | CLOSED | DS41真实用户/MA/V3诊断；schema/AJV与实例/版本冲突负例通过 |
| B03 | CLOSED | 旧三＋DS41真实HTTP/worker及Chrome15组检查，前端364项通过 |
| B04 | CLOSED | 四新模型官方参考/模式与用户/MA/诊断；73项已通过＋setup修复后相关38项通过；五真实view通过AJV；前端364项通过 |
| B05 | CLOSED | 真实历史副本的旧三重编码/读取，旧V4诊断前后窗口精确重现；4096/32/覆写/队列/回退/冲突通过 |
| B06 | TECHNICAL_PASS | 八模型真实HTTP/worker/浏览器27组＋服务重启只读复验；最终用户人工验收单列 |

最终监控回归307项首轮304通过，3项旧fixture与新默认/模式不符；修正fixture后所属两文件23项全部通过。补充L4/L5与Token规则兼容27项通过。失败attempt保留，未改生产算法来满足旧fixture。mypy143文件、ruff、TypeScript/eslint通过；生产dist构建成功。前端测试364通过。每新模型40K–60K Token长输入编码及峰值RSS记录在[资源记录](../../../../artifacts/validation/simulator-v41/V41-B06/encoding-resources.json)，不作为推理性能。

最终主输入128条标准请求（八型号×两个APP×8条）＋32条MA请求；浏览器另实际提交16条DS41覆写运行。建议规模略收紧，检查范围未降低；所有模型有完整L1实际修改收益，统计P=H+C；不设命中改善目标。原始CSV/输入摘要、配置/编码身份、所有报告、候选source/dist SHA保存在[e2e-01](../../../../artifacts/validation/simulator-v41/V41-B06/e2e-01/)。

[最终机器结论](../../../../artifacts/validation/simulator-v41/V41-B06/LOCAL_TECHNICAL_PASS.json) · [批次完整实录](V41_BATCH_EXECUTION.md) · [浏览器检查](../../../../artifacts/validation/simulator-v41/V41-B06/browser-02/PASS.json)。浏览器表单仅预期的2次设置PUT、1次新建POST；浏览历史不启动分析。重启后的只读复验无写请求，八模型报告可读、封存run文件摘要及运行数量未变。

## 旧结果与运行边界

旧state初始化只追加缺失模型，不重置旧V4的32或用户覆写。若以后升级现有state，先预览完整设置/revision和排队任务，不能仅凭值32判断未被人工设置；由现有设置接口追加revision，已经4096时无需重复PUT。已claim运行冻结，未claim运行采用更新设置。原本机真实state及华为state未访问或写入。

诊断WorkerSpec原来绑定state绝对路径，直接把state搬到另一目录会被校验拒绝。本次只在项目内合成验收目录暂存原件、原路径测试隔离副本，finally恢复原件并全文件SHA核对；[恢复证据](../../../../artifacts/validation/simulator-v41/V41-B05/compat-02/RESTORED.json)。未放宽完整性校验，也未宣称新增state迁移能力。

唯一候选地址18002；当前WSL PID `862975`；CPU预算2；输入/state/dist均在V41-B06。确需停止时先核 `ps -p 862975 -o args=` 与[实际命令](../../../../artifacts/validation/simulator-v41/V41-B06/e2e-01/server-restart.json)一致，再 `kill -TERM 862975`；保留state与证据。B00的18141和DS41中间候选已停。无镜像/容器操作；本机未安装Docker命令。

候选身份使用基线HEAD `40e5301f1721c9c2a7e3aa642d8395edf8d43c26`＋实际source/dist/锁文件SHA，未提交；旧软件版本字符串保留，不能单凭它认定源码相同。其他会话dirty保持。本轮不将新模型理想命中换算成延迟/吞吐，也不把本机V100/CPU回放当NPU部署验证。

## 给下一 V5 产品设计会话

用户自行新开session，先读AGENTS→CURRENT→SESSIONS→本文件。技术接入已完成，可从产品目标继续讨论；当前尚无用户人工验收结论。可讨论但未授权实施的方向包括真实部署校准、Token新探测器、完整缓存状态恢复、业务收益口径及TTFT参数。不得把本轮合成收益当真实业务收益，也不默认启动现场、打包、模型训练或新模块。
