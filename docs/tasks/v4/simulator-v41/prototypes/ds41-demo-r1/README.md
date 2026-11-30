# DS41 前端交互 DEMO R1

2026-11-24。状态：`DEMO_READY / USER_DISPLAY_APPROVAL_PENDING`。本DEMO是B00展示审批对象，不是产品端到端验收。

本机地址：[打开DEMO](http://127.0.0.1:18141/#/users)。静态入口为[index.html](index.html)；浏览器刷新恢复演示设置。仅监听本机，服务根目录为当前原型目录。

## 请检查

1. 原四入口与用户监控布局；新模型、部署名称与当前结果参数能否看清。
2. 新建分析和运行设置：DS41默认B128、CP1、MTP开启；改演示默认后，新建表单使用新值，已有结果保持原值。
3. 打开历史DeepSeek V4结果仍为B32；其新默认展示4096。异常分析保留低命中/Token、L4/L5与修改前后对照。
4. 无时间参数显示待配置；不从理想命中率推算速度。其余四新型号在DS41闭环后复用这些控件，不新增页面。

所有指标是固定展示示例；未读真实数据，未使用华为报告的近似92%指标；按钮不创建真实分析任务。未连接后端、未改产品配置、未引入编码资产。新五模型CP1、MTP=true已按用户决定写入计划；MTP默认开启不抹除显式覆写和历史值。

## 验证与复现

复用现有产品三份CSS的只读快照，另加原型局部样式；对应SHA见[manifest.json](manifest.json)。Chrome/Playwright验证19项通过，1440/390布局、四入口、模型/历史/设置/提交预览、异常证据与无写请求已核。实际证据：`artifacts/validation/simulator-v41/V41-B00/demo-r1-20261124-02/CHECK.json`及同目录截图。它们只证明原型交互。

本轮静态服务：WSL `.venv/bin/python -B -m http.server 18141 --bind 127.0.0.1 --directory /home/zhangxiyue/TokenScope/docs/tasks/v4/simulator-v41/prototypes/ds41-demo-r1`。原型无构建步骤；没有重启/停用产品服务。服务会话89136；停止前先核命令与PID归属，仅停止本原型进程。

复验（项目根目录Windows PowerShell，选择新的不存在attempt目录）：`node docs/tasks/v4/simulator-v41/prototypes/ds41-demo-r1/check.cjs artifacts/validation/simulator-v41/V41-B00/<新attempt>`。依赖项目已有Playwright及本机Chrome。

按用户要求，明确“前端展示审批通过”后先给出DS41前后端全流程契约，再进行产品实现与本机E2E；不提前以此DEMO登记后端能力通过。
