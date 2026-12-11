# -*- coding: utf-8 -*-
"""md_cg · 主动遗忘闸门（写入情景层前的三问筛选）

理论出处（全部来自本仓已有文档）：

  · `memory_score.md:12`
      J 判断引擎 9-10 档 = 「独立元认知 + **主动遗忘**」；灵枢正因「无主动遗忘」
      停在 8.0。→ 主动遗忘是 J 维上 9 分的门槛项，不是可选优化。
  · `docs/白箱智能系列·第五篇:174-180`
      「把经历兑换成结构…整理完之后记忆库变小了，但信息量反而更可用——
      噪音被扔掉了，骨架被留下。」
  · AEIS 工具表 `docs/mdcg/tool_table_v0.3.0.md:15-19`
      `prefeed`（H1 新奇检测 → 高新奇输入当场强化编码）、
      `pattern_separation`（H3 扫描相似节点对）、
      `nightly_cleanup`（知识层夜间整理、无边孤岛降级）。
      本模块 = 这三件事的**写入侧前置版**：不等夜间整理，写之前就裁决。
  · `docs/theory/智能的公理化基石.md:758-763` —— **诚实边界**
      「信息差与热力学熵之间只能进行结构类比，不应宣称数学同构」。
      故本模块一律称「自信息代理 / 惊奇度」，**不称香农熵**，也不做熵的物理断言。

三问 → 四态裁决（对齐白箱四态，落库动作分四种）：

    Q1 重复？    redundancy  = 新内容被既有同层节点覆盖的最大比例（bigram 覆盖率）
    Q2 重要？    importance  = 显式 hint 优先，否则启发式（新奇/来源/长度）
    Q3 惊奇？    self_info   = -log2(dup + ε)（bit，**代理量**，非香农熵）

    ACCEPT 写入      /  MERGE 并入既有（不新增，强化既有节点）
    DROP   丢弃      /  DEFER 待定（不写，留痕待复核）

裁决顺序（**顺序即语义**）：
    1) 重要度 ≥0.7            → ACCEPT（保护优先）
    2) 确定性内部产生 且 冗余 → DROP  ← 先于 MERGE：机器例行输出再"重复"也只是
                                        噪音，不该去强化既有记忆（否则例行日志
                                        会把普通记忆刷成高重要性）
    3) 冗余 ≥0.85             → MERGE ← 外部/未知来源的重复 = 又一次确认，强化
    4) 半重复 且 未触发保护   → DEFER ← 与重要度无关：半重复是「变更确认」的输入端
    5) 重要度 ≥0.30           → ACCEPT
    6) 新信息 ≥0.15           → ACCEPT
    7) 其余                   → DEFER

一切裁决都写进 `_forgetting.jsonl`（append-only），可审计：
「这条为什么没被记住」和「为什么被记住」同样有据可查。
"""
import hashlib
import json
import math
import os
import threading
import time

from . import lifecycle, nodefile, protect
from . import crypto
from . import fsutil as _fsutil
from . import security as _security
from .fsutil import append_jsonl, atomic_write, publish, read_jsonl
from .mdcg import bigrams

# ---------------------------------------------------------------- 判据常量

DUP_MERGE = 0.85            # 重复度 ≥ 此值 → MERGE
DUP_DROP = 0.60             # 重复度 ≥ 此值 → 进入 DROP / DEFER 判据
NOVELTY_MIN = 0.15          # 新信息 < 此值 → 视为无新信息
IMPORTANCE_MIN = 0.30       # 重要度 < 此值 → 不予写入
PROTECT_IMPORTANCE = 0.70   # 对齐 tool_table：≥0.7 触发不可遗忘保护
MAX_BITS = 4.0              # 自信息归一化上限（dup=0 时 4.0 bit）
EPS = 0.0625                # 自信息平滑（避免 dup=0 时取 log(0)）
MAX_COMPARE = 240           # 单次重复检测的**下限**（写入非热路径）
# issue #929 问题4（2026-11-14）：同层池 >240 时纯截断 ⇒ 漏比且调用方只看到 truncated。
# 改为**自适应上限**：池大时按比例放大，封顶 MAX_COMPARE_CAP（单点 ~38µs，1200 次 ≈ 46ms，
# 写路径可接受）。仍超出上限才标 truncated（如实，不静默）。
MAX_COMPARE_CAP = 1200      # 自适应上限的**缺省**封顶（防病态大池拖垮写路径）
# 运行期开关（复核意见：常量无法回退）：MDCG_MAX_COMPARE_CAP 覆盖，
# 设成 240 即等价旧行为（硬截断）；设成 0 或负数 ⇒ 关掉自适应，回到 240。


def _max_compare_cap() -> int:
    import os as _os
    try:
        # 缺省写成字面量 "1200"（与 config_registry 登记一致）；常量仍在，供文档与旧引用
        v = int(_os.environ.get("MDCG_MAX_COMPARE_CAP", "1200"))
    except ValueError:
        return MAX_COMPARE_CAP
    return v if v > MAX_COMPARE else MAX_COMPARE


# 生效条件：candidate_total 为正整数时返回本次实际比对上限——池 ≤240 原样；否则按池半量放大并封顶
def _adaptive_limit(candidate_total: int) -> int:
    n = int(candidate_total or 0)
    if n <= MAX_COMPARE:
        return MAX_COMPARE
    # 池超过下限 ⇒ **尽量全比**（只受 CAP 约束）：半量放大仍会在 240–480 区间继续截断，
    # 与「不漏比」的目标相悖。单点 ~38µs，1200 次 ≈ 46ms，写路径可接受。
    return min(_max_compare_cap(), n)

# 来源类型 → 权重（确定性内部产生 = 低权；外部惊奇 = 高权）
SOURCE_WEIGHT = {
    "external_surprising": 1.00,
    "unknown": 0.60,
    "self_generated": 0.50,
    "internal_deterministic": 0.25,
}
EXTERNAL_ROLES = ("user",)
INTERNAL_ROLES = ("command", "tool-output", "edit", "system")
# 注意：文科的 textbook/public_kb **不在此列**——它们是「权威来源表述一致」，
# 不是「内部确定性产生」，故仍按外部来源计权（见 source_kind）。
DETERMINISTIC_BASIS = ("data", "measurement", "compiler", "test", "formal_proof")

LOG_FILE = "_forgetting.jsonl"

# 合并面「新正文去向」/「归属并列」的常量（B3 / H3，2026-09-30）
MERGE_SOURCES_KEEP = 20         # fm.merge_sources 只保留最近 N 条「新写入方归属」
AGG_MARK = "聚合"               # 聚合行标记（与 writelimit.converge_into 同款）


# ---------------------------------------------------------------- 三问

# 生效条件：role 与 verification_basis 各自经 str(x or "").strip().lower() 后按序判——role 命中模块常量 EXTERNAL_ROLES 返回 "external_surprising"；否则 role 命中 INTERNAL_ROLES、或两者都不命中前者时 verification_basis 命中 DETERMINISTIC_BASIS，返回 "internal_deterministic"；否则 role 为 "assistant"/"agent" 返回 "self_generated"；全不命中返回 "unknown"。
def source_kind(role=None, verification_basis=None):
    """Q3 的来源面：内部确定性产生 vs 外部惊奇来源。"""
    r = str(role or "").strip().lower()
    vb = str(verification_basis or "").strip().lower()
    if r in EXTERNAL_ROLES:
        return "external_surprising"
    if r in INTERNAL_ROLES:
        return "internal_deterministic"
    if vb in DETERMINISTIC_BASIS:
        return "internal_deterministic"
    if r in ("assistant", "agent"):
        return "self_generated"
    return "unknown"


# 生效条件：new_grams 为空集（假值）时返回 0.0；非空时返回 len(new_grams & body_grams)/len(new_grams)。
def _coverage(new_grams, body_grams):
    if not new_grams:
        return 0.0
    return len(new_grams & body_grams) / float(len(new_grams))


# CCG 六要素的固定标签：所有节点都一样，属**模板骨架而非内容**。
# 不剥离它们，任何两条记忆都会因共享 `# 功能名：`/`# 生效条件：` 而虚高重复度
# （实测：两条毫不相关的记忆 dup≈0.33，全部来自模板）。故重复检测只看"值"。
# 标签集合同源于 nodefile.CCG_MARKS（真源单点，issue #183）——勿再复制第二份字面量。
_TEMPLATE_LABELS = tuple(nodefile.CCG_MARKS)


# 生效条件：content 为 None 或假值时按 "" 处理，结果为空串；否则逐行剥离 "#" 与 _TEMPLATE_LABELS 标签后以 "" 直接拼接。
def payload(content):
    """剥离 CCG 固定标签后的**内容骨架**（保留字段值，丢弃字段名与标记）。"""
    out = []
    for line in (content or "").splitlines():
        s = line.strip()
        if s.startswith("#"):
            s = s.lstrip("#").strip()
            for lab in _TEMPLATE_LABELS:
                if s.startswith(lab):
                    s = s[len(lab):].lstrip("：: ").strip()
                    break
        if s:
            out.append(s)
    return "".join(out)


# 生效条件：node_id 为真值且 cg.index 的 nodes 中已有该 id 时返回该 id（本次写入是覆写既有同 id 节点）；node_id 为空、cg 无 index 或取 index 抛异常、id 不在索引中时返回 None。
def prior_node(cg, node_id):
    """本次写入是否为**覆写既有同 id 节点**——返回既有 id 或 None（存在性判据单点）。

    P-9b(a) 根因（探针实测）：同 id 覆写时 `redundancy(exclude=node_id)` 自排除
    （「不与自身比正文」本身正确），但该层若只此一个节点 ⇒ `compared=0`、
    `duplicate_with=None`、`duplicate_ratio=0.0`——裁决里「覆写」与「全新写入」
    **完全不可区分**（审计面全 null，静默洞）。存在性判据收敛在此一处：`assess`
    的 entropy 标注与直写路径的返回体共用，不各写一份。

    #415 同族更正（2026-10-16，**推翻原边界描述**）：本函数原判据裸读 `cg.index`（无探活），
    原注说「陈旧时最坏漏标一次覆写提示，不影响落盘」——**实测不成立**：它同时是
    `rollback.preimage_for` 的**前置闸**（`prior_node(cg, target) is None` ⇒ 直接返回 None），
    误判会让「执行时点前像」整个不拍、变更单的执行时点回滚载荷为空——**是写路径决策**，
    不是读面提示。故它并入 T1：判前经**集合形态的探活单点** `protect.known_nodes(cg)`。
    """
    if not node_id:
        return None
    try:
        return node_id if node_id in protect.known_nodes(cg) else None
    except Exception:
        return None


