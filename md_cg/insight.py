# -*- coding: utf-8 -*-
"""洞察条件层（P2 · insight）：洞见事件四件套。

对齐 `docs/mdcg/tool_table_v0.3.0.md`（insight_record / insight_verify /
insight_report / insight_window）与 `docs/mdcg/灵枢82工具_功能整理与迁移映射_v0.1.md`
§五 P2 缺口。

四件套
------
- ``record``  记录一条洞见事件 + C1–C8 条件快照（state=pending）
- ``verify``  用 V1/V2/V3 外部证据裁决 → verified / falsified；verified 重要度保底 0.9
- ``report``  CER 条件有效洞见率 + 2×SE 显著性 + 层状态 reliable/watch/degraded
- ``window``  开窗条件：C1 ≥ 0.6 ∧ 跨域 ∧ 低压力

诚实边界（写进返回值，不靠调用方自觉）
--------------------------------------
- 本层只做**结构性记账与统计**，不产生洞见正文——正文必须由调用方给出，
  缺失即报错，绝不臆造；
- 窗口开 ≠ 洞见有效：``window`` 只回答「条件是否具备」，有效性一律交由
  ``verify`` 的外部证据说话；
- 样本不足时 ``report`` 显式返回 ``insufficient`` 并**不给结论**（宁可不说）。

零第三方依赖。
"""
from __future__ import annotations

import hashlib
import math
import os
import time

from . import protect
from . import fsutil
from .fsutil import append_jsonl

INSIGHT_LOG = "_insight.jsonl"
INSIGHT_LAYER = "contextual"       # 条件层：低阶情境记录，不承担事实断言
TAG_EVENT = "insight_event"
TAG_VERIFIED = "insight_verified"
TAG_FALSIFIED = "insight_falsified"

STATE_PENDING = "pending"
STATE_VERIFIED = "verified"
STATE_FALSIFIED = "falsified"

C1_WINDOW_MIN = 0.6                # C1 可检索度开窗门槛
V1_MIN_EVIDENCE = 3                # V1（可检索/被引用）需 ≥3 条才成立
#: verified 后的重要度**保底**（对齐工具表）。
#: ★ 与「高重要度」保护门槛是**两个语义**：后者是全仓单点 `protect.AUTO_PROTECT_IMPORTANCE`=0.70。
#: 共用过一个常量名 `IMPORTANCE_FLOOR`（#433：改一个会改两个）⇒ 本批拆名归位。
VERIFY_IMPORTANCE_FLOOR = 0.9
CER_MIN_SAMPLES = 20               # 样本 < 20 不判定层状态

PRESSURES = ("low", "medium", "high")
TONES = ("neutral", "curious", "defensive", "urgent")

# C1–C8 条件快照字段（顺序即编号，便于审计对读）
CONDITION_KEYS = ("retrievability", "outside_observer", "cross_domain",
                  "premise_questioned", "pressure", "continuity_turns",
                  "externalized", "tone")
V_TYPES = ("v1", "v2", "v3")
V_LABELS = {"v1": "可检索/被引用", "v2": "实践重复", "v3": "外部确证"}


# ---------------------------------------------------------------- 基础

# 生效条件：cg 可提供 root 时返回 os.path.join(cg.root, INSIGHT_LOG)。
def log_path(cg):
    return os.path.join(cg.root, INSIGHT_LOG)


# 生效条件：向 log_path(cg) 追加 JSONL 的调用若抛任何异常都会被 except Exception 吞掉，无论成败最终都返回 rec。
def _append(cg, rec):
    """留痕（best-effort）：审计不该反过来打断主流程。"""
    # issue #443：调用方可控字段可无限长 ⇒ 单条记录先过总字节闸；超限跳过写入
    # 并记失败（不抛——本函数是 best-effort 审计路径，抛错会被下面 except 吞掉）。
    if not fsutil.bounded_record(rec):
        fsutil._note_append_failure(log_path(cg), ValueError("record_too_large: issue #443"))
        return rec
    try:
        fsutil.append_jsonl_ledger(log_path(cg), rec)
    except Exception:                              # noqa: BLE001
        pass
    return rec


# 生效条件：getattr(cg,"index",None) 或其 "nodes" 为 None/假值时返回空列表，否则返回 nodes 中 (e or {}).get("tags") or [] 含 TAG_EVENT 的节点 id 列表。
def _events(cg):
    """全部洞见事件节点 id（按 index 层标签粗筛，避免全量读盘；尊重可见性）。"""
    from . import security as _sec
    nodes = (getattr(cg, "index", None) or {}).get("nodes") or {}
    return [nid for nid, e in list(nodes.items())
            if TAG_EVENT in ((e or {}).get("tags") or [])
            and _sec.current_node_visible(cg, nid, nodes)]


