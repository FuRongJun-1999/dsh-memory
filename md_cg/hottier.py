# -*- coding: utf-8 -*-
"""md_cg · 本地热层（分库分表的第一层）——把「自我信息 + 短期记忆」固化成本地库，检索优先。

【为什么】总库 3.5 万节点，一次 `search/read` 实测 24s（成本在检索本体，不在条数）。
而 agent 每轮真正需要的，往往只有三类：
  ① 自我（self / anchor 层）——身份、价值观、状态卡，变了要立刻可见；
  ② 短期（最近 N 天的 contextual）——刚才聊了什么；
  ③ 高重要度知识（importance ≥ 阈值）——少数但常被引用。
这三类合起来只有几千条。把它们**固化**成一个本地小库（`_hot/`），检索先问它，
答不上再回总库——这就是「分库分表 + 本地优先」的最小可用形态。

【设计（白箱 + 可回滚）】
  - 热层是**派生物，不是真源**：随时可从总库重建；删掉 `_hot/` 不影响任何数据；
  - 产物三个文件（同目录 `_hot/`）：
      `hot_nodes.json`  精选节点快照（id / layer / importance / t / session / preview≤300）
      `hot_postings.json` 倒排（归一化词 → id 列表），O(1) 候选召回
      `hot_meta.json`   构建元数据（built_at / 源库 index mtime+size / 计数 / 跳过原因）
  - **过期判定**：源库 `_index.json` 的 (mtime, size) 变了 ⇒ 视为过期（外部改库/本进程写入都会推进）；
    未过期时 `ensure()` 直接复用，零成本。
  - **优先检索**：`MDCG_HOT_FIRST=1` 时，`search` 先走热层取候选并前置（去重后合并），
    meta 里带 `hot_hits` 与 `hot_built_at`；关掉即回到原行为（默认关闭，可随时回滚）。

【边界】
  - 热层检索是**词法**（归一后包含匹配 + 命中密度），不做向量/语义——它只负责「先看近的」，
    答不上就回总库，**不假装是完整检索**；
  - 不写总库、不改任何节点；短期的「整理写入」在 `scripts/sync_hot_tier.py` 里，且幂等、可软删；
  - preview 截断 300 字（只做召回与预览，正文仍回总库取）。

零第三方依赖。
"""
from __future__ import annotations

import json
import os
import re
import time

HOT_DIR = "_hot"
NODES_FILE = "hot_nodes.json"
POSTINGS_FILE = "hot_postings.json"
META_FILE = "hot_meta.json"

#: 短期记忆窗口（天）
RECENT_DAYS = 7
#: 高重要度阈值
IMPORTANCE_MIN = 0.7
#: 热层上限（防止有人把「热层」做成第二个总库）
MAX_NODES = 6000
#: preview 截断
PREVIEW_MAX = 300

# 2026-11-26：中文改 **bigram** 索引。此前是 [\u4e00-\u9fff]{1,4}——按每 4 字硬切，
# 「我们的亲密约定」被切成 ['我们的亲','密约定']，而同一词在正文里因起始位置不同被切成别的块，
# 于是长中文查询在热层里**零命中**（实测 raw hot: []），只能回落主库吃 13 秒。
# bigram 让任意两字词恒可命中，索引膨胀约 3~4 倍（本地派生文件，重建 3 秒）。
_TOKEN = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9_]{2,}")
_CJK = re.compile(r"^[\u4e00-\u9fff]+$")


def _hot_dir(root: str) -> str:
    return os.path.join(str(root or ""), HOT_DIR)


