# 模型编码资产与 V4.1 默认参数

2026-11-24：八个模型固定小型编码资产已在本机验证；不含权重，不代表现场推理部署身份。最终端到端结果见[本轮执行记录](../docs/tasks/v4/simulator-v41/V41_BATCH_EXECUTION.md)。

| 规范模型 ID | 新建 state 的 B | 编码来源 revision | 状态 |
| --- | ---: | --- | --- |
| GLM-5.2 | 128 | [cf457fa734ab](https://huggingface.co/zai-org/GLM-5.2/tree/cf457fa734ab149ffef225f80893eb38c6ff5cdc) | 用户已定仿真默认 |
| Qwen3.6-27B | 1536 | [6a9e13bd6fc8](https://huggingface.co/Qwen/Qwen3.6-27B/tree/6a9e13bd6fc8f0983b9b99948120bc37f49c13e9) | 用户已定仿真默认 |
| DeepSeek-V4-Flash-0731 | 4096 | [7872f01b1d1f](https://huggingface.co/deepseek-ai/DeepSeek-V4-Flash-0731/tree/7872f01b1d1fe23eabc4c98b48bffcef5a386062) | 用户已定仿真默认 |
| DeepSeek-V4.1-Flash | 128 | [314113f8a7da](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/tree/314113f8a7dadb388215396ba5fbee2c610a04d6) | 用户已定仿真默认 |
| GLM-5.3 | 128 | [ba32f8c19c87](https://huggingface.co/zai-org/GLM-5.3/tree/ba32f8c19c8738e2c57c71798c601d477a7bf844) | 用户已定仿真默认 |
| GLM-5.3-Flash | 640 | [46a050bec130](https://huggingface.co/zai-org/GLM-5.3-Flash/tree/46a050bec13002ad29ee795c16e61cf4fa3c4a9c) | B暂定，待部署校准 |
| Qwen3.8-27B | 896 | [37561816e66b](https://huggingface.co/Qwen/Qwen3.8-27B/tree/37561816e66b5b9153b1b64c10968c18c1e6f4a0) | B暂定，待部署校准 |
| Qwen3.8-Flash-Next | 896 | [812d96e10a0d](https://huggingface.co/Qwen/Qwen3.8-Flash-Next/tree/812d96e10a0dd82b69d749e68693698cf6c36daa) | B暂定，待部署校准 |

B单位是原始模板后输入Token跨度；CP=1、MTP=true为默认，保留显式覆写。整块链式算法不变，末Token规则与MTP退一块继续作为近似；不是实际引擎性能或统一保守下界。旧state不自动更新，旧V4历史32保持；新建state为4096。

## 复用与模式

- GLM5.3、GLM5.3 Flash：Tokenizer/config与GLM5.2摘要相同；各自Template不同。默认effort=max、clear_thinking=false；官方固定模板不支持关闭thinking，此模式明确拒绝。MTP与thinking是独立参数。
- Qwen3.8-27B、Qwen3.8-Flash-Next：三份编码文件完全相同，可共享字节与HF实现；分别登记身份。与旧Qwen3.6不同。默认thinking开启、effort=xhigh，支持medium/low和明确关闭thinking。
- DS41：使用独立词表及固定官方参考；旧V4配置文件相同不等于词表或编码协议相同。默认thinking开启、effort75，支持1–100及low/high/max。既有recipe0.2.0的数字effort差异通过DS41局部桥接实现，官方参考Token序列验证通过；旧V4编码身份保持。
- 所有模型仍仅支持既有文本输入范围，不因上游模型支持媒体就宣称已支持媒体缓存。Qwen Flash Next对应公开Qwen3.8-Flash-Next；现场服务名称仍未验证。

## 暂定值条件

Qwen3.8-27B的896来自新版布局、BF16 KV/conv、FP32 state、TP1/2/4；Qwen Flash Next的896对应TP4；GLM5.3 Flash的640对应TP8、BF16 KV、FP32 state。参考布局无MTP，本次用户选择MTP=true并应用旧退块近似，不能声称验证了真实MTP状态布局。条件与覆写状态进入新运行runtime.parameter_source。

文件URL/完整SHA/许可见[编码锁](../env/encoding-assets.lock.json)、[来源锁](../env/sources.lock.json)；special token数量与摘要见[资产核验](../artifacts/validation/simulator-v41/V41-B04/assets-audit.json)。模型目录被Git忽略，固定资产由清单追溯；本轮无打包。旧三个spec不改，新增spec不能把旧结果改名。

后续开发生成当前前端契约使用 `node apps/viewer/scripts/generate-v41.mjs eight-models-r2`；旧契约目录与旧生成脚本保留历史用途，勿用旧三模型脚本覆盖当前绑定。
