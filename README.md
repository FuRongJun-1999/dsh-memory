# 灵枢记忆 · 官方门户

**从一张图找回一件事，沿着来源核对它。** 在日记里看经历，在图书馆里整理知识与技能，在联系人里查人物和约定。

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

## 为什么有两个仓库

本仓库持续提供下载、升级路径、问题反馈和历史入口。原有 Star、议题、标签和下载仍在这里。1.0 的代码、测试与开发 PR 集中在 [dsh-lingshu-memory](https://github.com/FuRongJun-1999/dsh-lingshu-memory)。原 `main` 保留旧版代码，默认分支 `portal` 只维护用户入口。旧用户无需更换本地分支。此版本不通过 npm 分发。
