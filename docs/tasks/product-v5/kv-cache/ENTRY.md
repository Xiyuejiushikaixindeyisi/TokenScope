# KV cache技术调研、同事推荐与仿真设计

更新：2026-11-30。原 Codex 旧会话（`01a20bb8-e535-7770-885d-3464ee46da75`）已按用户指示废弃，本线现由 Antigravity 主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e` 承接，负责 **V5 KV 同事工作台线** 及完整 V5 HTML DEMO 维护。**2026-11-30 已按用户「选项 A」先将 V4.1 + V5 产品优化（不含 B2b 与 KV 代码）精准合入并推送 `origin/main`（commit `18c39a275d810e48c4f6e62bc69ecd9ec8862edd`），随后完成本线 B5 后端挂载、前端三页接入与全新浏览器冷启动 E2E 验收**：
- 后端 `src/tokenscope/kv_workbench/`（10 模块）已挂载至 `src/tokenscope/api/app.py`（`/monitoring/kv-workbench/*` + `Dispatcher` 轮转注册），`pytest` 18 passed、`ruff` 0 错、`mypy` 11 文件 0 错；
- 前端 `apps/viewer/src/features/kv/`（Page 1 数据分析 / Page 2 驱逐与容量 / Page 3 三模式驻留策略 + 1 分钟上手引导 + 术语白话悬浮窗）保持四入口侧栏不破坏，在同事工作台顶栏新增四视图切换；`tsc --noEmit` 0 错、`vitest` 39 文件 372/372 通过、`vite build` 成功；
- 独立新 `state_root` + 端口 `18002` 冷启动全链路浏览器 E2E（实时新建 2h KV 分析 → Page 1 KPI/CDF/APPID 下钻/热点原文弹窗 → Page 2 GLM-5.3 MLA FP16/FP8 仿真与导出 → Page 3 三模式与分 APPID `Δpp` 明细 → 390px 响应式）全部通过（0 控制台错误、0 未捕获异常、0 失败请求），并同步修复了 E2E 暴露的浏览器 `fetch` 绑定、DTO 字段对齐、高命中 APPID 画像归类与模式卡纵向排布；临时服务已停、端口 `18002` 已释放。
- 按用户「选项 A」，本线 KV 同事工作台改动全部保留在本地工作区、**暂不合入 `main`**，待华为机真实 2h 数据验证与报告回传后再决定是否合入 `main`。

当前唯一已批准展示入口：[TokenScope V5 R2 最终整合 HTML](../frontend-demo/index.html) · [说明与核验](../frontend-demo/README.md)（SHA256 `7e6cd6ff26e92a16e92dea374ac29012f123cc781b9bc1c0ae621ff7bfa51459`；本机预览 `http://127.0.0.1:65345/`）。当前首读：[B0 与 KV-S0 冻结](B0_TECHNICAL_REVIEW_AND_KV_S0_FREEZE_20261130.md) → [开发方案 R2](DEVELOPMENT_PLAN_R2_20261130.md) → [华为数据探测 pending](HUAWEI_KV_PROBE_PENDING_20261126.md)。

## 身份与阶段

- 角色：V5 KV 同事工作台线（主会话／本session）。
- 实际ID：`c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`；2026-11-30 本人 Antigravity `ANTIGRAVITY_CONVERSATION_ID` 实测一致（旧 Codex 会话 `01a20bb8-e535-7770-885d-3464ee46da75` 已废弃，仅留历史追溯）。
- 状态：**B0/KV-S0 已冻结，B1–B4 纯独立模块与单测已验收通过**（18 passed / ruff 0 / mypy 0）。下一步待用户授权启动 **B5（`api/app.py` 路由与 Dispatcher 注册、`apps/viewer/` 前端三页接入、全新 state 冷启动 E2E）**。华为 2h probe 保持高重要性 pending。
- 本线记忆：[product-v5-kv-cache.md](../../../../memory/tasks/product-v5-kv-cache.md)；统一身份：[SESSIONS](../../../../memory/SESSIONS.md)。

## 任务与优先级

1. **已完成：展示设计与用户审批**。完整HTML为后续实现基线，不再等待原展示审批。
2. **当前：开发方案R1已产出，待技术审查收敛KV-S0**。数据分析优先，随后基础驱逐和GB曲线；已明确复用模块、输入集合、模型布局、作业和验证。首批源自Python／SQLite现有体系，外部工具用于算法参考与同口径对照。
3. **驻留深入研究**。优先分段热点保护／S3-FIFO、优先级＋期限；TTL机制保留，不能代表全部驻留。高级负载概率策略后置，不提前冻结秒数。
4. **现场依赖pending**。先完成KV数据分析，再探测真实生命周期观察与热点，之后确定TTL／保护期候选。公开研究及无TTL基线不受此阻塞；现场不自动执行。

以上均为本线设计与技术研究职责。当前授权包括开发方案成稿；未启动仿真器编码、压测、现场试验、部署参数修改或正式产品页面实施。V4.1既有实现和交付由原责任线维护。

## 输入与产出

- 先读[两线范围修订](../SCOPE_REVISION_20261125.md)第6节、[业界调研](../RESEARCH_20261124.md)中推理相关部分；历史材料按问题追溯，不全量继承旧实验任务。
- 用户已提供Agent／Chatbot三类命中差距思路，以及κ^safe参考目录；本轮只读定位参考页。进一步技术材料、现场缓存口径与事件可用性待核。
- 已补齐vLLM／SGLang、AIBrix、KVSET、Tair及业界展示源码，新增《KVCache Cache in the Wild》复用／生命周期方法核查。用户已将主线转为数据分析优先，覆盖此前容量比较优先的建议；不要求额外预热文件或真实块事件才开展输入前缀分析。

## 文件分工与并行约定

- 本session维护本目录、`../frontend-demo/`统一展示稿、上述本线记忆，以及共享入口中自己的状态；既有产品设计总记忆保留为共同历史索引。
- 副本维护`../product-optimization/`及其记忆，本线不继续代做1–5产品方案。
- 双方共享既有指标／模型身份等事实，发现交集时通过文档记录接口与来源；不把一线完成作为另一线开工或验收前提。
- 11-26用户明确授权整合完成后通知副本；已发送成品、归档与入口交接。副本维护自己的ENTRY／记忆，未创建新会话或委派子Agent。
