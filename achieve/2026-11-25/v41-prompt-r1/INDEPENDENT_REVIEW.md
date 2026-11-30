# V4.1 B08 独立审查与交付记录

2026-11-24，镜像打包与审查 session `01a1800e-80b4-7400-a78b-a84f5b6e888d`。Windows CODEX_THREAD_ID/CODEX_SESSION_ID一致。结论：**独立本机 E2E 与容器复测通过；华为真实数据与业务收益待现场验证。** 不代用户签署现场或视觉审批。

## 范围与候选身份

已通过应用 read_thread 核实V4.1会话 `01a1f7b1-dedb-7791-aa6d-e37ecbd505d4` 的最新用户直接授权：“修改结束后，主动发送请求给镜像打包与审查，进行端到端验证、打包，prompt准备。等华为机回传报告后，再进行修改。” 同轮确认Qwen3.8 B896。此授权覆盖本线早期仅整理V5文档、不打包的范围；本轮不改产品、不发布Git、不远程执行、不停止华为正式服务。V5继续独立规划。

开发交接：[B07/B08](../v4/simulator-v41/V41_B07_B08_EXECUTION_HANDOFF_20261124.md)。B07的335文件全部SHA一致，交接清单SHA256 `90639bfd92b28cafc8d6c534b12459f1180e99ab0e47cd9f509e87fa0ebb469e`。实际候选包括未提交V4.1开发，不能仅拉main构建。

main保持`5f9d4f3d4bec4eaf986c16a431a2d2565bbdf1dd`。通过独立Git index固定677个相关源码/配置/测试/契约/交接文件到本地 `backup/20261124-tokenscope-v41-b08-source`，源码commit **`370eb67565ba496acaa24f0f9e84a56cfaa8d342`**；不切换共享工作树、不改主index、不push。其余已跟踪文件取基线Git对象，不夹带其他session未提交研究修改。23个编码资产逐项匹配锁，38个离线wheel全部属于requirements哈希白名单。

## 源码审查结论

- 八模型共用ModelId/生成目录与新V4.1契约；历史S0/V2冻结契约保持原摘要。新增模型使用各自固定revision/tokenizer/template；DS41原生适配与数字effort不回退旧代理，GLM不支持的关闭thinking显式拒收。
- 新state八模型MTP=false，反序列化省略字段仍保留历史True语义；已有设置和已claim运行快照不覆盖。新旧状态差异必须通过明确revision解释。Q38B896保持，旧DSV4新默认4096不改旧B32结果。CP、MTP、thinking属于不同参数。
- 监控与MA仅新增参数来源记录，核心ledger/replay计量、P/H/C口径保持；新模型TTFT不借旧参数。页面设置切换绑定实际模型，历史元信息读取冻结参数。
- AppShell、异常报告展示及四入口/L4/L5主结构未改；本线不编码或重新设计。浏览器检查包括模型切换、真实建议详情、MA详情、移动窗口、刷新和新context。展示业务GET不提交计算，观察到的写请求仅显式设置/新建任务操作。
- 导出、ETag、SSE生命周期相关实现未因本次模型扩展被改写；新增模型实际结果进一步做容器只读验证。Token新执行保持disabled，历史读取规则不扩展为新开发。

## 独立验证

先核实WSL旧PID862975命令、cwd、B06 state归属，正常TERM并确认18002释放；Windows进程盘点未发现旧TokenScope服务，保留无关应用进程。B06旧state不删除。WSL重建新dist，B08空state与全新Chrome context启动；随后停止本机候选，再以容器新state在同18002端口冷启动，不让旧候选并行。

