# V4.1 batch执行记录

最新结论：B00用户已批准，B01–B05 CLOSED；B06 LOCAL_TECHNICAL_PASS，用户人工验收待确认。[最终报告与唯一服务入口](V41_LOCAL_ACCEPTANCE_AND_V5_HANDOFF_20261124.md)。下列IN_PROGRESS标题为当时启动记录，以后续闭环结论为准。

实际session：`01a1f7b1-dedb-7791-aa6d-e37ecbd505d4`；角色由架构讨论按用户授权增量承担本线开发与验证。计划：[V41_BATCH_PLAN_20261124.md](V41_BATCH_PLAN_20261124.md)。

## V41-B00 / 2026-11-24

状态：`CLOSED`。用户2026-11-24明确“前端展示审批通过”，G00关闭；随后授权先给契约并推进开发。

### 代码方案与范围

只在`prototypes/ds41-demo-r1/`创建HTML/CSS/JS独立原型与验证脚本；引用原AppShell/V2样式快照。旧三模型＋DS41演示、DS41 B128/CP1/MTP=true、冻结历史、新建预览、设置、四入口及L4/L5。其余四型号不虚报已支持，后续复用同界面。原型无后端调用；正式源码、运行配置、锁文件、契约、资产与旧服务未改。回退仅关闭本静态原型服务，保留文档与验证证据。

最新计划已改为DEMO批准后才给全流程契约和开展产品开发；原B00资产核验移至B01。新五型号CP1/MTP=true为用户已定，不再列待批。保持七个记录检查点，实际按DEMO/DS41/四模型扩展三段推进，不增加重复审批。

### 问题与处理

- B00-I01：Windows Node24从WSL UNC定位模块包时出现上层package路径错误。原型目录增加private/type=commonjs的局部package.json，不改产品依赖；复验成功。初次启动错误发生在创建attempt之前。
- B00-I02：初稿设置说明固定写DS41，切换旧GLM/Qwen会产生错说明。改为所选模型名称及对应默认B；保留旧V4历史32/新默认4096的专门说明。第二次原型复验通过。

### 实际测试

命令：Windows项目根目录运行`node docs/tasks/v4/simulator-v41/prototypes/ds41-demo-r1/check.cjs artifacts/validation/simulator-v41/V41-B00/demo-r1-20261124-02`；退出0；Chrome/Playwright；19检查PASS、pageerror为空、非GET/HEAD写请求为空。完整CHECK和9张截图见该attempt。第一次通过的attempt-01保留，修正说明后以-02为当前证据。桌面设置弹窗、390宽度页面图已人工视觉检查；无关键溢出。

代码/只读参考文件/HEAD及CHECK摘要：[manifest.json](prototypes/ds41-demo-r1/manifest.json)。产品目录git diff无本线修改；其他会话dirty保留。产品单元/集成/编码/worker/HTTP E2E均NOT_RUN，不以原型测试代替。

### 闭环与下一步

原型技术检查完成，当前待用户展示审批；不将等待视为批准。唯一展示URL为http://127.0.0.1:18141/#/users，仅静态原型服务；未操作旧版产品服务。收到明确展示批准后先交DS41前后端全流程契约，再按计划实施，DS41本机闭环后扩四模型。仅本机验收，无镜像/Huawei/Git发布/V5建会话动作。

## V41-B01 / 2026-11-24 · IN_PROGRESS

DS41全流程设计契约已先行给出：[契约](DS41_FULL_FLOW_CONTRACT_20261124.md)。机器契约待B02实测冻结。产品改动前基线保存于`artifacts/validation/simulator-v41/V41-B01/baseline-20261124/baseline.json`；其他会话dirty原样保留。下一步固定官方小型资产、核模式及参考编码，按原计划实施，不重新申请既有授权。

### B01验证闭环

G01 CLOSED：真实官方DS41 revision314113f8、Tokenizer SHA c90dfa01…、配置6ac8c8dc…（与旧V4配置相同）、Template d959d804…已固定；Tokenizer不同，未直接复用旧词表。pytest-03.xml记录76通过（49.37s），ruff通过。原旧三个asset spec字节语义与adapter identity输入保持，single/batch/explain/直接库参考、长输入、字面控制串、模式/坏资产负例通过。

B01-I01：下载中SSL EOF；固定revision有限重试完成，未换来源。B01-I02：recipe0.2.0虽有V41渲染但请求转换不接受数字effort，首轮17失败59通过（pytest-01.xml保留）。新DS41局部桥接仅调整显式生成的思考前缀数字并移动后续控制边界；不搜索替换用户内容，旧模型不经过此分支。DS41新增独立adapter identity；官方Python参考在1/75/100及low/high/max、thinking开/关全部对齐；直接native别名/批量路径也通过。无依赖升级、无仿真修改。

