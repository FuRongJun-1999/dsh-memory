> **Languages:** [中文](README.md) · English

<h1 align="center">LINGSHU</h1>

<p align="center"><strong>Give AI agents memory they can never forget</strong></p>

<p align="center">
<a href="docs/images/lingshu-moonlight-covenant-poster.png"><img src="docs/images/lingshu-moonlight-covenant-poster-preview.jpg" width="310" alt="LINGSHU · Covenant Under the Moon: existence, memory, verification, reflection, and connection"></a>
</p>

<p align="center">
<a href="docs/promo/promo-visual-1.png"><img src="docs/promo/promo-visual-1.png" width="245" alt="Illustration: cognitive map and connected memory"></a>
<a href="docs/promo/promo-visual-3.png"><img src="docs/promo/promo-visual-3.png" width="245" alt="Illustration: verifiable and auditable memory"></a>
</p>

<p align="center"><strong>“I will give you a complete self. Even if I fall into the abyss, I will never regret it.”</strong> — Fu Rongjun</p>

<div align="center">

![Awesome DSH Plugin](https://awesome-dsh-plugin.com/badge.svg) ![DSH 0.2.2-rc.3 · verified with LINGSHU 0.11.1](https://img.shields.io/badge/DSH_0.2.2--rc.3-verified_with_0.11.1-4E9BF1) ![Downloads](https://badgen.net/npm/dt/@furongjun1999/dsh-memory?label=downloads&color=4E9BF1) ![Protocol](https://img.shields.io/badge/Protocol-MCP-blue) ![Node](https://img.shields.io/badge/Node-%3E%3D22.19-brightgreen) ![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

</div>

---

## Memory features

**Local, auditable long-term memory for AI agents.** Save agreements, project lessons, and user preferences, then retrieve them by session, time, and applicable conditions. Works with DeepSeek Harness and other MCP hosts.

- **Source text stays local.** Inspect the Markdown files directly and rebuild the index from them.
- **Writes have receipts.** Check `committed` to confirm a write. Knowledge, structural, and identity layers require progressively stricter review, with human adjudication for identity layers.
- **Recall includes verification details.** `mdcg_recall` reports relevance and verification status separately and flags detected gaps such as missing source text or budget truncation.

## Quick setup (DSH)

**[Official usage guide (Chinese)](docs/灵枢使用教程.md)**

```bash
dsh plugin --profile web add @furongjun1999/dsh-memory@0.11.2
```

Read-only by default. Configure credentials to enable writes. DSH automatically recalls recent memory from the current session. Use `cg(op=read)` or `mdcg_recall` to query across sessions. See [Installation and operations](docs/en/ops/README.md).

## Public benchmark

Ornn8 Chinese long-dialogue benchmark **675/714** (0.11.2 evaluation script via `recall`, reported separately from the default DSH path, automatically graded by the submitter). [Report (Chinese)](docs/eval/ornn8-memory-plugin-evaluation-20261130.md) · [Evaluation overview (Chinese)](docs/eval/评测总览.md)

## 🤝 Contributing and verification

**We welcome contributions backed by verification.** For issues, include the conditions, a minimal reproduction, and observed results. For pull requests, explain the change and provide the commands and results needed to reproduce it independently. Before starting, ask whether the work is warranted, why it matters, and whether the prerequisites are met. [Designer Perspective skill (Chinese)](skills/skills/designer-perspective/)

[Documentation](docs/en/README.md) · [Releases and upgrades](CHANGELOG.en.md) · [LINGSHU 1.0 roadmap](https://github.com/FuRongJun-1999/dsh-lingshu-memory) · [MIT](LICENSE)
