# 灵枢记忆 LINGSHU · 官方门户

**为 AI Agent 提供可追溯、可复核的本地长期记忆，建立可信的自我。** 在日记里看经历，在图书馆里整理知识与技能，在联系人里查人物和约定。从一张图找回一件事，核对原文、来源与版本。

[下载 1.0.6 本机版](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.6)　·　[安装与校验](INSTALL.md)　·　[旧用户升级](UPGRADE.md)　·　[反馈问题](https://github.com/FuRongJun-1999/dsh-memory/issues)　·　[English](README.en.md)

| 你想做什么 | 从这里开始 |
| --- | --- |
| 在 Windows 上体验画布 | [下载便携版](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.6/lingshu-1.0.6-windows-x64.zip)，核对摘要、解压，先试练习库 |
| Python、Codex 或 DSH 接入 | [下载 Python 包](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.6/lingshu_memory-1.0.6-py3-none-any.whl)，按[安装说明](INSTALL.md)选入口 |
| 通过 npm 试接 DSH | [安装 1.0.6 插件](INSTALL.md#dsh-npm) · 选 `next` 或精确版本，在独立环境核验。首次发布保留 `latest` 为 0.12.1 |
| 继续使用 0.12.x | [查看旧版源码与使用说明](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12) · [查阅旧版研究](RESEARCH.md) |
| 参与开发 | [1.0 工程仓库](https://github.com/FuRongJun-1999/dsh-lingshu-memory) · [开发与反馈分工](CONTRIBUTING.md) |

> **单人本机使用，资料明文保存，安装包未签名。** 安装不会自动接管旧库、签发权限或切换 DSH。请在独立空目录试用。GitHub 自动生成的 Source code 下载只包含门户文件，程序源码见[对应工程提交](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/198f41360990bdced69743f642f21a92891c2af7)。

![灵枢个人工作台中的虚构练习资料，三个部件关联到事项和原文](https://raw.githubusercontent.com/FuRongJun-1999/dsh-lingshu-memory/198f41360990bdced69743f642f21a92891c2af7/docs/memory-atlas.png)

## 先试三件小事

1. 打开[记忆全景](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/MEMORY_ATLAS.md)，选「周报交接」，看同一事项来自哪些记录。
2. 打开一条结论，核对它引用的原文，再看修改前的版本。只有来源线索的内容仍要单独复核。
3. 需要管理不同身份时，先看[本机授权台](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/LOCAL_ACCESS.md)。个人工作台与受管账户使用独立目录。

## 怎样核对一条记忆

比如，助手记得「周四交付」，你想知道这是谁说的、后来有没有改期。可以先查原话，再按版本查看订正和复核依据。受管账户把能否查阅与能否当作已核准依据分开。获准迁入的旧记录默认标为「未验证」，只有核准过的当前版本才有资格参加自动调阅。

**1.0.6 的原文在哪里？** 个人库与受管账户分开存放。每份原文和订正都写成独立的 **Markdown 文件**，SQLite 管理版本、索引和回执。个人库另有 `journal.json` 发布清单。请通过工作台订正，直接编辑原件会触发完整性检查。请按明文保护整个目录，包含数据库和索引。

**从旧版升级**　使用 dev12 或更早 1.0 版本时，先停写并完整备份，再在独立副本上按[升级说明](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/MARKDOWN_ORIGINALS.md)预演、转存和复验。0.12.x 的 Markdown 原件另走[受管旧件迁入](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/MANAGED_IMPORT.md)，不向旧程序交回已转换的目录。

**让下一个接手人也会核对。** 试试 `lingshu1 skill find "盘点时累计和新增该如何对账"`。灵枢能取回方法与依据，用 [evidence-v1](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/EVIDENCE_SKILL.md) 对照时间、动作主体、单位和结果类型。遇到重复实绩只算一次，遇到冲突则保留出处并暂缓。自由叙述仍可能需要人或宿主整理成可核对的字段。

[受管索引](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/MANAGED_SEARCH.md)和[独立原件](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/MARKDOWN_ORIGINALS.md#同机对照)先后用 1 万和 10 万条合成记忆实测。固定索引算法后，Windows 10 万条查单号的中位耗时由 5.13 增至 5.22 毫秒，取 20 条由 3.58 增至 5.59 毫秒。大量短文件会占用更多磁盘空间，迁移前请先用一小批估算。

## 中英文历史测评

[测量方法和边界](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/RELEASE_NOTES_1.0.6.md#怎样读中英文成绩)　以下均是研发期间的公开题库本地记录。没有用本机版默认设置重答全卷。

| 英文 LongMemEval | 答对 / 全卷 | 适用范围 |
| --- | ---: | --- |
| S 全历史 · GPT-6 Luna | **281/500（56.2%）** | 从完整历史中召回，3,200 字符。标记原话齐全 283/479 |
| Oracle · GPT-6.1 Terra | **483/500（96.6%）** | 题库提供目标会话，5,000 token。原话齐全且答对 462/500（92.4%） |

两卷各有 21 题无逐句标注。Oracle 用过 33 道旧错题改进方案。历史范围、预算与模型不同，不能从两个分数的差值推断某项功能的单独效果。

### 中文对话与查证

以下是 [Ornn8 公开合成题库](https://github.com/Ornn8/chat-memory-benchmark)的本地全卷记录。题目已用于研发，成绩仅描述当时的配置，未作官方盲测排名。当前源码和下载包的默认配置仍需独立复测。

| 2.2 sealed1 历史方案 | 总分，按运行顺序列出 | 首轮自然对话原始分 | 首轮主动召回率 |
| --- | ---: | ---: | ---: |
| 优化材料顺序，自然对话上限 16,000 字符 | **60.566516** | **59.69** | **178/476（37.39%）** |
| 宽松联想 | **61.945503**、61.018496、61.871965 | 56.29 | 154/476（32.35%） |
| 标准联想 | 60.654745、61.132224、60.955250 | 54.15 | 145/476（30.46%） |
| 逐条核验联想 | 58.699147、59.327478、60.379318 | 50.16 | 99/476（20.80%） |
| 早期对照 | 52.803542 | 55.14 | 143/476（30.04%） |

每轮包含短对话 1,107 题、长对话 1,077 题、自然对话 536 个探针共 990 轮。总分对三项计入成本后按 25%、25%、50% 加权。主动召回率只看需要回忆的 476 轮，要求提到目标记忆且回应当下问题。宽松联想首轮总分最高，优化材料顺序版在自然对话中想起目标记忆的次数更多。

**旧版 714 题显式查证**　每题连同提示最多 3,200 字符。首轮通过 **691/714（96.78%）**，复测 **690/714（96.64%）**，两轮错题有 18 道重合。首轮出现一次不当披露合成人物私事。旧卷通过率与 2.2 总分不能直接比较。

可查阅[计分分项](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/scripts/replay_trial.py)和[材料复核与重新答题方法](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/RELEASE_NOTES_1.0.6.dev11.md#测评与复核)。离线复算不调用模型，重新答题和判分会产生费用。

## 为什么有两个仓库

这里是灵枢记忆的官方门户，提供版本下载、升级指南、问题反馈和历史入口。原有 Star、议题、标签和下载仍在这里。1.0 的代码、测试与开发 PR 集中在 [dsh-lingshu-memory](https://github.com/FuRongJun-1999/dsh-lingshu-memory)。[旧版源码](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12)保留在 `legacy/0.12`，默认分支 `portal` 只维护用户入口。旧用户无需更换本地分支。
