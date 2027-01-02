<h1 align="center">灵枢记忆 · LINGSHU</h1>

<p align="center"><strong>留住你们聊过的事，也留住她是谁。</strong></p>

灵枢是面向 AI 助手的**通用 MCP 记忆服务**。记忆保存在你的电脑上，随时可以查回原话、来源和修改记录。

**[下载 1.1.4 试用版 · Windows x64](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu-1.1.4-windows-x64.zip)**　[四步图解](V4_TRIAL.md#under-review) · [旧版更新](V4_TRIAL.md#preview-upgrade) · [发布说明与校验值](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.1.4) · [English](README.en.md)

1. 右键压缩包选 **全部提取**，打开新文件夹，双击 **灵枢.exe → 开始使用**。只看示例可选 **进入练习**。
2. **已有日常助手，想保持原样？** 请用[人格管理 → 创建新人格 → 打开新聊天](V4_TRIAL.md#personas)。空白助手可直接点 **连接 DSH** 或 **连接 Codex**。看到 **已设置** 后彻底退出再重开助手。无需安装插件、Python 或填写参数。
3. 在新聊天说「只检查灵枢工具和当前记忆权限」。默认 **人类批准**。再试着让助手记一条虚构的约定，在 **待我批准** 核对后点卡片下方的批准按钮。

**联系人会从记忆中自动整理。** 试试「请记住，张伟是我的大学同学，他喜欢摄影」。批准原话后，打开 **联系人** 查看张伟和原件。点 **打开关系网** 查看有依据的关系。同名难以判断时先保留线索。[查看示例](V4_TRIAL.md#人物与经验)

**想让助手主动想起以前的约定？** DSH 接入后已启用。Codex 可再点 **允许自动联想**。相关原文可能被送到你在用的在线助手。[怎样用、怎样停](V4_TRIAL.md#association)

**一个人格，一份私有库。** 同一个聊天可以从开发换到审阅，也可以请助手换个角度。写错的申请在原卡更正，只批准最终版一次。想分开试用，请在[人格管理](V4_TRIAL.md#personas)创建新人格、打开新聊天。换解压目录仍会打开原默认库。

**换电脑前先选用途。** 打开 **人格管理 → 备份与恢复 → 导出加密备份**。想在原机继续用，选 **带到另一台电脑**。准备正式交接，选 **迁移并保留原库**。把备份和配套恢复文件分开保管。新机先核验再启用。[换机、试恢复和独立继承](BACKUP_PREVIEW.md)

**断线后不用再写一遍。** 先让助手查刚才的结果。要查人物分工、同名事项或活动变更，请看[用几句话核对新版](TRIAL_FIXES.md)。暂停记忆时，已确认的人格仍然生效。只有你能只读查看资料，备份和恢复也须等到恢复记忆后再做。

已有记忆请保留原程序和备份。旧插件用户先看[原有入口](INSTALL.md#which-memory)。本次发布 GitHub 试用包，npm 未更新。[工程构建 93d86cd](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/93d86cd563292b84f7e8dd989313e1658f4ff635) · [逐项实测](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_J_CHECKS.md#release-114) · [反馈时怎么看版本](V4_TRIAL.md#feedback-build)

## 继续使用 1.0.10

**目前只实测了 DSH 和 Codex**，两者都可一键接入。使用其他助手时，请看[通用 MCP 接入](MCP.md)。

**[下载灵枢 1.0.10 · Windows x64 便携包](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu-1.0.10-windows-x64.zip)**　[四步图解](V4_TRIAL.md#第一次使用) · [核对下载](INSTALL.md#先确认包的用途) · [从 1.0.9 升级或退回](V4_TRIAL.md#升级和退回)

右键选 **全部提取**，打开 **灵枢.exe**，点 **开始使用 → 连接 DSH** 或 **连接 Codex**。彻底退出助手，再按原方式打开，新建聊天检查灵枢工具。无需安装插件、Python 或填写参数。有多套 DSH 时选平时打开的那套。[看按钮位置和修复方法](V4_TRIAL.md#dsh-quick-start)。

以前用过旧版？[按用途找回原入口](INSTALL.md#which-memory) · [核对旧任务和待批准内容](UPGRADE.md#old-tasks)

启动窗口仍显示「单人格试用版」。1.0.10 沿用通过人工接入复测的 pack-3，包内「先读我」保留打包时的文字。[核对发布说明](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.10)。

<p align="center">
  <a href="https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.10"><img src="https://badgen.net/badge/Lingshu/v1.0.10/107767" height="20" alt="Lingshu 1.0.10" title="Lingshu 1.0.10"></a>
  <a href="https://www.npmjs.com/package/@furongjun1999/dsh-memory"><img src="https://badgen.net/npm/dt/@furongjun1999/dsh-memory?label=npm%20downloads&amp;color=4E9BF1" height="20" alt="npm 累计下载量，含所有版本" title="npm 累计下载量，含所有版本"></a>
  <a href="INSTALL.md#dsh-npm"><img src="images/dsh-verified.svg" height="20" alt="灵枢 1.0.10 在 DSH 0.2.2-rc.5 和 0.3.0-rc.5 通过隔离验证" title="灵枢 1.0.10 在 DSH 0.2.2-rc.5 和 0.3.0-rc.5 通过隔离验证"></a>
  <br>
  <a href="https://awesome-dsh-plugin.com/"><img src="https://awesome-dsh-plugin.com/badge.svg" height="20" alt="Awesome DSH Plugin" title="Awesome DSH Plugin"></a>
  <a href="V4_TRIAL.md#第一次使用"><img src="https://badgen.net/badge/Protocol/MCP/406097" height="20" alt="Protocol MCP" title="Protocol MCP"></a>
  <a href="INSTALL.md"><img src="https://badgen.net/badge/Python/3.11%2B/406097" height="20" alt="Python 3.11+" title="Python 3.11+"></a>
  <a href="https://www.npmjs.com/package/@furongjun1999/dsh-memory/v/1.0.10"><img src="https://badgen.net/badge/Node/%3E%3D24.9.0/397850" height="20" alt="DSH 0.2 的 Node 最低版本为 24.9.0，0.3 请看安装说明" title="DSH 0.2 的 Node 最低版本为 24.9.0，0.3 请看安装说明"></a>
  <a href="LICENSE"><img src="https://badgen.net/badge/License/MIT/af7014" height="20" alt="License MIT" title="License MIT"></a>
</p>

<p align="center">
  <a href="https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.10">下载 1.0.10</a> ·
  <a href="#新手推荐配置">推荐配置</a> ·
  <a href="MCP.md">接入 MCP</a> ·
  <a href="STARTER_SKILLS.md">新手技能包</a> ·
  <a href="FIRST_MEMORY.md">1.0.9 图解</a> ·
  <a href="#两份答卷">实测</a> ·
  <a href="UPGRADE.md">升级</a> ·
  <a href="README.en.md">English</a>
</p>

## 换个聊天窗口，还能接着聊

<a href="https://github.com/FuRongJun-1999/dsh-memory/blob/612d20edf2feaa26648b316ca31af8a639b527c2/docs/images/lingshu-moonlight-covenant-poster.png"><img align="right" src="images/moonlight.jpg" width="178" alt="旧版纪念海报《月下契约》"></a>

昨晚你跟她说，「我累的时候，想先有人听我说完。」

今天开了个新窗口。她很热心，一口气给了你五条建议。你看了半天，还是得从头解释。

**灵枢让你挑出想留下的那句话，存在自己的电脑上。** 下次聊天，接好灵枢的 AI 可以回头找原话。你也能打开它看一眼，知道她记住了什么。

后来你又补了一句，「可要是我问你怎么办，就直接给我建议吧。」

这两句话都值得留下。只记住第一句，她可能在你最需要帮忙时一声不吭。只记住第二句，她又会忘了，有时候你只是想说说话。

**信任从一句「你还记得我是怎么说的吗？」开始。** 她的名字、你们习惯的称呼、想一直保留的约定，都可以写下来。你能翻出原文，看到这句话是谁说的、什么时候说的，后来又有了哪些变化。

<br clear="right">

**一个实例，一个 AI 人格**　连接到同一实例的助手共用这个人格的记忆和权限。会话独立，按工作找回内容。要给另一个人格单独保存记忆时，再启动另一实例。

**已有 DSH 原生插件**　[指定旧会话接续与自动日记](INSTALL.md#history)及[旧版统一工作台](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MANAGED_MEMORY.md)的原有流程仍保留。新连接不会自动导入旧对话。

<a id="新手推荐配置"></a>

## 新手先试这几步

**第一次使用，让助手记住一条虚构约定，再开一个新聊天找回来。**

| 想做什么 | 点哪里 | 怎样验收 |
| --- | --- | --- |
| 连接常用助手 | [开始使用，点连接 DSH 或连接 Codex](V4_TRIAL.md#under-review) | 完整重开助手，在新聊天里查到灵枢工具和默认权限「人类批准」 |
| 让 AI 记住一件事 | 说出约定，在工作台的「待我批准」核对原文再点「批准」 | 新建聊天，只提工作和问题，检查能否查回 |
| 第一次用 AI 编程 | 给练习项目加[工作规范和设计者视角](STARTER_SKILLS.md)，先试一次只读委托 | 能指出误改风险，还能说清哪些情况没验证 |

日常写入默认需你批准，也可点 **完全访问**。切换不会自动批准以前的待办。[查看谁能读取不同范围的记忆](V4_TRIAL.md#批准核实和纠错)。外部模型可能看到交给它的材料。旧版的[只读服务与候选箱](MCP.md)和[受管账户插件](INSTALL.md#dsh-npm)有单独的接入说明。

## 第一次让 AI 写代码，推荐这两个技能

你说「读书会从三点改到四点，帮我修一下提醒」。要是 AI 把所有三点都替换掉，连看牙的时间也跟着变了。

- **[工作规范](starter/lingshu-work-rules/SKILL.md)** 是新手的安全护栏。[完整七条工作纪律](starter/lingshu-work-rules/references/work-discipline-v1.1.json)包括中文思考、删除前确认、Python 执行、访谈澄清、理论先行、结论复用和信任优先。
- **[设计者视角](starter/lingshu-designer-perspective/SKILL.md)** 让 AI 先反思，再验证。只改读书会，怎么证明没动到别的约定？拿同一时间的牙医预约一试，就能发现问题。

**[打开新手技能包，跟着做一次只读练习](STARTER_SKILLS.md)** · 两份中文指引，复制就能试。文末附旧版完整资料。

## 先记一件小事

[下载 1.1.4 Windows 试用版](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu-1.1.4-windows-x64.zip) · [核对下载文件](INSTALL.md) · [跟着图解使用 DSH 或 Codex](V4_TRIAL.md#under-review)

> 这是读书会的工作。请记住，雨天见面时在一楼大厅等。
>
> 批准后新开一个聊天，问「继续读书会的工作。下雨时在哪里见面？」

能查回「一楼大厅」就完成了第一次跨聊天找回。只看到助手口头答应时，请核对工具有没有实际调用、内容是否还在「待我批准」。旧版个人工作台的记录与订正请看[1.0.9 图解教程](FIRST_MEMORY.md)。

两件不同的工作请用容易区分的名字。正式版 1.0.10 可能把同名工作接在一起。[同名分开、点选续接与停用会话](V4_TRIAL.md#under-review)可在 1.1.4 试用包中体验。

**按场次查活动**　同一活动的「第二场」和「第2场」可以相互匹配。请用原来的活动名，核对原件，尤其是改期、取消或同时提到几场的时候。

**1.1.4 试用反馈**　请在[门户问题区](https://github.com/FuRongJun-1999/dsh-memory/issues)写明系统、助手版本、关于灵枢里的构建号、点过哪些按钮、预期和实际发生的情况。请用虚构资料复现，别上传记忆、灵魂文件、路径、凭据或带登录链接的截图。[双端实测与边界](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_J_CHECKS.md#release-114)

**1.1.4** 的申请写错时，请[在原聊天更正内容和存放位置](V4_TRIAL.md#批准核实和纠错)。想查联系人、经历和关系请看[人物与经验](V4_TRIAL.md#人物与经验)。[1.0.10 的操作说明](V4_TRIAL.md#第一次使用)仍然保留。

| 你想找什么 | 从哪里开始 | 试着问一句 |
| --- | --- | --- |
| 一段经历 | [日记](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/PERSON_LIFE.md) | 上次读书会，大家最后在哪儿碰的头？ |
| 一种做法 | [图书馆](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/EVIDENCE_SKILL.md) | 上次盘点怎样排除了重复报数？ |
| 一个人和他的约定 | [联系人](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/CONTACT_NETWORK.md) | 谁答应复核周报？他和这件事还有什么关系？ |

**同一件事，有时要拉开三个抽屉。** 看看练习库里的「周报交接」。日记里有对方的回复，联系人里有人答应复核，图书馆里有验收方法。顺着线点开右边的卡片，看看「已读」能不能算「验收通过」。

[![工作台实拍。点选周报交接，日记、图书馆和联系人连到同一事项，右侧列出六条原件](images/atlas.png)](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MEMORY_ATLAS.md)

## 两份答卷

一个问题是，隔了好些天再问，还能不能答对？另一个问题是，相关对话已经摆在眼前，能不能把几段话合在一起，分清谁做了什么、先后顺序和数量？

以下是**公开题库上的本地研发记录**。两次实验的模型、材料和判分方式不同。题目参与过开发，分数不代表官方排名或下载后默认配置的准确率。

### 中文 · 隔了很久，还记得那句话吗？

![Ornn8 中文 714 题。首测 691 题通过，96.78%。同题复测 690 题通过，96.64%。图中按当天、第 3、15、45 天分组](images/chinese-714.svg)

[Ornn8 中文旧卷](https://github.com/Ornn8/chat-memory-benchmark/tree/0d8cde311a0d095f1e2122241294e6ac90b763e9/datasets/natural-timegrid-20261101-v2)按模拟对话里的时间追问。第 45 天的 167 题里，首测通过 **159** 题，复测通过 **160** 题。只在明确提问时查证，每题连同提示最多 3,200 字符。

同一套材料交给 DeepSeek Flash 重新作答、判分，两轮有 **685 题都通过，18 题都没通过，11 题结果不同**。首轮还出现过一次不恰当披露合成人物私事的情况。记得一件事，和此刻适不适合说出来，需要分开判断。

### 英文 · 给出相关对话，能把事情说清吗？

![LongMemEval Oracle，题库已给出目标会话。500 题答对 483 题，准确率 96.6%。六类题中跨会话整合答对 125/133](images/longmemeval-oracle.svg)

[LongMemEval Oracle](https://github.com/xiaowu0162/LongMemEval/tree/9e0b455f4ef0e2ab8f2e582289761153549043fc) **已由题库给出目标会话**。灵枢从中选材，GPT-6.1 Terra 在最多 5,000 token 的输入里作答，另开会话判分。此处没有测量从全部历史中找出目标会话的能力。

答对 **483/500**。再加一条要求，题库标记的原话必须全部送到模型眼前，同题达成两项的有 **462/500（92.4%）**。有 17 题原话齐全仍答错，另有 21 题没有逐句标注，无法计为原话齐全。改进方案时用过 33 道旧错题。

[查看测量条件与复核方法](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/RELEASE_NOTES_1.0.6.md#怎样读中英文成绩) · [复算中文分项](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/scripts/replay_trial.py)

<details>
<summary>另看中文 Ornn8 2.2 的自然对话与成本计分</summary>

| 2.2 sealed1 历史方案 | 总分，按运行顺序列出 | 首轮自然对话原始分 | 首轮主动召回率 |
| --- | ---: | ---: | ---: |
| 优化材料顺序，自然对话上限 16,000 字符 | **60.566516** | **59.69** | **178/476（37.39%）** |
| 宽松联想 | **61.945503**、61.018496、61.871965 | 56.29 | 154/476（32.35%） |
| 标准联想 | 60.654745、61.132224、60.955250 | 54.15 | 145/476（30.46%） |
| 逐条核验联想 | 58.699147、59.327478、60.379318 | 50.16 | 99/476（20.80%） |
| 早期对照 | 52.803542 | 55.14 | 143/476（30.04%） |

每轮包含短对话 1,107 题、长对话 1,077 题、自然对话 536 个探针共 990 轮。总分对三项计入成本后按 25%、25%、50% 加权。主动召回率只看需要回忆的 476 轮，要求提到目标记忆且回应当下问题。宽松联想首轮总分最高，优化材料顺序版在自然对话中想起目标记忆的次数更多。

可查阅[计分分项](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/scripts/replay_trial.py)和[材料复核与重新答题方法](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/RELEASE_NOTES_1.0.6.dev11.md#测评与复核)。离线复算不调用模型，重新答题和判分会产生费用。

</details>

## 选一种用法

| 我想…… | 下一步 |
| --- | --- |
| 在自己的电脑上用 | [安装与校验](INSTALL.md) · Windows x64 便携包，或 [1.1.4 试用版的 Python 3.11+ 安装包](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu_memory-1.1.4-py3-none-any.whl) |
| 让其他助手接入 | [标准 MCP 与高级选项](V4_TRIAL.md#连接断开与排查) · [原有只读入口](MCP.md) |
| 继续用原有经验候选箱 | [MCP 候选箱](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MCP_HOSTS.md) · 助手先查原件、提候选，你在本机看过差异并确认后才进图书馆。使用 Python 包并单独启用 |
| 让 Codex 续接项目 | [点「连接 Codex」](V4_TRIAL.md#under-review) · [保留 1.0.9 按事项只读接入](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/CODEX_STUDIO.md) |
| 给 DSH 接入记忆 | [点「连接 DSH」](V4_TRIAL.md#under-review) · 原生插件维护者另看[独立环境自检](INSTALL.md#dsh-npm)。`@furongjun1999/dsh-memory@1.0.10` 使用 `next`，`latest` 保留在 0.12.1 |
| 已经有旧记忆 | [先备份，在副本上升级](UPGRADE.md) · [0.12 旧版手册](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12) · [历史研究](RESEARCH.md) |

**记忆放在哪里？** 原文和订正保存在本机 Markdown 文件中。SQLite 管理索引、版本和回执。请通过工作台修订，直接改原件会触发完整性检查。停写后请备份整个目录。

**谁能看到？** 程序未签名，记忆以明文保存在本机。能读工作库、本机备份或恢复前副本的人也能看到内容。要把备份带走，请选 **导出加密备份**。接入在线助手后，调阅的材料可能随请求发送给模型。DSH 原生插件的历史导入默认关闭，需持有人另行授权。

<details>
<summary>开发、性能与版本出处</summary>

[受管索引](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MANAGED_SEARCH.md)和[独立原件](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MARKDOWN_ORIGINALS.md#同机对照)先后用 1 万和 10 万条合成记忆实测。固定索引算法后，Windows 10 万条查单号的中位耗时由 5.13 增至 5.22 毫秒，取 20 条由 3.58 增至 5.59 毫秒。大量短文件会占用更多磁盘空间，迁移前请先用一小批估算。

这里是[官方门户](https://github.com/FuRongJun-1999/dsh-memory)，负责教程、下载和反馈。1.1.4 的程序源码请取[发布附件中的源码包](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu_memory-1.1.4.tar.gz)或[工程构建提交](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/93d86cd563292b84f7e8dd989313e1658f4ff635)。[1.0.10 原附件](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.10)仍可下载。GitHub 自动生成的 Source code 只包含门户文件。

[工程主线](https://github.com/FuRongJun-1999/dsh-lingshu-memory) · [开发分工](CONTRIBUTING.md) · [练习内置技能](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/EVIDENCE_SKILL.md)

</details>

[反馈使用问题](https://github.com/FuRongJun-1999/dsh-memory/issues) · 请用虚构例子说明卡在哪一步，别贴真实聊天、密钥或完整配置。
