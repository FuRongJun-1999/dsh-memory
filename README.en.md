# Lingshu Memory · Official portal

[中文](README.md) · [1.0.6 local edition](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.6) · [Engineering source](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/198f41360990bdced69743f642f21a92891c2af7) · [Report a problem](https://github.com/FuRongJun-1999/dsh-memory/issues)

Lingshu gives AI agents local memory with sources, revisions and independent review. Keep original messages and corrections as separate Markdown files. SQLite tracks versions, indexes and receipts. The personal workspace and managed account use separate directories and permission models. Authorized legacy imports start as unverified references. Automatic recall requires an approved, readable, current version.

Start with the Windows x64 portable ZIP in an empty directory or install the Python wheel in a new Python 3.11+ virtual environment. Verify [the manifest and your download](INSTALL.md) before running. The automatic GitHub source archives contain only portal files.

```bash
python -m pip install --no-index --no-deps ./lingshu_memory-1.0.6-py3-none-any.whl
python -I -B -m lingshu --version
python -I -B -m lingshu studio --open
```

This unsigned single-user application stores plaintext. Use the practice workspace first. Do not point it at an existing database. DSH needs separate dependencies, grants and host approval. Installation does not activate DSH or migrate existing files.

[0.12 source](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12) and historical downloads remain available. Keep a verified backup, test on a separate copy and preserve post-cutover changes before rollback. See the [upgrade guide](UPGRADE.md).

**DSH via npm.** For an isolated trial, explicitly select `@furongjun1999/dsh-memory@1.0.6` from the [next channel](INSTALL.md#dsh-npm). At launch, npm `latest` stays on 0.12.1. The plugin starts disabled and requires a separate Python environment with MCP dependencies. Preserve the existing profile, plugin and data. The legacy commands and sidebar are not included.

Send code contributions to [the engineering repository](https://github.com/FuRongJun-1999/dsh-lingshu-memory). Never post message content, personal data, tokens or private logs.

**Upgrading from dev12 or earlier.** Preserve the full directory and original program. Use the workbench for corrections. Direct file edits trigger integrity errors. Follow the [upgrade guide](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/MARKDOWN_ORIGINALS.md) on an offline copy of an existing 1.0 workspace. Check the copy before switching. Keep any new writes separate if you roll back.

The [index tests](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/MANAGED_SEARCH.md) and [file storage comparison](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/MARKDOWN_ORIGINALS.md#同机对照) used 10,000 and 100,000 synthetic records. With the same search algorithm on Windows, median lookup time for an early receipt among 100,000 records rose from 5.13 to 5.22 ms. A 20-result query rose from 3.58 to 5.59 ms. Check allocated disk space on a small sample before migrating many short files.

## From a mistake to a reusable check

Use `lingshu1 skill find "inventory balance"` to look up the [built-in verification method](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/EVIDENCE_SKILL.md). Try `lingshu1 skill check evidence-v1` for a successful case and five cases that must stop. The checker requires explicit roles, units and adequate coverage. Free text can require a human or host to map the fields.

## Historical local evaluations

| English LongMemEval | Answer accuracy | Inputs |
| --- | ---: | --- |
| S, GPT-6 Luna | **281/500 (56.2%)** | Full history retrieval, 3,200 characters. Complete marked turns for 283 of 479 annotated questions |
| Oracle, GPT-6.1 Terra | **483/500 (96.6%)** | Target sessions supplied, 5,000 tokens. Both complete marked evidence and a correct answer for 462/500 (92.4%) |

Each set included 21 questions without turn-level labels. Development reused earlier errors. The models, budgets and available history differed. These [historical runs](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/RELEASE_NOTES_1.0.6.md) do not establish accuracy for the current defaults.

### Chinese dialogue and evidence lookup

These runs used public synthetic [Ornn8](https://github.com/Ornn8/chat-memory-benchmark) data during development. They carry no official rank. The current defaults still need a fresh evaluation.

| Historical 2.2 sealed1 setting | Total scores in run order | First run, raw natural dialogue | First run, proactive recall |
| --- | ---: | ---: | ---: |
| Reordered context, 16,000-character cap for natural dialogue | **60.566516** | **59.69** | **178/476 (37.39%)** |
| Relaxed associations | **61.945503**, 61.018496, 61.871965 | 56.29 | 154/476 (32.35%) |
| Standard associations | 60.654745, 61.132224, 60.955250 | 54.15 | 145/476 (30.46%) |
| Per-item checks | 58.699147, 59.327478, 60.379318 | 50.16 | 99/476 (20.80%) |
| Early baseline | 52.803542 | 55.14 | 143/476 (30.04%) |

Each run covered 1,107 short and 1,077 long questions plus 536 natural probes over 990 turns. The total weights the three cost-adjusted scores at 25%, 25% and 50%. Proactive recall counts responses that addressed the question and recalled the target on the 476 turns that called for it.

**Legacy explicit lookup, 714 questions.** Each prompt was limited to 3,200 characters including instructions. The two runs passed **691/714 (96.78%)** and **690/714 (96.64%)**, with 18 errors in common. The first run inappropriately disclosed a synthetic personal detail once. These pass rates have different units from the 2.2 scores.

See the [component scores](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/scripts/replay_trial.py) and [replay instructions](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/RELEASE_NOTES_1.0.6.dev11.md#测评与复核).