# 生效条件：cg 具备 get，node_id 经 str(node_id or "").strip() 后非空（0/空串等假值回落空串即返回 None）、cg.get(nid) 返回真值节点、且该节点 frontmatter 的 tags（缺键或假值时按 [] 计）包含 TAG_EVENT 时返回该节点，否则返回 None。
def _read_event(cg, node_id):
    """读洞见事件节点；非事件节点（标签不符）返回 None。"""
    from . import security as _sec
    nid = str(node_id or "").strip()
    if not nid or not _sec.current_node_visible(cg, nid):
        return None
    try:
        node = cg.get(nid)
    except Exception:                              # noqa: BLE001
        return None
    if not node:
        return None
    fm = node.get("frontmatter") or {}
    if TAG_EVENT not in (fm.get("tags") or []):
        return None
    return node


# ---------------------------------------------------------------- 条件快照

# 生效条件：conditions 为 None/假值时按空 dict 处理且 missing 登记 CONDITION_KEYS 中不在其中的键；retrievability 由 raw.get("retrievability",0.0) or 0.0 转 float（失败落 0.0）并截断到 [0,1]，pressure/tone 不在 PRESSURES/TONES 白名单（含空串回落 "medium"/"neutral"）时落 "medium"/"neutral"，cross_domain 为字符串时包成单元素列表再排序去重，continuity_turns 经 int(raw.get(...) or 0)（失败落 0）取 max(0,·)。
def normalize(conditions=None):
    """C1–C8 归一化；**缺失项显式登记**而不是静默补默认值。"""
    raw = dict(conditions or {})
    missing = [k for k in CONDITION_KEYS if k not in raw]
    out = {}
    raw_c1 = raw.get("retrievability", 0.0)
    if isinstance(raw_c1, bool) or raw_c1 is None:
        c1 = 0.0
    else:
        try:
            c1 = float(raw_c1)
        except (TypeError, ValueError, OverflowError):
            c1 = 0.0
        if not math.isfinite(c1):
            c1 = 0.0
    out["retrievability"] = min(1.0, max(0.0, c1))
    out["outside_observer"] = bool(raw.get("outside_observer", False))
    cd = raw.get("cross_domain") or []
    if isinstance(cd, str):
        cd = [cd]
    out["cross_domain"] = sorted({str(x) for x in cd})
    out["premise_questioned"] = bool(raw.get("premise_questioned", False))
    pr = str(raw.get("pressure") or "medium").strip().lower()
    out["pressure"] = pr if pr in PRESSURES else "medium"
    raw_ct = raw.get("continuity_turns")
    if isinstance(raw_ct, bool) or raw_ct is None:
        out["continuity_turns"] = 0
    else:
        try:
            if isinstance(raw_ct, float) and not math.isfinite(raw_ct):
                out["continuity_turns"] = 0
            else:
                out["continuity_turns"] = max(0, int(raw_ct))
        except (TypeError, ValueError, OverflowError):
            out["continuity_turns"] = 0
    out["externalized"] = bool(raw.get("externalized", False))
    tn = str(raw.get("tone") or "neutral").strip().lower()
    out["tone"] = tn if tn in TONES else "neutral"
    return {"conditions": out, "missing": missing}


# 生效条件：conditions 经 normalize 后，retrievability ≥ C1_WINDOW_MIN、cross_domain 非空、pressure == "low" 三者同时成立时 open 为 True 且 blocked_by 为空，否则 blocked_by 列出未通过的闸门键名。
def window(conditions=None):
    """开窗判定：C1 ≥ 0.6 ∧ 跨域（≥1 个域）∧ 低压力。

    返回逐闸门结果与阻塞项，便于调用方知道「差在哪」，而不是只拿到一个 bool。
    """
    n = normalize(conditions)
    c = n["conditions"]
    gates = {
        "c1_retrievable": c["retrievability"] >= C1_WINDOW_MIN,
        "cross_domain": bool(c["cross_domain"]),
        "low_pressure": c["pressure"] == "low",
    }
    blocked = [k for k, ok in gates.items() if not ok]
    return {"open": not blocked, "gates": gates, "blocked_by": blocked,
            "c1": c["retrievability"], "c1_min": C1_WINDOW_MIN,
            "conditions": c, "missing": n["missing"],
            "note": "开窗仅表示「条件具备」；是否有效一律由 verify 的外部证据裁决"}


