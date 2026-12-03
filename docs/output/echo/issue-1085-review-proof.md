# echo 页：复核凭据与显式验证上下文

版本锚: 理论=review-proof-fail-closed-v1，架构=0.11.3，本投影=issue-1085-local-patch

## 1 解决什么问题
避免把可用通道误当复核凭据；让验证者可选读取反思结论。

## 2 凭什么可信
review_evidence 三源闸 fail-closed；test_ccgc 91/0。

## 3 怎么用一次
调用 cg op=ccg action=review，role=verify 并显式传 reflect_rows。

---
真源: README.md
