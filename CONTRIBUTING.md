# 反馈与开发

**J0–J13 开工必读**　先读[工作任务树](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_J_TASKS.md)、[71 项产品决定](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_J_DECISIONS.md)、[实测记录](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_J_CHECKS.md)和[回归清单](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_J_REGRESSION.md)。核对两仓基线、发布成品、工作树和已有证据。工程根运行 `python -X utf8 -B scripts/v4_tasks.py`，从首个未通过项继续，交付前加 `--strict`。实施、验证、回填分开，受影响的前项重验。修改前和版本更新前按有效文档核对，冲突按缺陷修复。历史兼容只验 0.12.1。每项用隔离 DSH、Codex 和虚构资料串行实测，禁用本地模型及 GPU，不并行压测。没有实测、有退化或失败不勾选。J11.7 暂停仅人类查看。发布、日常配置和真实资料迁移分别授权。下方是历史记录。

**2027-01-02　1.1.3 交付核对**　先读[任务树](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/a54c54598ccd52796cf6cfbdaaafc9d7d0b7448a/docs/V4_B_TASKS.md)、[分项验收](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/a54c54598ccd52796cf6cfbdaaafc9d7d0b7448a/docs/V4_B_CHECKS.md)和[发布说明](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/a54c54598ccd52796cf6cfbdaaafc9d7d0b7448a/docs/RELEASE_NOTES_1.1.3.md)。按当前用户文档核对实际操作、版本、构建和文件校验值，遇到冲突按缺陷处理。历史兼容只验灵枢 0.12.1。两端隔离实测，禁用本机模型和 GPU，压测串行。门户只分发 GitHub Release，本轮未授权 npm。以下为历史记录，合并与发布权限不沿用。

**2027-01-01 备份保护开工必读**　先读[门户 #1210 任务树](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/cd6b2f048b937e55ce664f3dbfc79a440f3ffc9d/docs/V4_B_TASKS.md)与[逐项实测](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/cd6b2f048b937e55ce664f3dbfc79a440f3ffc9d/docs/V4_B_CHECKS.md)。核对两仓基线、文档、工作树和既有证据，工程根运行 `python -X utf8 -B scripts/v4_tasks.py`，从 B0–B6 首个未通过项续接。每项独立 DSH 和 Codex 串行实测，禁止本地模型、GPU 推理及向量计算，不并行压测。文档冲突按缺陷修复，历史兼容只测 0.12.1。实施、实测、回填分开。无证据或退化不得勾选。本轮只提交 PR，合并、发布另等确认。旧版 cg 插件暂缓。以下历史授权不沿用。

- 使用问题、安装和升级反馈请[在门户提问](https://github.com/FuRongJun-1999/dsh-memory/issues/new)。请先查找已有议题，保留原讨论。
- 请注明操作系统、程序版本、包类型、合成复现步骤、预期与实际结果。请勿粘贴个人记忆、账户编号、授权文件、临时网址、密钥、真实路径或完整配置。
- 如涉及敏感资料，请勿公开提交。请先使用仓库提供的私密报告渠道，或仅向维护者询问安全联系方式。
- 1.0 代码、测试和开发文档的 PR 请投向[工程主线](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/main/CONTRIBUTING.md)，关联门户议题时使用完整链接。门户的 PR 仅用于安装、升级、历史索引与用户文档，目标分支为 `portal`。
- 旧版问题请注明 0.12.x 的具体版本。保留旧源码供查阅，不把旧接口兼容或旧生产数据切换作为默认升级动作。