# 生效条件：任意 statement（假值按 "" 计）与 ts（None/0 等假值时回落 time.time()）下恒返回 "ins_%d_%s"，其中时间数字为 int(ts or time.time())、哈希为 str(statement or "").encode("utf-8") 的 sha1 前 8 位。
def event_id(statement, ts=None):
    return "ins_%d_%s" % (int(ts or time.time()),
                          hashlib.sha1(str(statement or "").encode("utf-8")).hexdigest()[:8])


# ---------------------------------------------------------------- record

# 生效条件：cg 具备 add/_append，statement 经 str(statement or "").strip() 为空时抛 ValueError；非空时以 str(node_id or event_id(statement)).strip() 为 nid（node_id 假值时回落到 event_id(statement)），_read_event 命中已有事件则返回 duplicate=True/existed_before=True 且 state 取该节点 frontmatter 的 insight_state，未命中则以 STATE_PENDING 写入新节点并返回 duplicate=False/existed_before=False，返回中的 window 来自 window(conditions)。
def record(cg, statement=None, conditions=None, category="", source="",
           tags=None, importance=0.5, node_id=None, actor=None, **extra):
    """记录一条洞见事件（pending）＋ C1–C8 条件快照。

    ``statement`` 必填：洞见正文由调用方给出，本层不臆造；缺正文直接报错。
    幂等：同一正文派生同一 id，重复调用不重复写盘。
    """
    statement = str(statement or "").strip()
    if not statement:
        raise ValueError("insight record 需要 statement：洞见正文由调用方给出，本层不臆造")
    w = window(conditions)
    nid = str(node_id or event_id(statement)).strip()
    existing = _read_event(cg, nid)
    if existing:
        fm = existing.get("frontmatter") or {}
        _append(cg, {"action": "record", "node_id": nid, "duplicate": True,
                     "actor": actor, "ts": time.time()})
        return {"ok": True, "action": "record", "node_id": nid,
                "state": fm.get("insight_state"), "window": w,
                "existed_before": True, "duplicate": True,
                "note": "同正文事件已存在，未重复写入（幂等）"}
    tg = [TAG_EVENT] + [
        str(t) for t in (tags or [])
        if str(t) not in (TAG_VERIFIED, TAG_FALSIFIED)
    ]
    if category:
        tg.append("insight_cat:%s" % category)
    body = statement if statement.endswith("\n") else statement + "\n"
    if isinstance(importance, bool):
        raise ValueError(f"importance 必须是有限数值（非 bool）：{importance!r}")
    try:
        imp_val = float(importance)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"importance 必须是有限数值：{importance!r}") from exc
    if not math.isfinite(imp_val):
        raise ValueError(f"importance 必须是有限数值（非 inf/nan）：{importance!r}")
    fm_extra = {
        "insight_state": STATE_PENDING,
        "insight_category": category,
        "insight_source": source,
        "insight_conditions": w["conditions"],
        "insight_missing": w["missing"],
        "insight_window_open": bool(w["open"]),
        "insight_statement": statement,
        "insight_evidence": [],
        "insight_history": [],
    }
    _reserved = frozenset(fm_extra.keys()) | {
        "protected", "protection_reason", "verification_basis",
        "insight_reason", "tags", "layer", "importance", "actor",
    }
    merged_extra = {k: v for k, v in extra.items() if k not in _reserved}
    merged_extra.update(fm_extra)
    cg.add(nid, body, layer=INSIGHT_LAYER, tags=tg,
           importance=imp_val, actor=actor, **merged_extra)
    _append(cg, {"action": "record", "node_id": nid, "category": category,
                 "source": source, "window_open": w["open"],
                 "blocked_by": w["blocked_by"], "missing": w["missing"],
                 "actor": actor, "ts": time.time()})
    return {"ok": True, "action": "record", "node_id": nid, "state": STATE_PENDING,
            "window": w, "existed_before": False, "duplicate": False,
            "note": "已记录为 pending；有效性待 verify 的外部证据裁决"}


# ---------------------------------------------------------------- verify

