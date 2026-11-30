# 八模型默认块设置：仅配置、不停服可行性核查

2026-11-23。V4.1仿真架构讨论；本人Windows SESSION/THREAD复核均为 `01a1f7b1-dedb-7791-aa6d-e37ecbd505d4`。本轮为只读源码/已交付身份核查及文档记忆更新，未连接华为机。

## 用户最新决定

| 模型 | 目标默认block_size | 决定性质 |
| --- | ---: | --- |
| GLM 5.2 | 128 | 用户确定 |
| GLM 5.3 | 128 | 用户确定 |
| DeepSeek V4 Flash | 4096（原32） | 用户确定；历史结果保留原参数身份 |
| DeepSeek V4.1 Flash | 128 | 用户确定 |
| Qwen 3.6 27B | 1536 | 用户确定 |
| GLM 5.3 Flash | 640 | 先设此值，待用户提供部署方案后检查修正 |
| Qwen 3.8 27B | 896 | 同上 |
| Qwen Flash Next | 896 | 同上；准确型号身份仍待核 |

以上是用户目标参数决定，不证明现场恢复粒度已经验证。用户要求提供仅增加配置信息、不影响现有服务和前端的华为prompt；若必须停服务重新部署，应直接告知并停止产出prompt。没有授权本机或现场编码、停服、重部署。

## 结论

**修改已有模型的运行设置可在线完成；新增五模型不能在现有版本中仅靠配置实现。按已交付C04架构，新增模型需要更新程序/资产及相应前端模型识别，并重启或替换服务。因此触发用户停止条件，本轮不产出现场执行prompt，也不执行局部设置变更。**

“单块仿真算法可继续复用”与“现有产品能动态注册任意模型”是不同能力。前者成立，不推出后者。

## 定向证据

- `src/tokenscope/domain.py:9,31,98`：ModelId、模式映射和DEFAULT_SETTINGS仅含GLM-5.2、Qwen3.6-27B、DeepSeek-V4-Flash-0731；新模型不是外部配置自动发现的条目。
- `src/tokenscope/monitoring/service.py:56`：模型列表遍历DEFAULT_SETTINGS；`storage.py:131`的更新先读取已有模型，再新增配置revision，不能用于注册未知模型。
- `src/tokenscope/api/app.py:208`和`api/views.py:135`提供已有模型设置PUT；`storage.py:217`在claim时冻结最新revision。无需重启进程，但会影响之后领取的任务（包括尚未claim的排队任务），不改变已经冻结的任务和历史结果。它修改当前state的运行默认，不会改变程序初始化DEFAULT_SETTINGS或所有独立state。
- `src/tokenscope/encoding/assets.py:22,42`的锁记录也受ModelId限制；当前锁仅三旧型号。只向锁追加新型号可能导致整份锁校验失败，不能作为新增注册方法。新型号还需Tokenizer/Template/有效模式身份，DeepSeek有专用recipe分支。
- `apps/viewer/src/features/v2/common.tsx:3`固定三个模型选项；`api/validate.ts:3`加载编译内置schema，`api/generated/schema.json`的ModelId枚举仅三种。保持页面布局可作为后续目标，但现有前端代码/协议不能原封不动承诺支持新模型。
- `deploy/monitoring/Dockerfile`将源码、模型资产、锁及前端dist复制进镜像；`compose.yaml`为只读容器，挂载inputs/state；`src/tokenscope/cli.py`普通启动uvicorn，无模型注册热加载入口。现有设置接口不具备热更新代码/模型枚举的能力。

上述核心注册、设置、编码、启动、部署和前端文件已定向与已交付源码 `57fe9f64d78f6363ee18a12ff97693e00ae1fe3d` 比较，无差异。现场回传登记版本为 `tokenscope-v3-c04-20261112`，见[原报告身份](../../../huawei/HUAWEI_V3_C04_ACCEPTANCE_REPORT.md)与[用户验收通过](../../delivery/V3_USER_ACCEPTANCE_20261113.md)。本轮没有远端实时核验，不把历史部署记录表述为11-23现场探测。

## 当前边界与后续

GLM5.2=128、Qwen3.6=1536已是代码初始化默认；实际state是否另有覆盖须现场只读查询才可确定。DeepSeek V4现有ID的block_size可经已有接口改为4096，但不自动改变CP、MTP或末尾规则，也不构成本轮完整八模型接入。遵照停止条件，本轮不附带一个仅改旧模型的替代执行prompt。

不得以新模型作为旧模型alias代替独立身份，也不手改运行数据库或容器代码绕过注册/资产/协议限制。本轮只记录用户参数决定和核查结论；原源码、运行配置、锁、契约、前端、state、历史报告及包保持，无现场命令、测试服务、分析、构建、提交或push。
