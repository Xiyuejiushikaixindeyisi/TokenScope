# TokenScope V4.1 B08 华为换版、全量新数据与前端验收

修订：**prompt-r2-20261125**。本文件完整替代11-24的隔离离线prompt；软件版本与代码/镜像包不变。你是华为机新session，先读完再执行，不能沿旧V2/V3目录或旧prompt继续操作。

## 一、用户最新决定与完成标准

1. 停止旧TokenScope服务、容器、worker和预览进程；约135G旧state只需保留可恢复且已校验的备份，旧容器及专用运行环境清理。**已授权换版，不再维持旧正式服务并行运行，不重复申请这项许可。** 只清理确认属于本用户TokenScope的对象；共享Docker/系统Python/GPU驱动和其他业务不动。
2. 新版使用全新state，只分析本文件列出的四个新RAR。**不再使用10.20_MA、10.20_Trace，也不导入/合并旧state结果。** 原始四包、旧备份、历史发布包和原始证据保留。
3. 顺序固定：**DeepSeek V4.1用户监控全量→其MA→其全部appid逐一有界低命中分析；之后Qwen3.8用户监控全量→其MA→其全部appid逐一有界低命中分析。** 用户已明确“新CSV的全部appid逐一分析”，不再只限此前两个DS41和一个Q38目标。每模型从实际新CSV枚举appid，不套旧名单。
4. 监控对完整新CSV及指定MA窗口的全部有效记录计算；不要以32/64/128/665条探针替代全量监控。异常分析仍用产品有界样本，所有appid逐组执行，不等于对每组做全量无界诊断。Token异常新执行继续休眠，本次“异常分析”执行低命中链，不自动唤醒休眠功能。
5. 新版统一监听宿主`127.0.0.1:18002`；分析完成后前端必须能看到两个新模型的用户监控、搜索、MA和异常方案/样本收益。**结束后保留新版健康运行供用户验收，不执行旧prompt中的收尾停候选。** 原V2四入口和L4/L5不重设计。
6. 只使用真实输入，不造演示结果，不发实际模型推理请求。先调查规模/质量/预算，但不能因需要较长时间擅自缩小已授权全量范围；资源不足时给实际瓶颈和继续方案，不能称全量通过。
7. 不修改产品源码/仿真/契约/探测器。命令、路径、验收脚本错误可修正并记录；产品缺陷复现后交本机开发。最终仅回传 **`HUAWEI_V41_B08_ACCEPTANCE_REPORT.md` 一份Markdown**，关键源码、原始字段、复现、脚本修改、测试和前端证据直接嵌入正文，不另发证据压缩包。

本文件授权现场agent执行上述步骤；本机撰写prompt不等于已执行华为部署。所有通过结论必须来自你实际核验，用户人工接受由用户确认。

## 二、固定交付与工作目录

| 身份 | 值 |
| --- | --- |
| 完整交付目录名 | `tokenscope-v41-b08-20261124` |
| prompt修订 | `prompt-r2-20261125` |
| 本地备份源码commit | `370eb67565ba496acaa24f0f9e84a56cfaa8d342`，未推GitHub，不能git pull main代替 |
| 镜像tag | `tokenscope/full-service:tokenscope-v41-b08-20261124` |
| 镜像ID | `sha256:a255356ebaa8cab8595e9d2e0ceef81dadb5fc0bc4e0fdde4da9eb54d396a18f` |
| 代码包SHA256 | `404a4ccc9e4f5d266fd8b820cd77ffcfdccf3af3f453ea4edaff3d9e2cc9f1d6` |
| 镜像包SHA256 | `d4dd6dce3beeb168c42cf58677f0ceeca77b91b21011801a6d2be69cd107c3a5` |

先在实际收到的完整交付目录执行以下Bash。不要猜交付目录位置，不把旧目录当新版。每个新shell恢复JOB/env；保留命令和退出码。

