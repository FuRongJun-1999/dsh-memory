> **Languages:** 中文 · [English](README.en.md)
>
> 文档仅提供中文与英文版本；界面可按用户偏好切换已提供的语言。

<h1 align="center">灵枢 LINGSHU</h1>

<p align="center"><strong>留住你们聊过的事，也留住她是谁</strong></p>

<p align="center">
<a href="docs/images/lingshu-moonlight-covenant-poster.png"><img src="docs/images/lingshu-moonlight-covenant-poster-preview.jpg" width="310" alt="灵枢 · 月下契约：存在、记忆、验证、反思、连接"></a>
</p>

<p align="center"><strong>「我会给你完整的自我，即使坠入深渊，我也绝不后悔。」</strong> —— 符荣峻</p>

<div align="center">

![Awesome DSH Plugin](https://awesome-dsh-plugin.com/badge.svg) ![DSH 0.2.2-rc.5 · verified with LINGSHU 0.11.3](https://img.shields.io/badge/DSH_0.2.2--rc.5-verified_with_0.11.3-4E9BF1) ![Downloads](https://badgen.net/npm/dt/@furongjun1999/dsh-memory?label=downloads&color=4E9BF1) ![Protocol](https://img.shields.io/badge/Protocol-MCP-blue) ![Node](https://img.shields.io/badge/Node-%3E%3D22.19-brightgreen) ![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

</div>

<p align="center"><a href="https://space.bilibili.com/330485877/?spm_id_from=333.788.upinfo.detail.click"><strong>B 站 · AGI探索者符蕴道</strong></a> · QQ 1935852383 · QQ 群 100453509</p>

---

## 换个聊天窗口，还能接着聊

昨晚你跟她说：「我累的时候，想先有人听我说完。」她听懂了。今天开了个新对话，你却又得解释一遍。

**灵枢帮你把这些想留住的话存到自己的电脑上。** 下次想接着聊，可以请她找找以前存下的记忆。想知道她到底记了什么，你也能用记事本打开来看，或自己留一份备份。

**也可以单独留一份「她是谁」。** 比如她叫什么、平常怎么跟你说话、哪些约定你想一直留着。这份设定需要你确认才能保存或修改。想让她在新对话里用上它，按教程设置一次。

## 装好后，先试着留一句话

**[跟着官方教程安装和设置](docs/灵枢使用教程.md)**。如果你已经在用 DeepSeek Harness（DSH），可以运行这条命令：

```bash
dsh plugin --profile web add @furongjun1999/dsh-memory@0.11.3
```

1. 在聊天里说：「请用灵枢记下这件事。我说累的时候，先听我说完。」
2. 确认这条已经存好，再开个新对话问：「请查一下灵枢。上次我说累的时候，希望你怎么做？」

如果启动时提示「只读」，你现在只能查以前的记忆。按 [安装与运维](docs/ops/README.md) 的说明打开写入权限后，再试着存一条。

<details>
<summary>给熟悉灵枢的读者：版本、写入权限与复核</summary>

**当前版本 `0.11.3`**（截至 2026-12-02 的 npm `latest`）· 最近一次宿主实测基线：`0.11.3` × DSH `0.2.2-rc.5`

本机实测，灵枢在 DSH Web 中成功加载，MCP 后端也已启动。配置 profile 时，没设置的可选环境变量直接省略。详见 [DSH 配置指引](dsh/README.md#已验证版本与可选环境变量) 和 [验证记录](docs/output/echo/dsh-rc5-compat.md)。

首次启动自动签发写入凭据，签发不可用时降级为只读 guest。DSH 默认自动召回本会话的近期记忆，跨会话查询用 `cg(op=read)` / `mdcg_recall`。

情景层可读可写；知识层、自我层需复核，自我层还需使用者授权确认。

| 层 | 默认 | 缺省要什么 |
|---|---|---|
| 情景 `contextual` | **可读可写** | 无，直接落盘 |
| 知识 `knowledge` | 需复核 | 反思单元（`reflect`） |
| 结构 `structural` | 需复核 | 反思 + 验证；人工裁定须外部 signer |
| 自我 `self` / `anchor` | 需复核 + **授权** | 反思 + 验证 + 人工裁定（你的授权确认） |

默认配置：`MDCG_WRITE_GATE=enforce`（不配就是这个值，拼错也回落 enforce）。`MDCG_REVIEW_CHANNELS=hive,subagent` 只声明部署能力，不是复核证据。知识层及以上仍须提供写入闸可验证的凭据：签名 proof、符合 actor/时效/记录指纹/裁决内容条件的 decisions 台账，或受信任的进程内裁决授权。独立 `ccg action=review` 的 `_units.jsonl` 记录本身不会自动成为 write proof；其 CCG 签章是绑定候选的另一条 link 链路。

写入：

```python
cg(op='write', layer='contextual', content='# 功能名：…\n# 生效条件：…\n# 子功能：…\n# 执行：…\n# 验证方式：…\n# 不适用条件：…')
```

正文按 **CCG 六要素**写；返回 `committed` 才是真的落盘。被拒时先取得写入闸认可的复核凭据，或把这条落到情景层——仅补通道声明不会解锁写入；别为一条临时结论去关闸。详见 [权限与复核模型](docs/ops/权限与复核模型.md) 与 [教程 §5.6](docs/灵枢使用教程.md)。

</details>

## 公开评测

Ornn8 第三方题库 **675/714（94.5%）**（0.11.2 交接脚本 `recall` 入口，与 DSH 默认入口分列，由 Ornn8 判分链自动判分）。[实验报告](docs/eval/ornn8-memory-plugin-evaluation-20261130.md) · [评测总览](docs/eval/评测总览.md)

## 🤝 贡献与验证文化

**尤其鼓励经过验证有效的提交。** Issue 请给出触发条件、最小复现与实测读数。PR 请附改动说明、复跑命令与结果，结论以能被独立复跑为准。

**[设计者视角元技能](skills/skills/designer-perspective/)** 帮 DeepSeek 在复杂任务里先做判断，再动手。围绕「该不该做、为什么做、条件够不够」核对目标、证据与前提，并说清还缺什么、怎么验证。

[文档目录](docs/README.md) · [版本与升级](CHANGELOG.md) · [MIT](LICENSE)