# 生效条件：node_id 为真值且 cg.get(node_id) 返回真值时返回覆盖度（_coverage(bigrams(payload(content)), bigrams(payload(既有正文)))，1.0＝逐字同构的重写）；node_id 为空、节点取不到、既有正文为空时返回 None。
def self_coverage(cg, node_id, content):
    """「本次正文 vs 同 id 既有正文」的覆盖度（1.0 = 内容等同的重写）。

    与 `redundancy` 共用同一套骨架（payload/bigrams/_coverage），不另写一份
    重复度算法；差别只在比较对象是**自己**（故不适用 exclude）。用途：同 id
    覆写时回答「这次是空写还是真改了」（P-9b(a) 提示的主体信息）。
    """
    try:
        node = cg.get(node_id)
    except Exception:
        node = None
    if not node:
        return None
    body = bigrams(payload(node.get("content") or ""))
    if not body:
        return None
    return round(_coverage(bigrams(payload(content)), body), 4)


def _redundancy_access_key(cg):
    """Access-scope + DEK fingerprint witness for the forgetting bigram cache.

    Any change to the DEK (lock/unlock/rotate) or principal identity/clearance/
    session/role/admin/expiry MUST invalidate all cached payload bigrams so
    encrypted or inaccessible nodes are never served stale.
    """
    dek = getattr(cg, "dek", None)
    if isinstance(dek, (bytes, bytearray, memoryview)):
        dek_fp = hashlib.sha256(bytes(dek)).digest()
    elif dek:
        dek_fp = hashlib.sha256(str(dek).encode("utf-8")).digest()
    else:
        dek_fp = None
    principal = getattr(cg, "principal", None)
    if principal is None:
        return (dek_fp, None)
    expires = getattr(principal, "expires_at", None)
    expired = bool(expires and expires <= time.time())
    layers_allow = getattr(principal, "layers_allow", None)
    if isinstance(layers_allow, (list, set, frozenset, tuple)):
        layers_key = tuple(sorted(str(x) for x in layers_allow))
    else:
        layers_key = layers_allow
    return (
        dek_fp,
        expired,
        getattr(principal, "tenant", None),
        getattr(principal, "actor", None),
        getattr(principal, "session", None),
        getattr(principal, "clearance", None),
        getattr(principal, "role", None),
        bool(getattr(principal, "can_admin", False)),
        bool(getattr(principal, "can_write", False)),
        layers_key,
    )


def _can_use_bigram_index(cg):
    """Exact incremental bigram index eligibility check.

    Eligible ONLY for real cache-backed engines (`_read_cache` + `_DirtyDict`
    with write_gen/path_gen/broad_gen + dict `index["nodes"]`). Falls back
    cleanly to the linear path for mock/stub `cg` objects, `MDCG_READ_CACHE=0`,
    or instances whose `get`/`_readable`/`_open_content` methods were
    monkey-patched.
    """
    dirty = getattr(cg, "_dirty", None)
    if (not hasattr(cg, "_read_cache")
            or dirty is None
            or not hasattr(dirty, "write_gen")
            or not hasattr(dirty, "path_gen")
            or not hasattr(dirty, "broad_gen")):
        return False
    inst_dict = getattr(cg, "__dict__", None)
    if isinstance(inst_dict, dict):
        if ("get" in inst_dict or "_readable" in inst_dict
                or "_open_content" in inst_dict):
            return False
    idx = getattr(cg, "index", None)
    return isinstance(idx, dict) and isinstance(idx.get("nodes"), dict)


_BIGRAM_INIT_LOCK = threading.Lock()


class _LayerBigramIndex:
    """Per-layer incremental inverted bigram index for exact `redundancy()`.

    Maintains `bigram -> set(nid)` postings and `nid -> payload bigrams` for
    all readable non-empty nodes in one layer (or all layers when `layer_key`
    is `""`). `doc_pos` mirrors `cg.index["nodes"]` insertion order so tie-
    breaking matches the linear scan's strict `cov > best["max"]`.
    """

    __slots__ = (
        "layer_key",
        "_lock",
        "initialized",
        "write_gen",
        "total_nodes_seen",
        "layer_nids",
        "doc_pos",
        "docs",
        "doc_meta",
        "skipped",
        "retry_nids",
        "postings",
    )

    def __init__(self, layer_key):
        self.layer_key = layer_key
        self._lock = threading.RLock()
        self.initialized = False
        self.write_gen = -1
        self.total_nodes_seen = -1
        self.layer_nids = set()
        self.doc_pos = {}
        self.docs = {}
        self.doc_meta = {}
        self.skipped = {}
        self.retry_nids = set()
        self.postings = {}

    def _remove_doc(self, nid):
        grams = self.docs.pop(nid, None)
        self.doc_pos.pop(nid, None)
        self.doc_meta.pop(nid, None)
        if grams is None:
            return
        postings = self.postings
        for g in grams:
            p = postings.get(g)
            if p is not None:
                p.discard(nid)
                if not p:
                    del postings[g]

    def _add_doc(self, nid, pos, grams, meta):
        self.docs[nid] = grams
        self.doc_pos[nid] = pos
        self.doc_meta[nid] = meta
        postings = self.postings
        for g in grams:
            p = postings.get(g)
            if p is None:
                postings[g] = {nid}
            else:
                p.add(nid)

    def sync(self, cg, raw_nodes, dirty):
        # Serialize sync() under self._lock (A1-03): concurrent syncs across a
        # write previously interleaved _remove_doc/_add_doc and could commit
        # write_gen == dirty.write_gen over stale docs/postings permanently.
        with self._lock:
            for _attempt in range(2):
                # Capture write_gen & broad_gen BEFORE snapshotting raw_nodes
                # so any concurrent write during sync advances dirty past
                # gen_before and prevents committing stale postings as fresh.
                gen_before = dirty.write_gen
                broad_before = dirty.broad_gen
                if (self.initialized
                        and self.write_gen == gen_before
                        and self.total_nodes_seen == len(raw_nodes)
                        and not self.retry_nids):
                    return

                # W7 G1a concurrency guard: snapshot live nodes dict before iterating.
                nodes_snap = dict(raw_nodes)
                layer_key = self.layer_key
                path_gen = dirty.path_gen

                new_layer_nids = set()
                docs = self.docs
                doc_pos = self.doc_pos
                doc_meta = self.doc_meta
                skipped = self.skipped
                retry_nids = self.retry_nids

                pos = 0
                for nid, entry in nodes_snap.items():
                    e = entry or {}
                    if layer_key and str(e.get("layer") or "") != layer_key:
                        continue
                    new_layer_nids.add(nid)
                    path = e.get("path")
                    sens = e.get("sensitivity")
                    sess = e.get("session")
                    valid_path = isinstance(path, str) and bool(path)
                    p_gen = path_gen.get(path, 0) if valid_path else -1

                    meta = doc_meta.get(nid)
                    if (meta is not None and valid_path
                            and meta[1] == path and meta[2] == sens and meta[3] == sess
                            and p_gen <= meta[0]):
                        doc_pos[nid] = pos
                        pos += 1
                        continue

                    if nid not in retry_nids:
                        smeta = skipped.get(nid)
                        if (smeta is not None and valid_path
                                and smeta[1] == path and smeta[2] == sens
                                and smeta[3] == sess and p_gen <= smeta[0]):
                            pos += 1
                            continue

                    if nid in docs:
                        self._remove_doc(nid)
                    skipped.pop(nid, None)
                    retry_nids.discard(nid)

                    tf_before = _fsutil.TRANSIENT_READ_FAILURES
                    errored = False
                    try:
                        node = cg.get(nid, probe=False)
                    except Exception:
                        node = None
                        errored = True
                    # Re-read entry metadata after cg.get (MdCGSecure._readable may
                    # backfill e["sensitivity"] in place on first read).
                    sens_after = e.get("sensitivity")
                    sess_after = e.get("session")
                    if not node:
                        if errored or _fsutil.TRANSIENT_READ_FAILURES != tf_before:
                            # C-3: never negatively cache transient read failures.
                            retry_nids.add(nid)
                        else:
                            skipped[nid] = (gen_before, path, sens_after, sess_after)
                        pos += 1
                        continue
                    body = bigrams(payload(node.get("content") or ""))
                    if not body:
                        skipped[nid] = (gen_before, path, sens_after, sess_after)
                        pos += 1
                        continue
                    self._add_doc(nid, pos, body, (gen_before, path, sens_after, sess_after))
                    pos += 1

                gone = self.layer_nids - new_layer_nids
                if gone:
                    for nid in gone:
                        if nid in docs:
                            self._remove_doc(nid)
                        skipped.pop(nid, None)
                        retry_nids.discard(nid)

                self.layer_nids = new_layer_nids
                if (dirty.write_gen == gen_before
                        and dirty.broad_gen == broad_before
                        and len(raw_nodes) == len(nodes_snap)):
                    self.total_nodes_seen = len(nodes_snap)
                    self.write_gen = gen_before
                    self.initialized = True
                    return
                # Generation drifted during sync: leave write_gen uncommitted
                # so the retry (or the next sync) re-scans mutated entries.
                self.write_gen = -1
                self.total_nodes_seen = -1
                self.initialized = False

    def query(self, new, exclude=None):
        """Exact Rare-First Prefix-Filter + Dynamic Upper-Bound Branch-and-Bound.

        Sort active query bigrams g_0..g_{k-1} by ascending posting-list length
        |L(g_0)| <= ... <= |L(g_{k-1})|. Every doc is evaluated for its exact
        overlap the first time it is encountered (`seen`), so at step j every
        unseen doc d can share bigrams ONLY from `rem_set = {g_j..g_{k-1}}`
        (size R = k - j):
            |Q & B_d| = |rem_set & B_d| <= min(R, |B_d|).
        Stopping when R < best_ov (or R == best_ov and best_pos == 0) is
        provably exact (no unseen doc can beat best_ov or win an earlier-order
        tie). Tie-breaking strictly selects the smallest `doc_pos` (matching
        the linear scan's `cov > best["max"]`).
        """
        with self._lock:
            return self._query_locked(new, exclude=exclude)

    def _query_locked(self, new, exclude=None):
        layer_nids = self.layer_nids
        candidate_total = len(layer_nids) - (
            1 if exclude is not None and exclude in layer_nids else 0
        )
        docs = self.docs
        compared = len(docs) - (
            1 if exclude is not None and exclude in docs else 0
        )
        if compared == 0:
            stats = {
                "posting_lists_total": 0,
                "posting_lists_scanned": 0,
                "docs_scored": 0,
                "docs_pruned": 0,
                "early_stopped": False,
            }
            return {
                "max": 0.0,
                "with": None,
                "jaccard": 0.0,
                "compared": 0,
                "candidate_total": candidate_total,
            }, stats

        postings = self.postings
        active = []
        for g in new:
            p = postings.get(g)
            if p:
                # issue #1021：**先快照再迭代**（与线性路径 nodes = dict(...) 同族纪律）。
                # 直接迭代活的 posting set，另一线程 sync() 的 p.add/p.discard 会让
                # for nid in plist 抛 RuntimeError: Set changed size during iteration。
                # 长度与内容取自同一个快照（不得先 len(p) 再 tuple(p)）。
                snap = tuple(p)
                active.append((len(snap), g, snap))
        if not active:
            stats = {
                "posting_lists_total": 0,
                "posting_lists_scanned": 0,
                "docs_scored": 0,
                "docs_pruned": 0,
                "early_stopped": False,
            }
            return {
                "max": 0.0,
                "with": None,
                "jaccard": 0.0,
                "compared": compared,
                "candidate_total": candidate_total,
            }, stats

        active.sort(key=lambda item: (item[0], item[1]))
        k = len(active)
        rem_set = {item[1] for item in active}
        doc_pos = self.doc_pos

        best_ov = 0
        best_pos = len(layer_nids) + 1
        best_nid = None
        best_body_len = 0
        seen = set()
        seen_add = seen.add
        lists_scanned = 0
        docs_scored = 0
        docs_pruned = 0
        early_stopped = False

        for j, (_, g, plist) in enumerate(active):
            remaining = k - j
            if remaining < best_ov or (remaining == best_ov and best_pos == 0):
                early_stopped = True
                break
            lists_scanned += 1
            for nid in plist:
                if nid == exclude or nid in seen:
                    continue
                seen_add(nid)
                # issue #1021：docs/doc_pos 同样可能在查询期间被 _remove_doc 删掉
                # （另一线程 sync），裸下标会 KeyError；取不到就跳过（等价「本批没这个文档」）。
                body = docs.get(nid)
                if body is None:
                    continue
                blen = len(body)
                pos = doc_pos.get(nid)
                if pos is None:
                    continue
                ub = remaining if remaining < blen else blen
                if ub < best_ov or (ub == best_ov and pos >= best_pos):
                    docs_pruned += 1
                    continue
                docs_scored += 1
                ov = len(rem_set & body)
                if ov > best_ov or (ov == best_ov and pos < best_pos):
                    best_ov = ov
                    best_pos = pos
                    best_nid = nid
                    best_body_len = blen
                    if remaining == best_ov and best_pos == 0:
                        early_stopped = True
                        break
            if early_stopped:
                break
            rem_set.discard(g)

        stats = {
            "posting_lists_total": k,
            "posting_lists_scanned": lists_scanned,
            "docs_scored": docs_scored,
            "docs_pruned": docs_pruned,
            "early_stopped": early_stopped,
        }

        if best_ov == 0 or best_nid is None:
            return {
                "max": 0.0,
                "with": None,
                "jaccard": 0.0,
                "compared": compared,
                "candidate_total": candidate_total,
            }, stats

        m = len(new)
        cov = best_ov / float(m)
        union_len = m + best_body_len - best_ov
        jaccard = best_ov / float(union_len or 1)
        return {
            "max": cov,
            "with": best_nid,
            "jaccard": jaccard,
            "compared": compared,
            "candidate_total": candidate_total,
        }, stats