# 生效条件：evidence 为 str/dict 时先包成单元素列表、为 None 或假值时按 [] 遍历；每个 dict 项 type 经 str(...).strip().lower() 属 V_TYPES 才保留否则回落 "v1"，ref 取 item.get("ref") 或 item.get("source") 或 ""、note 取 item.get("note") 或 ""，非 dict 项一律记为 {"type":"v1","ref":str(item),"note":""}；v_types 中仅 strip().lower() 后属 V_TYPES 的项追加空 ref/note 条目，最终返回 out。
def _normalize_evidence(evidence=None, v_types=None):
    """证据归一化：接受 ``["ref", ...]`` / ``[{"type","ref","note"}]`` / ``v_types``。"""
    ev = evidence
    if isinstance(ev, (str, dict)):
        ev = [ev]
    out = []
    for item in (ev or []):
        if isinstance(item, dict):
            t = str(item.get("type") or "").strip().lower()
            out.append({"type": t if t in V_TYPES else "v1",
                        "ref": str(item.get("ref") or item.get("source") or ""),
                        "note": str(item.get("note") or "")})
        else:
            out.append({"type": "v1", "ref": str(item), "note": ""})
    for t in (v_types or []):
        t = str(t).strip().lower()
        if t in V_TYPES:
            out.append({"type": t, "ref": "", "note": ""})
    return out


