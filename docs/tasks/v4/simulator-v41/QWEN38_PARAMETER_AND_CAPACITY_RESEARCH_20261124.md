# Qwen3.8部署推导、误差来源与V4.1容量判断（2026-11-24）

本轮依据用户最新要求做本机静态研究，不追加现场探索、不运行全量分析、不修改源码/默认参数/服务。V5设计由独立会话继续。本文件补充上一份回传核查，尤其纠正将代理资产差异泛称为词表差异的不足。

## 1. B的可计算部分

用户提供GF_PACK=vllm_ascend_0_23_0/0.0.1.20261021110355.8b091e6f、TP4/DP1、24卡三对PD、Mooncake、MTP关闭、P启用APC、D关闭APC。没有显式block-size/prefix-match-unit/KV及SSM dtype；入口脚本及模型目录可提供隐式配置，不能由环境变量表唯一恢复最终值。不访问私有入口，不保存其中凭证。

本轮联网核查公开v0.23.0及此前固定commit：
- [Ascend通用默认](https://raw.githubusercontent.com/vllm-project/vllm-ascend/v0.23.0/vllm_ascend/utils.py) refresh_block_size中128确实存在；hybrid专用尺寸逻辑不由普通分支统一压回128。
- [hybrid旧布局](https://raw.githubusercontent.com/vllm-project/vllm-ascend/v0.23.0/vllm_ascend/patch/platform/patch_mamba_config.py) kernel_block_size=128；以SSM页除K单页计算attn_block_size，配置小于该值会被放大。Mooncake并不等于代码中专门判断的AscendStoreConnector。
- [dtype计算](https://raw.githubusercontent.com/vllm-project/vllm/v0.23.0/vllm/model_executor/layers/mamba/mamba_utils.py) GDN的auto可继承conv/model dtype；[模型配置更新](https://raw.githubusercontent.com/vllm-project/vllm/v0.23.0/vllm/model_executor/models/config.py)也可由模型配置mamba_ssm_dtype覆盖，不能自动假定FP32或BF16。
- [Qwen3.8新版文档](https://docs.vllm.ai/projects/ascend/en/v0.30.0/tutorials/models/Qwen3.8-27B.html)有独立prefix-match-unit=16示例，说明管理页/匹配单位可分离，不证明用户0.23定制包支持或默认开启。

沿固定参考材料Q38形状计算，TP4下value heads=12，KV heads=1，head dim=256，state维度128×128，conv历史3、分片通道2560。假设KV/conv为BF16且无MTP：

- K bytes/token=1×256×2=512；K+V=1024。
- FP32 state bytes=12×128×128×4=786432；conv=2560×3×2=15360。
- 旧布局B=128×ceil(786432/(128×512))=1536。
- 新完整布局B=128×ceil((786432+15360)/(128×1024))=896。
- 若state为BF16，相同两式分别为768/512。

这是条件计算，不是现场观测。128是有源码依据的通用/kernel粒度或潜在细粒度匹配候选，但在上述hybrid旧布局下不是推导出的管理块。公开0.23路径比新版896更贴近用户包标签，但内部补丁/入口/权重配置不能从标签推断。建议撤销“896已按该部署校准”的解释，亦不凭倒挂直接认定128为真实值。产品单B仍定义为有效复用粒度，无需升级成完整状态仿真。

## 2. 编码资产静态比较（新证据）

直接比较TokenScope锁定的Qwen3.6 revision 6a9e13bd6fc8f0983b9b99948120bc37f49c13e9与Qwen3.8 revision 37561816e66b5b9153b1b64c10968c18c1e6f4a0：

- tokenizer.model完全相同：248044词条及ID完全一致；247587条merges完全一致。
- pre_tokenizer/normalizer/post_processor/decoder/truncation/padding全部相同。
- added_tokens从26增至33，原26项对象完全相同。新增7项均audio/tts标记（ID248070–248076）。
- tokenizer_config仅response_template/chat_template两键不同。
- Chat Template实质变化：3.8默认thinking下注入reasoning-effort指令（默认xhigh）；历史assistant默认preserve_thinking由显式true才保留改成默认保留；不再从content内think标签抽取reasoning_content；tool_call空参数处理变化。

因此，对同一渲染文本、未触及新增标记的纯文本输入，基础Tokenizer替换不产生BPE差异；现场报告所谓词表全面变化/ID系统偏移不能成立。真正需要避免的是沿用旧模板与旧thinking历史处理。该结论仅针对以上锁定资产，不冒充已核实现场权重目录摘要。

不能从聚合统计算出方差解释率或R²；尚无逐请求成对原生结果。现有证据允许缩小方向：基础词表因素可排除，模板保留历史reasoning会使长度与前缀结构发生数据依赖变化，可能产生远大于长度百分比的命中率偏差，但不保证解释全部倒挂。不开MTP不等于不生成/不保留thinking。

## 3. 参数影响的上界

当前FullBlockStrategy的H=B×max(matched_blocks-int(mtp),0)，无容量逐请求发布输入完整块。固定编码、历史、范围及顺序时，设X=min(P-1,历史最长共同输入前缀)，MTPfalse的H=B×floor(X/B)。此模型不含历史生成Token、真实状态恢复或共享KV。

896=7×128，所以仅B896→128，每请求收益只能是0/128/256/384/512/640/768 Token。两个MA总体最多分别提高0.913和1.078个百分点（上界未考虑冷请求，实际可更低）。B1536→896的已报观测仅+0.140和+0.126pp。

MTPtrue→false在现实现中每个原有匹配请求增加一块，B896下两个MA上界1.065/1.258pp；本报告原本false，MTP对本次倒挂的解释为零。若从B896/true一起改至B128/false，上界也仅每请求1664、约1.98/2.34pp。

因此配置默认需要改进，但不能说已经证实B与MTP导致约45pp差距。缺历史/共享范围/PD计数/模板及输出历史不完整仍有大影响；不因用户不追加实验就伪造原因比例。

## 4. 6万请求/20GB容量推导

依据样本均长76085外推（非总体已知均值）：60000请求约4,565,100,000输入Token。uint32分片18.2604GB（十进制）。按真实63896条估算则4.862B/19.446GB。

B896约509万完整块处理量，B128约3566万，约7倍；这是处理次数尺度，唯一ledger条目取决于共享，耗时不一定7倍。若全部不同，32字节hash净载荷约0.163GB/1.141GB，另有SQLite页及索引开销。

源码事实：CSV及编码默认256条或16MiB批次（单条超批限仍可入批），token shard按64MiB滚动，回放逐请求读token，ledger磁盘SQLite缓存8MiB；不是全量Python对象常驻。编码同时处理raw JSON和模板文本，16MiB并非进程RSS上限，单条超大输入与并发作业仍可能抬峰。

低命中分析automatic_profile至多300条、64MiB原文、4M输入Token，之后按模型VmPeak继续缩减；候选每请求前驱默认16，不是6万请求两两比较。故全量监控与全量诊断不可混称；诊断结果覆盖范围必须标明样本。

现场既有10-26环境证据：40逻辑CPU、375.9GiB RAM、/home约401GiB余量，非当前空闲保证。物理规格足以支撑受限流式分析，GPU不是离线回放前提。建议未来验收起始配额8逻辑CPU、16–32GiB RAM、单监控作业，预留100–150GB磁盘，属工程预算而非保证的实测峰值；20GB原始/快照、SQLite正文、18GB token、临时文件和多次结果须分别计数。

有效编码吞吐若按“完成模板输入Token数/总编码阶段墙钟秒”（含raw JSON编码和render）定义：2万Token/s约63.4h；10万约12.7h；50万约2.54h；仅是情景计算，不是现场预测，不含后续回放/I/O。既有本机Q38资源记录仅单条60052Token/3.281s、RSS峰约496MiB，不能证明20GB吞吐。2小时完成编码需约63.4万有效prompt Token/s，不能凭40CPU保证。

风险：analysis_common/execution_v3.py::available_memory仅检查cgroup v2 memory.max/current；既有现场是v1。若容器限额小于宿主，诊断预算可能高估；其65%预算与RLIMIT_AS不能替代识别实际v1限额。后续部署评估应处理这一具体兼容问题。不是当前已发生OOM证据。

另外原CSV非标准JSON大面积拒收，不能把快速拒收算成功吞吐；正式验收必须区分原始拒收与明确身份的修复衍生输入。

## 5. V4.1与V5范围建议

支持V5继续产品规划；仿真器和用户工作台将被长期沿用，建议V4.1安排一次集中真实数据/规模验收，不再反复追加旧版小样本探索。

建议V4.1先收口：新任务MTP默认false且历史不覆盖；Q38用本版已补齐原生资产/模板及实际模式，不继续旧模板代理；B保留单值覆写和来源条件，不把临时896升格部署事实；处理数据质量与资源识别问题。没有授权本轮编码。

建议未来华为验收用实际V4.1候选，验证用户监控/MA真实规模、低命中有界诊断和收益闭环、重启后已有结果读取、峰值RSS/CPU/磁盘/墙钟及覆盖率。精度应按已冻结的近似口径验收，不能以“必须超过上报值”为唯一标准。该验收不验证NPU真实缓存恢复，也不意味着运行业务推理。镜像/部署/旧服务替换需另行明确执行范围，当前不执行。