class _ForgettingBigramIndex:
    """Per-engine holder of per-layer incremental bigram indexes.

    Invalidates all layers whenever the authoritative `index["nodes"]` dict
    object changes (reload/rebuild/compact), `_dirty` object changes,
    `dirty.broad_gen` advances (delete/rebuild/pathless mutation), or the
    access scope / DEK fingerprint changes (lock/unlock/rotate/principal).
    """

    __slots__ = (
        "_lock",
        "nodes_ref",
        "dirty_ref",
        "access_key",
        "broad_gen",
        "layers",
        "last_stats",
    )

    def __init__(self):
        self._lock = threading.RLock()
        self.clear()

    def clear(self):
        with self._lock:
            self.nodes_ref = None
            self.dirty_ref = None
            self.access_key = None
            self.broad_gen = -1
            self.layers = {}
            self.last_stats = None

    def query_layer(self, cg, raw_nodes, dirty, new, layer, exclude=None):
        with self._lock:
            access = _redundancy_access_key(cg)
            broad_before = dirty.broad_gen
            if (self.nodes_ref is not raw_nodes
                    or self.dirty_ref is not dirty
                    or self.access_key != access
                    or self.broad_gen != broad_before):
                self.clear()
                self.nodes_ref = raw_nodes
                self.dirty_ref = dirty
                self.access_key = access
                self.broad_gen = broad_before

            layer_key = str(layer) if layer else ""
            layer_idx = self.layers.get(layer_key)
            if layer_idx is None:
                layer_idx = _LayerBigramIndex(layer_key)
                self.layers[layer_key] = layer_idx

            layer_idx.sync(cg, raw_nodes, dirty)
            result, stats = layer_idx.query(new, exclude=exclude)
            self.last_stats = stats
            return result


# 生效条件：先判断 content 经 payload/bigrams 是否为空集（空集直接返回零值 best，不带 truncated 键）；随后循环/索引前经 cg._maybe_reload_index() 单探一次（N276）。若 limit is None、cg 具备真实读缓存与 _DirtyDict 脏集（非测试桩/未关读缓存/未在实例上覆写 get/_readable/_open_content），且未通过 MDCG_MAX_COMPARE_CAP 把自适应上限显式压到同层候选数以下，则走按层增量维护的精确稀有优先前缀过滤 + 动态上界分支定界倒排索引（对全层可读非空候选求数学精确最大覆盖度、零截断，并按 cg.index["nodes"] 顺序精确打破平局）；否则回落线性路径——按 cg.index["nodes"] 顺序扫描候选、受 limit / _adaptive_limit 约束，截断时（scanned<candidate_total）如实落 candidate_total 与 truncated=True（#358/#929 契约不变）。
def redundancy(cg, content, layer="contextual", exclude=None, limit=None, *, deadline=None):
    """Q1 重复？——新内容被既有同层节点覆盖的最大比例。

    issue #358 ①（外部校准）：MAX_COMPARE=240 按索引序截断近重复比对，而
    返回体只有 compared——同层先写 300 节点后，位于第 241 个之后的近重复
    **漏比且调用方无从得知**（实测 candidate_total=301 / compared=240 /
    with=None；assess 判 ACCEPT 而非 MERGE）。处置：截断时返回体显式带
    candidate_total（同层候选总数）与 truncated=True，assess 的 entropy
    同步透出并在 reason 末尾标注；**不改 limit、不改比对顺序、不改裁决**。
    未截断时不新增键（与历史返回体逐位一致）。

    精确前缀过滤优化（白箱、零第三方依赖）：
    · 正常写路径（limit is None、真实缓存引擎、未显式以 MDCG_MAX_COMPARE_CAP
      压低上限触发截断）走 `_ForgettingBigramIndex`：按层增量维护 payload
      bigram 倒排索引（受 `nodes` 对象身份 / `_dirty.write_gen` / `path_gen` /
      `broad_gen` / 访问域 + DEK 指纹严格失效约束），查询按 posting 长度升序
      扫描并在 `remaining < best_ov` 时精确早停，全层无截断且与全量线性扫描
      逐位一致（含索引序平局规则）。
    · 显式传 `limit`、显式设 `MDCG_MAX_COMPARE_CAP` 使 `_adaptive_limit(ct) < ct`、
      `MDCG_READ_CACHE=0`、测试桩或实例 monkey-patch `get` 一律回落下方线性路径，
      完整保留 `#358` / `#929` / `test_mode_parity` / `N276` 既有契约。
    """
    new = bigrams(payload(content))
    best = {"max": 0.0, "with": None, "jaccard": 0.0, "compared": 0}
    if not new:
        return best
    # N276（第 32 轮性能面）：**批内代际探针只做一次**——循环里每次 cg.get
    # 都会经 MdCG.get 首行重算索引签名（快照 stat + listdir + 逐分片 stat，
    # 单点实测 ~38µs；本库 240 次/调用全同签名重探）。此处在进入索引/循环前
    # 单探一次、内部统一 cg.get(nid, probe=False)。无探活面的载体（测试桩）
    # 回落原 cg.get(nid)，行为零变。
    _probe = getattr(cg, "_maybe_reload_index", None)
    if callable(_probe):
        _probe()
    else:
        _probe = None

    if limit is None and _can_use_bigram_index(cg):
        raw_nodes = cg.index["nodes"]
        use_exact = True
        if "MDCG_MAX_COMPARE_CAP" in os.environ:
            # 显式运行期开关把封顶压到候选数以下时，回落线性路径履行截断契约（#358/#929 L8）。
            _lkey = str(layer) if layer else ""
            _ct = sum(
                1 for nid, e in list(raw_nodes.items())
                if nid != exclude
                and (not _lkey or str((e or {}).get("layer") or "") == _lkey)
            )
            if _adaptive_limit(_ct) < _ct:
                use_exact = False
        if use_exact:
            idx = getattr(cg, "_forgetting_bigram_index", None)
            if idx is None:
                with _BIGRAM_INIT_LOCK:
                    idx = getattr(cg, "_forgetting_bigram_index", None)
                    if idx is None:
                        idx = _ForgettingBigramIndex()
                        cg._forgetting_bigram_index = idx
            return idx.query_layer(cg, raw_nodes, cg._dirty, new,
                                   layer=layer, exclude=exclude)

    # 并发写面守据（W7 G1a）：从 cg.index 取回的映射先**快照**再迭代——
    # 直接迭代活字典在别的线程/进程写入时抛 "dictionary changed size during
    # iteration"（#316 同族）。快照成本 O(n)，本函数本就要遍历一遍候选。
    nodes = dict(((getattr(cg, "index", None) or {}).get("nodes") or {}))
    # 候选集先一次算出（同一索引快照，不改变原先后序）：candidate_total 是
    # 「本该比多少个」的真值，与 compared（实际计入数，空正文节点不计）分开。
    cands = [nid for nid in nodes
             if nid != exclude
             and (not layer or str(nodes[nid].get("layer") or "") == layer)]
    candidate_total = len(cands)
    # issue #929 问题4：未显式给 limit 时用自适应上限（池大则多比，封顶 CAP）
    if limit is None:
        limit = _adaptive_limit(candidate_total)
    n = 0
    scanned = 0
    for nid in cands:
        # 巡检的线性回退路径逐条检查预算，截断沿用下方 candidate_total/truncated 口径。
        if deadline is not None and time.time() >= deadline:
            break
        scanned += 1
        try:
            node = (cg.get(nid, probe=False) if _probe is not None
                    else cg.get(nid))
        except Exception:
            node = None
        if not node:
            continue
        body = bigrams(payload(node.get("content") or ""))
        if not body:
            continue
        n += 1
        cov = _coverage(new, body)
        if cov > best["max"]:
            best = {"max": cov, "with": nid,
                    "jaccard": len(new & body) / float(len(new | body) or 1),
                    "compared": n}
        if n >= limit:
            break
    best["compared"] = n
    # issue #358 ①：截断可观测——只有真的没扫完候选集才落键（未截断时返回体
    # 与改动前逐位一致；mode_parity Q 组对拍依赖这一点）。
    # issue #929 问题4：candidate_total **恒定透出**（调用方需要知道池有多大），
    # truncated 只在真的没比完时为 True——不静默、也不虚报。
    best["candidate_total"] = candidate_total
    if scanned < candidate_total:
        best["candidate_total"] = candidate_total
        best["truncated"] = True
    return best


