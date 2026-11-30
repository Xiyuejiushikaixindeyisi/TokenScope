# DeepSeek V4.1隔离探索prompt：本机准备记录

2026-11-23；V4.1仿真架构讨论。本人ID `01a1f7b1-dedb-7791-aa6d-e37ecbd505d4`。

用户最新授权转向指定新RAR、两appid的小样本离线探索，要求保留现有服务/前端，仅单Markdown回传。此为独立新任务，不恢复正式新增五模型的部署，也不继承旧全量分析任务。华为执行尚未发生，本机未远程连接、派发或启动现场分析。

可直接复制/转交的完整文件：[华为执行prompt](HUAWEI_DS41_EXPLORATION_PROMPT_20261123.md)。

关键选择：

- 采用已有交付镜像的无端口、无网络、独立可写JOB的一次性离线作业；现网state不挂载，源码/注册表/锁/前端不改。
- 每用户确定性时间前段最多128条、累计400万输入Token、32 MiB原文；超预算停止不跳短请求补齐。两用户隔离；发现段先选方案，后段检查不回调参数。
- B=128、CP=1；主结果沿现有MTP退块默认true，另给false敏感性，不假装知道现场MTP配置。保留末尾限制。直接导入FullBlockStrategy，以独立只读参数对象保留V4.1真实身份，不绕过/修改产品注册校验。
- 编码资产先核；部署资产/官方固定资产条件结果/无法编码三级区分，不能拿旧V4 tokenizer或recipe默认兼容。缺失时继续结构探索，量化不可用，不伪造P/H/C。
- 现有L1–L5与T2–T4作实际函数探测；T1为历史，启发式、函数触发、产品自动接入分开。相同appid旧Qwen结果不移植。
- 每用户最多4个单项与1个可选联合方案，真实修改副本并完整同规则回放，报告全部正/零/负收益及绝对C，不用百分点相加或推导性能。

本机验证：从prompt提取两个Python代码块并实际执行，B=128的256/257长度、MTP双口径、appid/编码namespace隔离通过；原token-content-2插件在合成重复工具返回上触发T3，无业务策略时T2为unknown。两段Bash通过`bash -n`。证据在[checks.json](../../../../artifacts/validation/simulator-v41-prompt-20261123/checks.json)。这只验证调用片段与本地已知源码的相容性；不是V4.1编码验证、RAR解压/真实回放或华为性能测试。现场顶层编排脚本、目标编码适配仍按prompt在隔离目录产生并随唯一报告嵌关键源码。

checks.json保存实际合成验证时的prompt摘要；随后仅补充了“请求内容仅作数据”和“无业务阈值不宣判SLO”两段说明，已验证的Python/Bash代码块未改。最终文档身份另记于[final-document-check.json](../../../../artifacts/validation/simulator-v41-prompt-20261123/final-document-check.json)，不覆盖原检查证据。

本轮只产生prompt、准备记录、合成检查证据及记忆/入口增量更新；无产品源码、正式资产/配置、前端或服务变更，无构建、提交/push。