## V41-B02 / IN_PROGRESS

共享ModelId用于用户和MA契约；新运行runtime追加参数来源，旧结果不回填。下一步新契约目录及真实后端/异常链检查；旧冻结文件不改。

### B02验证闭环

G02 CLOSED：DS41真实CSV→用户注册/worker/发布/排行与冻结view→user_v2来源prepare/自动diagnose→完整方案重编码重放通过；修改当前B256后旧结果仍B128，冲突409与错误型号422、用户接口实例失配409通过。MA真实pre/now回放与参数来源通过。pytest-03共48通过、1失败为旧测试仅期待三个默认；按新增模型事实改为四型号精确映射，pytest-04的17项全部通过。新DS41两项完整链在pytest-03中已通过。实际ViewSnapshot通过独立AJV与未知模型负例；机器包ds41-r1冻结，mypy143文件通过。

B02-I01：本机未装旧contract脚本使用的jsonschema，改为现有前端AJV对捕获真实响应独立验证，不新增运行依赖。B02-I02：测试初稿误将基础view GET当强制身份门禁，改为实际有该契约的用户接口验证409，前端仍校验基础结果身份；不扩大旧接口语义。B02-I03：源码确认Token新建休眠，契约/计划勘误为低命中完整执行＋旧Token只读，不启用legacy_diagnostics。

## V41-B03 / IN_PROGRESS

从已验证ds41-r1机器契约生成前端类型/AJV/握手，复用已批准四入口与控件。随后盘点/停止旧本机TokenScope服务，以新state、新dist及新浏览器完成真实E2E；不依赖B00静态原型。

### B03验证闭环

G03 CLOSED：WSL Node22.22.2构建候选dist-01成功，TypeScript/eslint通过；vitest-02共364通过。服务盘点仅发现B00原型18141，已验证PID/命令后停止，端口释放；无旧产品18002监听，无Docker命令，编辑器进程保持。独立e2e-01空state、真实worker/API完成旧三＋DS41各2appid监控、正常V3低命中诊断、MA回放，全部守恒，数据均为固定合成输入。

真实Chrome/Playwright browser-04共15组检查通过，pageerror/API400+为空；实际UI新建DS41 B256，既有B128结果保持，恢复当前128；四入口、模型/APP切换、报告卡片/证据详情、MA展开、刷新及新浏览器连接通过。1440/390截图已视觉核查，未见关键溢出。新模型TTFT明确未配置，不继承旧耗时。

B03-I01：Windows Node无法加载Linux rolldown，使用项目已安装WSL Node22，不改依赖。B03-I02：旧测试fixture缺新增显示使用的冻结settings、握手fixture仍三型号，补全真实fixture并增加拒绝旧三型号runtime检查。B03-I03：browser-01/02定位了两个filter-meta；收紧至主监控区域。browser-03使用同页hash替换模拟历史打开，但该旧页面只在挂载读取URL；改走真实“打开运行”控件验证历史切换，未扩大路由实现。失败attempt均保留。证据根：artifacts/validation/simulator-v41/V41-B03/。

## V41-B04 / IN_PROGRESS

DS41 G03闭环后启动其余四模型；沿固定官方revision、逐文件摘要、有效模板模式、统一编码/仿真/契约路线接入。未启动完整状态恢复或部署仿真。

### B04验证闭环

G04 CLOSED：固定四型号官方revision及三份编码文件；GLM两新型号Tokenizer/config与GLM5.2相同、Template各自不同；Qwen3.8两型号的Tokenizer/config/Template全部相同，与旧Qwen3.6不同。独立模型身份保留，均只支持既有纯文本范围。资产摘要/special tokens数量与摘要见V41-B04/assets-audit.json。

实际pytest-01共73通过，另31项因验收脚本未先创建basetemp父目录而setup失败；创建父目录后仅重跑受影响集及相关回归，pytest-02共38通过。官方参考Token IDs、原生/显式模式、tool/字面特殊串/长输入、batch/single/detail通过；五新模型实际用户→低命中诊断和MA流水线通过。AJV独立校验5份真实view及未知模型负例通过。eight-models-r2机器包冻结、前端重新生成；TypeScript/eslint通过，vitest364通过，mypy143文件通过。