# 生效条件：_read_event(cg,node_id) 取不到事件节点、或 verdict 经 str(verdict or "").strip().lower() 后非空且不是 verified/falsified 时抛 ValueError；verdict 为 None 或空白时按 v3 → v2 → v1 条数 ≥ V1_MIN_EVIDENCE 的顺序定 verified，有证据但不达门槛或无证据则保持 STATE_PENDING 并附 reason；显式 verdict 直接采信，verified 分支重要度保底 VERIFY_IMPORTANCE_FLOOR 并置保护位，falsified 分支打 TAG_FALSIFIED；裁决分支落盘前经 protect.guard_overwrite（层闸 + 保护闸），写盘后同步内存索引条目并**标脏**（cg._dirty[node_id]=ent，推进读缓存代际与索引增量日志）。
def verify(cg, node_id=None, evidence=None, v_types=None, verdict=None,
           actor=None, note=""):
    """用 V1/V2/V3 外部证据裁决洞见事件。

    判定规则（先声明后判定，避免「有证据就算过」）：
      · 显式 ``verdict``（verified/falsified）→ 直接采信（证伪只能由此路径产生）；
      · V3 外部确证 或 V2 实践重复 → verified；
      · V1 可检索/被引用 需 **≥ V1_MIN_EVIDENCE 条** 才成立；
      · 其余（无证据 / V1 不足）→ **保持 pending 并给出原因**，不判定。
    verified 后：重要度保底 0.9（``VERIFY_IMPORTANCE_FLOOR``）并置保护位。
    裁决分支落盘前过 ``protect.guard_overwrite``（层闸 + 保护闸），写盘后同步
    内存索引条目并**标脏**（``cg._dirty[node_id]``，C-1）——否则读缓存默认开时
    同进程「verify 后读」拿旧 insight_state/tags/importance。
    """
    node = _read_event(cg, node_id)
    if not node:
        raise ValueError("不是有效的洞见事件节点：%r" % (node_id,))
    fm = dict(node.get("frontmatter") or {})
    ev = _normalize_evidence(evidence, v_types)
    kinds = {e["type"] for e in ev}
    explicit = str(verdict or "").strip().lower() or None
    if explicit is not None and explicit not in (STATE_VERIFIED, STATE_FALSIFIED):
        raise ValueError("verdict 只能是 verified / falsified / None：%r" % (verdict,))

    final, reason = explicit, ""
    if final is None:
        if "v3" in kinds:
            final, reason = STATE_VERIFIED, "V3 外部确证"
        elif "v2" in kinds:
            final, reason = STATE_VERIFIED, "V2 实践重复"
        elif sum(1 for e in ev if e["type"] == "v1") >= V1_MIN_EVIDENCE:
            final, reason = STATE_VERIFIED, "V1 可检索/被引用 ≥ %d 条" % V1_MIN_EVIDENCE
        elif ev:
            reason = ("仅 V1 证据且不足 %d 条：不判定，保持 pending"
                      % V1_MIN_EVIDENCE)
        else:
            reason = "无外部证据：不判定，保持 pending（窗口开不等于有效）"
    if final is None:
        _append(cg, {"action": "verify", "node_id": node_id, "state": STATE_PENDING,
                     "decided": False, "reason": reason, "evidence": ev,
                     "actor": actor, "ts": time.time()})
        return {"ok": True, "action": "verify", "node_id": node_id,
                "state": STATE_PENDING, "decided": False, "reason": reason,
                "evidence": ev, "importance": fm.get("importance"),
                "note": "未达判定门槛，保持 pending"}

    hist = list(fm.get("insight_history") or [])
    hist.append({"ts": time.time(), "from": fm.get("insight_state"),
                 "to": final, "reason": reason or "显式裁决",
                 "actor": actor, "note": note})
    fm["insight_state"] = final
    fm["insight_evidence"] = list(fm.get("insight_evidence") or []) + ev
    fm["insight_history"] = hist
    fm["insight_reason"] = reason or "显式裁决"
    tg = [t for t in (fm.get("tags") or []) if t not in (TAG_VERIFIED, TAG_FALSIFIED)]
    if final == STATE_VERIFIED:
        tg.append(TAG_VERIFIED)
        raw_imp = fm.get("importance")
        try:
            cur_imp = 0.0 if (isinstance(raw_imp, bool) or raw_imp is None) else float(raw_imp)
        except (TypeError, ValueError, OverflowError):
            cur_imp = 0.0
        if not math.isfinite(cur_imp):
            cur_imp = 0.0
        fm["importance"] = max(cur_imp, VERIFY_IMPORTANCE_FLOOR)
        fm["protected"] = True
        fm["protection_reason"] = "insight_verified"
        fm["verification_basis"] = "data"
    else:
        tg.append(TAG_FALSIFIED)
    fm["tags"] = tg
    # N197（2026-09-28）：本面是**既有节点的覆写**——原先直调 `cg._write_node`，
    # 既无 `principal.require_layer_write` 亦无 `protect.guard_write`，与同一身份
    # 对同层 `add` 的待遇相反（add 被 AccessDenied，这里照样落盘）：越层腿
    # （sustain layers=('self',) verify 他人的 contextual 事件）+ 保护腿
    # （self/anchor/immutable 节点被无痕覆写、无快照无审计）都由这一处补闸收口。
    # 层与敏感度取**本节点已读到的 frontmatter 真值**（不靠索引缺字段时的回落）。
    _disk = os.path.join(cg.root, node["path"])
    _content = node.get("content") or ""
    protect.guard_overwrite(cg, node_id, layer=fm.get("layer"),
                            sensitivity=fm.get("sensitivity"), actor=actor)
    cg._write_node(node_id, _disk, fm, _content)
    _ent = cg._node_entry(_disk, fm.get("layer"), fm, _content)
    # 写点专有键：真源不含它，重建后叠加（不是「凭记忆补几键」）。
    _ent["insight_state"] = final
    # 落库走 `cg._stage`——索引条目写入的**单点**（`_dirty` + `_set_index_entry`
    # 的桶计数与 stg 同钩）。旧形态手写两处（ent + _dirty），两处必然漂开；N133
    # 当年的标脏诉求（读缓存 path_gen 不推进 ⇒ 同进程「verify 后读」拿旧值）由
    # `_stage` 一并满足。
    # **不下沉进 `_write_node`**（该口另有「只对账索引不落盘」的调用方，下沉会
    # 凭空产生写入代际与自重载）。
    cg._stage(node_id, _ent)
    # issue #416（2026-10-16 DSH 端）：索引条目**由真源重建**，不再手写键子集。
    # 旧形态只补 importance/tags/insight_state 三键，而 fm 刚写下的
    # protected=True / protection_reason="insight_verified"（:295-296）**没有**
    # 同步进条目 ⇒ `protect._fm` 对**非受保护层**不回退读文件（N213 逐字：恒落
    # 三键 ⇒ 「缺键」判据恒假 ⇒ 100% 信任索引）⇒ 条目里的 None 被当「未标记」
    # 采信 ⇒ 盘面写着 protected: true 的节点判 (False, '')，`cg.forget` 无需
    # override 即软删（零前像、零保护审计行），且跨重启存活（走快照+日志）。
    # **真源 ＝ MdCG._node_entry**（自述「_scan_nodes 与定向 upsert 共用的唯一
    # 真源」）——由它重建整条 entry，真源将来加键本写点**自动跟上**；手写子集
    # 无论补成 3 键还是 4 键，都只是「下一次漏」的形态（#192 同款教训）。
    _append(cg, {"action": "verify", "node_id": node_id, "state": final,
                 "decided": True, "reason": reason or "显式裁决",
                 "evidence": ev, "importance": fm.get("importance"),
                 "actor": actor, "ts": time.time()})
    return {"ok": True, "action": "verify", "node_id": node_id, "state": final,
            "decided": True, "reason": reason or "显式裁决", "evidence": ev,
            "evidence_count": len(fm["insight_evidence"]),
            "importance": fm.get("importance"),
            "protected": bool(fm.get("protected")),
            "note": "verified 后重要度保底 %s 并置保护位" % VERIFY_IMPORTANCE_FLOOR}


# ---------------------------------------------------------------- list / report

