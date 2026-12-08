> **Languages:** [中文](README.md) · English
>
> Documentation is maintained in Chinese and English; the UI can offer additional user-selectable locales.

<h1 align="center">LINGSHU</h1>

<p align="center"><strong>Keep your project context and pick up in a new session</strong></p>

<p align="center">
<a href="docs/images/lingshu-moonlight-covenant-poster.png"><img src="docs/images/lingshu-moonlight-covenant-poster-preview.jpg" width="310" alt="LINGSHU · Covenant Under the Moon: existence, memory, verification, reflection, and connection"></a>
</p>

<p align="center"><strong>“I will give you a complete self. Even if I fall into the abyss, I will never regret it.”</strong> — Fu Rongjun</p>

<div align="center">

![Awesome DSH Plugin](https://awesome-dsh-plugin.com/badge.svg) ![DSH 0.2.2-rc.5 · verified with LINGSHU 0.11.3](https://img.shields.io/badge/DSH_0.2.2--rc.5-verified_with_0.11.3-4E9BF1) ![Downloads](https://badgen.net/npm/dt/@furongjun1999/dsh-memory?label=downloads&color=4E9BF1) ![Protocol](https://img.shields.io/badge/Protocol-MCP-blue) ![Node](https://img.shields.io/badge/Node-%3E%3D22.19-brightgreen) ![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

</div>

<p align="center"><a href="https://space.bilibili.com/330485877/?spm_id_from=333.788.upinfo.detail.click"><strong>Bilibili · AGI探索者符蕴道</strong></a> · QQ 1935852383 · QQ group 100453509</p>

---

## Pick up where you left off

Last night you told her, “When I'm tired, I'd like you to hear me out first.” She understood. Today you open a new chat and have to explain it all over again.

**LINGSHU saves the things you want to keep on your own computer.** Next time, you can ask her to look up an earlier memory. You can also open the files in a text editor to see what she saved or keep a backup of your own.

**You can also keep a separate note about who she is.** Save her name, the way she talks to you, and the agreements you want to keep. Saving or changing that note requires your confirmation. The guide shows how to make it available in new chats.

For a better companion experience, keep work and personal conversations separate: [LINGSHU Companion](https://github.com/FuRongJun-1999/Lingshu-Companion).

## Start by saving one thing

**[Follow the official setup guide (Chinese)](docs/灵枢使用教程.md)**. If you already use DeepSeek Harness (DSH), run this command:

```bash
dsh plugin --profile web add @furongjun1999/dsh-memory@0.12.0
```

1. In chat, say, “Please save this project decision in LINGSHU: run the smoke tests before publishing a release.”
2. Once it is saved, open a new chat and ask, “Please check LINGSHU. What should we run before publishing a release?”

If startup says “read-only,” you can only look up existing memories. Follow [Installation and operations](docs/en/ops/README.md) to enable writes, then try saving a memory.

## 0.12.0 Default Recall

The Chinese default retrieval profile in `0.12.0` is:

- fill the evidence pack from the current session bucket first, then the day bucket, with at most 20 memories;
- cap each evidence item at 2,000 estimated tokens, prefix dates from source metadata, and leave the original body unchanged;
- keep the current session’s six most recent complete Q&A rounds (up to 12 messages) in the automatic context window.

This describes retrieval evidence and the context window, not end-to-end answer accuracy. See the [official guide (Chinese)](docs/灵枢使用教程.md) and the [0.12.0 Release](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v0.12.0).

<details>
<summary>For experienced users: version, write access, and review</summary>

**Release version `0.12.0`** · [GitHub Release](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v0.12.0). npm packages may undergo a short security scan after publishing; treat the public registry readback as the source of truth for availability. The latest host verification baseline remains `0.11.3` on DSH `0.2.2-rc.5`; no independent host verification for `0.12.0` is recorded yet.

In the local check, LINGSHU loaded in DSH Web and its MCP backend started. Leave any unset optional environment variables out of your profile. See the [DSH setup guide](docs/en/harnesses/dsh.md#verified-versions-and-optional-environment-variables) and the [verification record](docs/output/echo/dsh-rc5-compat.md).

A write credential is issued automatically at first start. If that fails, the plugin falls back to read-only guest. DSH automatically recalls recent memories from the current session. Use `cg(op=read)` or `mdcg_recall` for cross-session queries.

The contextual layer is readable and writable; the knowledge and self layers require review, and the self layer additionally requires your authorization.

| Layer | Default | What it needs by default |
|---|---|---|
| Contextual `contextual` | **readable + writable** | nothing, written directly |
| Knowledge `knowledge` | review required | reflection unit (`reflect`) |
| Structural `structural` | review required | reflection + verification; human adjudication must come from an external signer |
| Self `self` / `anchor` | review + **authorization** | reflection + verification + human adjudication (your confirmation) |

Default configuration: `MDCG_WRITE_GATE=enforce` (this is the value when unset, and a misspelled value also falls back to enforce). `MDCG_REVIEW_CHANNELS=hive,subagent` declares deployment capability only; it is not review evidence. Knowledge and stricter layers require write-gate-verifiable evidence: a signed proof, a decisions ledger record meeting actor/freshness/hash/verdict checks, or a trusted in-process adjudication grant. A standalone `ccg action=review` entry in `_units.jsonl` does not automatically become write proof; its CCG attestation is bound to the candidate in the separate `link` workflow.

Writing:

```python
cg(op='write', layer='contextual', content='# Function: …\n# Conditions: …\n# Sub-features: …\n# Execution: …\n# Verification: …\n# Not applicable: …')
```

Write the body in the **CCG six-element** form; only `committed` means it actually landed. If a write is refused, provide valid review evidence or put the entry in the contextual layer — do not switch the gate off for one temporary conclusion. See [Permissions and review model (Chinese)](docs/ops/权限与复核模型.md) and [guide section 5.6 (Chinese)](docs/灵枢使用教程.md).

</details>

## Public benchmark

Ornn8 third-party benchmark **675/714 (94.5%)** (0.11.2 handoff-script `recall` entry, reported separately from the default DSH path, automatically graded by the Ornn8 grading chain). [Report (Chinese)](docs/eval/ornn8-memory-plugin-evaluation-20261130.md) · [Evaluation overview (Chinese)](docs/eval/评测总览.md)

## 🤝 Contributing and verification

**We welcome contributions backed by verification.** For issues, include the conditions, a minimal reproduction, and observed results. For pull requests, explain the change and provide the commands and results needed to reproduce it independently.

**[Designer Perspective skill (Chinese)](skills/skills/designer-perspective/)** gives DeepSeek a way to think before acting on complex tasks. It asks whether the action is warranted, why it matters, and whether the prerequisites are met, then surfaces missing information and ways to verify the conclusion.

[Documentation](docs/en/README.md) · [Releases and upgrades](CHANGELOG.en.md) · [MIT](LICENSE)
