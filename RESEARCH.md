# 旧版研究与版本定位

[返回门户](README.md) · [升级步骤](UPGRADE.md)

## 0.12 系列

原工程继续保留在 [main](https://github.com/FuRongJun-1999/dsh-memory/tree/main)。[legacy/0.12](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12) 记录门户分离时的旧源码，引用研究结果时请固定[完整提交](https://github.com/FuRongJun-1999/dsh-memory/tree/b0e07d30ff0bab3eef1e6ab527003f09348d2e10)。历史 [标签](https://github.com/FuRongJun-1999/dsh-memory/tags)、[发布附件](https://github.com/FuRongJun-1999/dsh-memory/releases)与议题继续保留。分支快照与版本标签分别引用，不能互换。

| 要研究的内容 | 固定入口 |
| --- | --- |
| 旧记忆的编目与检索 | [md_cg](https://github.com/FuRongJun-1999/dsh-memory/tree/b0e07d30ff0bab3eef1e6ab527003f09348d2e10/md_cg) |
| 协作、工作流与并行试验 | [hive](https://github.com/FuRongJun-1999/dsh-memory/tree/b0e07d30ff0bab3eef1e6ab527003f09348d2e10/hive) · [swarm](https://github.com/FuRongJun-1999/dsh-memory/tree/b0e07d30ff0bab3eef1e6ab527003f09348d2e10/swarm) |
| 旧工程的其他实现和试验 | [Rust](https://github.com/FuRongJun-1999/dsh-memory/tree/b0e07d30ff0bab3eef1e6ab527003f09348d2e10/rust) · [实验](https://github.com/FuRongJun-1999/dsh-memory/tree/b0e07d30ff0bab3eef1e6ab527003f09348d2e10/experiments) |
| 旧接入方法和设计记录 | [文档](https://github.com/FuRongJun-1999/dsh-memory/tree/b0e07d30ff0bab3eef1e6ab527003f09348d2e10/docs) · [DSH](https://github.com/FuRongJun-1999/dsh-memory/tree/b0e07d30ff0bab3eef1e6ab527003f09348d2e10/dsh) |

只需门户时，可用 `git clone --depth 1 --single-branch --branch portal https://github.com/FuRongJun-1999/dsh-memory.git`。完整克隆依然会取回其他分支的历史。已有旧工作目录请继续在原分支维护，不要尝试把门户合入旧源码。

## 1.0 的旧影子库

[冻结工程快照](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/823efd2bd1783814469f0f223b1eb9eb9862acc8)保留旧影子库、专属实验和原测试。复验请在独立的完整 1.0 工程克隆中运行 `python -I -X utf8 -B scripts/verify_shadow_archive.py`，参阅[工程说明](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/8bff18b1569c6d140838b8544bf329b94f2889e4)。当前产品已移除旧服务，离线摘录需单独核对。历史实验结果仅适用于当时的条件。

旧手册中提及的 `test_single_journal.py` 等影子库专属用例在冻结快照中执行。当前入口的迁入验收另见[工程回归](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/tests/test_product_boundary.py)。两组读数分开报告。