```bash
set -euo pipefail
export RELEASE_DIR="$(pwd -P)"
test "$(basename "$RELEASE_DIR")" = tokenscope-v41-b08-20261124
test -f "$RELEASE_DIR/HUAWEI_AGENT_PROMPT.md"
sha256sum -c "$RELEASE_DIR/SHA256SUMS"
export PROJECT_ROOT=/home/aarc/zhangxiyue/TokenScope
export DATA_ROOT=/home/aarc/zhangxiyue/10.20_Trace_extract
test -d "$PROJECT_ROOT"
test -d "$DATA_ROOT"
export JOB="$PROJECT_ROOT/artifacts/agent_runs/v41-b08-r2-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p "$JOB"/{inputs,state,tools,evidence,extract,rollback}
printf '%s\n' "$JOB" | tee "$JOB/JOB_PATH.txt"
printf 'export RELEASE_DIR=%q\nexport PROJECT_ROOT=%q\nexport DATA_ROOT=%q\nexport JOB=%q\n' \
  "$RELEASE_DIR" "$PROJECT_ROOT" "$DATA_ROOT" "$JOB" > "$JOB/session.env"
date -u > "$JOB/evidence/started.txt"
id > "$JOB/evidence/id.txt"
uname -a > "$JOB/evidence/kernel.txt"
free -h > "$JOB/evidence/memory.txt"
df -h "$JOB" "$DATA_ROOT" > "$JOB/evidence/disk.txt"
docker version > "$JOB/evidence/docker-version.txt"
docker compose version > "$JOB/evidence/compose-version.txt"
docker ps -a --no-trunc > "$JOB/evidence/containers-before.txt"
ss -lntp > "$JOB/evidence/ports-before.txt"
ps -eo user,pid,ppid,args > "$JOB/evidence/processes-before.txt"
```

核实本人实际session ID，无法取得写“未知”。核Docker endpoint为本机，不操作误指向其他主机的daemon。历史报告是CentOS7/x86_64、Docker26.1.4、Compose2.27.1；需重新核实。宿主RAM、容器限额、GPU显存是不同概念，不能把“V100 32GB”当宿主可用RAM。此服务是CPU离线计量，不为本轮修GPU驱动。

先校验/加载新包与核实四个输入包存在，再停旧服务，避免明显缺包导致无谓停机。对代码tar成员检查路径越界/绝对路径/链接/重复成员，确认后解压：

```bash
tar -tzf "$RELEASE_DIR/tokenscope-v41-b08-20261124-code.tar.gz" > "$JOB/evidence/code-members.txt"
# agent检查成员路径及类型通过后：
tar -xzf "$RELEASE_DIR/tokenscope-v41-b08-20261124-code.tar.gz" -C "$JOB"
export IMAGE=tokenscope/full-service:tokenscope-v41-b08-20261124
gzip -dc "$RELEASE_DIR/tokenscope-v41-b08-20261124-image.tar.gz" | docker load | tee "$JOB/evidence/image-load.txt"
test "$(docker image inspect --format '{{.Id}}' "$IMAGE")" = sha256:a255356ebaa8cab8595e9d2e0ceef81dadb5fc0bc4e0fdde4da9eb54d396a18f
docker image inspect --format '{{json .Config.Labels}}' "$IMAGE" > "$JOB/evidence/image-labels.json"
```

核源码、实际镜像、candidate.json、编码资产锁和HTTP静态资源，不能仅凭旧后端/viewer版本字符串或SPA返回200判断身份。代码包内历史prompt/README是历史资料，**根目录本R2 prompt是当前执行权威**。

## 三、停止旧服务，校验备份135G state，再清理旧环境

### 3.1 先盘点并固化回退信息

从容器inspect/Compose标签/命令行/挂载确认本用户TokenScope旧容器、测试容器、前后端进程及18002、旧预览端口的实际归属。保存容器image ID/tag、完整启动参数、Mounts、user、端口、环境配置（敏感值不写报告）、Compose文件和.env到`$JOB/rollback`。确定所有state路径，包括曾运行的旧测试/离线state，不能只猜一个目录。

用文件表逐项记录`旧对象→类型→归属证据→备份/清理动作→回退办法`。本次获准清理不需要再向用户重复确认；归属不明的对象先查清，不能按“名字含python/docker”全局kill。对运行中的长任务先记录状态、正常结束/停止，不能带写入复制SQLite。