| 检查 | 实际结果 |
| --- | --- |
| 后端独立针对性回归 | 44 passed；默认/显式MTP、历史冻结、DS41及其他新模型编码、正常业务链 |
| 前端 | 364 passed；TypeScript通过；16份实际snapshot通过eight-models-r2 schema，未知模型被拒绝，历史契约摘要不变 |
| WSL构建 | Node22.22.2；固定commit重新构建的4份dist与本机验收dist字节一致 |
| 本机真实worker/API | 八模型各16用户请求+4MA请求，用户/低命中任务/MA均到成功终态；不是mock |
| 本机Chrome | 27组通过；无页面异常/400以上响应；DS41 UI提交B256、原B128历史保持、恢复设置与刷新、新context通过 |
| 独立计量校验 | 直接读已固定Token分片，用逐Token最长共同前缀oracle核128请求的P/H/C，不调用产品ledger算法，全部一致 |
| 容器 | 独立空state再次完成八模型用户/低命中/MA及27组Chrome；Docker26.1.4/Compose2.27.1、linux/amd64 |
| 容器身份 | OCI源码commit/版本匹配；187个实际运行文件匹配，其中186个必需文件存在且匹配；4个HTTP资源字节匹配 |
| 容器重启 | service_instance_id保持，40份用户snapshot/排行/MA/诊断响应完全一致，仅GET读取 |
| 容器只读回归 | 16个appid模型范围、每范围1029分箱、ETag/304、NDJSON行摘要/计数、CSV格式、持久终态SSE通过 |
| 华为prompt命令 | 候选容器内实测Q38精确alias设置API，B896/MTPfalse保持；未执行真实数据或华为机器 |

资源隔离、输入只读、非root、rootfs只读与镜像标签已检查。构建固定base digest并network=none，pip离线--require-hashes。镜像ID **`sha256:a255356ebaa8cab8595e9d2e0ceef81dadb5fc0bc4e0fdde4da9eb54d396a18f`**。本机32GiB容器上限不冒充现场预算测试；华为prompt按2CPU/6GiB先测真实样本。

## 问题、修正与边界

本轮未发现需产品修复的阻断项。验证工具保留的失败：两次契约脚本调用缺少revision/实际响应目录参数，后按脚本真实参数完整重跑16份响应通过；归档首轮将已跟踪空占位data/derived/.gitkeep判成运行数据，保留部分归档，逐项核对README/空占位和已跟踪证据清单后修正打包规则。未删业务断言、未改产品换通过。

WSL无可用Node时在项目artifacts/builds/v41-tools下载固定22.22.2 Linux发行并对官方SHASUMS核验，SHA256 `88fd1ce767091fd8d4a99fdb2356e98c819f93f3b1f8663853a2dee9b438068a`。sudo无非交互权限，采用WSL显式root启动项目专用Docker daemon，不修改系统daemon或权限配置。旧前端包版本、Vite bundle大小提示、Starlette弃用提示如实保留，未据此改动业务。

华为现有Q38/DS41原始非法JSON仍可能阻断验收，不纳入本轮导入修复。旧报告的now/full混比、665条覆盖率、词表ID偏移归因、旧MA历史扩大后H降低均在新prompt要求补证，不能据聚合数值改仿真器。单块链式仿真不等于真实容量/驱逐/状态恢复，样本命中改善不直接等于线上时延或吞吐。

## 交付与证据

发布目录 `artifacts/releases/tokenscope-v41-b08-20261124`；完整清单、最终SHA和桌面复制结果见[发布记录](V41_B08_DELIVERY_20261124.md)。[华为执行prompt](HUAWEI_V41_B08_ACCEPTANCE_PROMPT_20261124.md)以隔离离线作业保护现网，只用真实数据，先量级/预算、后原生完整链，唯一Markdown正文嵌关键证据。正式服务切换另获用户明确授权；产品问题回本机，不现场扩功能。

原始证据目录：`artifacts/validation/simulator-v41/V41-B08`、`artifacts/reviews/v41-b08-20261124`。B00–B07原证据不覆盖，临时服务/专用daemon在交付收尾停止，旧state与失败记录保留。代码与镜像只本地/桌面，backup分支不上GitHub；本轮main不增加commit或push。
