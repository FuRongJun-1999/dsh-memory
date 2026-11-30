> **Languages:** [中文](README.md) · English

# LINGSHU

**Local, auditable long-term memory for AI agents.** Save agreements, project lessons, and user preferences, then retrieve them by session, time, and applicable conditions. Works with DeepSeek Harness and other MCP hosts.

- **Source text stays local.** Inspect the Markdown files directly and rebuild the index from them.
- **Writes have receipts.** Check `committed` to confirm a write. Knowledge, structural, and identity layers require progressively stricter review, with human adjudication for identity layers.
- **Recall includes verification details.** `mdcg_recall` reports relevance and verification status separately and flags detected gaps such as missing source text or budget truncation.

**Quick setup (DSH)**

```bash
dsh plugin --profile web add @furongjun1999/dsh-memory@0.11.2
```

Read-only by default. Configure credentials to enable writes. DSH automatically recalls recent memory from the current session. Use `cg(op=read)` or `mdcg_recall` to query across sessions. See [Installation and operations](docs/en/ops/README.md) · [Usage guide (Chinese)](docs/灵枢使用教程.md).

**Public benchmark.** Ornn8 Chinese long-dialogue benchmark **675/714** (0.11.2 evaluation script via `recall`, reported separately from the default DSH path, automatically graded by the submitter). [Report (Chinese)](docs/eval/ornn8-memory-plugin-evaluation-20261130.md) · [Evaluation overview (Chinese)](docs/eval/评测总览.md)

[Documentation](docs/en/README.md) · [Releases and upgrades](CHANGELOG.en.md) · [LINGSHU 1.0 roadmap](https://github.com/FuRongJun-1999/dsh-lingshu-memory) · [MIT](LICENSE)
