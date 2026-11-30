# V4.1 仿真架构讨论

**最新：B07默认MTP关闭已完成，Q38 B896获用户日志确认。** 用户授权主动交接镜像线做独立E2E、打包及华为prompt；资源识别/导入不改。以下早期不打包/不华为和MTP=true说明为历史。[B07/B08执行计划与结果](V41_B07_B08_EXECUTION_HANDOFF_20261124.md)。

2026-11-24更新。角色：V4.1仿真架构讨论；本轮按授权完成V4.1八模型开发与本机验证。本人 Windows `CODEX_SESSION_ID` 与 `CODEX_THREAD_ID` 再次复核均为 `01a1f7b1-dedb-7791-aa6d-e37ecbd505d4`。

当前阶段：B00展示已批准；DS41契约→DS41本机闭环→四模型扩展均完成，B06 **LOCAL_TECHNICAL_PASS**，用户人工验收待确认。唯一候选18002；[打开DS41](http://127.0.0.1:18002/#/users?run=ur-00fddf729354456b84da307ebbd533cc) · [最终验收与V5交接](V41_LOCAL_ACCEPTANCE_AND_V5_HANDOFF_20261124.md)。只本机，无镜像/华为验证；V5独立，不自动接管。

- **已批准原型：[DS41交互DEMO](prototypes/ds41-demo-r1/README.md)**。原型仅示意，18141已停；实际候选18002。
- **开发依据：[优化batch计划](V41_BATCH_PLAN_20261124.md)** · [验收附件](V41_TESTS_20261124.md) · [实际执行记录](V41_BATCH_EXECUTION.md)。[DS41全流程契约](DS41_FULL_FLOW_CONTRACT_20261124.md)；实际进度见执行记录。
- 11-23历史：[V4.1最小优化方案](V41_MINIMAL_PLAN_20261123.md) · [回传审核](HUAWEI_REPORT_REVIEW_20261123.md)。报告使用自建近似词表且时间窗矛盾，不作为正式编码或收益oracle；原件保持。
- [DeepSeek V4.1双用户隔离探索prompt](HUAWEI_DS41_EXPLORATION_PROMPT_20261123.md) · [本机准备与校验](PROMPT_REVIEW_20261123.md) · [现场原始报告](../../../huawei/HUAWEI_DS41_FLASH_TWO_APP_EXPLORATION_20261123.md)。历史执行指令与原始回传保留，不将回传改写为已验证结论。
- [目标默认值决定及仅配置可行性核查](CONFIG_ONLY_CHECK_20261123.md)：正式新增五模型仍需更新程序/重部署；该任务的执行prompt依用户条件停止。最新隔离探索不修改正式注册/配置。
- [首轮独立判断、最小方案与待决问题](DISCUSSION_20261120.md)
- [本人记忆](../../../../memory/tasks/simulator-v41.md)
- [前轮两次讨论](../SIMULATOR_DISCUSSION_20261120.md)，以末尾“同日第二轮：V4.1单一块大小方案的范围澄清”为范围依据。
- [原模型资产复用核查要求](../MODEL_REUSE_MATRIX.md)；本线不接管模型开发任务。

八模型目标B沿用用户决定，新五CP1/MTP=true覆盖旧建议。旧模型不批量重置，历史结果/显式覆写保留。本轮已按授权修改产品、资产锁及新revision契约，并进行本地前端构建和候选冷启动；无现场/镜像打包/Git发布动作。四入口、V2与L4/L5保持，不创建/唤醒会话、委派或跨会话消息。

- 11-24新增：[华为Qwen3.8双文件代理编码小样本探索prompt](HUAWEI_QWEN38_PROXY_EXPLORATION_PROMPT_20261124.md)。仅本实验Qwen3.6编码/B896/CP1/MTP=false；最多320请求，单Markdown回传；本机未执行现场任务，不改变已完成产品默认或V5分工。
