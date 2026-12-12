# Codex Harness · v2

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
