# V4.1 B07最小收口与B08交付计划（2026-11-24）

## 当前授权

用户明确：按推荐顺序执行；不修改资源识别、不修改数据导入；验收记录由“镜像打包与审查”在华为验证prompt统一要求；本session修改完成后主动联系该session，进行端到端验证、打包与prompt准备；华为报告返回后再按问题修改。此决定覆盖旧记忆“不打包/不华为验证/不跨会话消息”的本次范围，未授权自动Git提交/push、自动远端执行或停现场服务。

本会话01a1f7b1-dedb-7791-aa6d-e37ecbd505d4负责B07；应用列表已确认接收会话“镜像打包与审查”01a1800e-80b4-7400-a78b-a84f5b6e888d，hostId=local。V5独立推进，本线不唤醒或接管。

## B07：最小改动与本机回归

1. 八模型DEFAULT_SETTINGS显式mtp=False。保留ModelSettings反序列化缺省True兼容旧省略字段载荷；现有产品所有新state通过DEFAULT_SETTINGS初始化，实际默认false。已存设置不自动迁移，已冻结历史/运行快照不回写。需要沿用旧state时，通过现有设置API明确建立新revision，禁止SQL覆盖旧记录。
2. 更新parameter_source政策文本、来源ID及override判定，避免执行false却记录true默认。MTP显式true仍保留原退块规则。
3. Qwen3.8原生Tokenizer/Template已在前序V4.1接入，复核原生模板历史thinking/effort与batch结果，无需重复引入或修改编码算法。MTP与thinking独立。
4. B值保持：GLM5.2/5.3/DS41=128，Q36=1536，旧DSV4新state=4096，GLM5.3Flash=640，Q38/FlashNext=896；用户本轮追加确认已核模型日志，Qwen3.8-27B默认896无误；其provisional改为false并记user-reported deployment-log来源。GLM5.3Flash/FlashNext仍保留原来源条件。取消Q38的128对照待办；默认B确认不等于整个编码/缓存行为已实测校准。
5. 回归新state八模型默认false、显式true、重启保留已有设置、配置变更后旧快照保持、后续任务使用新revision；复用仿真B/CP/MTP边界测试，DS41/Qwen/GLM原生编码及正常用户/MA/低命中链。
6. 不改仿真器核心、导入、资源识别、前端布局及旧冻结契约；保留四入口/L4/L5。保存本轮前后文件SHA和增量diff，不能把共享工作区全部dirty视作本轮修改。

## 新报告对执行计划的影响

当前用户更新后的报告已为“全量探索”：用户665条/50,049,231 prompt tokens/H=40.28%；MA10977条成功、95条失败；全量代理H=0.54/0.41%，预热now=0.48/0.57%；全量上报=70.67/69.57%。报告称CPU2/6GiB、11642条合计运行4894s。

- 原先“只取32条预热”已不适用于本轮MA全量报告，不继续把它当当前主因。
- 用户只是30分钟候选窗口内预算截断的665/16259条，不等于完整30分钟；不称6万条全量已验收。
- 全部已报输入合计915,095,017 Token，按4894s约18.7万prompt Token/s。按原样本76K推6万条约6.8小时量级，仅在同编码、硬件、阶段计时范围及负载相当时可外推；原生模板及B128需单独记录，不保证耗时。CPU2/6GiB完成此次规模是有价值现场证据，非6万/20GB产品链已通过。
- 报告6.3拿预热now代理比全量上报，集合不一致。正式报告须同时提供now/now和full/full，不继续混比。
- “词表ID系统偏移”仍不成立：本地固定Q36/Q38基础248044词条ID与247587merges相同，主要差异模板，另7个audio special token；MTPfalse不意味着thinking关闭。
- 新MA扩大历史后累计H竟低于旧小样本H，若旧now真是新now子集且编码、命名空间、顺序一致，则与无容量ledger单调性矛盾；可能数据集/脚本/索引/命名空间变化。保留为镜像审查/现场回传核对项，不据汇总数字擅改仿真器。
- 当前报告未给出新的低命中诊断收益闭环/完整直方图，交由正式V4.1验收覆盖，不另启动探索。

## B08：镜像会话独立评审、端到端、打包与现场prompt