# 生效条件：dup 必填并转 float；dup=0 时 p 取 EPS，返回 -log2(EPS) 这一有限大值；dup>=1 时返回 0.0。
def self_information(dup):
    """Q3 的自信息代理：I = -log2(min(1, dup + ε))，单位 bit。

    注意：dup 是「被既有记忆覆盖率」的估计，不是概率模型的真实 P(x)，
    因此这是**结构类比的代理量**（见模块 docstring 的诚实边界）。
    """
    p = min(1.0, max(0.0, float(dup)) + EPS)
    return -math.log(p, 2.0)


# 生效条件：hint 非 None 且可转 float（含 hint=0）时返回 from="hint" 的裁剪分数；否则用 novelty、SOURCE_WEIGHT.get(kind, SOURCE_WEIGHT["unknown"])、len(content)/200 三因子启发式。
def importance_score(hint, novelty, kind, content):
    """Q2 重要？——显式 hint 优先，否则启发式（对齐 longterm_snapshot 四因子简化版）。"""
    if hint is not None:
        try:
            return {"score": round(max(0.0, min(1.0, float(hint))), 4),
                    "from": "hint"}
        except (TypeError, ValueError):
            pass
    lf = min(1.0, len(content or "") / 200.0)
    s = (0.5 * novelty
         + 0.3 * SOURCE_WEIGHT.get(kind, SOURCE_WEIGHT["unknown"])
         + 0.2 * lf)
    return {"score": round(max(0.0, min(1.0, s)), 4), "from": "heuristic"}


# 生效条件：以 source_kind(role,verification_basis) 的 kind 与 redundancy(cg,content,layer=layer,exclude=node_id) 的 red["max"] 为输入，按 if/elif 顺序取首个命中分支——imp["score"]≥PROTECT_IMPORTANCE→"ACCEPT"（reason 按 imp["from"] 分叉：hint→「触发不可遗忘保护」，heuristic→「未落保护——保护须显式声明」，issue50-d）；否则 kind=="internal_deterministic" 且 red["max"]≥DUP_DROP→"DROP"；否则 red["max"]≥DUP_MERGE→"MERGE"；否则 red["max"]≥DUP_DROP→"DEFER"（**与 imp 无关**）；否则 imp["score"]≥IMPORTANCE_MIN→"ACCEPT"；否则 novelty≥NOVELTY_MIN→"ACCEPT"；否则→"DEFER"。返回体附带 P-9b 可见性字段：entropy.overwrite_of / entropy.overwrite_ratio（同 id 覆写时非 null）、dedup_skipped（**仅 PROTECT 分支**非 null，标注「因保护优先未走去重」+ 去重判据读数）——两者都不改 verdict、不改落盘行为。red 截断（red.truncated 为真）时 entropy 追加 candidate_total/truncated 两键且 reason 末尾追加截断提示（issue #358 ①）；未截断时不落这两键。
def assess(cg, content, layer="contextual", role=None, verification_basis=None,
           importance_hint=None, node_id=None):
    """三问 → 四态裁决。返回完整判据（可审计，不只给结论）。

    P-9b（2026-09-30）：本函数此前有两处**静默洞**（探针实测），都只补可见性、
    不动裁决语义：
      (a) 同 id 覆写：`redundancy(exclude=node_id)` 自排除 ⇒ 该层只此一节点时
          compared=0、dup 字段全 null，「覆写」与「全新写入」不可区分。处置：
          entropy 增 `overwrite_of`（既有 id）+ `overwrite_ratio`（新正文对既有
          正文的覆盖度，1.0=空写）——判据单点在 `prior_node`/`self_coverage`。
      (b) importance≥PROTECT_IMPORTANCE 的保护优先分支**排在冗余判定之前** ⇒
          高重要度的近重复内容直接 ACCEPT，绕过 MERGE/DROP 而审计面只剩一句
          「触发不可遗忘保护」。处置：该分支返回 `dedup_skipped`
          （reason=protect_importance + duplicate_with/duplicate_ratio/compared +
          overwrite_of），并在 reason 文案里显式写出「因保护优先未走去重」。
          **为何不把 PROTECT 挪到冗余判定之后**（依据）：① 该分支语义是「不可
          遗忘保护」（PROTECT_IMPORTANCE 与 writelimit.py 模块头注 :9-12 的
          「importance_hint≥0.7 保护优先」是跨模块同一口径，且 writelimit 是
          文档化设计不许动）；挪位后高重要度内容会被 DROP（内部确定性来源）或
          MERGE 并入低重要度节点，**削弱的正是保护本身**，且造成两模块对同一
          阈值的语义分叉；② DROP 分支的伤害（重要内容被丢弃）不可逆，MERGE 会把
          关键正文并入他节点、检索归属漂移——风险高于收益；③ 缺陷本体是「绕过
          去重而不可见」而非「保护存在」，标注即可消除静默且零回归面
          （test_p9_forget_protect.py 的「importance_hint≥0.7→ACCEPT」逐字不变）。

    issue50-d（2026-10-02）：保护分支的 reason 文案按 **imp["from"] 分叉**——
    改前启发式路径（不传 hint）过线时也声称「触发不可遗忘保护」，但落盘面
    importance=0.5（默认）且无保护位（隔离沙箱直读 frontmatter 实证：
    u_heur_new 裁决 0.837/落盘 0.5；t_heur 裁决 0.711/落盘 0.5）——审计面在
    声称未发生的事。处置：from=="hint" 且 ≥0.7 维持原文案（add 的自动保护位
    对显式声明真落 protected 位，文案与落盘一致）；from=="heuristic" 且 ≥0.7
    改为如实文案「启发式 …（未落保护——保护须显式声明）」。裁决面 verdict、
    分支顺序、常量均不变；落盘口径的修复在 remember_gated ACCEPT 分支
    （mdcos.py：落盘=裁决值 + importance_source 标注来源）。

    issue50-a（2026-10-01）：分支 ④「半重复 → DEFER」此前写作
    `red["max"] >= DUP_DROP and imp["score"] < IMPORTANCE_MIN`，**结构性不可达**：
    用户角色属外部惊奇来源（`SOURCE_WEIGHT["external_surprising"]=1.00`），启发式
    重要度 = 0.5·novelty + 0.3·1.00 + 0.2·lf ⇒ 基线恰为 0.30 = IMPORTANCE_MIN，
    且比较用 `>=`；插件侧还显式传 `hint=0.6`（同样 ≥0.30）。实测：重复度 0.7324 /
    0.7606 的半重复内容一律走分支 ⑤ 判 ACCEPT，`_forgetting.jsonl` 的 DEFER 计数为
    0（在役库 215 条留痕：ACCEPT 201 / MERGE 14）——本应是「变更确认」输入端的
    那条回路从不产生输入。处置：**删去 `and imp["score"] < IMPORTANCE_MIN`**，
    半重复（且未触发保护）一律 DEFER，与重要度解耦。分支顺序与其余六条分支的
    判据/文案均不变，保护优先（①）仍最先，故保护面零回归。
    """
    kind = source_kind(role, verification_basis)
    red = redundancy(cg, content, layer=layer, exclude=node_id)
    novelty = round(1.0 - red["max"], 4)
    bits = round(self_information(red["max"]), 4)
    imp = importance_score(importance_hint, novelty, kind, content)
    # P-9b(a)：同 id 覆写的存在性/覆盖度（不与自身比的 redundancy 之外的另一读法）
    prior = prior_node(cg, node_id)
    entropy = {
        "source_kind": kind,
        "novelty": novelty,
        "self_information_bits": bits,
        "normalized": round(min(1.0, bits / MAX_BITS), 4),
        "duplicate_with": red["with"],
        "duplicate_ratio": round(red["max"], 4),
        "compared": red["compared"],
        # 非 null = 本次是覆写既有同 id 节点（原先此处无法与全新写入区分）
        "overwrite_of": prior,
        "overwrite_ratio": (self_coverage(cg, prior, content)
                            if prior is not None else None),
    }
    # issue #358 ①：去重比对被 MAX_COMPARE 截断时，读数必须随裁决一起可见
    # （否则调用方只看到 compared=240，无法知道还有 candidate_total-240 个
    # 同层节点没比）。同样只在截断时落键，未截断报文零变化。
    if red.get("truncated"):
        entropy["candidate_total"] = red.get("candidate_total")
        entropy["truncated"] = True

    dedup_skipped = None
    if imp["score"] >= PROTECT_IMPORTANCE:
        # P-9b(b)：保护优先分支先于冗余判定——近重复/覆写时不静默，给出去重读数
        due = []
        if prior is not None:
            due.append("覆写既有同 id 节点 %s（正文覆盖度 %s）"
                       % (prior, "—" if entropy["overwrite_ratio"] is None
                          else "%.2f" % entropy["overwrite_ratio"]))
        if red["with"] and red["max"] >= DUP_MERGE:
            due.append("与 %s 重复度 %.2f≥%.2f（够 MERGE 阈值）"
                       % (red["with"], red["max"], DUP_MERGE))
        # issue50-d（2026-10-02）：文案按来源分叉——`imp["from"]` 就在手上的
        # imp 里，单点可判。显式 hint 维持「触发不可遗忘保护」（add 的自动
        # 保护位会真落 protected 位，文案与落盘一致）；启发式过线**只落分、
        # 不打保护位**（issue50-d 裁决②：保护须显式声明），文案改成如实
        # 表述——改前启发式 0.84 也声称「触发不可遗忘保护」，而落盘面
        # importance=0.5 且无保护位（隔离沙箱实证），审计面在声称未发生的事。
        # 分支顺序与 verdict 不变（硬边界：issue50-a 的那行除外，本批不动）。
        if imp["from"] == "hint":
            verdict, why = "ACCEPT", (f"重要度 {imp['score']:.2f}≥{PROTECT_IMPORTANCE}"
                                      f"（触发不可遗忘保护）")
        else:
            verdict, why = "ACCEPT", (f"启发式 {imp['score']:.2f}≥{PROTECT_IMPORTANCE}"
                                      f"（未落保护——保护须显式声明）")
        dedup_skipped = {
            "reason": "protect_importance",
            "detail": ("保护优先分支排在冗余判定之前：本次未走 MERGE/DROP"
                       + ("（" + "；".join(due) + "）" if due else
                          "（重复度 %.2f<%.2f 且非覆写，无近重复）"
                          % (red["max"], DUP_MERGE))),
            "duplicate_with": red["with"] if red["max"] >= DUP_MERGE else None,
            "duplicate_ratio": round(red["max"], 4),
            "compared": red["compared"],
            "overwrite_of": prior,
        }
        if due:
            why += "；⚠ 因保护优先未走去重（" + "；".join(due) + "）"
    elif kind == "internal_deterministic" and red["max"] >= DUP_DROP:
        verdict, why = "DROP", (f"确定性内部产生且冗余 {red['max']:.2f}≥{DUP_DROP}"
                               f"（低熵噪音，不编码）")
    elif red["max"] >= DUP_MERGE:
        verdict, why = "MERGE", (f"重复度 {red['max']:.2f}≥{DUP_MERGE}"
                                f"（并入 {red['with']}，强化既有）")
    elif red["max"] >= DUP_DROP:
        verdict, why = "DEFER", (f"半重复 {red['max']:.2f}∈[{DUP_DROP},{DUP_MERGE})"
                                f" 且未触发不可遗忘保护"
                                f"（待定复核）")
    elif imp["score"] >= IMPORTANCE_MIN:
        verdict, why = "ACCEPT", f"重要度 {imp['score']:.2f}≥{IMPORTANCE_MIN}"
    elif novelty >= NOVELTY_MIN:
        verdict, why = "ACCEPT", f"新信息 {novelty:.2f}≥{NOVELTY_MIN}"
    else:
        verdict, why = "DEFER", "重要度与新信息均不足判据（待定）"

    # issue #358 ①：截断提示并入 reason（审计面一眼可见）；仅截断时追加，
    # 未截断的既有文案逐字不变。
    if red.get("truncated"):
        why += ("；⚠ 同层候选 %s 个超过单次比对上限 %s：本次仅比对 %s 个"
                "（truncated，重复度可能被低估）"
                % (red.get("candidate_total"), MAX_COMPARE, red.get("compared")))

    return {"verdict": verdict, "reason": why, "redundancy": red,
            "importance": imp, "entropy": entropy,
            # P-9b(b) 可见性字段：仅 PROTECT 分支非 null（其余分支本来就去重/裁决）
            "dedup_skipped": dedup_skipped}