B04-I01：资产登记脚本误用sources键，改为现有repositories；下载中SSL EOF固定revision重试成功，已完成文件按摘要恢复。B04-I02：GLM新模板只支持思考前缀，明确拒绝关闭thinking，设置控件不提供该无效模式；native max/clear_thinking=false与low/high/clear=true均对齐官方。MTP独立仍true。B04-I03：基准材料的Qwen Flash Next官方身份确认Qwen3.8-Flash-Next，现场服务拼写仍待用户部署证据；明确别名不等于已核实现场部署。

## V41-B05 / IN_PROGRESS

开始旧V4新默认4096、既有32/人工覆写/历史结果兼容验证。只在隔离测试副本执行版本化设置变更，不重置本机既有用户state。

### B05验证闭环

G05 CLOSED：旧V4新空state默认4096；ControlStore仍INSERT OR IGNORE，不自动重置既有记录。compat-02使用B03真实合成结果的一致副本，原路径隔离验证后原件恢复、全文件SHA不变。旧三编码重放和报告读取通过；旧V4冻结32重新诊断，所有recommendation前后窗口与原报告完全一致。已claim32/待claim4096、preview、expected_revision更新、409冲突、不重复PUT的幂等升级流程、人工777/CP2/MTPfalse重启保留、新revision回退32通过。无schema迁移/无启动时批量升级/原用户state未访问。

pytest-02：86通过4失败；其中旧pipeline样本不足两个4096块、对新GLM强制关闭thinking，以及旧契约测试仍读三型号schema。按有效模式/足够边界样本和新冻结八模型契约修正测试，旧冻结文件不动；pytest-03相关31项全部通过。B32/128/640/896/1536/4096及CP、MTP、尾Token独立参考算例通过；原阈值签名与TTFT默认隔离测试通过。

B05-I01：compat-01搬迁state直接读诊断触发既有WorkerSpec绝对路径完整性409。未放宽校验；compat-02先停止已闭环DS41服务，暂存原件，只把隔离副本置于原路径测试，再finally恢复原件并全量哈希核对。复制state到任意新路径仍不是受支持的迁移方式。B05-I02：首条pytest命令含不存在的测试文件，未运行；修正到现有文件，attempt记录保留。

## V41-B06 / IN_PROGRESS

停止旧候选的PID/命令与18002释放证据在B05/services-stopped.json。用最终八模型源码、独立新state/dist、全新Chrome上下文做最终验收；旧四入口、L4/L5及Token休眠政策保持。最终技术结论不代用户人工验收。


### B06技术闭环

G06技术门槛通过：最终八模型真实worker/API完成，128标准请求＋32MA请求；前端实际提交另16条DS41覆写运行。browser-02共27组检查通过，pageerror/HTTP400+为空；只发生预期2PUT＋1POST。八模型用户/异常证据/MA、模型与APP切换、全部新建模型别名/当前B预览、DS41覆写及旧参数保持、四入口与新浏览器/390布局通过。1440实际异常页/设置及390监控截图已视觉检查。原AppShell/Reports、统一仿真/MA replay/收益evaluation、旧三个asset spec及TTFT默认源均与B01基线一致。

最终监控回归pytest-01为304通过3失败；test_robustness对GLM两新型号固定关闭thinking，test_user_runs旧重复样本不足4096块命中边界。修正合成fixture有效模式/长度，pytest-02相关23项全通过；无生产算法改动。pytest-03的L4/L5与Token规则/变换兼容27项通过。B06-I01是上述旧fixture；B06-I02 browser-01文字定位漏了原提示中的τ，修正测试文字后browser-02通过。保留失败证据。

最终服务重启：原PID857980核验后停止、18002释放，按相同源码/dist/state重启为PID862975；八型号监控/报告/MA全部可读，9个基础运行数不变，封存run文件SHA不变，instance身份稳定。新Chrome只读复验无POST/PUT/pageerror。资源记录覆盖五新型号40K–60K Token长输入，Linux峰值RSS约262–497MiB，无推理性能结论。mypy143文件通过，最终改动文件ruff/format和git diff空白检查通过，TypeScript/eslint与前端364项通过；源码/dist实际SHA核对无漂移。

结论文件：artifacts/validation/simulator-v41/V41-B06/LOCAL_TECHNICAL_PASS.json；最终报告：V41_LOCAL_ACCEPTANCE_AND_V5_HANDOFF_20261124.md。候选18002保留供用户验收；当前无未关闭技术FAIL。用户人工验收仍PENDING；无镜像/华为/打包/提交/push/V5编码或建会话动作。