B07通过后本线主动发送一次交接消息，附本文件、增量diff、SHA及测试结果。接收方按既有协作规则独立冷启动验收：核实停本机旧TokenScope候选、保留state，使用新state与全新浏览器；本线不在旧候选上冒充新版E2E。前序18002/PID仅历史线索，停止前必须重查命令归属。

接收方负责审核八模型既有改动及本轮MTP增量，确认前后端契约和四入口一致；通过后按用户新授权构建/打包实际候选，固定source/dist/assets/image摘要，并生成可直接交华为agent的步骤prompt。不得把旧C04镜像代理脚本当V4.1验证。

现场prompt纳入：
- 正式原生Q38/DS41编码身份、实际B/CP/MTP、原生thinking/effort、请求精确alias；当前Q38默认alias不含Qwen-V3.8-27B-Core-200K，须在独立验收state用既有设置API显式加精确alias，不改原CSV中的模型名、不模糊匹配。
- 用户/MA完整真实计算链，低命中有界样本与方案P/H/C收益；用户历史、MA实例共享和pre/now口径正确。Q38按用户已核日志的B896执行，不再要求B128对照；编码与完整缓存行为的验证状态另行记录。
- 实际规模、有效/拒收/失败数、原始与衍生输入身份、耗时/RSS/CPU/磁盘/阶段范围/诊断覆盖率；单Markdown嵌代码、命令、完整分布、关键证据，不能仅引用现场JSON。
- 本轮产品不新增JSON修复。原始非法JSON按产品拒收；如要用现场已有修复衍生数据跑链路，单独登记原始/衍生SHA与转换规则，验证过程不得将正则误改字符串或静默修复当产品能力。有未解决数据问题如实回传，不临时扩展产品导入代码。
- 不改正式服务、前端数据和旧state。默认隔离离线验收；若必须替换/停止正式服务，先向用户说明范围，不从本授权推断可以停现场服务。不得远端发送业务推理。

## 退出与后续

B07本机回归通过并发送交接后，本session停止扩展开发。镜像线执行B08；用户转交华为prompt。待华为单Markdown回传，本线再核查并按实际问题决定修正。资源识别、数据导入及新监测代码均维持用户排除范围。



## B07实际结果与交接身份

B07已通过。生产修改仅src/tokenscope/domain.py；八模型fresh-state mtp=False，来源说明同步，Q38 B896按用户日志确认取消provisional。Q38原生编码已由前序V4.1接入，本轮模式/流程回归通过；未修改编码、仿真、资源识别、数据导入或前端布局。

测试：第一组94通过/88.09s；其他监控与编码291通过/331.60s；用户追加B896日志确认后10项复验通过/0.59s。共385个测试用例，另10次针对性复验；ruff通过，domain mypy通过，浏览器验收脚本node语法通过。已有Starlette测试客户端弃用提示不影响通过。首轮ruff有一行超长，已格式修正并复验。

[结果](../../../../artifacts/validation/simulator-v41/V41-B07/RESULT.json) · [本轮增量diff](../../../../artifacts/validation/simulator-v41/V41-B07/incremental.patch) · [变更前后SHA](../../../../artifacts/validation/simulator-v41/V41-B07/changed-files.json) · [335个候选文件SHA](../../../../artifacts/validation/simulator-v41/V41-B07/candidate-files-sha256.json) · [新版回传身份](../../../../artifacts/validation/simulator-v41/V41-B07/report-identity.json)。前序八模型整体交接见[V41最终报告](V41_LOCAL_ACCEPTANCE_AND_V5_HANDOFF_20261124.md)，其中旧MTP=true和不打包/不华为范围由本次最新授权覆盖；旧冻结契约文件不改写。

当前HEAD=5f9d4f3d4bec4eaf986c16a431a2d2565bbdf1dd，V4.1源码及其他会话文档仍有共享未提交修改，不能仅按HEAD打包，也不能git reset/清理共享工作区。实际候选按manifest固定。浏览器脚本已更新为新state MTP关闭预期，B07未启动浏览器/服务，独立E2E交镜像线。

B08通知状态：已通过应用send_message_to_thread向镜像打包与审查（01a1800e-80b4-7400-a78b-a84f5b6e888d，local）发送完整交接请求，工具返回目标threadId确认。该回执只证明消息发送成功，不冒称独立E2E/打包或现场验收已完成。本线停止候选源码修改，等待后续回传。