# ---------------------------------------------------------------- 落库动作

# 生效条件：cg 与 rec 必填；append_jsonl 写 cg.root/LOG_FILE 抛任意异常时被吞掉，仍返回 rec。
def log(cg, rec):
    """裁决留痕（append-only）。DROP/DEFER 也留痕——否则遗忘变黑箱。"""
    try:
        append_jsonl(os.path.join(cg.root, LOG_FILE), rec)
    except Exception:
        pass
    return rec


# 段边界字符集（aggregate_line 的「已覆盖」判据用，issue #323 / #347）：除串端外，
# 只有紧邻这些字符才算「整段出现」——「】」收束聚合行前缀，「；」是段连接符，
# 「\n」是正文行界。**行内空白不算段界**（issue #347：空白入边界集时，去掉首尾
# 整词的更正（`do not deploy X` → `deploy X`）左右都落在空格上 ⇒ 仍判已覆盖 ⇒
# 更正被吞、旧值被 reinforce 强化并推过保护线）。
_SEG_BOUNDARY = "；】\n"


# 生效条件：s 非空且 hay 为「逐行空白归一、以 \n 连接」的正文串时，判断 s 是否以「整段」
# 形态出现在 hay——匹配处左右两侧须分别落在段边界（串端 / 聚合行前缀结束符「】」/
# 段分隔符「；」/ 行界「\n」）；s 为空时返回 False。
def _segment_covered(s, hay) -> bool:
    """新行 s 是否已以「整段」形态存在于 hay（而非任意子串）。

    issue #323（B3 判据缺陷）：旧判据 s in have 是**子串**判据——旧正文
    「报销上限 15000 元」+ 新值「报销上限 1500」时它判「已存在」，新行一字不追加，
    而 reinforce 照常把 importance +0.05、merge_count +1 并写盘 ⇒ 回执说已合并、
    库里留下并**强化**的是过时值（静默失真 + 可信度投毒）。触发面不止前缀：
    v3.10→v3.1、8080→808、2026-10-15→2026-10-1 同病，任何「新值恰为旧正文
    连续片段」的更正都被吞。

    判据取「段边界对齐」而非「整串相等」：聚合行是「- 【聚合 …】」+ 若干段以
    「；」连接，故段边界 = 串端 /「】」/「；」/ 行界「\n」。这样：
      · 同文重写、逐段再写仍判「已覆盖」⇒ 幂等性（B3 的原目标）不退化；
      · 前缀式/片段式更正左右必有一侧紧贴非分隔字符 ⇒ 判「未覆盖」⇒ 原样追加，
        可被 read/search 命中。
    取段边界而非「整串相等」的理由：段文本本身可能含「；」，若按「；」拆成集合
    再判相等，「a；b」这类单段内容每次再写都会重复追加（正文无界增长）——段边界
    判据同时守住这两个方向。

    不适用条件：不判相似度（assess 的 redundancy）、不判该不该合并（gate 层）、
    不改聚合行的拼接格式（仍是「；」连接），只回答「这一行要不要追加」。
    """
    if not s:
        return False
    i = hay.find(s)
    while i >= 0:
        j = i + len(s)
        left = i == 0 or hay[i - 1] in _SEG_BOUNDARY
        right = j == len(hay) or hay[j] in _SEG_BOUNDARY
        if left and right:
            return True
        i = hay.find(s, i + 1)
    return False


# 生效条件：body 与 content 必传（None 按空串）；把 content 逐行空白归一去重、剔除已以整段形态出现在 body 中的行（段边界判据，见 _segment_covered）；delta 为空（零新增信息）时返回 (None, None, None)，否则返回 (追加后的正文, 追加行, 行号)。
def aggregate_line(body, content, stamp=None):
    """MERGE 聚合行（**单点**）：新正文里「目标正文还没有的」行 → 追加一行。

    B3（2026-09-30）根因：近重复合并（`forgetting.reinforce`，MERGE）与同构
    聚合（`writelimit.converge_into`，CONVERGE）都只改 frontmatter
    （importance/merge_count），新正文**逐字节丢弃**——「近重复但关键值不同」
    的第二次写入在库里 0 命中（探针实测：新值 9595 全库 0 命中、节点未落盘）。
    本函数是「新正文怎么进目标正文」的**唯一实现点**：两处落库动作共用，
    第二处委托调用（硬约束：单点优先），不各自再写一份追加口径。

    与 `converge_into` 旧口径（`" ".join(content.split())[:80]`）的两点差别，
    均为**收窄信息损失**而非放宽判据：
      · 不截断——旧口径把新值丢在 80 字外即整体丢失（P-3 实测：端口 9090
        变体在库中 0 次落盘），而「新值必须在库里可检索」正是本修的目标；
      · 只追加 delta——旧口径无条件追加，逐字重复的再写也会让目标正文无限
        增长。按「归一化行是否已以**整段**形态出现在目标正文（含已追加的
        聚合行）中」判，纯重复零追加（不增长），带新信息的变体各追加一次
        （新值原样落盘，可被 read/search 命中）。**幂等性靠段边界判据**
        （_segment_covered，issue #323 收口）：聚合行自带「- 【聚合 …】」前缀、
        段间以「；」连接，故判「已覆盖」时要求匹配处左右两侧都落在段边界
        （串端 /「】」/「；」/ 行界「\n」）——既保住「第二次同文再写零追加」，又不再把
        「更正值恰为旧值前缀/片段」（15000→1500）与「去掉首尾整词的更正」
        （do not deploy X → deploy X，issue #347）误判为已存在。
    """
    # issue #347：逐行做空白归一后用 \n 连接（**不按空格把全文拼成一行**）。
    # 拼成一行会让行内每个词间空格都成为段边界，于是「新行 = 旧行去掉开头/结尾
    # 整词」的更正被判已覆盖 ⇒ 更正被吞、旧值反被强化并推过保护线。
    have = "\n".join(" ".join(l.split()) for l in (body or "").splitlines())
    delta, seen = [], set()
    for l in (content or "").splitlines():
        s = " ".join(l.split())
        if not s or s in seen or _segment_covered(s, have):
            continue
        seen.add(s)
        delta.append(s)
    if not delta:
        return None, None, None
    stamp = stamp or time.strftime("%m-%d %H:%M", time.localtime())
    line = f"- 【{AGG_MARK} {stamp}】" + "；".join(delta)
    new_body = ((body or "") + "\n" if body else "") + line
    return new_body, line, len(new_body.splitlines())