以下数组由agent从实际inspect确认后填写ID，空数组故意阻止误执行；不要填写文字占位符。

```bash
OLD_IDS=()
# 在这里填入已确认归属的实际旧TokenScope容器ID。
test "${#OLD_IDS[@]}" -gt 0
docker inspect "${OLD_IDS[@]}" > "$JOB/rollback/old-containers.json"
docker stop --time 60 "${OLD_IDS[@]}"
```

若旧服务是宿主进程，按准确PID先TERM，再核父子worker退出；必要时记录停止失败原因后只对这些PID处理。停用同一项目的旧自动启动单元/计划任务（先备份定义），防止新版启动后旧服务复活。确认旧端口释放和全部writer退出后才备份state。没有旧容器时记实际情况，走进程/state分支，不为通过制造容器。

### 3.2 归档旧state：备份通过前不删除

旧135G state不需要继续展示，也不必为本轮再复制一份到新state。**至少留下一个完整、可恢复、校验通过的归档目录。** 建议同文件系统把已停写的旧state原子移入专用备份根目录，避免无意义双份135G复制；不同文件系统才复制并全量核验。用清单明确这是归档备份，不宣称已有异机冗余。

1. 由真实挂载取得`OLD_STATE`绝对真实路径，拒绝`/`、`/home`、用户根、项目根、数据根、镜像包目录等上级路径。确认既不是JOB新state，也不包含备份目标；处理symlink/named volume时先解析真实位置、记录映射，不直接套用bind路径操作。
2. 选择新目录`$PROJECT_ROOT/artifacts/backups/v41-r2-<实际UTC批次>/...`；记录旧绝对路径和备份绝对路径。备份目录只存归档，不能被新版Compose当state挂载。
3. 停写后生成逐文件相对路径、大小、SHA256清单（流式读，含SQLite及现存WAL/SHM，不丢文件）；记录总文件数/字节。不要把“135G”当校验值。
4. 同盘采用精确路径rename，目标必须不存在；跨盘用`rsync -aH --numeric-ids -- "$OLD_STATE/" "$BACKUP_STATE/"`，空间不足先处理容量。**不要用可能跨文件系统中途删除源的盲目mv。**
5. 对归档重新生成清单，与停写前逐项一致；可在只读SQLite连接检查关键control/index库。清单与校验结果保存到JOB/evidence；原绝对路径映射写入回退说明。SHA全量读取可能较慢，不能以目录大小相同代替。
6. 跨盘复制若需清退源，必须在备份全量校验成功、实际路径再次核实且所有writer退出后，只处理该旧state目录；同盘归档已移走源，无需重复删除。**备份、原始输入、旧发布包和原始证据绝不作为清理目标。**

state可能记录绝对路径。回退时应恢复到原绝对路径或原容器挂载，不能随意改路径后宣称可读。旧容器/环境清理在备份PASS后进行。

### 3.3 清退旧运行对象

- 删除已停止且已固化配置的旧TokenScope容器，不使用`-v`；本用户旧专用Compose网络仅在无其他容器使用时按确切名称删除。
- 清理核实属于这些旧服务的PID文件、socket、临时启动脚本/重复解压的临时运行目录；将有用配置和日志先留回退/证据。旧源码目录、旧发布包和state备份用于回退，不能打着“环境清理”删除。
- 旧镜像若占空间，只删除明确过期且无其他容器依赖的tag；保留一个可用回退镜像或已验证的镜像归档。共享Docker daemon、runtime、系统依赖和其他项目不清理。禁止全局prune、down -v、模糊通配rm。
- 记录清理前后对象清单、释放空间、18002空闲证据。不要用换端口绕过旧服务清退。

## 四、四个新数据包与准确输入映射

四包全部位于`/home/aarc/zhangxiyue/10.20_Trace_extract/`。**DS用户用11.24包，不用旧11.23探索包；旧10.20_Trace/10.20_MA文件夹不作为输入。** 不把旧报告中的数量、时间窗、UUID、appid或非法JSON比例当新包事实。

