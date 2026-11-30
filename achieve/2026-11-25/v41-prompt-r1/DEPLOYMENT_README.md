# V4.1 B08交付说明

1. 在本完整目录执行sha256sum -c SHA256SUMS，核release-manifest.json与candidate.json。
2. 当前华为默认任务是HUAWEI_AGENT_PROMPT.md规定的隔离离线验收，不替换/停正式服务，不挂旧state；先查真实数据质量与资源预算，再运行原生用户/MA/低命中链。
3. image.tar.gz为docker save归档，gzip -dc后docker load；code.tar.gz在独立JOB目录解压，包含同一源码/模型编码资产/离线wheel/dist，未包含真实CSV、state或模型权重。
4. 附compose.yaml为本机验证过的完整同源服务定义（8CPU/32GiB、只读root/input、非root、127.0.0.1端口），不是自动切换华为正式服务的指令。正式切换需要用户明确授权；当前按prompt无宿主端口的2CPU/6GiB离线容器步骤执行。
5. 原包/state保留，回退停止本次隔离候选即可；不让旧版本读取新state，不down -v、不全局prune。Docker/GPU/Compose和磁盘现场实核，CPU功能不依赖GPU驱动。
6. 最终只回传一份Markdown，关键源码、请求/响应、问题复现、脚本修正及测试证据嵌入正文。产品缺陷交本机开发，不能现场扩功能。

Windows桌面完整目录与WSL原目录逐文件SHA核对。代码和镜像仅本地备份分支管理，不上传GitHub。