# 生效条件：session 与 actor 均为假值（None/空串等）时返回 None 且不改 fm；否则把 {"session","actor","t"} 追加进 fm["merge_sources"]（只保留最近 MERGE_SOURCES_KEEP 条）并返回该条。
def note_source(fm, session=None, actor=None, t=None):
    """H3 归属并列（**单点**）：把「新写入方」的归属记进目标 frontmatter。

    跨会话合并的处置选择与依据（探针读数：合并判定完全不看会话——`redundancy`
    按同层全量比、`writelimit.check` 的键是 `f"{layer}:{role}"`，两处都无会话维；
    实测 B 会话的近重复被并入 A 会话节点，B 的内容与归属双双消失）：
      · **不动合并判定**（不按会话切分）。依据：同一事实在另一会话再次出现
        仍是「又一次见到」= 确认信号，正是冗余闸门的既有语义；按会话切分会让
        同一事实在每个会话各长一个节点，与「噪声丢掉、骨架留下」的目的相悖。
      · **把双方归属并列落 fm**：目标自己的 `fm.session` 原样保留，新写入方
        记进 `fm.merge_sources`（保序、有界）。召回侧据此可识别「这条记忆被
        哪些会话/主体确认过」——当前会话的新内容不再无名无姓地消失。
    """
    if not session and not actor:
        return None
    src = {"session": None if session is None else str(session),
           "actor": None if actor is None else str(actor),
           "t": float(t if t is not None else time.time())}
    rows = list(fm.get("merge_sources") or [])
    rows.append(src)
    fm["merge_sources"] = rows[-MERGE_SOURCES_KEEP:]
    return src


# 生效条件：cg 与 node_id 必传，content 为本次被丢弃的正文，target 为近重复目标，verdict 为 forgetting.assess 的判据字典；恒写一条 verdict=="DROP" 的留痕并返回「去向单」（含 trace_id / 全文或摘要 / 检索入口）；密级属 crypto.ENCRYPTED_LEVELS 时 dropped_content 为 None 且 content_redacted 为 True（明文不落留痕）。
def record_drop(cg, content, node_id, target=None, verdict=None, layer=None,
                sensitivity=None, session=None, actor=None):
    """DROP 去向留痕（**单点**，B3-④）：被丢的新正文「去哪了」。

    为什么需要它：`assess` 的 `:214` 分支（internal_deterministic 且
    dup≥DUP_DROP，0.60）**先于** MERGE 分支命中，于是「近重复但关键值不同」的
    确定性内部写入走 DROP，连既有节点都不强化——新正文只在日志里留一个
    「低熵噪音，不编码」，正文本身零去向（探针实测：全库 0 命中）。

    处置：**不追加进目标正文**（该分支的既有语义是「例行输出不该污染既有
    记忆」，不能靠追加把它变相强化成 MERGE），改为把新正文**全文**与去向目标
    一并落进 `_forgetting.jsonl`，返回单给出可检索的句柄（trace_id / 文件 /
    sha1）。密级为加密级时不落明文（与写面 `mdcg._check_sensitivity_landing`
    的「加密级却明文落盘」fail-closed 同口径）——只留摘要与长度，返回单显式
    声明这一处取舍，不假装全文可检索。
    """
    flat = " ".join((content or "").split())
    digest = hashlib.sha1(flat.encode("utf-8")).hexdigest()[:12] if flat else ""
    enc = bool(flat) and crypto.is_encrypted_level(sensitivity)
    t = time.time()
    trace_id = f"drop-{node_id}-{int(t * 1000)}"
    log(cg, {"t": t, "node_id": node_id, "layer": layer, "verdict": "DROP",
             "reason": (verdict or {}).get("reason", ""),
             "importance": (verdict or {}).get("importance"),
             "entropy": (verdict or {}).get("entropy"),
             "duplicate_with": target, "actor": actor, "session": session,
             "trace_id": trace_id, "content_sha1": digest,
             "content_chars": len(flat),
             "dropped_content": None if enc else (flat or None),
             "content_redacted": enc})
    sink = {"verdict": "DROP", "duplicate_with": target, "trace_id": trace_id,
            "kept_in": LOG_FILE,
            "retrieval": (f"{LOG_FILE} 内 trace_id={trace_id}"
                          f"（forgetting_history 读回；节点未落盘，"
                          f"按 N229 读可见性过滤仅治理面可见）"),
            "content_sha1": digest, "content_chars": len(flat),
            "content_kept": bool(flat) and not enc}
    if enc:
        sink["redacted_reason"] = ("密级为加密级：明文不入留痕（与写面"
                                   "「加密级却明文落盘」fail-closed 同口径）")
    return sink


