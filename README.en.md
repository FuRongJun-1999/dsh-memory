> **Languages:** [中文](README.md) · English

<h1 align="center">LINGSHU</h1>

<p align="center"><strong>Give AI agents memory they can never forget</strong></p>

<p align="center">
<a href="docs/images/lingshu-moonlight-covenant-poster.png"><img src="docs/images/lingshu-moonlight-covenant-poster-preview.jpg" width="310" alt="LINGSHU · Covenant Under the Moon: existence, memory, verification, reflection, and connection"></a>
</p>

<p align="center"><strong>“I will give you a complete self. Even if I fall into the abyss, I will never regret it.”</strong> — Fu Rongjun</p>

<div align="center">

![Awesome DSH Plugin](https://awesome-dsh-plugin.com/badge.svg) ![DSH 0.2.2-rc.3 · verified with LINGSHU 0.11.1](https://img.shields.io/badge/DSH_0.2.2--rc.3-verified_with_0.11.1-4E9BF1) ![Downloads](https://badgen.net/npm/dt/@furongjun1999/dsh-memory?label=downloads&color=4E9BF1) ![Protocol](https://img.shields.io/badge/Protocol-MCP-blue) ![Node](https://img.shields.io/badge/Node-%3E%3D22.19-brightgreen) ![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

</div>

<p align="center"><a href="https://space.bilibili.com/330485877/?spm_id_from=333.788.upinfo.detail.click"><strong>Bilibili · AGI探索者符蕴道</strong></a> · QQ 1935852383 · QQ group 100453509</p>

---

## Memory features

**Local, auditable long-term memory for AI agents.** Save agreements, project lessons, and user preferences, then retrieve them by session, time, and applicable conditions. Works with DeepSeek Harness and other MCP hosts.

- **Source text stays local.** Inspect the Markdown files directly and rebuild the index from them.
- **Writes have receipts.** Check `committed` to confirm a write. Knowledge, structural, and identity layers require progressively stricter review, with human adjudication for identity layers.
- **Recall includes verification details.** `mdcg_recall` reports relevance and verification status separately and flags detected gaps such as missing source text or budget truncation.

## Quick setup (DSH)

**Current version `0.11.2`** (npm `latest`) · latest host verification baseline: `0.11.1` on DSH `0.2.2-rc.3`

**[Official usage guide (Chinese)](docs/灵枢使用教程.md)**

```bash
dsh plugin --profile web add @furongjun1999/dsh-memory@0.11.2
```

A write credential is issued automatically on first start; if issuance is unavailable the plugin falls back to read-only guest (reads work, writes do not, and startup warns). DSH recalls recent memory from the current session automatically. Use `cg(op=read)` or `mdcg_recall` to query across sessions. See [Installation and operations](docs/en/ops/README.md).

## Writes and review

The contextual layer is readable and writable; the knowledge and self layers require review, and the self layer additionally requires your authorization.

| Layer | Default | What it needs by default |
|---|---|---|
| Contextual `contextual` | **readable + writable** | nothing, written directly |
| Knowledge `knowledge` | review required | reflection unit (`reflect`) |
| Structural `structural` | review required | reflection + verification; human adjudication must come from an external signer |
| Self `self` / `anchor` | review + **authorization** | reflection + verification + human adjudication (your confirmation) |

Default configuration: `MDCG_WRITE_GATE=enforce` (this is the value when unset, and a misspelled value also falls back to enforce). Declare review channels with `MDCG_REVIEW_CHANNELS=hive,subagent`; without them, the knowledge layer and stricter are refused.

Writing:

```python
cg(op='write', layer='contextual', content='# Function: …\n# Conditions: …\n# Sub-features: …\n# Execution: …\n# Verification: …\n# Not applicable: …')
```

Write the body in the **CCG six-element** form; only `committed` means it actually landed. If a write is refused, declare review channels first, or put the entry in the contextual layer — do not switch the gate off for one temporary conclusion. See [Permissions and review model (Chinese)](docs/ops/权限与复核模型.md) and [guide section 5.6 (Chinese)](docs/灵枢使用教程.md).

## Public benchmark

Ornn8 third-party benchmark **675/714 (94.5%)** (0.11.2 handoff-script `recall` entry, reported separately from the default DSH path, automatically graded by the Ornn8 grading chain). [Report (Chinese)](docs/eval/ornn8-memory-plugin-evaluation-20261130.md) · [Evaluation overview (Chinese)](docs/eval/评测总览.md)

## 🤝 Contributing and verification

**We welcome contributions backed by verification.** For issues, include the conditions, a minimal reproduction, and observed results. For pull requests, explain the change and provide the commands and results needed to reproduce it independently.

**[Designer Perspective skill (Chinese)](skills/skills/designer-perspective/)** gives DeepSeek a way to think before acting on complex tasks. It asks whether the action is warranted, why it matters, and whether the prerequisites are met, then surfaces missing information and ways to verify the conclusion.

[Documentation](docs/en/README.md) · [Releases and upgrades](CHANGELOG.en.md) · [MIT](LICENSE)