| 模型/用途 | 压缩包（精确文件名） | CSV成员与处理 |
| --- | --- | --- |
| DS41用户/异常 | `DeepSeek-V4.1-Flash-1017-Core-200K-11.24.rar` | 1个CSV，全量用于用户监控；同一用户运行作为异常来源 |
| DS41 MA | `DeepSeek-V4.1-Flash-1017-Core-200K-MA.rar` | 2个CSV：`DeepSeek-V4.1-Flash-1017-Core-200K-11.24-pre`预热，`...-11.24-now`分析；核实际扩展名，保留已有分工 |
| Q38用户/异常 | `Qwen-V3.8-27B-Core-200K-11.23.rar` | 1个CSV，全量用户监控及异常父来源 |
| Q38 MA | `Qwen-V3.8-27B-Core-200K-11.23-MA.rar` | 1个CSV，按request_time前一小时pre、后一小时now，不按行数平分 |

```bash
for name in \
 'DeepSeek-V4.1-Flash-1017-Core-200K-11.24.rar' \
 'DeepSeek-V4.1-Flash-1017-Core-200K-MA.rar' \
 'Qwen-V3.8-27B-Core-200K-11.23.rar' \
 'Qwen-V3.8-27B-Core-200K-11.23-MA.rar'; do
  test -f "$DATA_ROOT/$name"
  sha256sum "$DATA_ROOT/$name"
done | tee "$JOB/evidence/new-archives.sha256"
```

RAR5优先使用现场已验证的`lsar/unar`：先检查成员清单/类型，拒绝链接、绝对路径、`..`、重复目标或加密成员，再各自解压到空的`$JOB/extract/ds-user`、`ds-ma`、`q38-user`、`q38-ma`目录。先`lsar -h`/`unar -h`核参数；典型命令`lsar -j "$DATA_ROOT/精确包名"`、`unar -o "$JOB/extract/对应目录" "$DATA_ROOT/精确包名"`。不要用已知不能读取RAR5的旧7z强行继续。可复用解压内容的前提是**与本轮精确原包成员及完整SHA一致**，不能仅因basename相似复用旧CSV。

用户CSV必需列：

```text
hash_id,appid,model_handle_start_time,completion_tokens,request_input
```

MA CSV列：

```text
model_standard_name,instance_uuid,hash_id,appid,request_time,model_handle_start_time,prompt_tokens,cached_tokens,completion_tokens,request_input
```

用CSV解析器（UTF-8 BOM可识别、newline空、足够field_size_limit）逐逻辑记录处理，不能split逗号或wc -l；检查精确表头、重名列和列数。MA的model_standard_name是数据字段，不能只填API参数而忽略CSV中的不一致；表头列出的空格不能误抄成列名的一部分。原文和原包不改，产物只写JOB。

## 五、量级、质量和MA分窗

先流式汇总每个新CSV的完整SHA、字节/逻辑记录数、每appid/模型/UUID计数、有效/缺失/重复/拒收数、时间范围、request_input字节分位与最大值。记录宿主可用RAM、容器实际限额、state增长和剩余磁盘。用真实少量记录做原生编码计时探针可估算资源，但**探针不要创建到正式state**；先DS41后Q38，不将旧代理耗时当新原生耗时保证。新监控按全量执行，编码/回放/视图/异常各阶段分别记录耗时，串行一个重任务，异常也逐appid串行。

对非法JSON/unsupported mode按现有产品规则记录，不静默正则改请求、不伪造cached_tokens，不把合法数据变成零流量。全量监控包含质量统计：合法行正常计算，拒收行数量/原因保留。若新数据大量非法导致关键结果为空，明确DATA_BLOCKED，给最小原文、严格解析错误及数据方修复方案，不能称功能通过；可使用**用户/数据方确认且与本轮源对应**的格式修复衍生文件，必须记录双SHA、完整转换脚本、逐行映射和字符串未误改检查。未经确认不新增数据修复功能或沿用旧探索内存修复。

### Q38单CSV拆分

以镜像源码`monitoring/ma/ingest.py`为准：窗口归属用`request_time`，回放次序用`model_handle_start_time`。用户时间列/MA时间列均采用产品`parse_utc`；无时区按既有UTC假设，不自行加减8小时。展示北京时间与计算UTC分开。

