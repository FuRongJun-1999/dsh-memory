# Lingshu Memory · Official portal

[中文](README.md) · [1.0.6.dev12 prerelease](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.6.dev12) · [Engineering source](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/8bff18b1569c6d140838b8544bf329b94f2889e4) · [Report a problem](https://github.com/FuRongJun-1999/dsh-memory/issues)

Lingshu gives AI agents local memory with sources, revisions and independent review. Legacy Markdown files are readable, searchable and easy to compare with ordinary tools. In the dev12 download, managed imports preserve the original bytes of approved items in `managed.sqlite3`. They start as unverified references and stay out of automatic recall until reviewed. The personal workspace uses a separate `journal.json`. Keep the original files and a backup.

Start with the Windows x64 portable ZIP in an empty directory or install the Python wheel in a new Python 3.11+ virtual environment. Verify [the manifest and your download](INSTALL.md) before running. The automatic GitHub source archives contain only portal files.

```bash
python -m pip install --no-index --no-deps ./lingshu_memory-1.0.6.dev12-py3-none-any.whl
python -I -B -m lingshu --version
python -I -B -m lingshu studio --open
```

This unsigned local preview stores plaintext. Use the practice workspace first. Do not point it at an existing database. DSH needs separate dependencies, grants and host approval. Installation does not activate DSH or migrate existing files.

[0.12 source](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12) and historical downloads remain available. Keep a verified backup, test on a separate copy and preserve post-cutover changes before rollback. See the [upgrade guide](UPGRADE.md). No npm update accompanies this prerelease.

Send code contributions to [the engineering repository](https://github.com/FuRongJun-1999/dsh-lingshu-memory). Never post message content, personal data, tokens or private logs.

**Engineering build 1.0.6.dev13** stores original text and corrections in separate Markdown files under `originals/`. SQLite manages indexing and revisions. Use the workbench for corrections. Direct file edits trigger integrity errors. Follow the [upgrade guide](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b38031d3790db2ac377590fd7f60e1ff700a2a07/docs/MARKDOWN_ORIGINALS.md) on an offline copy of an existing 1.0 workspace. The dev12 downloads above still use the previous format.

The [index tests](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/4f16bd57a6b574bac19a8c792fe9dc7e3f907b23/docs/MANAGED_SEARCH.md) and [file storage comparison](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b38031d3790db2ac377590fd7f60e1ff700a2a07/docs/MARKDOWN_ORIGINALS.md#同机对照) used 10,000 and 100,000 synthetic records. With the same search algorithm on Windows, median lookup time for an early receipt among 100,000 records rose from 5.13 to 5.22 ms. A 20-result query rose from 3.58 to 5.59 ms. Check allocated disk space on a small sample before migrating many short files.

## Historical local evaluations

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

See the [component scores](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/4f16bd57a6b574bac19a8c792fe9dc7e3f907b23/scripts/replay_trial.py) and [replay instructions](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/RELEASE_NOTES_1.0.6.dev11.md#测评与复核).
