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

第一次安装？从 [新手指南：让灵枢记住一件事，再把它找回来](docs/新手指南_让灵枢记住并找回.md) 开始，跟着完成一次写入、读回和跨会话检索。

昨晚你跟她说：「我累的时候，想先有人听我说完。」她听懂了。今天开了个新对话，你却又得解释一遍。

**灵枢帮你把这些想留住的话存到自己的电脑上。** 下次想接着聊，可以请她找找以前存下的记忆。想知道她到底记了什么，你也能用记事本打开来看，或自己留一份备份。

**也可以单独留一份「她是谁」。** 比如她叫什么、平常怎么跟你说话、哪些约定你想一直留着。这份设定需要你确认才能保存或修改。想让她在新对话里用上它，按教程设置一次。

想要更好的陪伴效果，那么将工作与聊天彻底分离：[灵枢伴侣（Lingshu-Companion）](https://github.com/FuRongJun-1999/Lingshu-Companion)。

## 装好后，先试着留一句话

第一次使用？先从[端到端新手指南](docs/新手指南_让灵枢记住并找回.md)开始：它会带你安装、写入、读回，再到新聊天里找回。更完整的安装和原理见[官方教程](docs/灵枢使用教程.md)。如果你要把灵枢接入桌宠、陪伴、社交或工作 Agent，可看[通用接线教程](docs/mdcg/通用接线教程_自我关系情绪与上下文隔离_v0.1.md)了解上下文隔离和接入边界（通用建议，不是特定宿主的安装手册）。DSH 用户可以运行这条命令：

```bash
dsh plugin --profile web add @furongjun1999/dsh-memory@0.12.0
```

1. 跟着[端到端新手指南](docs/新手指南_让灵枢记住并找回.md)完成一次提交和按 id 读回核验。
2. 再开一个新聊天，按指南显式搜索；不要只凭助手说“记住了”就认定已保存。

> **新手指南目前是草稿，欢迎真实体验者反馈。** 如果你是第一次使用灵枢，请按[新手指南](docs/新手指南_让灵枢记住并找回.md)实际走一遍，再到 [新手指南体验反馈表单](https://github.com/FuRongJun-1999/dsh-memory/issues/new?template=beginner-guide-feedback.yml) 告诉我们：你使用的宿主和插件版本、走到哪一步、哪里看不懂或卡住、你原本期待什么以及实际发生了什么。没有完成的步骤也请如实说，我们会据此继续修订。
>
> 请勿提交令牌、个人隐私、真实记忆正文或未脱敏日志；涉及安全问题请先不要公开敏感细节。试用前请使用自己的测试环境，指南中的真实写入需满足隔离库、权限和留存前置。

如果启动时提示「只读」，你现在只能查以前的记忆。不要自行改配置或扩大权限；请管理员按[安装与运维](docs/ops/README.md)确认隔离练习库、与操作匹配的最小权限及数据留存安排后，再做写入练习。

## 0.12.0 默认召回

`0.12.0` 的中文默认检索配置如下：

- 证据包优先取当前会话桶，再用日桶补足，最多 20 条记忆；
- 每条证据最多 2,000 个估算 token，日期前缀来自来源元数据，原文正文不改写；
- 自动上下文窗口保留当前会话最近 6 轮完整问答（最多 12 条消息）。

这里描述的是检索证据与上下文窗口，不等同于端到端作答准确率。详见[官方教程](docs/灵枢使用教程.md)和 [0.12.0 Release](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v0.12.0)。

<details>
<summary>给熟悉灵枢的读者：版本、写入权限与复核</summary>

**本次发行版本 `0.12.0`** · [GitHub Release](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v0.12.0)。npm 包发布后可能经历短暂的安全扫描，公开注册表可见性以 npm 实际读回为准；最近一次宿主实测基线仍为 `0.11.3` × DSH `0.2.2-rc.5`，尚无 `0.12.0` 的独立宿主实测记录。

本机实测，灵枢在 DSH Web 中成功加载，MCP 后端也已启动。配置 profile 时，没设置的可选环境变量直接省略。详见 [DSH 配置指引](dsh/README.md#已验证版本与可选环境变量) 和 [验证记录](docs/output/echo/dsh-rc5-compat.md)。

**解释器与工具**。插件 config.python 优先，其次是宿主进程环境 MDCG_PYTHON，再按平台用 Windows 的 python 或其他平台的 python3。遇到退出码 9009，先用 where.exe python 排查商店别名，改用已验证的绝对路径。默认 tools: core 只选 cg、stg，提案与复核列表可选 tools: brain。info.tools 描述后端，插件登记名见启动日志，会话可用性以当前工具列表为准。详见[配置和自检](docs/灵枢使用教程.md#解释器与工具自检)。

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
