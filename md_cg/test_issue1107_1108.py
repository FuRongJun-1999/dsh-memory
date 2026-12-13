# -*- coding: utf-8 -*-
"""回归守卫：#1107 普通提案 override 与 #1108 写闸提示。

运行：python -X utf8 -m md_cg.test_issue1107_1108
"""
import os
import shutil
import tempfile

from . import writegate
from .mdcos import MdCGSecure
from .security import AccessDenied, Principal

_BODY = ("# 功能名：issue1107_1108\\n"
         "# 生效条件：测试环境\\n"
         "# 子功能：复核写入\\n"
         "# 执行：执行测试\\n"
         "# 验证方式：回归断言\\n"
         "# 不适用条件：生产数据\\n\\n"
         "正文")


def _principal(actor):
    return Principal(actor=actor, role="designer", clearance="internal",
                     can_write=True, can_admin=True, session="sess-1107")


def main():
    old = {k: os.environ.get(k) for k in (
        "MDCG_WRITE_GATE", "MDCG_REVIEW_CHANNELS", "MDCG_REVIEWERS",
        "MDCG_REVIEW_DUAL_CHECK")}
    root = tempfile.mkdtemp(prefix="issue1107_1108_")
    passed = failed = 0

    def check(name, cond, detail=""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print("  PASS " + name)
        else:
            failed += 1
            print("  FAIL " + name + " :: " + str(detail)[:240])

    try:
        os.environ["MDCG_WRITE_GATE"] = "off"
        os.environ["MDCG_REVIEW_CHANNELS"] = "hive,subagent"
        os.environ["MDCG_REVIEWERS"] = "reflect"
        os.environ.pop("MDCG_REVIEW_DUAL_CHECK", None)
        cg = MdCGSecure(root, principal=_principal("issue1107"))
        cg.add("protected-1107", _BODY + "\\n旧正文", layer="contextual",
               importance=0.9, importance_source="hint")
        pid = cg.propose("protected-1107", _BODY + "\\n新正文",
                         layer="knowledge", tags=["issue1107"],
                         sensitivity="internal")
        denied = False
        try:
            cg.review_decide(pid, "accept", reason="无 override")
        except Exception as exc:
            denied = type(exc).__name__ in ("ProtectionError", "AccessDenied")
        check("1107 无 override 仍被保护闸拒绝", denied)
        pid2 = cg.propose("protected-1107", _BODY + "\\n新正文",
                          layer="knowledge", tags=["issue1107"],
                          sensitivity="internal", dedup_key="issue1107-override")
        cg_untrusted = MdCGSecure(root, principal=Principal(
            actor="issue1107-untrusted", role="designer", clearance="internal",
            can_write=True, can_admin=True, session="sess-1113", auth_mode="token"))
        blocked_override = False
        res_override = None
        try:
            res_override = cg_untrusted.review_decide(
                pid2, "accept", reason="显式授权", override=True)
            blocked_override = res_override.get("ok") is False
        except AccessDenied:
            blocked_override = True
        node = cg.get("protected-1107")
        check("1113 override 不能替代 knowledge 真实复核", blocked_override, res_override)
        check("1113 被拒后仍不升到 knowledge",
              bool(node) and node.get("frontmatter", {}).get("layer") == "contextual",
              node)
        # Issue #1121：全局 off 不能关闭**未受信面**（MCP/token）的 knowledge 复核。
        # 受信任本地直调（auth_mode=direct）保留 warn/off 逃生门——它本就控制着进程，
        # 闸门要守的是模型可见的写入面（见 test_issue1113_1121_security 的专项覆盖）。
        # 约束：MDCG_WRITE_GATE=off 不能关闭 **knowledge 晋升**复核（普通 knowledge 新写
        # 仍按档位；受信任直调保留逃生门，见 test_issue1113_1121_security 专项）。
        untrusted = MdCGSecure(root, principal=Principal(
            actor="issue1107-untrusted", role="designer", clearance="internal",
            can_write=True, can_admin=True, session="sess-1113", auth_mode="token"))
        untrusted.add("promo-src-1113", _BODY, layer="contextual", importance=0.9,
                      importance_source="hint")
        pid_promo = untrusted.propose("promo-src-1113", _BODY, layer="knowledge",
                                      sensitivity="internal")
        untrusted_blocked = False
        res_promo = {}
        try:
            res_promo = untrusted.review_decide(pid_promo, "accept", override=True)
            untrusted_blocked = res_promo.get("ok") is False
        except AccessDenied:
            untrusted_blocked = True
        check("1113 全局 off 不能关闭 knowledge 晋升复核", untrusted_blocked, res_promo)
        untrusted.close()
        cg_untrusted.close()
        cg.close()

        verdict = writegate.decide_write(
            "knowledge", reviewers=(), channels=("hive", "subagent"),
            mode="enforce", environ={})
        check("1108 缺 reviewers 判定 require_review",
              verdict.get("decision") == "require_review", verdict)
        check("1108 reason 明确写复核凭据", "复核凭据" in verdict.get("reason", ""), verdict)
        check("1108 reason 说明 MDCG_REVIEWERS 只是能力声明", "MDCG_REVIEWERS 仅是能力声明" in verdict.get("reason", ""), verdict)
        p = _principal("issue1108")
        os.environ["MDCG_WRITE_GATE"] = "enforce"
        os.environ["MDCG_REVIEW_CHANNELS"] = "hive,subagent"
        os.environ.pop("MDCG_REVIEWERS", None)
        try:
            p.require_layer_write("knowledge", "internal")
            check("1108 security 缺 reviewers 应拒绝", False, "未抛 AccessDenied")
        except AccessDenied as exc:
            msg = str(exc) + " " + str(getattr(exc, "hint", ""))
            check("1108 security 提示 MDCG_REVIEWERS", "MDCG_REVIEWERS" in msg, msg)
            check("1108 security 不再使用‘仍缺 reflect’歧义", "仍缺 reflect" not in msg, msg)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(root, ignore_errors=True)
    print("\\nissue1107_1108：%d 通过 / %d 失败" % (passed, failed))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
