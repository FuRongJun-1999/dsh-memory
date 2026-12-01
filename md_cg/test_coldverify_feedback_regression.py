# -*- coding: utf-8 -*-
"""用户反馈回归：冷验证生产入口、入队资格与 changed 读数。"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from md_cg import coldverify, mcp_server, writepipe
from md_cg.mdcos import MdCGSecure
from md_cg.security import Principal


def _cg(root, admin=True):
    return MdCGSecure(root, principal=Principal(
        role="designer", clearance="private", can_write=True,
        can_admin=admin), autoflush=1)


def _body(tag):
    return "\n".join(["# 功能名：" + tag, "# 生效条件：测试", "# 子功能：无",
                        "# 执行：测试", "# 验证方式：本测试", "# 不适用条件：无", ""])


def main():
    root = tempfile.mkdtemp(prefix="coldverify_feedback_")
    try:
        cg = _cg(root, admin=True)
        q = coldverify.attach(cg)
        # 普通首次写入的节点是 unverified；after hook 不得生成冷验证流水。
        cg.add("unverified_node", _body("未验证写入"), layer="knowledge")
        writepipe._after_trust({"cg": cg, "nid": "unverified_node"}, {"committed": True})
        assert q.status()["queue_size"] == 0, q.status()

        # 已验证节点仍进入 reverify 队列，保留原有冷路径语义。
        cg.add("verified_node", _body("已验证写入"), layer="knowledge")
        cg.set_verification("verified_node", "verified", reason="fixture", actor="test")
        writepipe._after_trust({"cg": cg, "nid": "verified_node"}, {"committed": True})
        assert q.status()["queue_size"] == 1, q.status()

        # MCP 显式入口：新宿主对象可恢复持久化队列，管理员 dry-run 不启动线程。
        cg_fresh = _cg(root, admin=True)
        preview = mcp_server._cg_call(cg_fresh, {"op": "status", "action": "coldverify_drain",
                                                  "dry_run": True, "limit": 1})
        q_fresh = coldverify.get(cg_fresh)
        assert preview.get("ok") is True and len(preview.get("would_process") or []) == 1, preview
        assert q_fresh.status()["queue_size"] == 1 and not q_fresh.status()["worker_alive"], q_fresh.status()

        # 实际消费时 changed 只统计发生状态迁移的任务，不把 processed 当成 changed。
        q.clear()
        cg.add("expired_node", _body("过期节点"), layer="knowledge",
               valid_until="2020-01-01")
        cg.set_verification("expired_node", "verified", reason="fixture", actor="test")
        q.enqueue("expired_node", "reverify")
        drained = mcp_server._cg_call(cg, {"op": "status", "action": "coldverify_drain",
                                             "dry_run": False, "limit": 1})
        assert drained.get("ok") is True and drained.get("processed") == 1, drained
        assert drained.get("changed") == 1 and drained["results"][0].get("new_state") == "expired", drained

        # 非管理员拒绝，并不泄露队列或队首 node_id。
        cg_guest = _cg(root + "_guest", admin=False)
        q_guest = coldverify.attach(cg_guest)
        q_guest.enqueue("secret_node", "reverify")
        denied = mcp_server._cg_call(cg_guest, {"op": "status", "action": "coldverify_drain",
                                                 "dry_run": True, "limit": 1})
        raw = json.dumps(denied, ensure_ascii=False)
        assert denied.get("ok") is False and denied.get("error") == "forbidden", denied
        assert "secret_node" not in raw and "would_process" not in denied, denied
        print("PASS coldverify feedback regression")
    finally:
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(root + "_guest", ignore_errors=True)


if __name__ == "__main__":
    main()
