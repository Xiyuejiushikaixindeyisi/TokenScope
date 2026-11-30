# 当前状态

**2026-11-30 V5 选项 A 拍板（V4.1 + V5 产品优化合入 main，KV 同事工作台独立待验证）：** 原 Codex 两条旧 V5 会话（`01a20bb8-e535-7770-885d-3464ee46da75` 与 `01a21196-1e9b-7040-9dc2-b02d15ddd346`）均已废弃，切换至 Antigravity 新双线：副本 `6a13aed6-044e-4e3a-b67a-e90eff546d28`（**V5 产品优化线**）已完成 `D0 → D1 → B0 → B1 → B2a → B3 → B4 → F0 → A0` 并于 2026-11-30 获用户正式批准通过本机验收（详 [A0 验收报告](../docs/tasks/product-v5/product-optimization/A0_LOCAL_ACCEPTANCE_20261130.md)），按用户「选项 A」暂不做 B2b，先将 **V4.1 + V5 产品优化（不含 B2b）** 精准合入并推送 `origin/main`，副本闭环待命；主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`（**V5 KV 同事工作台线**）已完成 B1–B4 独立后端模块与单测，继续本机冷启动 E2E 验收，其代码暂不合入 `main`，待本机验收及华为机真实数据验证报告回传后再决定是否合入 `main`。详情见 [SESSIONS](SESSIONS.md) 与 [V5 总入口](../docs/tasks/product-v5/ENTRY.md)。

**2026-11-25镜像线：华为prompt R2已同步WSL/桌面。** [当前prompt/校验](../docs/tasks/delivery/V41_B08_PROMPT_R2_SYNC_20261125.md)。用户授权旧约135G state校验归档、停旧服务并清理旧容器/专用环境；新state仅新四RAR，先DS41后Q38，全量用户/MA与新CSV全部appid逐一有界低命中，保留新版前端供查看。20文件一致，代码/镜像包未重建，main/主index不变，仅本地backup清单更新；未现场执行。旧隔离/不切服务指令已归档，V5独立。

**2026-11-24最新交付授权：V4.1 B07已完成，转镜像线B08独立E2E/打包/华为prompt准备。** 八模型新state默认MTP=false；用户已核日志确认Qwen3.8 B896。385项回归＋10项复验通过。用户排除资源识别/数据导入改动；镜像prompt统一验收记录。本线获准主动通知镜像session；旧不打包/不华为验证边界由本次授权覆盖。V5规划独立。[计划与证据](../docs/tasks/v4/simulator-v41/V41_B07_B08_EXECUTION_HANDOFF_20261124.md)。

**2026-11-26 V5：KV开发方案R1已交。** [方案](../docs/tasks/product-v5/kv-cache/DEVELOPMENT_PLAN_R1_20261126.md)明确模块、双来源／双时间轴、数据与驱逐、GB布局、接口／资源／验收及B0—B5，供技术审查；[已批准HTML](../docs/tasks/product-v5/frontend-demo/README.md)原字节保持。先数据分析再基础驱逐；[华为探测](../docs/tasks/product-v5/kv-cache/HUAWEI_KV_PROBE_PENDING_20261126.md)高重要性pending，TTL／保护期依赖真实数据。无异常不追加、不预热，未产品编码或现场执行。[优化副本](../docs/tasks/product-v5/product-optimization/ENTRY.md)已读全量回传并获准进入开发方案设计，[优化开发方案R1](../docs/tasks/product-v5/product-optimization/DEVELOPMENT_PLAN_R1_20261126.md)供审；用户选择全量准确、允许数小时、先减少重复工作，协议与代码尚未实施。不增加V4.1交付条件。[身份](SESSIONS.md)。Token异常休眠。

**2026-11-23汇报主线：两份七页讲稿标注Markdown已交Windows桌面。** 用户认可方案并授权成稿；[优化后／优化前对照](../docs/tasks/product-v4/promotion/speech-20261123/README.md)，均标重点、断句、逐页用时。优化后14分钟＋1分钟弹性，优化前约12分钟，均不含演示。P7按用户决定保留数据口径；XGBoost按用户新确认已实现并验证表述。原稿、HTML/PPT保持，无产品或Git动作。

**2026-11-24仿真线：V4.1八模型本机技术验收通过，用户人工验收待确认。** [最终报告/交接](../docs/tasks/v4/simulator-v41/V41_LOCAL_ACCEPTANCE_AND_V5_HANDOFF_20261124.md) · [契约](../docs/tasks/v4/simulator-v41/DS41_FULL_FLOW_CONTRACT_20261124.md)。DS41先闭环再扩四模型；新五CP1/MTP=true，旧V4新默认4096但历史32不覆盖。真实用户/低命中/MA及Chrome27组、重启读取通过；唯一候选18002/PID862975，18141已停。不打包/华为验证；V5独立。[本人记忆](tasks/simulator-v41.md)。

**2026-11-20最新：六页PPT已获用户审批通过，15分钟Markdown讲稿已交付。** [HTML／PPT入口](../docs/tasks/product-v4/promotion/huawei-report-r3/README.md) · [逐页演讲稿](../docs/tasks/product-v4/promotion/huawei-report-r3/speech/TOKENSCOPE_V4_SPEECH_15MIN_20261120.md) · [审核记录](../docs/tasks/product-v4/reviews/V4_HUAWEI_REPORT_R3_20261120.md)。讲稿按3／2／3／2.5／2／2.5分钟编排，不含现场演示；与成品同放桌面。用户明确只需Markdown。已批准HTML/PPT保持，无产品修改、服务、现场执行、commit或push。

**2026-11-19最新交付：三页可编辑PPT及对应HTML已放Windows桌面。** 用户授权三个subagent分别核对一页，主会话统一生成与显示检查；[文件、来源与校验](../docs/tasks/product-v4/promotion/huawei-report-r2/pptx/README.md)。桌面目录 `TokenScope_V4_三页汇报_20261119`，保留原HTML、华为风与内容，待用户评审。无commit／push。

2026-11-13用户明确：“我认可，可以认为V3已经通过验收。” **V3已通过用户验收并收口**，详[验收决定](../docs/tasks/delivery/V3_USER_ACCEPTANCE_20261113.md)。固定发布tokenscope-v3-c04-20261112、源码57fe9f6、WSL/桌面20文件及prompt修订保持身份；本轮文档commit不改变产品包。原报告/补证/已知限制保留，不再以“用户验收待定”阻断V4。

**2026-11-19最新：用户评审要求收紧为三页，华为风R2修改完成。** [打开V4三页](../docs/tasks/product-v4/promotion/huawei-report-r2/dist/index.html) · [修改与口径](../docs/tasks/product-v4/promotion/huawei-report-r2/README.md) · [文档检查](../docs/tasks/product-v4/reviews/V4_HUAWEI_REPORT_R2_20261119.md)。页序“场景与机会→ICSL案例→产品与协作”，删除业务覆盖页；原版／四页R1保留。86实例由C04九规格表核对，150,698请求／67appid由原只读回传核对；业务映射按用户最新补充。平台方向改资源池隔离，仍未启动实施。已通过离线版式／交互检查，待用户继续逐页评审；[角色状态](SESSIONS.md)。

研究路由仍为[流量HTML R2](../docs/tasks/product-v4/traffic/PRODUCTION_TRAFFIC_AND_USER_OPTIMIZATION.html)／[MaaS架构HTML R1](../docs/tasks/product-v4/maas/SCENARIO_ROUTING_MAAS_ARCHITECTURE.html)→原正文与内容底稿→原始证据／专题。两HTML是高优先级研究，汇报副本不替代它们；P2为次高优先级试点输入，详[长期入口](../docs/tasks/product-v4/V4_REVIEW_PACKAGE_20261115.md)。

重点支撑包含四象限HTML、MA流量画像HTML、MaaS现有架构、P1原始回传及主流MaaS／DeepSeek专项／扩展企业架构研究，路径与用途见[产品记忆](tasks/product-v4.md)。**[MA画像](../docs/huawei/MA_TRAFFIC_PROFILE.html)已接收为高优先级证据**：页面注明Qwen、10月20日08–09 UTC，仅登记文件与范围，引用的原回传／附件仍缺。调用类型／服务需求主线不变，H不是真实命中，[P2](../docs/tasks/product-v4/HUAWEI_P2_REVIEW_AND_PILOT_INPUTS_20261115.md)不能证明单MA承载。

MaaS P3-5单轮已回传：成功集合实际命中79.18%，协议完成2,814/2,911；末5分钟派发104条中85服务失败。按副线交接，用户已明确实验收口、不再追加实验；不能报告相对现网提速或容量已通过。流量短低场景切分样本独立27.67%对混合28.02%，不冒充新增理想收益。具体边界在审核及两线正文，Tokenization／编码复用和生产资源池实现仍pending。

主会话已完成V4汇报副本与离线文档检查，更新入口／记忆；未改两研究HTML／现场原件／产品，无提交或push、跨会话消息、现场执行／重跑／构建。既有本地Git检查点40e5301保持；详[主记忆](tasks/product-v4.md)。

KV cache优化→单卡任务产出方向不变；模型演进原分工保留，资产复用须核来源／配置／摘要／模式。本次仅批准汇报材料副本优化，产品前端／四入口／L4L5和旧数据结果／包保持；[协作与回传约定](../docs/tasks/v4/COLLABORATION.md)。

前序过程与登记原字节见[整理前快照](../achieve/2026-11-13/v3-close-v4-start/README.md)。
