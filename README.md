# Codex Harness · v2.2.2

给长期研究和软件交付使用的个人 Codex 协作规范。核心入口只负责权限、证据、恢复和任务分流。研究项目可以保留有效决策、反例和预算，并用本地脚本检查实验记录。

**Python 3.10+，仅使用标准库。** 安装与校验均在本机进行，不请求模型、不上传工作区、不更改插件、Hook 或账号设置。规则约束依赖执行者遵守。可执行校验需要显式运行并检查退出码。

## 先试一个会出错的例子

同一实验在两个时间点都找到了两个目标，但目标集合从 A、B 变成 B、C。只比较数量会漏掉 A 的消失。如果定义是当前快照，变化合理。如果定义是历史累计，就需要报警。

在仓库根目录运行下面两条命令。第一条应通过，第二条应报告丢失 sample-a 并返回 1。

```sh
tool=skills/proposition-driven-research/scripts/harness.py
python3 "$tool" metric examples/demo.json
sed 's/"snapshot"/"cumulative"/' examples/demo.json | python3 "$tool" metric -
```

## 安装、更新与卸载

先看 [默认正文](skills/yuzhou-collaboration/SKILL.md)。它采用中文协作偏好，包含个人的委派和成本规则。请检查这些偏好与自己的环境是否相符。安装路径按 --home、CODEX_HOME、~/.codex 的顺序选择。

```sh
git clone https://github.com/TAOYUZHOU/codex-harness.git
cd codex-harness
python3 -B -m unittest discover -s tests -v
python3 install.py
```

默认只打印计划。建议先在临时目录试装和复查。

```sh
sandbox=$(mktemp -d)
python3 install.py --home "$sandbox" --apply
python3 install.py --home "$sandbox"
```

确认后运行 `python3 install.py --apply`。遇到不同的已有文件默认拒绝。先对照输出清单检查本机规则，愿意用仓库版本替换整份同名文件时再使用 `python3 install.py --apply --replace`。范围由 [install.py](install.py) 的 FILES 限定。默认入口最后写入。已有的其他文件保留，目录中的旧版 UI 元数据不会被覆盖。

更新前先检查上游差异，拉取后重复预览和安装。安装后再次运行预览，预期 changed 为空。在新会话中核实是否真的读取了默认正文。旧会话、其他设备和其他配置目录要分别核实。

每次写入都会在目标目录的 harness-backups 下生成私有备份。将下方路径替换成安装输出的 backup。先预览再恢复。恢复会移除当次新增的文件、还原原文件内容与权限，保留空目录和回执。只使用自己可信的备份。若安装后有手动修改，恢复会拒绝覆盖，先单独保存并合并。多次更新按相反顺序恢复。

```sh
python3 install.py --rollback /path/to/backup
python3 install.py --rollback /path/to/backup --apply
```

每个文件单独替换，普通异常时尝试撤回已完成的修改。安装和恢复期间请避免并发写入。进程被强制终止时需根据回执检查各文件状态。备份可能包含原始私人指令，请勿提交。

## 按任务加载

| 入口 | 作用 |
| --- | --- |
| [全局入口](defaults/AGENTS.md) → [默认规范](skills/yuzhou-collaboration/SKILL.md) | 只加载必要背景，延续有效授权，识别适用规则 |
| [研究](skills/proposition-driven-research/SKILL.md) | 声明前提、反例、对照、停止条件和证据 |
| [工程](skills/solid-software-delivery/SKILL.md) | 跟踪版本、影响范围、兼容性和回滚 |
| [成本](skills/agent-cost-control/SKILL.md) | 避免重复监控和重复审查，限制委派 |
| [技术分享](skills/plain-language-tech-share/SKILL.md) | 给非项目读者讲清结论、案例与局限 |

这里的按需加载由正文指导。该工具不会裁剪宿主已经注入的工具目录，也不强制拦截任意外部调用。

## 建立项目记忆

进入要研究的项目根目录，使用已安装脚本。已有同名目录时初始化会停止。简单问答不需要初始化。

```sh
tool="${CODEX_HOME:-$HOME/.codex}/skills/proposition-driven-research/scripts/harness.py"
python3 "$tool" init .
python3 "$tool" status .
python3 "$tool" check .
```

在 .research 下维护四份记录。初始化会创建本地忽略规则，仍需在发布前核对 Git 实际跟踪内容。

