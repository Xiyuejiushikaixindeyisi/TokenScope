# DS41 前后端全流程契约 · V41-DS41-R1

日期2026-11-24；实际执行者`01a1f7b1-dedb-7791-aa6d-e37ecbd505d4`。用户已明确“前端展示审批通过”，并授权先给本契约、再按batch开发及本机E2E。B00关闭；本文件先固定实现约束，机器Schema/OpenAPI在B02实测后冻结，不能把设计写成已通过的能力。

## 1. 身份与参数

| 项 | 契约 |
| --- | --- |
| 规范模型ID | `DeepSeek-V4.1-Flash`，独立于`DeepSeek-V4-Flash-0731` |
| 展示名称 | DeepSeek V4.1 Flash；选择值/请求/结果均使用规范ID |
| 精确请求别名 | `DeepSeek-V4.1-Flash-1017-Core-200K`及规范名的小写拼写；无通配前缀，不自动归入旧V4 |
| common_name / model_standard_name | 部署服务标识与规范ID分别保存，不用部署名反推Tokenizer或最大长度 |
| 新默认 | block_size=128，block_size_unit=simulation_input_tokens，cp_world_size=1，mtp=true，prefix_cache_enabled=true，hybrid_enabled=false，cache_mode=full_block_approximation |
| 编码默认 | 使用官方参考thinking默认开启，对应thinking_enabled；不是部署模式已验证。显式请求可选开/关；MTP与thinking独立 |
| 算法 | 沿用full-block-mtp-v1，不修改仿真/MA重放/收益公式 |
| 时间参数 | 新型号无chunk_seconds标定，不继承旧V4值；原位置显示待配置，Token结果仍可用 |

旧三模型的ID、固定编码身份、历史参数与结果保持；旧V4新默认4096在B05处理，其历史32不回填。DS41试点契约仅旧三＋DS41；另四型号待DS41闭环后按独立契约revision扩展。

## 2. 编码与资产

官方来源为[DeepSeek-V4.1-Flash](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/tree/314113f8a7dadb388215396ba5fbee2c610a04d6)，本次固定revision `314113f8a7dadb388215396ba5fbee2c610a04d6`，MIT。仅获取Tokenizer、配置、Template/参考encoding与许可证等小文件，不下载权重。文件逐项SHA入资产清单；模板实际执行由现有deepseek-recipe 0.2.0的DeepseekV41Encoding及DeepseekV41Flash负责；该版本请求层仅接受命名effort，DS41局部适配把明确生成的75预算前缀替换为固定来源定义的数字预算，控制区间同步调整，官方Python参考与实际IDs验证。参考Python渲染、原生recipe和产品Token IDs须对齐；未对齐不能启用模型。

- 必须核完整special tokens含System、BOS/EOS、思考/DSML等边界。不能在旧词表补造ID或仅按词表数量相近声明复用。
- 有效选项保存到逐请求证据。仅DS41新增严格冲突检查：顶层与chat_template_kwargs同名不一致、thinking与enable_thinking含义冲突均拒绝。显式一致值优先于profile默认；缺省用经固定来源确认的默认。
- reasoning_effort支持官方1–100整数及low/high/max映射50/75/100；默认high/75，仅思考路径影响渲染。布尔值、越界/不支持别名拒绝，避免静默忽略。
- 仅现有文本请求范围；多模态保持明确拒绝。工具关联与参数JSON错误按既有质量/错误路径处理；不自动修JSON。
- 同一ModelEncoder服务single/batch/explain和异常重编码。用户正文中同形控制Token不可当模板控制Token；不截断输入。
- 新模型asset/encoder identity独立；旧spec、文件与旧adapter identity输入不改。新快照包含真实资产、profile、有效选项及参数来源；缺资产/错SHA/缺控制Token拒绝执行。

## 3. 前端到后端接口

保留路由与载荷结构，只在新契约中增加受控模型枚举及对应配置约束。精确计数沿现有wire规则：监控view/用户/MA的计数字符串保留，设置接口沿该接口已定义的字符串或数值类型转换；不通过浮点重新序列化大整数。下列ID为说明变量，不是可复用真实运行ID。

| 场景 | 现有接口与本次要求 |
| --- | --- |
| 能力/模型设置 | `/models`及`/monitoring/models/{model_id}/settings`的现有模型目录/GET/PUT；四模型统一目录，DS41设置与能力一致，缺资产不误称可执行 |
| 用户新建 | POST `/monitoring/user-v2/runs`，body=`{submission_key,file_ref,common_name,model_id}`；示例model_id=DeepSeek-V4.1-Flash，common_name=DeepSeek-V4.1-Flash-1017-Core-200K；202后按user_run_id读取回执 |
| 绑定既有运行 | POST `/monitoring/user-v2/bindings`，原body=`{submission_key,base_run_id,common_name}`；模型从已冻结base run取得，不重命名旧运行 |
| 状态/历史 | GET `/monitoring/user-v2/runs`及`/runs/{user_run_id}`；沿accepted/base_pending/indexing/ready/empty/failed/interrupted，ready必须有base_run_id/index_revision；切换模型不得串历史 |
| 排行/长度 | GET `/monitoring/user-v2/runs/{id}/rankings`、`/modes`，按同一appid/model/common_name范围，累计H/P，不平均逐条比率 |
| 时间预算 | 既有`/monitoring/user-v2/ttft/defaults`与evaluations；DS41无默认时间配置时维持未配置语义，禁止拿旧V4秒数补0或替代 |
| MA新建 | POST `/monitoring/ma/runs`；原submission_key/pre_file_ref/now_file_ref/model_standard_name/model_id/pre_start/now_start/now_end/source_timezone；pre/now各相邻1小时，独立文件、实例spec合法 |
| MA结果 | 原`/monitoring/ma/catalog`、`/runs/{id}`、`/instances/{uuid}`及availability；实例命名空间与实际/理想证据分开；DS41不改预热和重放次序 |
| 设置更新 | 复用expected_revision＋changes，冲突409后重新读取；新领取任务冻结新revision，已领取/已完成结果保持原参数；不会因查看页面触发重算 |

