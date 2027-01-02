# Lingshu Memory · Official portal

Lingshu is a **general-purpose MCP memory service** for AI assistants. It keeps long-term memories on your computer so you can trace each entry back to its source and review changes.

**[Download the 1.1.4 Windows x64 trial](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu-1.1.4-windows-x64.zip)** · [Illustrated guide](V4_TRIAL.en.md#under-review) · [Upgrade and rollback](V4_TRIAL.en.md#preview-upgrade) · [Release and checksums](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.1.4) · [中文](README.md)

1. Choose **Extract All** into a new folder. Open **灵枢.exe** and select **开始使用**. To see sample data first, choose **进入练习**.
2. To leave your everyday setup alone, use [人格管理 → 创建新人格 → 打开新聊天](V4_TRIAL.en.md#personas). For a blank assistant, click **连接 DSH** or **连接 Codex**, quit the assistant completely, then reopen it. Setup requires no manual settings or separate plugin.
3. In a new chat, ask the assistant to check its Lingshu tools and access mode. The default is **人类批准** (human approval). Try a fictional agreement and approve the final draft under **待我批准**.

**Contacts are organized from memory.** Save a note about a classmate, then approve it once. Open **联系人** to find that person and the source. Choose **打开关系网** to explore supported relationships. Ambiguous mentions stay separate. [See an example](V4_TRIAL.en.md#people-and-experience)

DSH uses [automatic recall](V4_TRIAL.en.md#association) when connected. In Codex, select **允许自动联想** to allow it. Relevant text may reach the provider of your online assistant.

Each persona has its own library. The same chat can change roles and work on several matters. For a separate trial, [create a persona and open a new chat](V4_TRIAL.en.md#personas). A different extraction folder still opens your original default library. Keep your original program and backups.

**Before backing up**

Open **人格管理 → 备份与恢复 → 导出加密备份**. For a spare copy, choose **带到另一台电脑**. To move your work to another PC, disconnect the assistants and choose **迁移并保留原库**. The original becomes read-only after verification. Store the backup and recovery file separately. [Verify the files or start a separate persona](V4_TRIAL.en.md#backup-preview)

**Lost a connection while saving?** Ask the assistant to check the previous result first. Try the [connection, contacts and event checklist](TRIAL_FIXES.en.md). While memory is paused, only the owner can view stored material. The confirmed persona stays active. Resume memory before backing up or restoring.

This trial is on GitHub only. The npm package did not change. [Older DSH plugins](INSTALL.md#which-memory) · [Build 93d86cd](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/93d86cd563292b84f7e8dd989313e1658f4ff635) · [Acceptance evidence](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/802ac259d6f1b6c15833ce590ba950e2f233f605/docs/V4_J_CHECKS.md#release-114) · [Find your build](V4_TRIAL.en.md#feedback-build)

## Keep using 1.0.10

**DSH and Codex are the clients tested so far.** Both offer one-click setup. For other clients, see [local MCP access over stdio](MCP.md).

**[Download Lingshu 1.0.10 for Windows x64](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu-1.0.10-windows-x64.zip)** · [Quick start](V4_TRIAL.en.md#first-use) · [Checksums](INSTALL.md#先确认包的用途) · [Upgrade or roll back](V4_TRIAL.en.md#upgrade-and-rollback)

Choose **Extract All**, open **灵枢.exe**, then **开始使用** and **连接 DSH** or **连接 Codex**. Choose the DSH installation you normally open. Fully quit and reopen the assistant. Check the memory tools and permissions in a new chat. No manual settings, npm or Python installation are required. [Troubleshoot a connection](V4_TRIAL.en.md).

The launcher still says “单人格试用版” (single-persona preview). The [release](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.10) uses the original pack-3 tested on Windows, including the offline note written before publication.

<p align="center">
  <a href="https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.10"><img src="https://badgen.net/badge/Lingshu/v1.0.10/107767" height="20" alt="Lingshu 1.0.10" title="Lingshu 1.0.10"></a>
  <a href="https://www.npmjs.com/package/@furongjun1999/dsh-memory"><img src="https://badgen.net/npm/dt/@furongjun1999/dsh-memory?label=npm%20downloads&amp;color=4E9BF1" height="20" alt="Cumulative npm downloads across all versions" title="Cumulative npm downloads across all versions"></a>
  <a href="INSTALL.md#dsh-npm"><img src="https://badgen.net/badge/DSH%200.2.2-rc.5%20%2B%200.3.0-rc.5/1.0.10%20isolated%20test%20passed/107767" height="20" alt="Lingshu 1.0.10 passed isolated checks with DSH 0.2.2-rc.5 and 0.3.0-rc.5" title="Lingshu 1.0.10 passed isolated checks with DSH 0.2.2-rc.5 and 0.3.0-rc.5"></a>
  <br>
  <a href="https://awesome-dsh-plugin.com/"><img src="https://awesome-dsh-plugin.com/badge.svg" height="20" alt="Awesome DSH Plugin" title="Awesome DSH Plugin"></a>
  <a href="V4_TRIAL.en.md#first-use"><img src="https://badgen.net/badge/Protocol/MCP/406097" height="20" alt="Protocol MCP" title="Protocol MCP"></a>
  <a href="INSTALL.md"><img src="https://badgen.net/badge/Python/3.11%2B/406097" height="20" alt="Python 3.11+" title="Python 3.11+"></a>
  <a href="https://www.npmjs.com/package/@furongjun1999/dsh-memory/v/1.0.10"><img src="https://badgen.net/badge/Node/%3E%3D24.9.0/397850" height="20" alt="Minimum for DSH 0.2 only. See the guide for DSH 0.3." title="Minimum for DSH 0.2 only. See the guide for DSH 0.3."></a>
  <a href="LICENSE"><img src="https://badgen.net/badge/License/MIT/af7014" height="20" alt="License MIT" title="License MIT"></a>
</p>

[中文](README.md) · [1.0.10 in four steps](V4_TRIAL.en.md#first-use) · [1.0.10 local edition](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.10) · [1.0.10 engineering source](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/d78b6b67cfd97a9968113b3c942c0b8c7f39cdf2) · [Report a problem](https://github.com/FuRongJun-1999/dsh-memory/issues)

Each local instance serves one AI persona. Assistants connected to the same instance share its memory and permissions. Conversations stay separate, and the assistant can look up prior work by task. Lingshu stores originals and corrections as separate Markdown files. SQLite tracks versions, indexes and receipts.

**First memory.** Ask the assistant to remember where your reading group meets on rainy days. Check the proposed entry in **待我批准** and approve it, then ask a new chat to continue the reading group work and look up the meeting place. Human approval is the default. Switching to full access leaves existing pending items for you to review.

Give different projects distinct names in 1.0.10. The public build can resume work by name alone. [Separate work for matching names, a work picker and session revocation](V4_TRIAL.en.md#under-review) are available in the 1.1.4 trial.

**Finding a session.** A query for 第2场 can match 第二场 for the same event. Use the original event name and check the source, especially when several sessions, changes or cancellations are mentioned.

**Feedback on 1.1.4**　[Open an issue](https://github.com/FuRongJun-1999/dsh-memory/issues) with your operating system, assistant version, the buttons you used, and expected and actual results. Use fictional examples. Keep private memories, persona files, paths, credentials and screenshots of login links offline. [Checks and limitations](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/802ac259d6f1b6c15833ce590ba950e2f233f605/docs/V4_J_CHECKS.md#release-114).

For the 1.1.4 trial, [correct the pending card in the original chat](V4_TRIAL.en.md#approval-verification-and-corrections) or [check a contact and the supporting notes](V4_TRIAL.en.md#people-and-experience). [1.0.10 instructions](V4_TRIAL.en.md#first-use) remain available.

**Maintaining a legacy integration?** [The original Python integration](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MCP_HOSTS.md) can generate separate local MCP configurations for reading and proposing library entries. The owner reviews each draft locally before it becomes searchable. Opt in with `--with-proposals`. Existing read-only connections keep their original permissions.

**New to coding with AI?** Try the [two starter skills in Chinese](STARTER_SKILLS.md). [Work rules](starter/lingshu-work-rules/SKILL.md) cover the [seven original collaboration rules](starter/lingshu-work-rules/references/work-discipline-v1.1.json), including confirmation before deletion. [Designer perspective](starter/lingshu-designer-perspective/SKILL.md) asks it to test its plan against a counterexample. The read-only exercise uses fictional appointments. These are optional instructions for your assistant, separate from the installed app.

**Optional Python tools.** Download the 1.0.10 wheel into an empty directory. Use a new Python 3.11+ virtual environment. Verify [the manifest and your download](INSTALL.md) before running. GitHub’s automatic source archives contain only the portal files.

```bash
python -m pip install --no-index --no-deps ./lingshu_memory-1.0.10-py3-none-any.whl
python -I -B -m lingshu --version
python -I -B -m lingshu studio --open
```

This unsigned application stores plaintext locally. Anyone with access to the working folder, local snapshots or rollback copies may be able to read them. For an encrypted copy, select **导出加密备份**. Online assistants may receive the material you share. Start with fictional examples and keep a verified backup of any earlier data.

[0.12 source](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12) and historical downloads remain available. Keep a verified backup, test on a separate copy and preserve post-cutover changes before rollback. See the [upgrade guide](UPGRADE.md).

**Optional native DSH plugin.** Isolated checks passed on DSH 0.2.2-rc.5 with Node 24.18.0 and 0.3.0-rc.5 with Node 24.22.3. For an isolated trial, explicitly select `@furongjun1999/dsh-memory@1.0.10` from the [next channel](INSTALL.md#dsh-npm). At publication, npm `latest` stays on 0.12.1. The plugin starts disabled and requires a separate Python environment with MCP dependencies. Preserve the existing profile, plugin and data. The legacy commands and sidebar are not included.

Send code contributions to [the engineering repository](https://github.com/FuRongJun-1999/dsh-lingshu-memory). Never post message content, personal data, tokens or private logs.

**Upgrading from dev12 or earlier.** Preserve the full directory and original program. Use the workbench for corrections. Direct file edits trigger integrity errors. Follow the [upgrade guide](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MARKDOWN_ORIGINALS.md) on an offline copy of an existing 1.0 workspace. Check the copy before switching. Keep any new writes separate if you roll back.

The [index tests](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MANAGED_SEARCH.md) and [file storage comparison](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MARKDOWN_ORIGINALS.md#同机对照) used 10,000 and 100,000 synthetic records. With the same search algorithm on Windows, median lookup time for an early receipt among 100,000 records rose from 5.13 to 5.22 ms. A 20-result query rose from 3.58 to 5.59 ms. Check allocated disk space on a small sample before migrating many short files.

**Continuing with the native DSH plugin** · [Resume a DSH conversation](INSTALL.md#history) in a new window. Owners can enable imports for named sources. Once connected, the diary keeps original passages and their occurrences, retrieves them on demand and marks them as unverified references. The [unified workbench](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MANAGED_MEMORY.md) starts in read-only mode. Personal entries stay outside DSH search.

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