1. 全文件共用一个窗口，不对各UUID分别从首条起计时。取全文件有效request_time最早所在的UTC整小时为t0，先核数据确实覆盖相邻两个小时；pre=`[t0,t0+1h)`，now=`[t0+1h,t0+2h)`。
2. 用`csv.DictReader/DictWriter`保留全部列与字段值、原文件相对顺序，输出不同文件`$JOB/inputs/q38-ma-pre.csv`与`q38-ma-now.csv`。不按文件物理顺序、记录数或handle_time切半，不按appid拆MA。
3. 保存`原CSV SHA+原始逻辑行号→pre/now派生文件行号`映射与两文件SHA；边界时刻恰为t0+1h归now，t0+2h不属于该窗口。
4. 验证N原始=Npre+Nnow+N异常时间/窗口外，并逐UUID列计数；任何额外时间窗必须列明，不能为凑2h静默裁掉。若有效数据并非这相邻两小时，停止MA提交，报告真实分布并向用户确认窗口；用户/异常的独立步骤可继续。

### DS41已有pre/now

按包内明确文件名保持预热/分析角色，不重新混合切分。用两个CSV的request_time核实pre和now各在连续1h窗口；起止边界从本轮实际数据确定，不照抄旧11-23的02:00/03:00。保留原字节复制到`ds41-ma-pre.csv`、`ds41-ma-now.csv`。如非连续1h或有范围外行，保存证据，不篡改API/丢行硬过。

两模型还需核同UUID的pre最大handle_time与now最小handle_time。出现warmup_order_conflict时按产品实际状态报告，不改时间戳掩盖。原始上报prompt/cached与原生编码P不一致应分别保留；比较只用相同UUID、相同now范围、相同有效记录集合，真实命中/理想命中/paired coverage不能混比。

将全量用户CSV复制为`$JOB/inputs/ds41-user.csv`、`q38-user.csv`并核SHA。input目录只放本轮六个实际使用CSV（两个用户+四个MA），不放旧10.20文件、探针CSV或旧结果。若使用已获确认的衍生输入，文件身份及原始质量分开登记。

## 六、全新state启动可访问的V4.1服务

所有旧writer已停、备份PASS、旧容器清理、18002释放后，核`$JOB/state`为空。使用已验证完整Compose，8CPU/32GiB为配置上限，不等于现场已有资源；若资源检查无法承载，先记录并生成清晰的override降低CPU/内存，CLI cpu-budget与RAYON同时匹配，不能盲目加并行或以缩数据替代。保留最终`compose config`和实际inspect证据。

```bash
test -z "$(find "$JOB/state" -mindepth 1 -maxdepth 1 -print -quit)"
test -d "$JOB/inputs"
cat > "$JOB/deployment.env" <<EOF
TOKENSCOPE_IMAGE=tokenscope/full-service:tokenscope-v41-b08-20261124
TOKENSCOPE_UID=$(id -u)
TOKENSCOPE_GID=$(id -g)
TOKENSCOPE_INPUT_DIR=$JOB/inputs
TOKENSCOPE_STATE_DIR=$JOB/state
TOKENSCOPE_PORT=18002
EOF
export COMPOSE_PROJECT=tokenscope-v41-b08-r2
dc() { docker compose --env-file "$JOB/deployment.env" -p "$COMPOSE_PROJECT" -f "$RELEASE_DIR/compose.yaml" "$@"; }
dc config > "$JOB/evidence/compose-resolved.yaml"
dc up -d --pull never
dc ps > "$JOB/evidence/new-service.txt"
dc logs --no-color > "$JOB/evidence/startup.log"
curl --fail --show-error http://127.0.0.1:18002/healthz
```

启动失败先查日志/健康/退出码，不反复up多个项目或改端口。healthz不是资产/业务验收；同时核capabilities、ready相关结果、镜像标签和实际静态资源SHA。新state的service_instance_id应不同于旧state，不导入旧运行目录。记录备份路径和新挂载，证明二者不同。

### 通用HTTP客户端

