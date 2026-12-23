# 灵枢记忆 LINGSHU · 官方门户

**为 AI Agent 提供可追溯、可复核的本地长期记忆，建立可信的自我。** 在日记里看经历，在图书馆里整理知识与技能，在联系人里查人物和约定。从一张图找回一件事，核对原文、来源与版本。

[下载 1.0.6.dev12 预发布版](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.6.dev12)　·　[安装与校验](INSTALL.md)　·　[旧用户升级](UPGRADE.md)　·　[反馈问题](https://github.com/FuRongJun-1999/dsh-memory/issues)　·　[English](README.en.md)

| 你想做什么 | 从这里开始 |
| --- | --- |
| 在 Windows 上体验画布 | [下载便携版](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.6.dev12/lingshu-1.0.6.dev12-windows-x64.zip)，核对摘要、解压，先试练习库 |
| Python、Codex 或 DSH 接入 | [下载 Python 包](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.6.dev12/lingshu_memory-1.0.6.dev12-py3-none-any.whl)，按[安装说明](INSTALL.md)选入口 |
| 继续使用 0.12.x | [查看旧版源码与使用说明](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12) · [查阅旧版研究](RESEARCH.md) |
| 参与开发 | [1.0 工程仓库](https://github.com/FuRongJun-1999/dsh-lingshu-memory) · [开发与反馈分工](CONTRIBUTING.md) |

> **当前为本机明文试测版，安装包未签名。** 安装不会自动接管旧库、签发权限或切换 DSH。请在独立空目录试用。GitHub 自动生成的 Source code 下载只包含门户文件，程序源码见[对应工程提交](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/8bff18b1569c6d140838b8544bf329b94f2889e4)。

![灵枢个人工作台中的虚构练习资料，三个部件关联到事项和原文](https://raw.githubusercontent.com/FuRongJun-1999/dsh-lingshu-memory/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/memory-atlas.png)

## 先试三件小事

1. 打开[记忆全景](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/MEMORY_ATLAS.md)，选「周报交接」，看同一事项来自哪些记录。
2. 打开一条结论，核对它引用的原文，再看修改前的版本。只有来源线索的内容仍要单独复核。
3. 需要管理不同身份时，先看[本机授权台](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/LOCAL_ACCESS.md)。个人工作台与受管账户使用独立目录。

## 怎样核对一条记忆

比如，助手记得「周四交付」，你想知道这是谁说的、后来有没有改期。可以先查原话，再按版本查看订正和复核依据。受管账户把能否查阅与能否当作已核准依据分开。获准迁入的旧记录默认标为「未验证」，只有核准过的当前版本才有资格参加自动调阅。

**当前下载版 dev12**　0.12.x 的 Markdown 原文可以用普通编辑器查看。dev12 的[受管迁入](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/MANAGED_IMPORT.md)会在 `managed.sqlite3` 中保留获准旧件的原始字节，方便按权限回查。个人画布另用 `journal.json`。请保留原始 Markdown 和独立备份。

**工程版 1.0.6.dev13**　个人库和受管库都恢复了独立的 **Markdown 原件**。在 `originals/` 里能找到原话和历次订正，SQLite 管理索引与版本。请通过工作台订正，直接编辑文件会触发完整性检查。已有 1.0 资料请按[升级说明](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b38031d3790db2ac377590fd7f60e1ff700a2a07/docs/MARKDOWN_ORIGINALS.md)在停写副本上预演和复验。此改动尚未进入上方下载包。

[受管索引](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/4f16bd57a6b574bac19a8c792fe9dc7e3f907b23/docs/MANAGED_SEARCH.md)和[独立原件](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b38031d3790db2ac377590fd7f60e1ff700a2a07/docs/MARKDOWN_ORIGINALS.md#同机对照)先后用 1 万和 10 万条合成记忆实测。固定索引算法后，Windows 10 万条查单号的中位耗时由 5.13 增至 5.22 毫秒，取 20 条由 3.58 增至 5.59 毫秒。大量短文件会占用更多磁盘空间，迁移前请先用一小批估算。

## 历史对话测评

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

可查阅[计分分项](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/4f16bd57a6b574bac19a8c792fe9dc7e3f907b23/scripts/replay_trial.py)和[材料复核与重新答题方法](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/RELEASE_NOTES_1.0.6.dev11.md#测评与复核)。离线复算不调用模型，重新答题和判分会产生费用。

## 为什么有两个仓库

这里是灵枢记忆的官方门户，提供试测下载、升级指南、问题反馈和历史入口。原有 Star、议题、标签和下载仍在这里。1.0 的代码、测试与开发 PR 集中在 [dsh-lingshu-memory](https://github.com/FuRongJun-1999/dsh-lingshu-memory)。[旧版源码](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12)保留在 `legacy/0.12`，默认分支 `portal` 只维护用户入口。旧用户无需更换本地分支。此版本不通过 npm 分发。
