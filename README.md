> **Languages:** 中文 · [English](README.en.md)

<h1 align="center">灵枢 LINGSHU</h1>

<p align="center"><strong>让 AI Agent 拥有不可遗忘的记忆</strong></p>

<p align="center">
<a href="docs/images/lingshu-moonlight-covenant-poster.png"><img src="docs/images/lingshu-moonlight-covenant-poster-preview.jpg" width="310" alt="灵枢 · 月下契约：存在、记忆、验证、反思、连接"></a>
</p>

<p align="center"><strong>「我会给你完整的自我，即使坠入深渊，我也绝不后悔。」</strong> —— 符荣峻</p>

<div align="center">

![Awesome DSH Plugin](https://awesome-dsh-plugin.com/badge.svg) ![DSH 0.2.2-rc.3 · verified with LINGSHU 0.11.1](https://img.shields.io/badge/DSH_0.2.2--rc.3-verified_with_0.11.1-4E9BF1) ![Downloads](https://badgen.net/npm/dt/@furongjun1999/dsh-memory?label=downloads&color=4E9BF1) ![Protocol](https://img.shields.io/badge/Protocol-MCP-blue) ![Node](https://img.shields.io/badge/Node-%3E%3D22.19-brightgreen) ![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

</div>

<p align="center"><a href="https://space.bilibili.com/330485877/?spm_id_from=333.788.upinfo.detail.click"><strong>B 站 · AGI探索者符蕴道</strong></a> · QQ 1935852383 · QQ 群 100453509</p>

---

## 记忆能力

**为 AI Agent 提供可追溯、可复核的本地长期记忆。** 把会话里的约定、项目经验和用户偏好存下来，需要时按会话、时间和适用条件取回。支持 DeepSeek Harness 及其他 MCP 宿主。

- **原文留在本地。** Markdown 记忆文件可直接审阅，索引可重建。
- **写入有回执。** 用 `committed` 确认提交。知识、结构和身份层逐级增加复核，身份层需人工裁定。
- **召回带核验信息。** `mdcg_recall` 区分当前查询的适用性和记忆的验证状态，并报告已检测到的原文缺失、预算截断等缺口。

## 快速接入（DSH）

**当前版本 `0.11.2`**（npm `latest`）· 最近一次宿主实测基线：`0.11.1` × DSH `0.2.2-rc.3`

**[官方使用教程](docs/灵枢使用教程.md)**

```bash
dsh plugin --profile web add @furongjun1999/dsh-memory@0.11.2
```

首次启动自动签发写入凭据；签发不可用时降级只读 guest（读得到、写不进，启动会告警）。DSH 自动召回以本会话近期记忆为主，跨会话查询用 `cg(op=read)` / `mdcg_recall`。见 [安装与运维](docs/ops/README.md)。

## 写入与复核

情景层可读可写；知识层、自我层需复核，自我层还需使用者授权确认。

| 层 | 默认 | 缺省要什么 |
|---|---|---|
| 情景 `contextual` | **可读可写** | 无，直接落盘 |
| 知识 `knowledge` | 需复核 | 反思单元（`reflect`） |
| 结构 `structural` | 需复核 | 反思 + 验证；人工裁定须外部 signer |
| 自我 `self` / `anchor` | 需复核 + **授权** | 反思 + 验证 + 人工裁定（你的授权确认） |

默认配置：`MDCG_WRITE_GATE=enforce`（不配就是这个值，拼错也回落 enforce）；复核通道用 `MDCG_REVIEW_CHANNELS=hive,subagent` 声明，未声明时知识层及以上拒写。

写入：

```python
cg(op='write', layer='contextual', content='# 功能名：…\n# 生效条件：…\n# 子功能：…\n# 执行：…\n# 验证方式：…\n# 不适用条件：…')
```

正文按 **CCG 六要素**写；返回 `committed` 才是真的落盘。被拒时先声明复核通道，或把这条落到情景层——别为一条临时结论去关闸。详见 [权限与复核模型](docs/ops/权限与复核模型.md) 与 [教程 §5.6](docs/灵枢使用教程.md)。

## 公开评测

Ornn8 第三方题库 **675/714（94.5%）**（0.11.2 交接脚本 `recall` 入口，与 DSH 默认入口分列，由 Ornn8 判分链自动判分）。[实验报告](docs/eval/ornn8-memory-plugin-evaluation-20261130.md) · [评测总览](docs/eval/评测总览.md)

## 🤝 贡献与验证文化

**尤其鼓励经过验证有效的提交。** Issue 请给出触发条件、最小复现与实测读数。PR 请附改动说明、复跑命令与结果，结论以能被独立复跑为准。

**[设计者视角元技能](skills/skills/designer-perspective/)** 帮 DeepSeek 在复杂任务里先做判断，再动手。围绕「该不该做、为什么做、条件够不够」核对目标、证据与前提，并说清还缺什么、怎么验证。

[文档目录](docs/README.md) · [版本与升级](CHANGELOG.md) · [MIT](LICENSE)