把下面代码保存为`$JOB/tools/api.py`，宿主使用已核实的Python3运行。它访问新服务18002，保存完整请求/回执到evidence，出错保留HTTP正文；HTTP202只是受理。可包装轮询，每2秒查询一次直到终态，不在页面GET中触发新计算，不重复POST制造任务。

```python
import json,sys,urllib.request,urllib.error
BASE='http://127.0.0.1:18002'
def api(method,path,body=None):
    with urllib.request.urlopen(BASE+'/diagnostics/v3/capabilities',timeout=30) as r:
        instance=json.load(r)['service_instance_id']
    req=urllib.request.Request(BASE+path,method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={'Content-Type':'application/json','X-TokenScope-Instance-Id':instance,
                 'X-TokenScope-Service-Instance':instance})
    try:
        with urllib.request.urlopen(req,timeout=60) as r:return json.load(r)
    except urllib.error.HTTPError as exc:
        print(exc.read().decode('utf-8',errors='replace'),file=sys.stderr)
        raise
if __name__=='__main__':
    print(json.dumps(api(sys.argv[1],sys.argv[2],
        json.loads(sys.argv[3]) if len(sys.argv)>3 else None),ensure_ascii=False,indent=2))
```

```bash
python3 "$JOB/tools/api.py" GET /diagnostics/v3/capabilities > "$JOB/evidence/capabilities.json"
python3 "$JOB/tools/api.py" GET /version > "$JOB/evidence/version.json"
```

### 新模型设置和精确alias

模型ID：DS41=`DeepSeek-V4.1-Flash`，Q38=`Qwen3.8-27B`。服务名以本轮CSV的实际`request_input.model`/MA `model_standard_name`核实；预期分别`DeepSeek-V4.1-Flash-1017-Core-200K`、`Qwen-V3.8-27B-Core-200K`。不能改CSV模型名让校验通过；混合规格需明确分组/映射，不模糊匹配。

Q38默认alias缺这个Core-200K精确名，须用既有settings API添加。下面脚本对两个已核实服务做幂等配置，仅加入缺的alias，不改变其他参数；实际数据不同先核其是否仍对应指定模型，再填确切值。

```bash
python3 - "$JOB/tools" <<'PY'
import sys,json
sys.path.insert(0,sys.argv[1])
from api import api
for model,alias,block in [
 ('DeepSeek-V4.1-Flash','DeepSeek-V4.1-Flash-1017-Core-200K',128),
 ('Qwen3.8-27B','Qwen-V3.8-27B-Core-200K',896)]:
    path='/monitoring/models/'+model+'/settings'
    before=api('GET',path)['settings']
    aliases=list(before['model_aliases'])
    if alias not in aliases:
        aliases.append(alias)
        after=api('PUT',path,{'expected_revision':str(before['revision']),
                            'changes':{'model_aliases':aliases}})['settings']
    else:after=before
    assert int(after['block_size'])==block and int(after['cp_world_size'])==1
    assert after['mtp'] is False
    print(json.dumps({'model':model,'before':before,'after':after},ensure_ascii=False))
PY
```

保存输出和revision。DS41 B128、Q38 **B896已由用户核部署日志确认，不再B128对照**；两者CP1/MTPfalse。MTP不等于thinking，使用各自原生tokenizer/template/effort，不借旧Qwen3.6代理、不伪造DS控制token。新模型TTFT τ尚未配置时正确显示未配置，不继承旧参数或填假值。

## 七、严格按DS41→Q38执行，全部appid逐一诊断

### 7.1 每个模型的全量用户监控与MA

先DS41：POST `/monitoring/user-v2/runs`：

```json
{"submission_key":"v41-r2-ds41-user-full","file_ref":"ds41-user.csv","common_name":"DeepSeek-V4.1-Flash-1017-Core-200K","model_id":"DeepSeek-V4.1-Flash"}
```

用回执user_run_id轮询 GET `/monitoring/user-v2/runs/{id}`。accepted/base_pending/indexing继续等；ready才成功，empty/failed/interrupted记录原因。保存base_run_id、index_revision。GET `/monitoring/user-v2/runs/{id}/rankings`和已发布用户目录，**处理所有next_offset/分页，不把第一页当全部appid**；如排名接口有筛选，appid权威集合用原CSV质量清单与完整目录交叉核对。

