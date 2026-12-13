# -*- coding: utf-8 -*-
# 功能名：Issue #1113 / #1121 知识层真实复核边界回归
# 生效条件：python -X utf8 -m md_cg.test_issue1113_1121_security；隔离临时目录内运行
# 子功能：①#1121 未受信面在 enforce 下仅凭 MDCG_REVIEWERS 声明不能写 knowledge；②同面带验签 reflect 令牌可写；③#1113 受保护 contextual→knowledge 仅 token+override 拒（闸 off 也拒）且层不变；④同组合另有另一 actor 可核验 review ledger 时放行；⑤受信任直调（direct）普通 knowledge 新写保留 warn/off 逃生门
# 执行：临时库 + 临时令牌文件；逐组断言并清理环境
# 验证方式：全部 PASS 退出 0，否则退出 1
# 不适用条件：不验证宿主 UI 确认弹窗；不验证 MCP JSON-RPC 传输层身份（那是 ticket broker 的工作）
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from md_cg import tokens  # noqa: E402
from md_cg.mdcos import MdCGSecure  # noqa: E402
from md_cg.security import AccessDenied, Principal  # noqa: E402

_BODY = ("# 功能名：issue1113_1121\n"
         "# 生效条件：测试环境\n"
         "# 子功能：复核写入\n"
         "# 执行：执行测试\n"
         "# 验证方式：回归断言\n"
         "# 不适用条件：生产数据\n\n"
         "正文")

_PASS, _FAIL = [], []


def ok(cond, msg, detail=""):
    (_PASS if cond else _FAIL).append(msg)
    print(("  PASS " if cond else "  FAIL ") + msg + ("" if cond else " :: " + str(detail)[:240]))


def _principal(actor, auth_mode="direct"):
    return Principal(actor=actor, role="designer", clearance="internal",
                     can_write=True, can_admin=True, session="sess-1113",
                     auth_mode=auth_mode)


def _review(untrusted, pid, token):
    try:
        res = untrusted.review_decide(pid, "accept", reason="token+override",
                                      override=True,
                                      reviewed_by=[{"token": token}])
        return res.get("ok") is False, res
    except AccessDenied:
        return True, {}


def main():
    old = {k: os.environ.get(k) for k in (
        "MDCG_ROOT", "MDCG_STATE_ROOT", "MDCG_AUX_ROOT", "MDCG_DATA_ROOT",
        "MDCG_TOKEN_FILE", "MDCG_SIGNER", "MDCG_SIGNER_KEY_FILE",
        "MDCG_WRITE_GATE", "MDCG_REVIEW_CHANNELS", "MDCG_REVIEWERS",
        "MDCG_REVIEW_DUAL_CHECK", "MDCG_ALLOW_ROOT_ISSUE")}
    root = tempfile.mkdtemp(prefix="issue1113_1121_")
    try:
        for k in list(os.environ):
            if k.startswith("MDCG_"):
                os.environ.pop(k, None)
        aux = os.path.join(root, "auxiliary")
        Path(aux).mkdir(parents=True, exist_ok=True)
        os.environ.update(
            MDCG_ROOT=os.path.join(root, "brain"),
            MDCG_STATE_ROOT=os.path.join(root, "state"),
            MDCG_AUX_ROOT=aux,
            MDCG_DATA_ROOT=os.path.join(root, "data"),
            MDCG_TOKEN_FILE=os.path.join(aux, "tokens.json"),
            MDCG_SIGNER="hmac-local",
            MDCG_SIGNER_KEY_FILE=os.path.join(aux, "signer.key"),
            MDCG_WRITE_GATE="off",
            MDCG_REVIEW_CHANNELS="hive,subagent",
            MDCG_REVIEWERS="reflect,verify,human",
            MDCG_ALLOW_ROOT_ISSUE="1",
        )
        os.environ.pop("MDCG_REVIEW_DUAL_CHECK", None)
        tok_reflect = tokens.issue(role="reflect", actor="independent-reflector",
                                   clearance="internal",
                                   path=os.environ["MDCG_TOKEN_FILE"])["token"]

        # ⑤ 受信任本地直调（direct）：普通 knowledge 新写在 off 下仍放行
        trusted = MdCGSecure(os.path.join(root, "brain"),
                             principal=_principal("trusted"), autoflush=1)
        trusted_ok = False
        try:
            trusted.add("trusted-knowledge", _BODY, layer="knowledge", importance=0.5)
            trusted_ok = True
        except AccessDenied:
            trusted_ok = False
        ok(trusted_ok, "⑤ 受信任直调（direct）普通 knowledge 新写保留 off 逃生门")
        trusted.close()

        untrusted = MdCGSecure(os.path.join(root, "brain"),
                               principal=_principal("untrusted", "token"), autoflush=1)

        # ③ #1113 受保护 contextual→knowledge，token + override：闸 off 也拒
        untrusted.add("protected-1113", _BODY + "\n旧正文", layer="contextual",
                      importance=0.9, importance_source="hint")
        pid = untrusted.propose("protected-1113", _BODY + "\n新正文",
                                layer="knowledge", sensitivity="internal")
        blocked_override, err = _review(untrusted, pid, tok_reflect)
        node = untrusted.get("protected-1113")
        ok(blocked_override and node.get("frontmatter", {}).get("layer") == "contextual",
           "③ #1113 全局 off 下 token + override 仍不能升受保护节点", err)

        # ④ 正路径：另一 actor 的可核验 review ledger
        with open(untrusted.decisions_log, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "t": time.time(), "pid": "p_ledger_1113", "decision": "accept",
                "status": "accepted", "actor": "independent-reviewer",
                "issues": [], "redteam_verdict": "pass", "verify_hash": "vh_1113",
                "record_hash": "rh_1113",
            }, ensure_ascii=False) + "\n")
        pid2 = untrusted.propose("protected-1113", _BODY + "\n新正文",
                                 layer="knowledge", sensitivity="internal",
                                 dedup_key="issue1113-ledger")
        ledger_ok = False
        try:
            res2 = untrusted.review_decide(pid2, "accept", reason="ledger",
                                           override=True,
                                           reviewed_by=[{"token": tok_reflect}])
            ledger_ok = bool(res2.get("ok"))
        except AccessDenied:
            ledger_ok = False
        node2 = untrusted.get("protected-1113")
        ok(ledger_ok and node2.get("frontmatter", {}).get("layer") == "knowledge",
           "④ #1113 token + override 在有可核验 review ledger 时可升层")

        # ①/② enforce 档：声明不是证据；验签令牌是证据
        os.environ["MDCG_WRITE_GATE"] = "enforce"
        blocked = False
        try:
            untrusted.add("untrusted-knowledge", _BODY, layer="knowledge", importance=0.5)
        except AccessDenied:
            blocked = True
        ok(blocked and untrusted.get("untrusted-knowledge") is None,
           "① #1121 enforce 下仅凭 MDCG_REVIEWERS 声明不能写 knowledge")
        token_ok = False
        try:
            untrusted.add("untrusted-token-knowledge", _BODY, layer="knowledge",
                          importance=0.5, reviewed_by=[{"token": tok_reflect}])
            token_ok = True
        except AccessDenied:
            token_ok = False
        ok(token_ok and untrusted.get("untrusted-token-knowledge") is not None,
           "② #1121 enforce 下带验签 reflect 令牌可写 knowledge")
        untrusted.close()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(root, ignore_errors=True)
    print("\nissue1113_1121：%d 通过 / %d 失败" % (len(_PASS), len(_FAIL)))
    return 0 if not _FAIL else 1


if __name__ == "__main__":
    raise SystemExit(main())