# 生效条件：state 为真值时只保留 insight_state 与之相等的项（state 为 None/空串等假值则不过滤），limit 为 0 等假值时返回按 created_at 排序后的全部列表，limit 为真值时返回 out[-int(limit):]——limit 为负时该切片等价于 out[|limit|:]，即去掉排序后前 |limit| 条而非取前 |limit| 条。
def list_events(cg, state=None, limit=0):
    out = []
    for nid in _events(cg):
        node = _read_event(cg, nid)
        if not node:
            continue
        fm = node.get("frontmatter") or {}
        st = fm.get("insight_state")
        if state and st != state:
            continue
        out.append({"node_id": nid, "state": st,
                    "category": fm.get("insight_category"),
                    "importance": fm.get("importance"),
                    "window_open": bool(fm.get("insight_window_open")),
                    "created_at": fm.get("created_at"),
                    "evidence_count": len(fm.get("insight_evidence") or []),
                    "reason": fm.get("insight_reason")})
    def _ts_key(val):
        if val is None or isinstance(val, bool):
            return 0.0
        try:
            fv = float(val)
        except (TypeError, ValueError, OverflowError):
            return 0.0
        return fv if math.isfinite(fv) else 0.0

    out.sort(key=lambda x: _ts_key(x.get("created_at")))
    if limit is None:
        return out
    if isinstance(limit, bool):
        raise ValueError(f"limit 不接受 bool：{limit!r}")
    lim = int(limit)
    if lim < 0:
        return []
    return out[-lim:] if lim > 0 else out


def _coerce_finite_opt(val, name, *, allow_neg=True):
    if val is None:
        return None
    if isinstance(val, bool):
        raise ValueError(f"{name} 不接受 bool：{val!r}")
    try:
        fv = float(val)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} 必须是有限数值：{val!r}") from exc
    if not math.isfinite(fv) or (not allow_neg and fv < 0.0):
        raise ValueError(f"{name} 必须是有限数值：{val!r}")
    return fv


# 生效条件：now 为 None/0 等假值时取 time.time()，window_days 为真值时按 now - window_days*86400 过滤 created_at；已裁决数 verified+falsified < CER_MIN_SAMPLES 时直接返回 cer/se/two_se/significant 为 None、layer_state="insufficient" 的结果，否则按 p=verified/denom 算出 se 与 significant，significant 为假时 p<0.3 取 degraded、否则 watch，significant 为真时 p≥0.5 取 reliable、否则 watch。
def report(cg, window_days=None, now=None):
    """CER 条件有效洞见率报告（样本不足不判定）。

    CER = verified /（verified + falsified）；显著性带宽 = 2×SE，
    SE = sqrt(p(1-p)/n)。层状态：reliable / watch / degraded / insufficient。
    """
    now_v = _coerce_finite_opt(now, "now")
    now = float(now_v or time.time())
    wd_v = _coerce_finite_opt(window_days, "window_days", allow_neg=False)
    events = list_events(cg)
    if wd_v:
        lo = now - wd_v * 86400.0
        def _ev_ts(e):
            v = e.get("created_at")
            if v is None or isinstance(v, bool):
                return 0.0
            try:
                fv = float(v)
                return fv if math.isfinite(fv) else 0.0
            except (TypeError, ValueError, OverflowError):
                return 0.0
        events = [e for e in events if _ev_ts(e) >= lo]
    n = len(events)
    verified = sum(1 for e in events if e["state"] == STATE_VERIFIED)
    falsified = sum(1 for e in events if e["state"] == STATE_FALSIFIED)
    pending = sum(1 for e in events if e["state"] == STATE_PENDING)
    open_windows = sum(1 for e in events if e["window_open"])
    denom = verified + falsified
    out = {"ok": True, "action": "report", "op": "insight",
           "window_days": window_days, "recorded": n,
           "verified": verified, "falsified": falsified, "pending": pending,
           "decided": denom, "window_open_count": open_windows,
           "window_open_rate": (round(open_windows / n, 4) if n else None),
           "sample_min": CER_MIN_SAMPLES, "cer": None, "se": None, "two_se": None,
           "significant": None, "layer_state": "insufficient", "note": ""}
    if denom < CER_MIN_SAMPLES:
        out["note"] = ("样本不足（已裁决 %d < %d）：按纪律不判定层状态，"
                       "避免小样本过拟合" % (denom, CER_MIN_SAMPLES))
        return out
    p = verified / denom
    se = math.sqrt(max(0.0, p * (1.0 - p)) / denom)
    out.update({"cer": round(p, 4), "se": round(se, 4),
                "two_se": round(2 * se, 4), "significant": bool(p > 2 * se)})
    if not out["significant"]:
        out["layer_state"] = "degraded" if p < 0.3 else "watch"
    else:
        out["layer_state"] = "reliable" if p >= 0.5 else "watch"
    out["note"] = ("CER = 已验证 /（已验证 + 已证伪）；2×SE 为显著性带宽；"
                   "reliable/watch/degraded 只描述条件层有效性趋势，不构成结论")
    return out