实例保护保持：用户/MA及明确要求身份的监控view写接口使用`X-TokenScope-Instance-Id`；诊断V3使用`X-TokenScope-Service-Instance`。不同命名空间不混用。失配409、错误输入422、缺资产503、未知资源404沿现有错误封装；不向客户端回显原始请求或文件路径。

## 4. 统一计量与异常全链

CSV的hash_id、appid、model_handle_start_time、completion_tokens、request_input走现有准入/质量/排序。J为原始JSON计量，P为完整模板输入，H为理想复用输入，C=P−H；输出completion_tokens独立统计。CP=1下有效B=128；保持末尾floor((P−1)/B)与MTP退一命中块。逻辑磁盘ledger无容量/并发/状态恢复建模，不输出实际引擎性能结论。

已有用户运行→正常诊断来源→POST `/diagnostics/v3/source-preparations`→轮询preparation/execution→POST `/diagnostics/v3/tasks`（preparation_id、submission_key）→轮询task→GET report/evidence。实际采样与执行参数沿现有PreparationRequest3；不添加DS41专属采样器。核查更正：当前正常产品Token异常新建为休眠，DiagnosticPolicy3对旧POST返回LEGACY_DIAGNOSTICS_READ_ONLY；V4.1保持此政策，只验证旧Token报告可读。隔离兼容测试可运行旧规则，但不宣称恢复产品执行能力；不改探测器定义。

至少用一个正常自动发现的L1场景走完整修改plan和统一重编码/重放，不以直接pair_prefix结果替代。对每方案固定同一成员/顺序/初态/模型/资产/profile/B/CP/MTP，保存P/H/C前后、命中率百分点变化、saved_C=C_before−C_after；允许零/负收益，不相加单项收益。旧Token报告的T2/T4待确认、T3等原语义保持；L4/L5使用原规则。页面GET只读已发布报告。

## 5. 已批准展示的落地约束

- 保持用户监控、搜索与排行、异常分析、MA集群监控四入口，复用现有组件/布局；不新增配置模块。
- 模型选择/新建/运行设置/筛选/历史采用同一受控模型列表，值为规范ID，名称和服务标识分别显示。初期只有旧三＋DS41。
- 用户监控与异常可见当前结果的冻结B/CP/MTP；设置弹窗显示当前设置，保存后不改变正在查看的历史结果。DEMO保存即未来任务生效是示意，正式实现遵循后端claim冻结时点。
- 缺资产/未配置时间/加载失败有明确状态，不静默切回旧V4。新模型收益来自正式实算，DEMO数字不会进入产品。
- L4/L5各一卡、最多3例保留。原有两类异常、深链/刷新/返回与历史可读保持；同稿不重复展示审批。

## 6. Schema、兼容与冻结

B02在新目录`docs/contracts/simulator-v41/ds41-r1/`产出机器契约和manifest；旧S0、用户2.0/2.1、MA及旧冻结文件原字节保留。本次模型集合变化以独立contract_revision标识及文件SHA固定；现有namespace/存储schema/version字段不为改模型名而强制迁移。静态监控OpenAPI需选择新包，不能仍注入旧三模型枚举。

先实测核心/用户/MA/异常Python DTO与真实HTTP成功错误例，再固定新Schema/OpenAPI；前端由该包生成types/AJV/握手输入，不手工放宽为string、不关闭校验。旧user操作兼容检查采用本次经过核验的四模型投影，旧冻结文档保留作回归基线；不能将旧三模型精确枚举握手误称仍完全相同。

旧三ID、旧封存报告/设置revision/编码identity均保持；新默认不会覆写旧结果。当前前后端需成对启动；旧前端不承诺识别新模型。回退使用旧候选＋旧state副本，不让旧程序消费含新型号的新state。

## 7. batch门槛与后续

B01：固定真实资产/模式，参考IDs/渲染、批量/详细路径、负例及旧编码身份通过。B02：正常用户/MA/V3低命中全链与旧Token只读兼容、冻结参数、实际OpenAPI与Schema一致。B03：按项目规则核停旧本机TokenScope进程/端口，用新state、新浏览器、候选源码/dist完成DS41真实HTTP/worker/浏览器E2E与旧读。通过后B04扩四新模型，B05默认升级兼容，B06最终本机验收。

测试计划仍为[V41_TESTS_20261124.md](V41_TESTS_20261124.md)。失败记录实际根因与复验；资源/业务边界不降低。正式技术通过与用户本机验收分开登记。不打包、不华为验证、不commit/push、不自动新开V5会话。