# 生效条件：cg 与 node_id 必填，delta 默认 0.05，content 默认 None（不传即与改动前逐位一致：只改 frontmatter、正文原样写回）；cg.get(node_id) 抛异常或返回假值时返回 None；随后以节点真层/敏感度过 protect.guard_overwrite（层闸 + 保护闸，override 为真时先快照 + 审计）；imp 跨过 PROTECT_IMPORTANCE 即写 protected；content 非 None 时按 forgetting.aggregate_line 把「目标正文没有的」行追加为聚合行（零新增信息则不追加），session/actor 非空时按 forgetting.note_source 并列记归属；写盘后同步内存索引条目并**标脏**（cg._dirty[node_id]=e，推进读缓存代际与索引增量日志）；返回体带 content_sink（新正文去向：节点/行/行号）与 source（归属）。
def reinforce(cg, node_id, delta=0.05, override=False, actor=None,
              content=None, session=None, sensitivity=None, src_id=None):
    """MERGE 的落库动作：不新增节点，把「又一次见到」折算成既有节点的强化。

    重要性 +delta，merge_count +1；一旦跨过 0.7 自动打上保护标记
    （对齐「importance 提升（保护：不可遗忘…且受保护标记）」）。

    B3（2026-09-30）：本函数此前**没有 content 槽**——MERGE 时新正文 100%
    丢弃（写回的是 `node.get("content")`，即既有正文），调用方手上正握着
    新正文却无处可传。现加 `content=None`（**缺省行为与改动前逐位一致**：
    不传即正文原样写回，既有调用零破坏）；MERGE 时按 `aggregate_line`
    （单点，与 `writelimit.converge_into` 共用）把新正文里目标还没有的行
    追加为聚合行，`merge_count` 口径不变。注意**不动 importance 之外的既有
    语义**：聚合行是「又一次见到 + 新值留痕」，不是新增节点、不改层、不改
    密级、不绕保护闸（`guard_overwrite` 仍在本函数内、写盘之前，见 :278）。

    H3（2026-09-30）：`session` 槽把「新写入方归属」并列记进目标
    frontmatter（`note_source`，单点）——跨会话合并时目标自己的
    `fm.session` 保留，新写入方记进 `fm.merge_sources`。

    #417（2026-10-16）：`src_id` 槽把**本次被并入的来源节点 id** 记进目标
    frontmatter（`fm.merge_source_ids`，有界复用 MERGE_SOURCES_KEEP）——两段式
    恢复期据此把「已合并落盘、commit 未落账」的意图判为 committed（事实来源＝盘面）。
    与 `merge_sources` 的分工：后者记**写入方归属**（`{session,actor,t}`），不含来源 id。

    C-1（2026-09-29）：写盘后**标脏**（`cg._dirty[node_id] = e`，对照
    `md_cg/mdcg.py` 的 update_tags / verify 直写分支先例）——不标脏时
    `_dirty.path_gen` 不推进，默认开（`MDCG_READ_CACHE=1`）的读缓存会把写盘前
    旧 fm 判新鲜，同进程「reinforce 后读」永久拿到旧 importance（FI-M03 实测）。

    N214（2026-09-28，同族未接线写点）：本函数此前**裸调 `cg._write_node`**
    覆写既有节点，两个入口（`mdcos.remember_gated` 的 MERGE 分支 :3380、
    `mdcos.maintain(action="prefeed", write=True)` 的 reinforce 分支 :2783）
    全程无 principal 层闸、无保护闸、无快照无审计——同一身份对**同层**的 `add` 被
    `AccessDenied`，而此路照样覆写（持 write 的 reflect 令牌以 `layer='self'`
    发 `mdcg_remember(gated=true)`：`writelimit.check` 因形参层≠contextual 放行、
    `assess` 按形参层比得重复度 1.0 → MERGE → 改写 self 层节点的
    importance/merge_count 并自动打保护位）。落盘前统一过
    `protect.guard_overwrite`（单点，对照 `MdCGSecure.add` 的层闸 + `MdCG.add`
    的保护闸），`override=True` 时先快照进 `_protected_history` 并写
    `_protected_audit.jsonl`。
    """
    try:
        node = cg.get(node_id)
    except Exception:
        node = None
    if not node:
        return None
    fm = node.get("frontmatter") or {}
    protect.guard_overwrite(cg, node_id, layer=fm.get("layer"),
                            sensitivity=fm.get("sensitivity"),
                            override=override, actor=actor)
    # issue #148（C 组）**落盘前**判降密级（与 writelimit.converge_into 同一单点）：
    # MERGE 会把 incoming 明文追加进既有节点，而目标节点 sensitivity 不变 ⇒ 低密级
    # 明文获得目标档可见性（访客可读）。判为降密级即 fail-closed，不写盘、不标脏。
    from .security import merge_downgrades as _merge_downgrades
    if _merge_downgrades(fm.get("sensitivity"), sensitivity):
        return {"ok": False, "error": "merge_downgrade_refused",
                "node_id": node_id,
                "target_sensitivity": fm.get("sensitivity"),
                "incoming_sensitivity": sensitivity,
                "detail": "合并会降低该内容的有效密级（incoming 密级**高于**目标节点"
                          "密级 ⇒ 合并后只按目标档可见）——fail-closed 未写盘："
                          "高密级明文不得并入低密级节点。",
                "hint": "如需保留该内容：确认其确为该档后以不高于目标节点密级的声明"
                        "重新写入，或新建独立节点（add，保持其声明密级）。"}
    imp = min(1.0, float(fm.get("importance") or 0.5) + delta)
    fm["importance"] = imp
    fm["merge_count"] = int(fm.get("merge_count") or 0) + 1
    fm["last_merge_at"] = time.time()
    if imp >= PROTECT_IMPORTANCE:
        fm["protected"] = True
        fm["protection_reason"] = (f"importance={imp:.2f}≥{PROTECT_IMPORTANCE}"
                                   f"（重复强化）")
    # ② 显式状态机收口（2026-09-16）：MERGE 的语义是「又一次见到」= **重新激活**
    # 信号——已降权（demoted）/已定型（converged）的节点经状态机**逐级回升**到
    # active（archived→active 亦合法，归档节点被再次见到即恢复参与）；active 为
    # 幂等 no-op（不写字段、不留痕）。protected 只豁免**降级**，回升不受限。
    lifecycle.stamp(fm, "active", reason="MERGE 重复强化（回升）",
                    actor="forgetting:reinforce")
    # B3：新正文去向（content 缺省 None → new_body 为 None → 正文原样写回，
    # 与改动前逐位一致）。聚合行只补「目标还没有的」行，纯重复零追加。
    new_body, line, line_no = (None, None, None)
    if content is not None:
        new_body, line, line_no = aggregate_line(node.get("content"), content)
    # H3：归属并列（新写入方 → fm.merge_sources；目标自己的 fm.session 不动）
    source = note_source(fm, session=session, actor=actor)
    # #417（2026-10-16）：把**来源节点 id** 并进目标 frontmatter——恢复期
    # （twophase._judge）据此把「内容已合并落盘、但 commit 未落账」的意图判为
    # committed（**事实来源＝盘面**，不再是「源 id 查不到 ⇒ 判未落盘」的推断）。
    # 为什么另立一列：merge_sources 记的是**写入方归属**（{session,actor,t}），
    # **不含**来源节点 id ⇒ 拿它反查来源永远查不到（判据与事实不符，正是本族病灶）。
    # 上限**复用既有常量** MERGE_SOURCES_KEEP（不新增模块级常量——配置登记面有
    # 「常量逐条登记」校验，新增常量会连带要求登记）。
    # ⚠ 本函数的 node_id 是**目标节点**（被强化的那个），来源 id 只有调用方知道
    # （缺省 None ⇒ **不记**，不编造）；记错方向会让反查永远落空（判据与事实不符）。
    if src_id:
        _src_ids = [x for x in (fm.get("merge_source_ids") or []) if x != src_id]
        fm["merge_source_ids"] = (_src_ids + [src_id])[-MERGE_SOURCES_KEEP:]
    cg._write_node(node_id, os.path.join(cg.root, node["path"]),
                   fm, new_body if new_body is not None
                   else (node.get("content") or ""))
    e = ((getattr(cg, "index", None) or {}).get("nodes") or {}).get(node_id)
    if e is not None:
        e["importance"] = imp
        if fm.get(lifecycle.STATE_FIELD):
            e[lifecycle.STATE_FIELD] = fm[lifecycle.STATE_FIELD]
        if fm.get("protected"):
            e["protected"] = True
            e["protection_reason"] = fm["protection_reason"]
        # H3 索引镜像（2026-09-30）：merge_sources 同款镜像（对照组
        # `writelimit.converge_into` :257-258 的 `entry["merge_sources"]`）。
        # 此前本段只同步 importance / lifecycle state / protected，盘面 fm 已
        # 有新写入方归属而同进程索引条目读到 None，直到索引重载——与
        # 「写盘后标脏、同进程读到新值」的既有纪律（C-1 / N133 同族，见下方
        # 标脏注释）不一致：CONVERGE 落点（converge_into）与 MERGE 落点
        # （reinforce）的读面行为必须同口径。
        if fm.get("merge_sources"):
            e["merge_sources"] = fm["merge_sources"]
        # #417：合并**来源 id** 同款镜像（同进程读 cg.index 即见；重建面由
        # mdcg._node_entry 的同名键承担——两面同口径，否则 rebuild 后整类消失）。
        if fm.get("merge_source_ids"):
            e["merge_source_ids"] = fm["merge_source_ids"]
        # 标脏（N133 修复，对照先例 mdcg.py 的 update_tags / verify 直写分支
        # `self._dirty[node_id] = e`）：只改内存 entry 时 path_gen 不推进，
        # 读缓存（默认开，MDCG_READ_CACHE=1）按 `_fresh` 把写盘前的旧 fm 判
        # 为新鲜——同进程「写后读」永久拿到旧 importance（FI-M03 实测）。
        # 标脏同时让本写进 `_dirty → flush → _index_log` 重放（重启后索引
        # 与盘面不再漂移）。**不把标脏下沉进 `_write_node`**：该函数另有
        # 「只对账索引、不落盘」的调用方（backfill 对账支路等），下沉会让
        # 它们凭空产生一次写入代际与自重载；此处按既有 48 处显式标脏同款
        # 补，口径与 `_sync_edge_entry` 一致。
        _dirty = getattr(cg, "_dirty", None)
        if isinstance(_dirty, dict):
            _dlock = getattr(cg, "_dirty_lock", None)
            if _dlock is not None:
                with _dlock:
                    _dirty[node_id] = e
            else:
                _dirty[node_id] = e
    return {"node_id": node_id, "importance": imp,
            "merge_count": fm["merge_count"], "protected": bool(fm.get("protected")),
            # 新正文去向（②）：写进了哪个节点/哪一行——调用方不必猜。
            "content_sink": {
                "node_id": node_id,
                "action": ("appended" if line else
                           ("already_covered" if content is not None
                            else "not_provided")),
                "line": line, "line_no": line_no,
                "chars": len(new_body if new_body is not None
                             else (node.get("content") or ""))},
            "source": source}


# 生效条件：cg 必填，limit 默认 100；日志路径不存在时返回 []；否则逐行 json.loads 后按行所属 node_id 做读可见性过滤（security.node_visible 为假的行整条剔除），再返回 out[-limit:]（limit=0 时 -0 退化为 out[0:] 即全量）。
def history(cg, limit=100):
    """读取遗忘留痕（最近 limit 条，**按节点读可见性过滤**）。

    N229（2026-09-28）：此前逐行 json.loads 原文返回（actor/verdict/reason/
    importance/layer/duplicate_with…），零可见性、零归属过滤 ⇒ 任何持 read op
    的身份（含无令牌 guest 经 `mdcg_forgetting_history`）读走全库他人的写入
    闸留痕，并可借 `duplicate_with` 枚举 private 目标 id。口径与库读面统一：
    逐行按 `security.node_visible`（跨层单点）判定行所属节点对本身份是否可见，
    不可见/已删（索引无条目）→ 整条不出；设计者豁免（治理面本职）。

    如实标注：行内 `duplicate_with` 指向的**另一**节点不做二次判定（那是
    「去重目标」，与行所属节点不同源）——本轮按行所属节点收口，见报告残留。
    """
    p = os.path.join(cg.root, LOG_FILE)
    if not os.path.exists(p):
        return []
    out = []
    try:
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        r = __import__("json").loads(line)
                    except Exception:
                        continue
                    if not _security.node_visible(cg, (r or {}).get("node_id")):
                        continue
                    out.append(r)
    except Exception:
        return []
    return out[-limit:]


# 生效条件：cg 必填；日志路径不存在返回 {"total": 0, "by_verdict": {}}；否则流式累计行数与 verdict 分布。
def summary(cg):
    """遗忘留痕聚合（流式，不把全量日志读进内存）：总数 + 四态分布。"""
    p = os.path.join(cg.root, LOG_FILE)
    counts, total = {}, 0
    if not os.path.exists(p):
        return {"total": 0, "by_verdict": {}}
    try:
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    v = json.loads(line).get("verdict") or "?"
                except Exception:
                    continue
                counts[v] = counts.get(v, 0) + 1
                total += 1
    except Exception:
        return {"total": total, "by_verdict": counts}
    return {"total": total, "by_verdict": counts}


# ==========================================================================
# 长期记忆快照（maintain.longterm）
# ==========================================================================
#
# 目标：评估后**分层落盘**，形成可回溯的历史断面（哪一刻哪些记忆处于长期态）。
# 与上面写入侧闸门的分工：闸门管「这条要不要记」，快照管「记住的现在稳稳站在哪一层」。
#
# 性能纪律：全部判据来自**索引快照**（免读节点文件），流式写 JSONL，不全量载入内存。
# 4500+ 节点下 dry-run 为 O(N) 纯内存计算；apply 为顺序写文件。

MAINTAIN_LOG = "_maintain.jsonl"
LONGTERM_DIR = "_longterm"
LONGTERM_KEEP = 10                 # 保留最近 N 个断面（多了自动清理）
TIERS = ("longterm", "working", "candidate")
# 白箱可 ACCEPT 的基底档位；文科来源一致性档同样认账（否则「白箱判定已通过、
# 长期分层却视作未验证」自相矛盾）。
VERIFIED_BASES = ("formal_proof", "compiler", "test", "textbook", "public_kb")
TIER_WORKING = 0.40


# 生效条件：e 必填；protected 为真、importance>=PROTECT_IMPORTANCE、或 evidence_count>=3 且 verification_basis 在 VERIFIED_BASES → "longterm"；importance>=TIER_WORKING 或 vb 在 VERIFIED_BASES → "working"；否则 "candidate"。
def _tier_of(e: dict) -> str:
    """索引快照 → 分层：longterm（长期）/ working（工作）/ candidate（候选待评估）。"""
    imp = float(e.get("importance", 0.5) or 0.5)
    vb = e.get("verification_basis")
    ev = int(e.get("evidence_count", 0) or 0)
    # issue #468：按分分支此前只看分数、**漏 importance_source 门** ⇒ heuristic 高分
    # 节点（权威 is_protected=False，见 guard 里 (imp:0.9,src:heuristic) 那条读数）被判
    # longterm。与 protect.is_protected 同口径（窄修：不动 ev/vb 那条 longterm 理由）。
    if (e.get("protected")
            or (imp >= PROTECT_IMPORTANCE and e.get("importance_source") in (None, "hint"))
            or (ev >= 3 and vb in VERIFIED_BASES)):
        return "longterm"
    if imp >= TIER_WORKING or vb in VERIFIED_BASES:
        return "working"
    return "candidate"