每组 GET `/analysis-runs/{base_run_id}/view-snapshot?appid={URL编码的appid}`；核请求数与CSV有效集、P=H+C、0≤H≤P、冻结B/CP/MTP/原生资产、数据范围、三类完整直方图/分位/精确总量。用户监控与异常必须引用同一完成的用户运行，不另造代理数据。

DS41 MA POST `/monitoring/ma/runs`。下面时间占位符必须替换为第五节核定的真实UTC值，替换前不要发送：

```json
{"submission_key":"v41-r2-ds41-ma-full","pre_file_ref":"ds41-ma-pre.csv","now_file_ref":"ds41-ma-now.csv","model_standard_name":"DeepSeek-V4.1-Flash-1017-Core-200K","model_id":"DeepSeek-V4.1-Flash","pre_start":"核定t0","now_start":"核定t0+1h","now_end":"核定t0+2h"}
```

按ma_run_id轮询 GET `/monitoring/ma/runs/{id}` 到completed；从完整catalog读取全部instance_uuids，逐UUID GET `/monitoring/ma/runs/{id}/instances/{URL编码UUID}`及`/availability`，质量页也遍历。核pre仅预热、now计算；Σ理想P/H/C、上报真实prompt/cached、整小时重算Token/s、实际重算Token、paired覆盖率与无数据原因。字段为空不能填0，质量拒收与真实零流量分开。

### 7.2 该模型所有appid逐个有界低命中

用户明确授权新CSV所有appid，不沿旧三个目标白名单。建立清单：`model/原始appid/原始N/有效N/user_run_id/任务ID/状态/原因/方案数/实际评估N/前端链接`。只有全无有效来源的appid可记DATA_BLOCKED，无异常/样本太少等按产品实际reason记录；不能因理想命中高或业务不熟而默跳过，不能预先套V5的10k/50%阈值。

每个有可用来源的appid，依次：

```json
{"submission_key":"每组稳定唯一的prep键","source":{"source_kind":"user_v2","user_run_id":"本模型ready回执ID","appid":"当前实际appid","expected_index_revision":"本模型ready回执revision"}}
```

POST `/diagnostics/v3/source-preparations`；GET `/diagnostics/v3/source-preparations/{preparation_id}`直到completed；再POST `/diagnostics/v3/tasks` body `{"submission_key":"本组稳定task键","preparation_id":"实际ID"}`，GET `/diagnostics/v3/tasks/{task_id}`到终态、GET其`/report`。等待当前组终态再做下一组，POST重试使用同一key/body，避免重复任务堆满内存。

报告每条方案的finding/recipe/方案ID、JSON pointer/文本范围、真实最小原文与建议改文、语义风险、父来源N与实际评估N、before/after P/H/C、命中率百分点变化、减少重算Token、coverage、stopped reason。多个同名L1说明模板/位置/样本区别，独立收益不能相加；没有组合实算就不报组合收益。不要求每组都发现问题或产生正收益，不能造clock换通过。

完成DS41全部组且前端可读后，再对Q38重复7.1/7.2，改为：

- 用户file_ref=`q38-user.csv`，common_name=`Qwen-V3.8-27B-Core-200K`，model_id=`Qwen3.8-27B`，唯一key `v41-r2-q38-user-full`。
- MA使用`q38-ma-pre.csv`/`q38-ma-now.csv`、同一实际规格名、第五节真实分窗、key `v41-r2-q38-ma-full`。
- 枚举Q38新CSV的**全部appid**逐一有界低命中，不只分析S...773。

单个模型/组若阻断，记录最小复现、错误字段/日志和已完成项；可以按记录顺序继续独立可运行项，不让已完成结果被重复计算。不能把未完成组从最终分母删掉。

## 八、前端是交付目标，必须验证新结果可见

使用新浏览器context/全新站点缓存访问新版；不清个人其他站点数据，不修改产品布局。用户电脑执行：

```bash
ssh -N -L 18002:127.0.0.1:18002 zhangxiyue@10.67.43.44
```

