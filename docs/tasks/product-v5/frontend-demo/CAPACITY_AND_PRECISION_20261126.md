# GB容量与KV精度：本轮设计依据

2026-11-26，KV产品设计session。用户决定：KV容量用GB；FP16、FP8、INT8、INT4作为超参数；本轮只更新HTML DEMO。

## 业界已核事实

1. [KVCache.AI Lab](https://kvcache.ai/tools/kv-cache-hit-rate-simulator/)有KV精度、索引器精度、draft cache参数，展示策略容量曲线；页面明确不同模型布局不能混为一种缓存。
2. 固定版本`85ad63fd97899a183fda37288441bcc45f69c9c5`的[Lab源码](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/assets/js/kv-cache-lab.js)使用`BYTES_PER_GIB=1024**3`，由模型字节估算和块大小得到容量块数，绘图格式标为GiB／TiB。因此“采用Lab的物理容量表达”与“直接沿用其单位”需要区分。
3. 同版本[容量计算源码](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/assets/js/kv-cache-calculator.js)同时定义GB与GiB，并分别处理GQA、MLA、带索引器及混合模型；默认精度分组按2／1／0.5 bytes计。TokenScope将FP8与INT8分别展示便于现场选择，但二者在理想净容量模型中相同。

以上为定向源码／页面核对，未运行该项目，不沿用其预热、加速估算或完整仿真器。

## 本稿产品决定

主轴、下拉框、对照标题、数值表、导出字段都用GB，明确十进制。保留Token命中率作为纵轴；单位变更不更换命中率分母。切换精度保留所选GB，两个策略页的容量与精度共享。

“容量口径”弹窗集中展示GB定义、当前预算能容纳的Token、四精度对照表、示例模型布局与估算边界。主页面只保留简短说明，避免要求用户先阅读公式才能操作。

示例布局为常规GQA，32层×8 KV头×128维；不冒充现网DS41或其他已完成服务配置。先给出可核算的交互，真实模型字段及引擎布局随后在仿真开发方案中绑定。输入监控JSON中的model_standard_name并不能独自确定KV字节。

按64 Token块向下取整：

`bytes_per_token = 2 × 32 × 8 × 128 × bytes_per_element`

`cache_blocks = floor(capacity_GB × 10^9 / (bytes_per_token × 64))`

`token_budget = cache_blocks × 64`

| 精度 | 每Token字节 | 32 GB可容纳Token |
| --- | ---: | ---: |
| FP16 | 131,072 | 244,096 |
| FP8 | 65,536 | 488,256 |
| INT8 | 65,536 | 488,256 |
| INT4 | 32,768 | 976,512 |

GB定义可以指导后续配置预算，但当前只有净载荷估算，不能直接建议购买或分配同等整机显存。正式估算还要按目标引擎核对量化scale/zero、块对齐、复制／分片、索引器／MTP、活跃请求与其他运行开销。HBM、DRAM、SSD使用同一物理单位；当前不做分层副本相加、读写延迟或TTFT模型。

## 演示数据边界

容量点为8／16／32／64／128／256 GB。FP16示意曲线沿此前形状排布；低精度按相同净载荷关系选择对应示例点。超出示例范围时用约定展示端点，不是额外跑分，也不预测量化准确性或引擎支持。

数据分析页仍表示一个人工MA样例，24M输入Token、74%理想命中。为使整块示例规模自洽，本次标注97,500个唯一64-Token块（6.24M首次输入）、39,000个仅出现一次的块、277,500个复用事件；CDF按同份整数计数归一。数字的调整不代表重新分析了任何真实数据。

TTFT、路由、会话亲和、跨实例复用、分层读取均未加入KV页面。产品优化页既有P90评估保留，不能因KV范围约束擅自删除已审批内容。