def _read_json(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def _write_json(path: str, value) -> None:
    from . import fsutil
    fsutil.atomic_write(path, json.dumps(value, ensure_ascii=False))


def _is_sensitive_for_hot(sens) -> bool:
    """是否禁止写入明文热层（SEC-01）：加密档（private/secret 及变体）、restricted 或未知密级均 fail-closed 跳过。"""
    if sens is None or sens == "":
        return False
    from . import crypto as _cr
    if _cr.is_encrypted_level(sens):
        return True
    return _cr.normalize_sensitivity(sens) not in ("public", "internal")


def _node_visible_for_hot(cg, nid: str, rec: dict) -> bool:
    """热层条目的基线可见性判定（SEC-01）：拒绝敏感、已删或当前身份不可读的节点。"""
    if _is_sensitive_for_hot((rec or {}).get("sensitivity")):
        return False
    if cg is None:
        return True
    nodes = (getattr(cg, "index", None) or {}).get("nodes")
    if isinstance(nodes, dict) and nid not in nodes:
        return False
    from . import security as _sec
    return _sec.node_visible(cg, nid)


def _dir_stamp(path: str) -> str:
    """目录戳：条目数 + 总字节 + 最新 mtime。追加写（文件数不变、大小变）也能看见。"""
    try:
        names = os.listdir(path)
    except OSError:
        return ""
    total = 0
    newest = 0
    for name in names:
        fp = os.path.join(path, name)
        try:
            st = os.stat(fp)
        except OSError:
            continue
        total += int(st.st_size)
        newest = max(newest, int(getattr(st, "st_mtime_ns", st.st_mtime * 1e9)))
    return "n=%d:bytes=%d:mt=%d" % (len(names), total, newest)


def source_stamp(root: str) -> str:
    """源库戳：`_index.json` 与 `_index_log/` 的合成戳。变即过期。

    为什么要两块：索引是**派生物**，`_index.json` 只由 compact/close 落盘，
    而每次写入都会往 `_index_log/` 追加。只认 `_index.json` 会在
    「刚写完但没 compact」的窗口里判「未过期」，热层就会漏掉最新写入。
    `_index_log/` 用「条目数 + 总字节 + 最新 mtime」而非目录自身 mtime——
    追加写不增加条目数，目录 mtime 也不一定变（实测同一 flush 前后戳相同）。
    两者都缺 ⇒ `missing`（调用方应按「无法判定」处理，即重建）。
    """
    base = str(root or "")
    parts = []
    fp = os.path.join(base, "_index.json")
    try:
        st = os.stat(fp)
        parts.append("_index.json:%d:%d" % (int(getattr(st, "st_mtime_ns", st.st_mtime * 1e9)), int(st.st_size)))
    except OSError:
        pass
    d = os.path.join(base, "_index_log")
    if os.path.isdir(d):
        seg = _dir_stamp(d)
        if seg:
            parts.append("_index_log:" + seg)
    return "|".join(parts) if parts else "missing"


def tokens(text) -> list:
    """归一化词元（与检索面同口径：fold_variants 先做 NFKC+casefold+繁简折叠）。"""
    try:
        from . import routing as _rt
        s = _rt.fold_variants(text)
    except Exception:
        s = str(text or "").lower()
    out = []
    for raw in _TOKEN.findall(s):
        raw = raw.strip()
        if not raw:
            continue
        if _CJK.match(raw):
            if len(raw) <= 2:
                out.append(raw)
            else:
                out.extend(raw[i:i + 2] for i in range(len(raw) - 1))
        else:
            out.append(raw)
    return out


def build(cg, *, recent_days: int = RECENT_DAYS, importance_min: float = IMPORTANCE_MIN,
          max_nodes: int = MAX_NODES, cooling_window_s: float = 7 * 86400) -> dict:
    """从总库重建热层（幂等；一次遍历）。返回 meta。"""
    root = getattr(cg, "root", "")
    nodes = (getattr(cg, "index", {}) or {}).get("nodes") or {}
    now = time.time()
    cutoff = now - recent_days * 86400
    picked = {}
    # 增量复用（2026-11-14，目标①）：既有热层里 content_hash 未变的节点**不重读正文**。
    # 实测全量重建 3.2s，其中约 3s 是 6000 次 cg.get 读盘；跳过未变节点即可。
    _prev_nodes = {}
    try:
        _ph = load(root)
        if _ph and isinstance(_ph.get("nodes"), dict):
            _prev_nodes = _ph["nodes"]
    except Exception:
        _prev_nodes = {}
    unreadable = 0
    skipped_sens_pre = 0
    skipped_sensitive = 0
    skipped_sens_ids = set()
    cooled_ids = set()
    truncated = False
    from .knowledge_usage import cooling_candidates
    for item in cooling_candidates(root, nodes, now=now, window_s=cooling_window_s):
        cooled_ids.add(str(item.get("node_id")))
    # 两遍：① 自我/锚点**永不因上限被挤掉**；② 其余按 (importance, 时间) 优先序取。
    priority = []
    for nid in list(nodes):
        e = nodes.get(nid) or {}
        if _is_sensitive_for_hot(e.get("sensitivity")):
            skipped_sens_pre += 1
            skipped_sensitive += 1
            skipped_sens_ids.add(nid)
            continue
        layer = str(e.get("layer") or "")
        if nid in cooled_ids:
            continue
        imp = float(e.get("importance") or 0.0)
        ts = float(e.get("t") or e.get("created_at") or e.get("last_access") or 0.0)
        # 常驻（2026-11-16 使用者裁定）：标了 `常驻` 的节点**永远在热层**——
        # 理论真源不能因为「不新、不重要度不够」被挤出去。
        # 起因：智能论 3.4 §1.6.3 五红线只在 doc_* 切片里、切片又进不了热层，
        # 结果「天天看书却把母语丢了」——检索永远从工作记录起步，不从理论起步。
        _tags = e.get("tags") or []
        if isinstance(_tags, str):
            _tags = [_tags]
        if any(str(t) == "常驻" for t in _tags):
            priority.append((3, nid, layer, imp, ts))
        elif layer in ("self", "anchor"):
            priority.append((2, nid, layer, imp, ts))
        elif layer == "contextual" and ts >= cutoff:
            priority.append((1, nid, layer, imp, ts))
        elif imp >= importance_min:
            priority.append((0, nid, layer, imp, ts))
    # 组内：高重要度 + 新近 优先；组间：self/anchor > 近期情景 > 高重要度知识
    priority.sort(key=lambda r: (-r[0], -r[3], -r[4]))
    from . import crypto as _cr
    for _grp, nid, layer, imp, ts in priority:
        if len(picked) >= max_nodes:
            truncated = True
            break
        try:
            node = cg.get(nid)
        except Exception:
            unreadable += 1
            continue
        if not node:
            unreadable += 1
            continue
        fm = node.get("frontmatter") or {}
        _ev = nodes.get(nid) or {}
        _raw_sens = fm.get("sensitivity") or _ev.get("sensitivity") or ""
        if _is_sensitive_for_hot(_raw_sens) or fm.get("encrypted"):
            skipped_sensitive += 1
            skipped_sens_ids.add(nid)
            continue
        body = str(node.get("content") or "")
        if body.lstrip().startswith(_cr.ENC_PREFIX):
            skipped_sensitive += 1
            skipped_sens_ids.add(nid)
            continue
        _norm_sens = _cr.normalize_sensitivity(_raw_sens) if _raw_sens else "internal"
        _raw_alias = fm.get("aliases") or fm.get("alias") or []
        if isinstance(_raw_alias, str):
            _raw_alias = [_raw_alias]
        _aliases = [str(x) for x in (_raw_alias or []) if str(x).strip()]
        _raw_tags = fm.get("tags") if "tags" in fm else (_ev.get("tags") or [])
        if isinstance(_raw_tags, str):
            _raw_tags = [_raw_tags]
        _tags_list = [str(t) for t in (_raw_tags or [])]
        _h = str(_ev.get("content_hash") or "")
        _pv = _prev_nodes.get(nid) or {}
        if (_h and _pv and str(_pv.get("content_hash") or "") == _h
                and _pv.get("preview")
                and not _is_sensitive_for_hot(_pv.get("sensitivity"))
                and _pv.get("sensitivity") == _norm_sens
                and _pv.get("tags") == _tags_list):
            picked[nid] = dict(_pv)
            continue
        picked[nid] = {
            "id": nid,
            "layer": layer or fm.get("layer") or "",
            "importance": float(fm.get("importance") or imp or 0.0),
            "t": ts,
            "session": fm.get("session") or "",
            "sensitivity": _norm_sens,
            "tags": _tags_list,
            # 2026-11-26：aliases（标题/别名）拼在 preview 最前——「回礼」这种查询
            # 打的正是篇名，而 preview 原先只有正文，篇名不在索引里 ⇒ 搜全名命中不到本篇。
            "preview": ((("【" + "/".join(str(x) for x in _aliases) + "】") if _aliases else "")
                        + re.sub(r"\s+", " ", body).strip())[:PREVIEW_MAX],
            "content_hash": _h,
        }
    # 兜底口径：self/anchor 若仍因上限被挤掉（理论不该发生），显式记为 truncated
    missing_self = [n for (_g, n, L, _i, _t) in priority
                    if L in ("self", "anchor") and n not in picked and n not in skipped_sens_ids]
    if missing_self:
        truncated = True
    postings = {}
    for nid, rec in picked.items():
        for tok in set(tokens(rec.get("preview") or "")):
            postings.setdefault(tok, []).append(nid)
    meta = {
        "built_at": now,
        "source_stamp": source_stamp(root),
        "recent_days": recent_days,
        "importance_min": importance_min,
        "nodes": len(picked),
        "index_fp": _index_fp(nodes),
        "tokens": len(postings),
        "skipped_layer": max(0, len(nodes) - len(priority) - skipped_sens_pre),
        "skipped_sensitive": skipped_sensitive,
        "unreadable": unreadable,
        "truncated": bool(truncated),
        "cooled": len(cooled_ids),
        "layers": {L: sum(1 for r in picked.values() if r["layer"] == L)
                   for L in sorted({r["layer"] for r in picked.values()})},
    }
    d = _hot_dir(root)
    _write_json(os.path.join(d, NODES_FILE), picked)
    _write_json(os.path.join(d, POSTINGS_FILE), postings)
    _write_json(os.path.join(d, META_FILE), meta)
    return meta


def load(root: str):
    """读热层（缺失返回 None）。"""
    d = _hot_dir(root)
    nodes = _read_json(os.path.join(d, NODES_FILE))
    postings = _read_json(os.path.join(d, POSTINGS_FILE))
    meta = _read_json(os.path.join(d, META_FILE))
    if not isinstance(nodes, dict) or not isinstance(postings, dict) or not isinstance(meta, dict):
        return None
    return {"nodes": nodes, "postings": postings, "meta": meta}


def _index_fp(nodes) -> str:
    """索引指纹：节点 id 集合的短哈希（O(n)，~毫秒级）。

    用途：判断「库里的节点集合变没变」——比文件 mtime/size 稳（不随轮转抖动），
    比全量重建便宜（全量 3.2s）。新增/删除节点 ⇒ 指纹变 ⇒ 重建；仅改标签 ⇒ 指纹不变 ⇒ 复用。
    """
    import hashlib
    h = hashlib.sha1()
    for nid in sorted(nodes):
        h.update(str(nid).encode("utf-8", "replace"))
        h.update(b"\n")
    return h.hexdigest()[:16]


def _root_of(x):
    """库对象或库根字符串 → 库根（统一 is_fresh/ensure/search 的入参口径）。"""
    return x if isinstance(x, str) else str(getattr(x, "root", "") or "")


def is_fresh(x, ttl_s=None, hot=None) -> bool:
    """热层是否新鲜（2026-11-14 重写）。

    判据优先级：
      ① 传库对象且 meta 有 index_fp ⇒ **比节点集合指纹**（增删节点即变；仅改标签不变）。
         这是最稳的一层：文件 mtime/size 会随轮转抖动，指纹不会。
      ② 否则比 source_stamp（源库戳）相等。
      ③ 都不成立时，构建后经过的秒数 < ttl（缺省 MDCG_HOT_TTL_S=600）也算新鲜——
         **只用于兜底**，避免在拿不到指纹时每次重建（实测每轮多 3 秒）。
    """
    root = _root_of(x)
    # hot 可传入已 load 的结果：热层三份 JSON 合计 ~13 MB，单次 load 实测 ~100 ms，
    # 判「新鲜」与「检索」若各 load 一次，读路径会被判据本身拖慢一倍（2026-11-22 实测）。
    h = hot if hot is not None else load(root)
    if not h:
        return False
    meta = h["meta"] or {}
    nodes = (getattr(x, "index", {}) or {}).get("nodes") if not isinstance(x, str) else None
    if nodes is not None and meta.get("index_fp"):
        return meta["index_fp"] == _index_fp(nodes)
    cur = source_stamp(root)
    if cur != "missing" and meta.get("source_stamp") == cur:
        return True
    if ttl_s is None:
        try:
            ttl_s = float(__import__("os").environ.get("MDCG_HOT_TTL_S", "600"))
        except ValueError:
            ttl_s = 600.0
    try:
        age = __import__("time").time() - float(meta.get("built_at") or 0.0)
    except (TypeError, ValueError):
        return False
    return 0 <= age < ttl_s


def ensure(cg, force=False, **kw):
    """取热层；不新鲜则重建。入参可传库对象（推荐）或库根字符串。

    2026-11-14 修：新鲜判据改走 is_fresh(cg)（支持对象 + TTL），
    此前 ensure 用 source_stamp(root) 只认戳 ⇒ 每写一条就重建，实测每轮多耗 3–4 秒。
    """
    root = _root_of(cg)
    h = load(root)
    if h and not force and is_fresh(cg):
        return dict(h["meta"], reused=True)
    return dict(build(cg, **kw), reused=False)


def search(cg, query: str, *, k: int = 10, root: str = "", hot=None, visible_fn=None) -> dict:
    """热层词法检索。返回 {items, meta}；未命中返回空列表（不抛错）。

    hot：可传入已 load 的热层，避免重复反序列化（单次 ~100 ms，见 is_fresh 注释）。
    SEC-01：每条命中均经 `_node_visible_for_hot(cg, nid, rec)` 校验（拒绝加密/受限/已删/无权节点），
    并支持调用方传入 `visible_fn(nid, rec)`（或单参 `visible_fn(nid)`）叠加域隔离与过滤条件。
    """
    root = root or getattr(cg, "root", "")
    h = hot if hot is not None else load(root)
    if not h:
        return {"items": [], "meta": {"available": False}}
    q = tokens(query)
    if not q:
        return {"items": [], "meta": {"available": True, "reason": "empty_query"}}
    score = {}
    for tok in set(q):
        for nid in h["postings"].get(tok, []):
            score[nid] = score.get(nid, 0.0) + 1.0
            # 2026-11-26：篇名命中加权。preview 头 40 字是 aliases/标题——
            # 问「回礼」时该先给《回礼》，而不是给正文里顺带提到「回礼」的另一篇。
            _pv = str((h["nodes"].get(nid) or {}).get("preview") or "")[:40]
            if tok in _pv:
                score[nid] = score[nid] + 1.0
    if not score:
        return {"items": [], "meta": {"available": True, "reason": "no_token_hit",
                                        "built_at": h["meta"].get("built_at")}}
    # 层加权：自我/锚点优先（这正是「先看自己与近的」）
    w = {"self": 2.0, "anchor": 1.8, "knowledge": 1.2, "structural": 1.0,
         "contextual": 1.0}
    ranked = sorted(score.items(), key=lambda kv: -(kv[1] * w.get(h["nodes"].get(kv[0], {}).get("layer"), 1.0)))
    vis_arity = 2
    if visible_fn is not None:
        try:
            import inspect as _inspect
            sig = _inspect.signature(visible_fn)
            pos = [p for p in sig.parameters.values()
                   if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
            has_var = any(p.kind == p.VAR_POSITIONAL for p in sig.parameters.values())
            if not has_var and len(pos) == 1:
                vis_arity = 1
        except (TypeError, ValueError):
            vis_arity = 2
    items = []
    limit = max(0, int(k))
    for nid, s in ranked:
        if len(items) >= limit:
            break
        rec = h["nodes"].get(nid) or {}
        if not _node_visible_for_hot(cg, nid, rec):
            continue
        if visible_fn is not None:
            try:
                ok_vis = bool(visible_fn(nid) if vis_arity == 1 else visible_fn(nid, rec))
            except Exception:
                ok_vis = False
            if not ok_vis:
                continue
        # 用字典字面量而非「索引键赋值」：后者会被 #416 守卫认作索引条目写点，需双向登记；
        items.append({**rec, "hot_score": round(s, 4)})
    return {"items": items, "meta": {"available": True, "built_at": h["meta"].get("built_at"),
                                     "candidates": len(score), "total": h["meta"].get("nodes")}}