# 生效条件：e 必填；e["edges"] 为假值（缺失/空列表）且 e["subgraph"] 为假值时返回 True，否则 False。
def _is_island(e: dict) -> bool:
    """无边孤岛：既无出边也无子图声明（夜间整理的首要候选）。"""
    return (not (e.get("edges") or [])) and (not e.get("subgraph"))


# 生效条件：cg 必填且提供 cg.root，恒返回 os.path.join(cg.root, LONGTERM_DIR)。
def longterm_dir(cg) -> str:
    return os.path.join(cg.root, LONGTERM_DIR)


# 生效条件：cg 必填，恒返回 longterm_dir(cg) 下的 "current.json" 路径。
def current_path(cg) -> str:
    return os.path.join(longterm_dir(cg), "current.json")


# 生效条件：apply 为真且由 cg.index 的 nodes（layer 为假值时不过滤、为真时仅取 layer 字段相等者，max_rows 为真值时先取 ids[:int(max_rows)]）算出的 snapshot_id 与 current.json 所记 snapshot_id 不同或其记录的 path 文件不存在（same 为假）时，才写断面文件、原子更新 current 指针、执行 _prune 并追加维护日志；apply 为假时只返回 dry_run=True 的统计（out 与 force 在源码中未被引用）。
def longterm_assess(cg, apply=False, out=None, layer=None, keep=LONGTERM_KEEP,
                    max_rows=None, force=False, actor="maintain"):
    """评估后分层落盘：生成一个可回溯的长期记忆断面。

    apply=False（默认）只出报表；apply=True 写 `_longterm/<ts>.jsonl` 并更新
    `current.json` 指针。幂等：断面内容相同则跳过重写（除非 force=True）。
    """
    nodes = (getattr(cg, "index", None) or {}).get("nodes") or {}
    ids = sorted(nid for nid, e in list(nodes.items())
                 if not layer or e.get("layer") == layer)
    if max_rows:
        ids = ids[:int(max_rows)]
    tiers, by_layer, islands, digest = {}, {}, 0, hashlib.sha1()
    t0 = time.time()
    total = len(ids)
    for nid in ids:
        e = nodes.get(nid) or {}
        t = _tier_of(e)
        tiers[t] = tiers.get(t, 0) + 1
        lay = e.get("layer") or "?"
        bl = by_layer.setdefault(lay, {k: 0 for k in TIERS})
        bl[t] += 1
        if _is_island(e):
            islands += 1
        digest.update(f"{nid}:{e.get('importance')}:{t};".encode("utf-8"))
    snapshot_id = digest.hexdigest()[:12]
    ts = time.strftime("%Y%m%d-%H%M%S")
    rel = f"{LONGTERM_DIR}/{ts}-{snapshot_id}.jsonl"
    path = os.path.join(cg.root, rel)
    cur = None
    try:
        with open(current_path(cg), encoding="utf-8") as f:
            cur = json.load(f)
    except (OSError, ValueError):
        cur = None
    same = bool(cur and cur.get("snapshot_id") == snapshot_id
                and os.path.exists(os.path.join(cg.root, cur.get("path") or "")))
    written, pruned = 0, []
    if apply and not same:
        d = longterm_dir(cg)
        os.makedirs(d, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for nid in ids:
                e = nodes.get(nid) or {}
                row = {"t": time.time(), "id": nid, "layer": e.get("layer"),
                       "importance": e.get("importance"),
                       "tier": _tier_of(e),
                       "verification_basis": e.get("verification_basis"),
                       "evidence_count": e.get("evidence_count", 0),
                       "edges": len(e.get("edges") or []),
                       "island": _is_island(e),
                       "content_hash": e.get("content_hash")}
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                written += 1
        publish(tmp, path)
        atomic_write(current_path(cg), json.dumps(
            {"snapshot_id": snapshot_id, "ts": time.time(), "path": rel,
             "total": total, "tiers": tiers, "by_layer": by_layer,
             "islands": islands}, ensure_ascii=False))
        pruned = _prune(cg, keep)
        append_jsonl(os.path.join(cg.root, MAINTAIN_LOG), {
            "t": time.time(), "action": "longterm", "snapshot_id": snapshot_id,
            "path": rel, "total": total, "tiers": tiers, "actor": actor})
    return {
        "ok": True, "action": "longterm", "dry_run": not apply,
        "snapshot_id": snapshot_id, "path": rel, "same_as_current": same,
        "total": total, "tiers": tiers, "by_layer": by_layer,
        "islands": islands, "written": written, "pruned": pruned,
        "elapsed_ms": int((time.time() - t0) * 1000), "log": MAINTAIN_LOG,
        "note": ("dry-run：未写盘" if not apply else
                 (f"断面与 current 相同，跳过重写（id={snapshot_id}）" if same
                  else f"已写断面 {rel}（{written} 行）")),
    }


# 生效条件：cg 与 keep 必填；keep<=0 时不删除任何断面返回 []；否则删除除最近 keep 个 .jsonl 外的旧断面。
def _prune(cg, keep):
    """只保留最近 keep 个断面文件（按文件名时间前缀排序）。"""
    d = longterm_dir(cg)
    try:
        files = sorted(x for x in os.listdir(d) if x.endswith(".jsonl"))
    except OSError:
        return []
    removed = []
    for x in files[:-int(keep)] if int(keep) > 0 else []:
        try:
            os.remove(os.path.join(d, x))
            removed.append(x)
        except OSError:
            pass
    return removed


# 生效条件：cg 必填，limit 默认 20；目录不可读返回 []；否则新的在前逐个 append，因先 append 后判 len(out)>=limit，limit=0 时仍返回 1 条快照。
def longterm_list(cg, limit=20):
    """列出历史断面（新的在前）：{snapshot_id, path, ts, total, tiers}。"""
    d = longterm_dir(cg)
    out = []
    try:
        for x in sorted(os.listdir(d), reverse=True):
            if not x.endswith(".jsonl"):
                continue
            p = os.path.join(d, x)
            out.append({"file": x, "path": f"{LONGTERM_DIR}/{x}",
                        "bytes": os.path.getsize(p)})
            if len(out) >= int(limit):
                break
    except OSError:
        return []
    cur = None
    try:
        with open(current_path(cg), encoding="utf-8") as f:
            cur = json.load(f)
    except (OSError, ValueError):
        cur = None
    return {"current": cur, "snapshots": out}


# 生效条件：longterm_dir(cg) 不可列出（OSError）时返回 {"ok":False,"error":"no_snapshot"}；否则在倒序文件名中取首个满足 snapshot_id 为 None 或为其子串的 .jsonl（snapshot_id="" 与任意文件名匹配），无匹配返回 {"ok":False,"error":"snapshot_not_found"}；命中则逐行聚合该文件（空行与 json.loads 抛 ValueError 的行跳过），返回 file/total/tiers/by_layer/islands。
def longterm_show(cg, snapshot_id=None):
    """读取某个断面的分层统计（不载全量行，只聚合）。"""
    d = longterm_dir(cg)
    target = None
    try:
        files = sorted(x for x in os.listdir(d) if x.endswith(".jsonl"))
    except OSError:
        return {"ok": False, "error": "no_snapshot"}
    for x in reversed(files):
        if snapshot_id is None or snapshot_id in x:
            target = x
            break
    if not target:
        return {"ok": False, "error": "snapshot_not_found", "snapshot_id": snapshot_id}
    tiers, by_layer, islands, n = {}, {}, 0, 0
    with open(os.path.join(d, target), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            n += 1
            t = r.get("tier") or "?"
            tiers[t] = tiers.get(t, 0) + 1
            lay = r.get("layer") or "?"
            by_layer.setdefault(lay, {k: 0 for k in TIERS})
            by_layer[lay][t] = by_layer[lay].get(t, 0) + 1
            if r.get("island"):
                islands += 1
    return {"ok": True, "file": target, "total": n, "tiers": tiers,
            "by_layer": by_layer, "islands": islands}


# ==========================================================================
# 海马体前馈（maintain.prefeed）
# ==========================================================================
#
# 写入**之前**的新奇检测：重复项并入既有（MERGE），而非新增；无关噪音丢弃；
# 有歧义的半重复留痕待复核。这是「写入侧前置」的落库动作，比夜间整理更早一步。

# 生效条件：cg 与 content 必填；恒经 assess 得四态并映射 decision（ACCEPT→write 等），落留痕后返回 ok=True，不写任何节点。
def prefeed(cg, content, layer="contextual", role=None, verification_basis=None,
            importance_hint=None, node_id=None):
    """前馈裁决（不写盘）：返回四态 + 判据，并留痕 `_forgetting.jsonl`。

    落库由调用方按 verdict 执行（ACCEPT 新增 / MERGE 强化 / DROP|DEFER 不写），
    使「裁决」与「落库」解耦——便于 dry-run 预演与单测。
    """
    vd = assess(cg, content, layer=layer, role=role,
                verification_basis=verification_basis,
                importance_hint=importance_hint, node_id=node_id)
    decision = {"ACCEPT": "write", "MERGE": "reinforce",
                "DROP": "discard", "DEFER": "defer"}.get(vd["verdict"], "defer")
    rec = {"kind": "prefeed", "layer": layer,
           "node_id": node_id or _prefeed_id(content),
           "verdict": vd["verdict"], "decision": decision,
           "reason": vd["reason"], "duplicate_with": vd["redundancy"]["with"],
           "duplicate_ratio": vd["redundancy"]["max"],
           "novelty": vd["entropy"]["novelty"],
           "self_information_bits": vd["entropy"]["self_information_bits"],
           "actor": getattr(cg, "actor", "unknown"), "t": time.time()}
    log(cg, rec)
    return {"ok": True, "action": "prefeed", **rec}


# 生效条件：content 为 None 或假值时按 "" 计算，恒返回 "pre_"+sha1(content).hexdigest()[:12]。
def _prefeed_id(content):
    return "pre_" + hashlib.sha1((content or "").encode("utf-8")).hexdigest()[:12]


# 生效条件：cg 必填，limit 默认 100；action 为假值（None/空串）时不过滤，真值只留该 action；返回 recs[-int(limit):]，limit=0 时退化为全量。
def maintain_history(cg, limit=100, action=None):
    """维护留痕（`_maintain.jsonl` 最近 limit 条），可按 action 过滤。"""
    recs = list(read_jsonl(os.path.join(cg.root, MAINTAIN_LOG)))
    if action:
        recs = [r for r in recs if r.get("action") == action]
    return recs[-int(limit):]