- state.json 记录目标、负责人、阶段、下一步、阻塞和启用的决策 ID。active 只允许 accepted。
- decisions.json 为数组，每项包含 id、decision、reason、status。状态为 accepted、pending、rejected、deferred 或 superseded。最后一种用 by 指向已接受的替代项。
- experiments.jsonl 每行一个实验，包含 id、contract、source、metrics。用版本和数据来源明确适用域。evidence/ 保存本地证据，archive/ 存历史记录。
- propositions.json 为命题数组。depends 列出全部必要前提。新范围或版本使用新 ID，保留旧证据。支持与反驳分别占一位。10 有支持，01 有反例，00 未判定，11 冲突。00 和 11 还要填写 reason。

例如在 experiments.jsonl 写入一行合成数据。

```json
{"id":"demo","contract":"toy-v1","source":"synthetic","metrics":[{"kind":"budget","used":3,"limit":5}]}
```

在 propositions.json 写入以下数组。

```json
[
  {
    "id": "P1", "version": 1, "claim": "本次记录的调用量未超预算",
    "scope": "toy-v1", "criterion": "0 ≤ used ≤ limit",
    "claim_type": "descriptive", "bits": "10", "depends": [],
    "evidence": [{"kind":"observation","side":"support","ref":"run:demo"}]
  }
]
```

`python3 "$tool" check . --require P1` 同时要求 P1 及全部前提为 10。单独 check 检查记录结构、引用和指标，可以合法地保留被反驳的命题。失败返回非零。证据支持 support 或 refute，可指向 run:实验ID 或 evidence/ 下的非空文件。

| claim_type | 支持证据要求 |
| --- | --- |
| descriptive（默认） | 可以用 observation 表达观测 |
| implementation | implementation，实际实现验证 |
| deductive | definition，明确写出假设与推导 |
| causal | intervention，另填 control 说明对照 |
| external | independent，另填 isolation 说明隔离 |

counterexample 只能作反驳。脚本检查证据声明、引用和依赖关系。证据是否真实、同一适用域、证明是否有效、归因是否可信仍须独立核查。未绑定 Lean 检查器。

## 指标约定

| kind | 输入与约束 |
| --- | --- |
| snapshot / cumulative | points 中每项有严格递增的 at 和无重复 ids，累计要求历史集合包含于后来集合 |
| best | direction 取 min 或 max，points 每项有 at 和 score，历史最优不回退 |
| split | train、test 为非空、不重叠的来源 ID 数组 |
| ranking | win、loss、tie、missing 互斥且恰好覆盖 targets |
| gradient | required 列出的参数组在 norms 中须有正的有限范数 |
| budget | 0 ≤ used ≤ limit，单位由 contract 说明 |
| control | 两份配置 a、b 实际不同的顶层字段恰为 vary 声明的集合 |

复现与维护请查阅 [版本清单](MANIFEST.json) 和 [测试](tests)。仓库仅含通用示例，工作区记录与本机安装回执请保留在仓库之外。

## v2.1 配对评测

在维护仓运行独立的 [评分器](benchmark.py)。它读取已保存的回答，不会调用模型或改变默认上下文。用 [合成试卷](examples/pairs.json) 可以复现一题改对、一题超时的例子。

```sh
python3 -B benchmark.py examples/pairs.json
```

先固定题目、证据、参考答案、输入版本、模型、推理档位、时限和要比较的两组。只改一个因素，例如删除与任务无关的规则。每组用独立会话，隐藏答案，保存每次提示与回答的摘要。不同来源分开留出，同一故障的多条变体按一组处理。更正参考答案时保留原结果并做删题复算。

- `key` 以题号为键。每题包含数值列表 values 和逐项判断的 0/1 字符串 bits。答案使用相同格式。bits 的每一位是一个问题的答案，和研究记录中用于表示支持及反驳的两位证据分开。
- `arms` 指定组名。可用 `pairs` 指定有向比较，如 `[["long","short"]]`，默认比较相邻两组。records 每个任务每组至多一条，重复或未计划的记录报错。
- 数值绝对误差上限默认 0.0001，可用输入的 tol 改写。`--digits 4` 额外容许非零参考值第 4 位有效数字的半个单位。exact 要求数值和判断全部答对。开放文本质量另审。
- up 和 down 列出改对与改错题号。缺答、错误和格式无效按未通过计，both_valid 只比较两侧均有效的任务。分别检查覆盖和答题质量。p 是双侧精确符号检验，需独立配对才可用于统计推断。合卷或来源重复时只作描述。
- 可选的 elapsed 按秒计，usage 包含 prompt、cached、output、thinking。缓存量已包含在输入中，推理量已包含在输出中。报告仅统计有回执的条目，使用 usage_count 和 timed 检查覆盖。合卷用量应按卷另计。不要据此推断账单。