然后打开 **http://localhost:18002/**。明确SSH客户端的localhost是用户电脑，服务器端绑定仍127.0.0.1，不对公网暴露。若用户电脑18002已被旧SSH转发占用，核归属后关闭旧转发再用同端口，不擅自改用户访问计划。

前端逐项验收：

1. 四入口“用户监控、搜索与排行、异常分析、MA集群监控”保持；实际HTML/JS SHA对应新镜像，service_instance_id为新state。
2. 用户监控两个新模型服务可切换，各appid/精确N/输入/命中/重算/分布与后端一致；无旧10.20运行被导入。空/无效组质量原因明确。TTFT缺参数如实显示，不能假造校准。
3. 搜索/排行展示当前选定的新完成用户运行，并可通过用户监控切换两模型后检查各自结果。V4.1既有耦合限制如实记录，跨全服务排行属于V5，不能本轮擅改。
4. MA两个模型全部UUID可打开，理想/真实命中率、整小时重算Token/s、实际重算Token及availability与同一范围API一致；缺数时定位质量/窗口/编码/paired原因，不能只截图空白。
5. 异常页能选择两个新模型各appid的新task/report，看到具体问题、修改方案、真实样本收益、风险及状态；后台完成前端为空就是待定位问题，不能仅凭任务completed通过。只含本轮新state任务；所有appid成功/无发现/不足/失败都有清单和解释。
6. 给用户直接可打开的固定链接，例如`/#/users?run=<user_run_id>&appid=<编码appid>&revision=<index_revision>`、`/#/users/ranking?run=<id>`、`/#/ma?run=<ma_run_id>`、`/#/analysis?task=<task_id>&direction=low_hit&mode=history`。不要让用户自己查数据库找ID。

若现场没有浏览器工具，继续完成API/静态资源/固定链接验证，明确浏览器实际NOT_RUN，请用户通过SSH查看后确认；不能编造截图或宣称视觉通过。用户人工验收待定与技术步骤完成分开写。

## 九、重启读取、收尾、回退和唯一报告

所有任务终态后，仅对本次新Compose服务做一次restart，验证原run/task结果、指标和前端链接仍可读，GET不触发重算，service_instance_id稳定；正在计算时不要重启。核host端口归属唯一、无旧worker残留。**重启验证后保持新版运行**，记录PID/容器ID/image/StartedAt/health/挂载/状态目录/资源限额，给用户验收。

旧state备份保持只归档；旧容器/专用运行环境实际清理清单与回退配置留存。回退时先停新服务、保留新state，恢复旧归档到其记录的原绝对路径（或相同容器挂载），用保留旧镜像/Compose重建旧容器；不能让旧版本直接读新state。不要未获用户指示就因为单个appid失败自动回退已可用新版。

最终唯一Markdown必须嵌入：

- 新版本/四输入包/所有派生CSV完整SHA、模型与编码/设置身份；本session ID与JOB路径。
- 旧服务停止、135G备份实际字节/文件数/前后SHA核验、旧容器/环境清理及回退映射的关键证据。
- 新数据每模型/appid/UUID完整规模与质量、MA切分脚本/边界/行数守恒，完整直方图可用紧凑表，不能只列几个高峰。
- 各阶段耗时/RSS或cgroup峰值/CPU/磁盘；采样值不冒称严格峰值，监控全量与异常实际样本覆盖明确分开。
- DS41→Q38实际执行顺序；全部appid任务清单，逐方案原文/改法/独立收益/stopped原因，全部UUIDMA状态。
- 新前端实际链接、关键页面和API字段对照；截图若嵌入需同时有文字/数值证据，不能只引用外部图片目录。
- 每个问题的输入最小片段、容器内复现命令、关键源码、错误/日志、原因、脚本修正diff及复测；产品代码未改，待本机开发事项明列。
- 结论矩阵PASS/PARTIAL/FAIL/DATA_BLOCKED/NOT_RUN及未决项，最终服务保留运行证据与用户人工验收状态。

现场中间日志/JSON/分片保留，不另发压缩包。报告不能只写“见某路径”；读者仅凭这一个Markdown应能判断范围、复现问题、核对收益和安排修复。本机通过不代替现场通过，现场技术通过也不代用户接受业务改法。
