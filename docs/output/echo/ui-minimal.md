# echo 页：极简前端增量包（ui/minimal）

版本锚: 理论=v1.1，架构=v0.9.14，本投影=issue998-ui-locale-integrity

## 1 解决什么问题

UI 支持中、英、俄；文档仅中英。

## 2 凭什么可信

判据：`test_ui_wiring_in_repo.py:87` B1h 变异使 stale hash 检查转红；locale 测试验证 zh/ru。

## 3 怎么用一次

构建重算 payload hash；npm run gate 复核。

---
真源: docs/UI_极简前端.md