真实题、业务记录、答案和模型回执放在仓库之外。v2.1 的评分器无需重装默认规则。

## v2.2.1 在新任务上验收协作方法

遇到旧错复发、昂贵实验或经验迁移的机会，主动选择一个有价值的决策点。只在命中时读[执行说明和记录样例](skills/proposition-driven-research/references/live.md)。默认复用交付物和既有检查，不启动额外模型或后台服务。普通任务沿用原流程。

升级会更新默认协作、研究两份技能正文，并安装一份按需读取的说明。使用上面的预览和备份流程。项目算子、评审权限与成本上限不变。仅凭当前会话自查，无法判断默认 Codex 的表现。完整对照需要独立隔离的原生配置和可复核回执。旧版 [trials.py](trials.py) 仍只用于有自主实验、复验和审核记录的完整任务，不能把单点检查伪装成完整任务。

## v2.2 自主研究评测和收益验收

新版本在研究规范中加入实验前的投入判断和交付后的成本核算。评分器留在维护仓。先按上面的安装说明预览，仅在核对差异后更新本机研究规范。

```sh
python3 -B trials.py examples/trials.json
```

**无解题提示的边界。** 业务目标、接口、可访问原件、硬约束和预算公开。故障位置、备选根因、参考实现、建议实验、历史答案和评分用例不进上下文。把修复提交、结论性文件名和带答案的列一并移出可查询范围。各组同等访问原件。可用完整背景、删去无关规则、以索引代替预览三组，逐题独立作答，轮换组序。报告实际可见内容，不将抽取的故障简例称为原系统复现。

**验收。** 开跑前锁定来源版本、题目、工具权限、验收逻辑、停止条件和重复次数。要求模型自己提出检验并取得结果，再交付结论与产物。在隔离环境中独立重跑，检查反例和正常对照，并复核科学结论。不能只凭自报通过。多次复现同一任务不增加独立问题数。

[通用汇总器](trials.py) 读取离线审核表，示例为合成数据。每个计划格子至多一条记录，记录以下字段。

- state 取 submitted、no_submission 或 infra。提交时 experiment、replay、review 分别记录有效自主实验、隐藏复验、科学复核，evidence 指向原始回执。汇总器检查字段，不替代独立验收，也不读取或执行该指针。
- calls 计入失败、重试、取证和终答。每项含 prompt、cached、output、thinking，用量未知填 null。没有用量回执时不计算每份合格交付的总 token。墙钟、硬件、实付和人工复核另计。
- up、down 只比较双方都有提交的题。缺交、基础设施故障另列。总成功数仍对照完整计划分母。逐题追查输入、取证、实现、回执和判定发生差异的最早位置。一次不同输出不足以断言上下文是原因。

**收益。** 先确认质量门槛，再用相同计价单位和相同交付量比较。单次净节省为正时，调用 `trials.payback(固定投入, 原单位成本, 新单位成本, 质量达标)` 返回覆盖投入所需的整次任务数。否则返回 None。没有真实费率时可做情景分析，不能当作账单。

## v2.2.2 共享准则与目标

[入口](defaults/AGENTS.md) 中版本标题下的段落是可移植准则。[P1–P7](skills/proposition-driven-research/references/live.md) 只在评估方法时使用。普通任务不必阅读整张表。目标尚待验证。

本机 dsh 可在启用 agent-instructions 且支持用户级 AGENTS.md 的配置上使用同一套文件。先运行 `python3 install.py --home "${DSH_HOME:-$HOME/.dsh}"` 核对范围，确认后按安装说明应用。已有自定义入口须先人工合并。各目录的升级和回滚独立。隔离运行时不得假设能读取宿主目录。

从已经打标签的干净版本运行 `python3 -B export_policy.py`，标准输出是固定到该提交的 Python 模块。导出器只读取 HEAD 对应的 Git 对象，核验标签、源文件摘要与七项目标。下游随代码保留副本，升级时显式重新生成，并逐字节比较。只向合适的角色传入 POLICY，TARGETS 留给评估者。该投影不授予权限，不替代宿主的角色指令或科学验收。
