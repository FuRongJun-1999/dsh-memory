# 灵枢门户开工必读

**2027-01-02 开工必读**　先读[十项修复任务树](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/2b6641f6c2d42bd26d4b3bafe094d0e1ccba452a/docs/V4_I_TASKS.md)和[双端逐项验收](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/2b6641f6c2d42bd26d4b3bafe094d0e1ccba452a/docs/V4_I_CHECKS.md)，再核对 1.1.3 发布记录。十项修复仍是候选，已发布的 1.1.3 不含这批修复。核对两仓、工作区和已有证据，工程根运行 `python -X utf8 -B scripts/v4_tasks.py --strict`，按有效文档从首个未通过项接续。保留备份和场次检索验收。实现、实测和记录分开，每项用隔离的 DSH 与 Codex 串行实测，禁用本地模型与 GPU 计算。旧版兼容只验 0.12.1。没有证据或有回退不得勾选。合并、发布按当次授权处理，下方是历史记录。

**2027-01-02　1.1.3 交付核对**　先读[任务树](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/a54c54598ccd52796cf6cfbdaaafc9d7d0b7448a/docs/V4_B_TASKS.md)、[分项验收](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/a54c54598ccd52796cf6cfbdaaafc9d7d0b7448a/docs/V4_B_CHECKS.md)和[发布说明](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/a54c54598ccd52796cf6cfbdaaafc9d7d0b7448a/docs/RELEASE_NOTES_1.1.3.md)。按当前用户文档核对实际操作、版本、构建和文件校验值，遇到冲突按缺陷处理。历史兼容只验灵枢 0.12.1。两端隔离实测，禁用本机模型和 GPU，压测串行。门户只分发 GitHub Release，本轮未授权 npm。以下为历史记录，合并与发布权限不沿用。

**2027-01-01 备份保护开工必读**　先读[门户 #1210 任务树](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/cd6b2f048b937e55ce664f3dbfc79a440f3ffc9d/docs/V4_B_TASKS.md)与[逐项实测](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/cd6b2f048b937e55ce664f3dbfc79a440f3ffc9d/docs/V4_B_CHECKS.md)。核对两仓基线、文档、工作树和既有证据，工程根运行 `python -X utf8 -B scripts/v4_tasks.py`，从 B0–B6 首个未通过项续接。每项独立 DSH 和 Codex 串行实测，禁止本地模型、GPU 推理及向量计算，不并行压测。文档冲突按缺陷修复，历史兼容只测 0.12.1。实施、实测、回填分开。无证据或退化不得勾选。本轮只提交 PR，合并、发布另等确认。旧版 cg 插件暂缓。以下历史授权不沿用。

**1.1.2 开工必读**　先读[文档纪律及 T0–T9 任务树](<https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/c95140296df8b2a1701c8dcf7cdfc46bbe692c0b/docs/V4_T_TASKS.md>)与[逐项实测](<https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/c95140296df8b2a1701c8dcf7cdfc46bbe692c0b/docs/V4_T_CHECKS.md>)。核对两仓基线、工作树、证据，工程仓运行 `python -X utf8 -B scripts/v4_tasks.py`，从首个空项续接。修改前、更新版本前分别按有效文档核对，代码冲突作为 Bug 修复，不得迁就错误实现修改文档。历史实现不构成要求，灵枢旧版只验 0.12.1。实施、实测和回填分开，无证据或退化不勾选。隔离 DSH 和 Codex、合成资料，禁用本机模型与 GPU 推理及向量计算，压测串行。保护日常助手和私有资料。下文为历史记录，旧授权不沿用。

**2026-12-31 · 1.1.1 开工必读**　先读[S0–S5 任务树](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8a2f9607fe602bd984cef87eb494d7a6717e634a/docs/V4_S_TASKS.md)及[逐项验收](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8a2f9607fe602bd984cef87eb494d7a6717e634a/docs/V4_S_CHECKS.md)。核对两仓默认分支、工作树及实测记录，在工程仓运行 `python -X utf8 -B scripts/v4_tasks.py`，按首个未通过项续接。每项用隔离 DSH、Codex 和合成数据串行复验。禁用本地模型及 GPU 推理和向量计算，不并行压测，不触碰日常配置。实现、验证、回填分开。缺证据、失败或退化不得勾选。两仓实测和检查通过再合并，发布门户 GitHub Release v1.1.1，不发 npm。以下旧记录仅供回溯。

**2026-12-30 · 两轮试用反馈**　先看[工程任务和实测记录](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/276cf9b933db283a7776d6d102289ddf17da830f/docs/V4_FEEDBACK.md)。在同级工程运行 `python -X utf8 -B scripts/v4_tasks.py`，从 D、B 第一处未完成项开始。核对公开版、试用包、旧插件和后续源码。已发包的构建要对照发布清单，勿把合并后的源码当成用户已安装的版本。本轮通过双端实测及双仓检查后合并，不发包。

**2026-12-30 自动联想**　先读[开工任务与逐项验收](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/5681a23fefeac7a0badb3a31d0cbf137a6b4f9d4/docs/V4_ASSOCIATION.md)，在工程仓运行 `python -X utf8 -B scripts/v4_tasks.py`。接续 C 首个空框，按新旧入口分别核实。隔离 DSH 和 Codex 串行实测，不用本地模型、GPU 或日常资料，不并行压测。本轮持有人授权两仓 PR 检查通过后合并，不发布。下方发布与草稿状态为历史记录。

**2026-12-30**　先看[人格管理与隔离任务树](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/5681a23fefeac7a0badb3a31d0cbf137a6b4f9d4/docs/V4_PERSONA_TASKS.md)和[逐项证据](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/5681a23fefeac7a0badb3a31d0cbf137a6b4f9d4/docs/V4_PERSONA_CHECKS.md)。本机在同级工程运行 `python -X utf8 -B scripts/v4_tasks.py`，从 M0–M9 首个空框接续。本轮余下验收由开发端独立完成，原 A03 失败仍保留，按 M8.9 盲测复核。全部通过后获准发布门户 GitHub Release 并回复关闭确已解决的相关问题。保留两份草稿，不合并、不发 npm、不动日常连接。P、R 作为既有功能基线，不替代新版 DSH 实测。

每次开工必须阅读同级工程 `../dsh-lingshu-memory/docs/` 下的 V4_ISSUE_TASKS.md、V4_PRODUCT_DECISIONS.md、V4_REGRESSION.md、V4_CHECKS.md 和本仓[贡献约定](CONTRIBUTING.md)。单独检出时查看[工程的 1.1.0 任务树](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/5681a23fefeac7a0badb3a31d0cbf137a6b4f9d4/docs/V4_ISSUE_TASKS.md)。先核对首个未完成项、两仓基线与实测。R0–R13 统一在工程仓库验收。每项使用隔离 DSH，禁止本机模型、GPU 和并行压测。候选只更新草稿 PR，不合并或发布。

核对正式发布件、候选版本和入口。未实测的功能不得写成正式版已支持。当前正式版的下载、历史说明和回退指引须保持可用。
