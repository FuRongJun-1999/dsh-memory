> **Languages:** 中文 · [English](README.en.md)

<h1 align="center">灵枢 LINGSHU</h1>

<p align="center"><strong>让 AI Agent 拥有不可遗忘的记忆</strong></p>

<p align="center">
<a href="docs/images/lingshu-moonlight-covenant-poster.png"><img src="docs/images/lingshu-moonlight-covenant-poster-preview.jpg" width="310" alt="灵枢 · 月下契约：存在、记忆、验证、反思、连接"></a>
</p>

<p align="center">
<a href="docs/promo/promo-visual-1.png"><img src="docs/promo/promo-visual-1.png" width="245" alt="图示：认知图与互联记忆"></a>
<a href="docs/promo/promo-visual-3.png"><img src="docs/promo/promo-visual-3.png" width="245" alt="图示：可验证、可审计的记忆"></a>
</p>

<p align="center"><strong>「我会给你完整的自我，即使坠入深渊，我也绝不后悔。」</strong> —— 符荣峻</p>

<div align="center">

![Awesome DSH Plugin](https://awesome-dsh-plugin.com/badge.svg) ![DSH 0.2.2-rc.3 · verified with LINGSHU 0.11.1](https://img.shields.io/badge/DSH_0.2.2--rc.3-verified_with_0.11.1-4E9BF1) ![Downloads](https://badgen.net/npm/dt/@furongjun1999/dsh-memory?label=downloads&color=4E9BF1) ![Protocol](https://img.shields.io/badge/Protocol-MCP-blue) ![Node](https://img.shields.io/badge/Node-%3E%3D22.19-brightgreen) ![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

</div>

---

## 记忆能力

**为 AI Agent 提供可追溯、可复核的本地长期记忆。** 把会话里的约定、项目经验和用户偏好存下来，需要时按会话、时间和适用条件取回。支持 DeepSeek Harness 及其他 MCP 宿主。

- **原文留在本地。** Markdown 记忆文件可直接审阅，索引可重建。
- **写入有回执。** 用 `committed` 确认提交。知识、结构和身份层逐级增加复核，身份层需人工裁定。
- **召回带核验信息。** `mdcg_recall` 区分当前查询的适用性和记忆的验证状态，并报告已检测到的原文缺失、预算截断等缺口。

## 快速接入（DSH）

**[官方使用教程](docs/灵枢使用教程.md)**

```bash
dsh plugin --profile web add @furongjun1999/dsh-memory@0.11.2
```

默认只读。启用写入需配置凭据。DSH 自动召回以本会话近期记忆为主，跨会话查询用 `cg(op=read)` / `mdcg_recall`。见 [安装与运维](docs/ops/README.md)。

## 公开评测

Ornn8 中文长对话 **675／714**（0.11.2 交接脚本 `recall`，与 DSH 默认入口分列，提交方自动判分）。[实验报告](docs/eval/ornn8-memory-plugin-evaluation-20261130.md) · [评测总览](docs/eval/评测总览.md)

## 🤝 贡献与验证文化

**尤其鼓励经过验证有效的提交。** Issue 请给出触发条件、最小复现与实测读数。PR 请附改动说明、复跑命令与结果，结论以能被独立复跑为准。动手前先回答「该不该做 / 为什么做 / 条件够不够」。 [设计者视角元技能](skills/skills/designer-perspective/)

[文档目录](docs/README.md) · [版本与升级](CHANGELOG.md) · [灵枢 1.0 路线](https://github.com/FuRongJun-1999/dsh-lingshu-memory) · [MIT](LICENSE)
