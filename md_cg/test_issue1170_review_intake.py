"""旧线提案入队及核验边界。运行 python -X utf8 -m md_cg.test_issue1170_review_intake。"""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class Intake(unittest.TestCase):
    def setUp(self):
        """功能名：准备隔离旧库。适用条件：虚构身份、本机临时目录。
        子功能：固定强制分层复核、双单元及单独写入人。不适用条件：真实授权或外部凭据。
        """
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = base / "brain"
        self.enterContext(patch.dict(os.environ, {
            "MDCG_ROOT": str(self.root), "MDCG_STATE_ROOT": str(base / "state"),
            "MDCG_AUX_ROOT": str(base / "aux-files"), "MDCG_DATA_ROOT": str(base / "data"),
            "MDCG_EXPORT_ROOT": str(base), "MDCG_SUSTAIN": "0", "MDCG_SLEEP": "0",
            "MDCG_WRITE_GATE": "enforce", "MDCG_REVIEW_CHANNELS": "subagent",
            "MDCG_REVIEW_DUAL_CHECK": "1",
        }))
        self.writer = self.open_as("writer")

    def open_as(self, actor):
        """功能名：绑定测试会话。适用条件：每次测试的新目录。
        子功能：新建独立控制对象并登记清理。不适用条件：切换在用账户。
        """
        from .mdcos import MdCGSecure
        from .security import Principal

        user = Principal(tenant="isolated", actor=actor, role="designer", clearance="secret",
                         can_write=True, can_admin=True, auth_mode="direct")
        cg = MdCGSecure(str(self.root), principal=user, autoflush=1, async_flush=False)
        self.addCleanup(cg.close)
        return cg

    def test_invalid_before_enqueue_and_dedup(self):
        """功能名：拒绝不能落盘的提案编号。适用条件：完整 MCP 工具及库调用。
        子功能：核对空值、保留值、幂等命中和合法边界。不适用条件：修补存量坏提案。
        """
        from . import mcp_server
        from .mdcos import MdCGOS

        cg = self.writer
        name = "甲" * 128
        pid = cg.propose(name, "原提案")
        before = Path(cg.inbox_log).read_bytes()
        invalid = ("", " ", "null", "None", "a..b", "x" * 129, None, [])
        for i, nid in enumerate(invalid):
            with self.subTest(case=i):
                result = mcp_server.call_tool(
                    cg, "mdcg_propose", {"node_id": nid, "content": "原提案"})
                # 已有字符集和长度拒绝优先，保留两种原错误的结构。
                if nid in (" ", "x" * 129):
                    self.assertIn("node_id", result["error"])
                    self.assertFalse(result.get("committed"))
                else:
                    self.assertEqual(result["error"], "invalid_node_id")
                    self.assertFalse(result["ok"])
                self.assertNotIn("pid", result)
                with self.assertRaisesRegex(ValueError, "invalid_node_id"):
                    cg.propose(nid, "新提案")
                with self.assertRaisesRegex(ValueError, "invalid_node_id"):
                    MdCGOS.propose(cg, nid, "原提案")
        absent = mcp_server.call_tool(cg, "mdcg_propose", {"content": "新提案"})
        self.assertEqual(absent["error"], "invalid_node_id")
        self.assertEqual(cg.propose(name, "原提案", importance=.9), pid)
        self.assertEqual(before, Path(cg.inbox_log).read_bytes())
        self.assertEqual(len(cg.review_list()), 1)

    def test_add_is_not_a_verify_receipt(self):
        """功能名：分开写入授权与节点裁决。适用条件：强制闸和已落盘的知识。
        子功能：同人拒绝，独立直调落盘，核对四态拒绝与原件一致。不适用条件：给 verify 签发新权限。
        """
        from . import mcp_server
        from .security import AccessDenied

        units = ["reflect", "verify"]
        pid = self.writer.propose("sample", "记录原文")
        denied = self.writer.review_decide(pid, "accept", reviewed_by=units)
        self.assertEqual(denied["error"], "self_review_forbidden")
        reviewer = self.open_as("reviewer")
        untrusted = mcp_server.call_tool(reviewer, "mdcg_review_decide", {
            "pid": pid, "decision": "accept", "reviewed_by": units,
            "redteam": {"verdict": "pass", "round": 1},
        })
        self.assertEqual(untrusted["error"], "dual_check_required")
        result = reviewer.review_decide(pid, "accept", reviewed_by=units,
                                        redteam={"verdict": "pass", "round": 1})
        self.assertTrue(result["ok"])
        again = reviewer.propose("sample", "记录原文", importance=.9, info=True)
        self.assertTrue(again["dedup"])
        self.assertEqual((again["pid"], again["dup_status"]), (pid, "accepted"))
        other = self.writer.propose("later", "后继原文")
        self.assertTrue(reviewer.review_decide(
            other, "accept", reviewed_by=units, redteam={"verdict": "pass", "round": 1},
        )["ok"])
        node = self.root / reviewer.get("sample")["path"]
        before = node.read_bytes()
        for verdict in ("confirmed", "weakened", "falsified", "superseded"):
            args = dict(node_id="sample", verdict=verdict, evidence="另一次核对",
                        override=True, superseded_by="later")
            with self.subTest(verdict=verdict):
                with self.assertRaises(AccessDenied) as denied:
                    reviewer.verify(**args)
                self.assertIn("verify", denied.exception.hint)
                with self.assertRaises(AccessDenied):
                    mcp_server.call_tool(reviewer, "cg", dict(op="verify", **args))
                self.assertEqual(node.read_bytes(), before)

    def test_return_for_revision_is_pending(self):
        """功能名：核对打回与关闭。适用条件：已开启双单元复核。
        子功能：检查红队打回与旧轮次重批均不结案。不适用条件：替代独立复核。
        """
        pid = self.writer.propose("draft", "草稿")
        reviewer = self.open_as("reviewer")
        out = reviewer.review_decide(pid, "accept", redteam={"verdict": "reject", "round": 1})
        self.assertEqual(out["state"], "needs_reapproval")
        self.assertEqual([item["pid"] for item in reviewer.review_list()], [pid])
        stale = reviewer.review_decide(pid, "accept", redteam={"verdict": "pass", "round": 1})
        self.assertEqual(stale["error"], "round_not_advanced")
        self.assertIsNone(reviewer.get("draft"))
        end = reviewer.review_decide(pid, "reject", reviewed_by=["reflect", "verify"],
                                     redteam={"verdict": "pass", "round": 2})
        self.assertTrue(end["ok"])
        self.assertEqual(reviewer.review_list(), [])
        self.assertEqual(reviewer._pid_status()[pid]["status"], "rejected")
        self.assertIsNone(reviewer.get("draft"))


if __name__ == "__main__":
    unittest.main()
