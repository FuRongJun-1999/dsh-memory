# Lingshu Memory · Official portal

**Using the public Windows release?** [Download and verify the 1.0.9 portable ZIP](INSTALL.md#先确认包的用途), extract the whole folder and open **灵枢.exe**. Try the [first memory walkthrough](FIRST_MEMORY.md) without a plugin. Both guides are in Chinese. This release lacks the preview’s connection buttons.

**Already have the 1.0.10 Windows preview?** Use **Extract All** to unpack the original ZIP into a new folder on your desktop. Open **灵枢.exe**, select **开始使用** (Get started) and click **连接 DSH** or **连接 Codex**. Choose the edition you use. If prompted, click **修复 DSH 连接** (Repair DSH connection) and confirm. Restart DSH and check for Lingshu tools in a new chat. [Save your first memory](V4_TRIAL.en.md#first-use) · [Upgrade or roll back](V4_TRIAL.en.md#upgrade-and-rollback). The preview is unreleased. The downloads below are for the public 1.0.9 release.

<p align="center">
  <a href="https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.9"><img src="https://badgen.net/badge/Lingshu/v1.0.9/107767" height="20" alt="Lingshu 1.0.9" title="Lingshu 1.0.9"></a>
  <a href="https://www.npmjs.com/package/@furongjun1999/dsh-memory"><img src="https://badgen.net/npm/dt/@furongjun1999/dsh-memory?label=npm%20downloads&amp;color=4E9BF1" height="20" alt="Cumulative npm downloads across all versions" title="Cumulative npm downloads across all versions"></a>
  <a href="INSTALL.md#dsh-npm"><img src="https://badgen.net/badge/DSH%200.2.2-rc.5%20%2B%200.3.0-rc.5/1.0.9%20isolated%20test%20passed/107767" height="20" alt="Lingshu 1.0.9 passed isolated checks with DSH 0.2.2-rc.5 and 0.3.0-rc.5" title="Lingshu 1.0.9 passed isolated checks with DSH 0.2.2-rc.5 and 0.3.0-rc.5"></a>
  <br>
  <a href="https://awesome-dsh-plugin.com/"><img src="https://awesome-dsh-plugin.com/badge.svg" height="20" alt="Awesome DSH Plugin" title="Awesome DSH Plugin"></a>
  <a href="https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/CODEX_STUDIO.md"><img src="https://badgen.net/badge/Protocol/MCP/406097" height="20" alt="Protocol MCP" title="Protocol MCP"></a>
  <a href="INSTALL.md"><img src="https://badgen.net/badge/Python/3.11%2B/406097" height="20" alt="Python 3.11+" title="Python 3.11+"></a>
  <a href="https://www.npmjs.com/package/@furongjun1999/dsh-memory/v/1.0.9"><img src="https://badgen.net/badge/Node/%3E%3D24.9.0/397850" height="20" alt="Minimum for DSH 0.2 only. See the guide for DSH 0.3." title="Minimum for DSH 0.2 only. See the guide for DSH 0.3."></a>
  <a href="LICENSE"><img src="https://badgen.net/badge/License/MIT/af7014" height="20" alt="License MIT" title="License MIT"></a>
</p>

[中文](README.md) · [First memory walkthrough (中文)](FIRST_MEMORY.md) · [1.0.9 local edition](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.9) · [Engineering source](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e) · [Report a problem](https://github.com/FuRongJun-1999/dsh-memory/issues)

Lingshu gives AI agents local memory with sources, revisions and independent review. Keep original messages and corrections as separate Markdown files. SQLite tracks versions, indexes and receipts. Personal and managed records retain separate access checks, even when they share a store. Authorized legacy imports start as unverified references. Automatic recall requires an approved, readable, current version.

**Recommended first setup.** Save one fictional appointment in a local workspace and reopen it. To let an assistant look it up, connect only that event and the diary through [local MCP over stdio](MCP.md) (Chinese guide with JSON examples for Claude Desktop and VS Code, plus Codex TOML instructions). This profile exposes only `recall`, limits each response to 8,192 UTF-8 bytes and leaves title hints off. Remote URL-only clients cannot use it directly.

**Want to propose additions or revisions?** [The 1.0.9 Python package](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MCP_HOSTS.md) can generate separate local MCP configurations for reading and proposing library entries. The owner reviews each draft locally before it becomes searchable. Opt in with `--with-proposals`. Existing read-only connections keep their original permissions.

**New to coding with AI?** Try the [two starter skills in Chinese](STARTER_SKILLS.md). [Work rules](starter/lingshu-work-rules/SKILL.md) cover the [seven original collaboration rules](starter/lingshu-work-rules/references/work-discipline-v1.1.json), including confirmation before deletion. [Designer perspective](starter/lingshu-designer-perspective/SKILL.md) asks it to test its plan against a counterexample. The read-only exercise uses fictional appointments. These are optional instructions for your assistant, separate from the installed app.

Start with the Windows x64 portable ZIP in an empty directory or install the Python wheel in a new Python 3.11+ virtual environment. Verify [the manifest and your download](INSTALL.md) before running. The automatic GitHub source archives contain only portal files.

```bash
python -m pip install --no-index --no-deps ./lingshu_memory-1.0.9-py3-none-any.whl
python -I -B -m lingshu --version
python -I -B -m lingshu studio --open
```

This unsigned single-user application stores plaintext. Use the practice workspace first. Do not point it at an existing database. DSH needs separate dependencies, grants and host approval. Installation does not activate DSH or migrate existing files.

[0.12 source](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12) and historical downloads remain available. Keep a verified backup, test on a separate copy and preserve post-cutover changes before rollback. See the [upgrade guide](UPGRADE.md).

**DSH via npm.** Both 0.2.2-rc.5 and 0.3.0-rc.5 passed isolated checks on Node 24.22.3. For an isolated trial, explicitly select `@furongjun1999/dsh-memory@1.0.9` from the [next channel](INSTALL.md#dsh-npm). At launch, npm `latest` stays on 0.12.1. The plugin starts disabled and requires a separate Python environment with MCP dependencies. Preserve the existing profile, plugin and data. The legacy commands and sidebar are not included.

Send code contributions to [the engineering repository](https://github.com/FuRongJun-1999/dsh-lingshu-memory). Never post message content, personal data, tokens or private logs.

**Upgrading from dev12 or earlier.** Preserve the full directory and original program. Use the workbench for corrections. Direct file edits trigger integrity errors. Follow the [upgrade guide](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MARKDOWN_ORIGINALS.md) on an offline copy of an existing 1.0 workspace. Check the copy before switching. Keep any new writes separate if you roll back.

The [index tests](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MANAGED_SEARCH.md) and [file storage comparison](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MARKDOWN_ORIGINALS.md#同机对照) used 10,000 and 100,000 synthetic records. With the same search algorithm on Windows, median lookup time for an early receipt among 100,000 records rose from 5.13 to 5.22 ms. A 20-result query rose from 3.58 to 5.59 ms. Check allocated disk space on a small sample before migrating many short files.

**New in 1.0.9** · [Resume a DSH conversation](INSTALL.md#history) in a new window. Owners can enable imports for named sources. Once connected, the diary keeps original passages and their occurrences, retrieves them on demand and marks them as unverified references. The [unified workbench](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MANAGED_MEMORY.md) starts in read-only mode. Personal entries stay outside DSH search.

## From a mistake to a reusable check

Use `lingshu1 skill find "inventory balance"` to look up the [built-in verification method](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/EVIDENCE_SKILL.md). Try `lingshu1 skill check evidence-v1` for a successful case and five cases that must stop. The checker requires explicit roles, units and adequate coverage. Free text can require a human or host to map the fields.

## Historical local evaluations

In these local development runs, the team had already seen the questions. The results carry no official rank. They cover different models, inputs and grading methods. The defaults in the download have not been tested on a fresh set.

| Task | Result | What was available |
| --- | --- | --- |
| [Chinese · Ornn8, 714 questions](images/chinese-714.svg) | **691/714 (96.78%)** · repeat **690/714 (96.64%)** | DeepSeek Flash, explicit lookup with up to 3,200 characters including instructions |
| [English · LongMemEval Oracle](images/longmemeval-oracle.svg) | **483/500 (96.6%)** | GPT-6.1 Terra, up to 5,000 tokens. The benchmark supplied the target sessions |

In Chinese, 685 questions passed twice and 18 failed twice. The first run included one inappropriate disclosure of a synthetic personal detail. For Oracle, 462/500 (92.4%) had both complete marked evidence and a correct answer. Another 17 had complete evidence but a wrong answer, and 21 lacked turn-level labels. The team used 33 previous errors to improve the method. This evaluation covers selection and answering **within supplied sessions**. [Methods and limitations](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/RELEASE_NOTES_1.0.6.md#怎样读中英文成绩)

### Chinese dialogue and evidence lookup

The [Ornn8 2.2](https://github.com/Ornn8/chat-memory-benchmark) totals below are cost-adjusted scores, not percentages.

| Historical 2.2 sealed1 setting | Total scores in run order | First run, raw natural dialogue | First run, proactive recall |
| --- | ---: | ---: | ---: |
| Reordered context, 16,000-character cap for natural dialogue | **60.566516** | **59.69** | **178/476 (37.39%)** |
| Relaxed associations | **61.945503**, 61.018496, 61.871965 | 56.29 | 154/476 (32.35%) |
| Standard associations | 60.654745, 61.132224, 60.955250 | 54.15 | 145/476 (30.46%) |
| Per-item checks | 58.699147, 59.327478, 60.379318 | 50.16 | 99/476 (20.80%) |
| Early baseline | 52.803542 | 55.14 | 143/476 (30.04%) |

Each run covered 1,107 short and 1,077 long questions plus 536 natural probes over 990 turns. The total weights the three cost-adjusted scores at 25%, 25% and 50%. Proactive recall counts responses that addressed the question and recalled the target on the 476 turns that called for it.

See the [component scores](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/scripts/replay_trial.py) and [replay instructions](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/RELEASE_NOTES_1.0.6.dev11.md#测评与复核).