# ---------------------------------------------------------------- outlook

# 生效条件：entry 为假值或 (entry or {}).get("layer") 为假值时返回 "unknown"，否则返回该 layer 值的 str 形式。
def _layer_of(entry):
    return str((entry or {}).get("layer") or "unknown")


# 生效条件：values 为空/假值时返回 min/p50/p90/max 全为 None 的字典，否则对 sorted(values) 取 0.0/0.5/0.9/1.0 位置的值并各自 round(·,4)。
def _quartiles(values):
    if not values:
        return {"min": None, "p50": None, "p90": None, "max": None}
    vs = sorted(values)
# 生效条件：给定 f 与闭包列表 vs，取下标 i = min(len(vs)-1, max(0, int(round(f*(len(vs)-1)))))（f 越界被夹到两端）并返回 round(vs[i], 4)；vs 为空时 min 得到 -1 的取值行为源码未做校验。
    def _q(f):
        i = min(len(vs) - 1, max(0, int(round(f * (len(vs) - 1)))))
        return round(vs[i], 4)
    return {"min": _q(0.0), "p50": _q(0.5), "p90": _q(0.9), "max": _q(1.0)}


# 生效条件：cg.index（取不到或假值时 nodes 为空、total=0 使 protected_rate 与 growth 回落 None）与 now（假值时回落 time.time()）决定 d1，float(recent_days) 参与 lo_recent 计算，window_days 透传 report 得 d2；suggestions 依序在 basis["unset"] 非零、hi_imp_unprotected 非空、no_neg 非零、pending>=3、layers["unresolved"] 非零、contextual>max(3, knowledge)、rep["layer_state"]=="insufficient" 时各自追加一条，high_importance_unprotected 取排序后前 sample_limit 项（sample_limit=0 时为空列表）。
def outlook(cg, window_days=None, sample_limit=8, recent_days=7, now=None):
    """结构洞察：D1 结构判断 + D2 盲区与趋势建议（只读）。

    D1 —— 关于**自身记忆结构**的判断：分层分布、重要度分位、保护率、验证基底
          分布、条件缺口（缺不适用条件）比例、近期增长。
    D2 —— 盲区与趋势建议：洞见层 CER 报告、未裁决堆积、unresolved/无锚点盲区、
          以及**可执行的下一步建议**（带证据与建议调用）。

    诚实边界：本函数只做**结构描述与差距定位**，不判有效性、不替调用方下结论；
    样本不足或指标缺失时返回 None / 显式缺口，而不是编一个数。
    """
    from . import security as _sec
    if isinstance(sample_limit, bool):
        raise ValueError(f"sample_limit 不接受 bool：{sample_limit!r}")
    sample_limit = max(0, int(sample_limit))
    if isinstance(recent_days, bool):
        raise ValueError(f"recent_days 不接受 bool：{recent_days!r}")
    rd = float(recent_days)
    if not math.isfinite(rd) or rd < 0.0:
        raise ValueError(f"recent_days 必须是非负有限数：{recent_days!r}")
    now_v = _coerce_finite_opt(now, "now")
    now = float(now_v or time.time())
    nodes = (getattr(cg, "index", None) or {}).get("nodes") or {}
    vis_items = [(nid, e) for nid, e in list(nodes.items())
                 if _sec.current_node_visible(cg, nid, nodes)]
    total = len(vis_items)
    layers, basis = {}, {}
    imps, protected, no_neg, recent = [], 0, 0, 0
    lo_recent = now - rd * 86400.0
    hi_imp_unprotected = []
    for nid, e in vis_items:
        e = e or {}
        layers[_layer_of(e)] = layers.get(_layer_of(e), 0) + 1
        b = str(e.get("verification_basis") or "unset")
        basis[b] = basis.get(b, 0) + 1
        raw_iv = e.get("importance")
        try:
            iv = 0.0 if (isinstance(raw_iv, bool) or raw_iv is None) else float(raw_iv)
        except (TypeError, ValueError, OverflowError):
            iv = 0.0
        if not math.isfinite(iv):
            iv = 0.0
        imps.append(iv)
        # #433：① `d1.protected` 此前只认 `protected` 位（窄：漏层保护与按分保护）⇒ 走条目口径单点；
        # ② 「高重要度」门槛改引全仓单点 protect.AUTO_PROTECT_IMPORTANCE（0.70），
        #    **不再用私有 0.9**（那会把 [0.70,0.90) 的受保护节点漏掉）。
        if protect.is_protected_entry(e or {})[0]:
            protected += 1
        elif iv >= protect.AUTO_PROTECT_IMPORTANCE:
            hi_imp_unprotected.append(nid)
        if not e.get("has_neg_conditions"):
            no_neg += 1
        ca = e.get("created_at")
        if ca is not None and not isinstance(ca, bool):
            try:
                caf = float(ca)
                if math.isfinite(caf) and caf >= lo_recent:
                    recent += 1
            except (TypeError, ValueError, OverflowError):
                pass

    events = list_events(cg)
    pending = sum(1 for x in events if x["state"] == STATE_PENDING)
    rep = report(cg, window_days=window_days, now=now)

    d1 = {
        "total": total,
        "layers": dict(sorted(layers.items(), key=lambda kv: (-kv[1], kv[0]))),
        "importance": _quartiles(imps),
        "protected": protected,
        "protected_rate": (round(protected / total, 4) if total else None),
        "verification_basis": dict(sorted(basis.items(), key=lambda kv: (-kv[1], kv[0]))),
        "missing_non_applicable": no_neg,
        "missing_non_applicable_rate": (round(no_neg / total, 4) if total else None),
        "recent_%dd" % int(recent_days): recent,
        "growth_%dd" % int(recent_days): (round(recent / total, 4) if total else None),
    }
    d2 = {
        "insight": {"recorded": rep["recorded"], "pending": rep["pending"],
                    "verified": rep["verified"], "falsified": rep["falsified"],
                    "cer": rep["cer"], "two_se": rep["two_se"],
                    "layer_state": rep["layer_state"], "sample_min": rep["sample_min"]},
        "unresolved_nodes": layers.get("unresolved", 0),
        "high_importance_unprotected": sorted(hi_imp_unprotected)[:sample_limit],
    }

    suggestions = []
    if basis.get("unset", 0):
        suggestions.append({"priority": "P0", "action": "补验证基底",
                            "evidence": "%d 个节点 verification_basis 缺失" % basis["unset"],
                            "call": 'cg(op="maintain", action="importance", apply=true)'})
    if hi_imp_unprotected:
        suggestions.append({"priority": "P0", "action": "给高重要度节点补保护/裁决",
                            "evidence": "%d 个高重要度节点未保护" % len(hi_imp_unprotected),
                            "call": 'cg(op="insight", action="verify", node_id=..., evidence=[...])'})
    if no_neg:
        suggestions.append({"priority": "P1", "action": "补不适用条件（提升可判定性）",
                            "evidence": "%d 个节点缺不适用条件" % no_neg,
                            "call": 'cg(op="maintain", action="importance", apply=true)'})
    if pending >= 3:
        suggestions.append({"priority": "P1", "action": "给堆积的洞见补外部证据",
                            "evidence": "%d 条 pending 洞见未裁决" % pending,
                            "call": 'cg(op="insight", action="list", state="pending")'})
    if layers.get("unresolved"):
        suggestions.append({"priority": "P1", "action": "把未决查询转入盲区学习闭环",
                            "evidence": "%d 条 unresolved" % layers["unresolved"],
                            "call": 'cg(op="insight", action="learn", apply=true)'})
    if layers.get("contextual", 0) > max(3, layers.get("knowledge", 0)):
        suggestions.append({"priority": "P2", "action": "归纳情境记忆为概念层",
                            "evidence": "contextual %d > knowledge %d"
                                        % (layers.get("contextual", 0),
                                           layers.get("knowledge", 0)),
                            "call": 'cg(op="consolidate", action="induce", apply=true)'})
    if rep["layer_state"] == "insufficient":
        suggestions.append({"priority": "P2", "action": "积累洞见样本后再判层状态",
                            "evidence": "已裁决 %d < %d" % (rep["decided"], rep["sample_min"]),
                            "call": 'cg(op="insight", action="report")'})

    return {"ok": True, "action": "outlook", "op": "insight",
            "d1": d1, "d2": d2, "suggestions": suggestions,
            "generated_at": now,
            "note": ("结构描述与差距定位，不判有效性；suggestions 按优先级给出，"
                     "需调用方自行执行并核对")}
