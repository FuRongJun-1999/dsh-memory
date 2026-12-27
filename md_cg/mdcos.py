# -*- coding: utf-8 -*-
"""md_cg · 记忆操作系统扩展（MdCGOS）

在 MdCG（P0/P1 已验证引擎）之上补齐「记忆操作系统」的七项能力
（对标 deja-vu / dsh-noema 的工程实践）：

  1. Fix pairs 自动挖掘    行为日志（错误→修复）→ rejected/ 负记忆 + knowledge/ 修复知识
  2. role 分层索引         工具输出/命令/编辑 单独索引，默认不参与正排（不稀释召回）
  3. RRF 并行多路召回      词法 / 条件桶 / 图扩展 / 实体 四路并行 → Reciprocal Rank Fusion
                        （可选第 5 路 fuzzy：词表/大域驱动；第 6 路 semantic：条件结构驱动）
  4. 审核队列 edit/merge   海马体式 inbox→decisions（accept/reject/edit/merge）
  5. tombstone + 恢复检查   forget 软删除 + 删除清单（恢复时校验）
  6. payload-free 审计     每次变更只记事件 + 载荷哈希，不记内容
  7. budget-driven pack    recall 按 token 预算装包，跳过超大条目而非停下

设计约束：不修改 MdCG 的既有语义（P0/P1 测试须继续全绿）；本模块只**新增**能力。
零第三方依赖（D-005）。
"""
from __future__ import annotations
import io, sys

import hashlib
import json
import math
import os
import re
import threading
import time
from functools import lru_cache
import uuid

#: issue #1011-2：`scoped_scope(session=...)` 的「未指定」哨兵——用它区分「不改会话」
#: 与「显式把会话置空」（None 是合法值：跨会话视图）。
_SCOPE_UNSET = object()


# 生效条件：`with cg.scoped_scope(principal=..., session=...)` 进出时由 MdCGOS 构造——
# 只改**当前线程**的覆盖值，退出时精确还原（含原本无覆盖的情形）。
class _ScopeCtx:
    def __init__(self, owner, principal=None, session=_SCOPE_UNSET):
        self._owner = owner
        self._principal = principal
        self._session = session

    def __enter__(self):
        tls = self._owner._scope_tls
        self._prev_p = getattr(tls, "principal", None)
        self._prev_s = getattr(tls, "session", None)
        self._prev_s_set = getattr(tls, "session_set", False)
        if self._principal is not None:
            tls.principal = self._principal
            chain.invalidate_cache(self._owner)
        if self._session is not _SCOPE_UNSET:
            tls.session = self._session
            tls.session_set = True
        return self._owner

    def __exit__(self, *exc):
        tls = self._owner._scope_tls
        if self._principal is not None:
            if self._prev_p is None:
                try:
                    del tls.principal
                except AttributeError:
                    pass
            else:
                tls.principal = self._prev_p
            chain.invalidate_cache(self._owner)
        if self._session is not _SCOPE_UNSET:
            if self._prev_s_set:
                tls.session = self._prev_s
            else:
                for _a in ("session", "session_set"):
                    try:
                        delattr(tls, _a)
                    except AttributeError:
                        pass
        return False


from .mdcg import (MdCG, expand_query_terms, bigrams, normalize_en, fold_accents,
                    _optional_asset,
                    parse_min_score,
                    STATE_ACCEPT,
                   STATE_REJECT, STATE_DEFER, STATE_BLINDSPOT, TIER_BUCKET_LIKE,
                   TIER_BUCKET_SCAN, TIER_GLOBAL_LIKE, TIER_GLOBAL_SCAN,
                   GLOBAL_CAP, expand_query_terms_weighted,
                   expand_query_terms_llm, en_zh_bigrams, semantic_on,
                   cut_by_relevance, apply_retrieval_gates, NEG_ROUTE_LAYERS,
                   # P2-3（§5.4）：六要素后两行索引键的召回判据单点（mdcg 侧）
                   index_key_hits, boundary_mark,
                    # issue #275：层名合法集合——search 侧 layer 校验与 add 侧
                    # 同口径（唯一真源在 mdcg.LAYERS，此处只引入不复制）
                    LAYERS)
from . import (nodefile, routing, chain, subgraph, forgetting, protect,
               identity, consistency, metacognition, crypto, sustain,
               self_state, predict, evolution, weights, pooling,
               writelimit, reach, trust, roleviews, autonomy_modes, lifecycle,
               rrf_candidates, reldate)
from .fsutil import (FileLock, atomic_write, append_jsonl, read_jsonl,
                     read_jsonl_tail, count_jsonl, publish,
                     merge_rmw_lock, node_write_lock)
from .rotate import Rotator
from . import timeanchor as _timeanchor
from .security import (Principal, TenantRegistry, AccessDenied,
                       SENSITIVITY_ORDER, DEFAULT_SENSITIVITY, _rank)
from . import security as _security

# ---- 常量 ----------------------------------------------------------------

# 工作角色（默认不参与正排：工具输出/命令/编辑 会稀释召回）
WORK_ROLES = ("tool-output", "command", "edit")
ALL_ROLES = ("user", "assistant", "developer", "knowledge") + WORK_ROLES

# 错误 / 修复 的启发式特征（Fix pairs 挖掘）
_ERROR_RE = re.compile(
    r"(Traceback \(most recent call last\)|^\s*\w*Error\b|Exception\b|"
    r"\bfailed\b|\berror:\s|\bexit code [1-9]|报错|失败|异常|无法|不能)",
    re.I | re.M)
_FIX_RE = re.compile(
    r"^\s*(npm|pnpm|yarn|pip|pip3|python|python3|node|git|cargo|go|make|cmake|"
    r"curl|wget|cd|cp|mv|rm|mkdir|export|set|del|source|\.\/|\.\\|"
    r"pip install|npm i|git add|git commit|git push)\b",
    re.I | re.M)

RRF_K = 60          # RRF 常数
# issue #1005 补充①（测评端 2026-11-22 复测）：**标题卡**的标题截断长度。
# 动机：21 题里的材料覆盖 60.9%，相当一部分是「预算被长材料吃满 ⇒ 条目根本进不来」。
# 标题卡只带定位信息（标题/标签/日期/正文体量 + 取用方式），正文按需二次取，
# 同一预算下能铺开更多候选（memu-memory 的 name/id/tag 卡即此形）。
CARD_TITLE_MAX = 60
# 每路能贡献多少候选（融合循环里的 `[:cap]` 截断）——**单一真源**（issue #139 R-2）：
# `md_cg.bm25.LIMIT` 与 search_rrf 的融合 / 仅召回两处切片都引用本常量。
RRF_PATH_TERM_CAP = 50

# ---- issue #130：实体路（`_path_entity`）的**有判别力**打分 -------------------
# 缺陷现场：原实现命中即 `out.append((node, 1.0))`——全路同分，其"排序"只由
# `(-score, -importance, id)` 的兜底键决定＝枚举序（写入序），不携带相关性，
# 却仍以 w/(K+rank) 全额进 RRF 融合 ⇒ 标签命中获得与「正文相关」同等票权。
# 修法①：按 tag 与 query 的**匹配质量**给分（完全相等 > tag 是 query 的子串且
# 按覆盖长度分级 > query 是 tag 的子串），多 tag 命中轻微累加。分数只用于**本路
# 内部排序**（融合层只吃名次），故取相对量级即可，无需归一。
TAG_AFFINITY_EXTRA = 0.05   # 第 2 个及以后命中 tag 的累加步长（防条数支配排序）

# issue #130 追评：**名次不可信路**名单——这些路的分数是粗粒度、块内大量
# 并列的匹配强度（entity 的 tag 亲和 `_tag_affinity`），其「名次」只由
# `(-score, -importance, id)` 兜底键（写入序）决定、不携带相关性。它们只要
# 出现同分块（同一分数出现 >= 2 次）就整路弃权投票（退回 recall_only 语义：
# 只补候选池、不改排序），避免以写入序冒充名次（issue #130 实测：关掉实体路
# 即从第 50 位精确复原到第 26 位）。按真实打分排序的路（lexical/bm25/fuzzy）
# 不在名单内，行为逐位不变。
_RANK_ABSTAIN_PATHS = ("entity",)

# ---- issue #1005 补充②（测评端 2026-11-23 实测）：配额并集融合 ---------------
# 现场：29 条候选 / 22 题 / 同一判分器下只换召回——加权 RRF(0.5/0.5) 77.3%、
# RRF(0.7/0.3) 81.8%，而「各取前 4 再合并」的配额并集 86.4%。机理可解释：
# 一路排 1、另一路排 20 的条目，融合后掉出前 8；而并集保证两路最好的候选都在。
# 故小库上 RRF 的加权会互相稀释，并集更稳。约束：候选池变大后并集会把长尾
# 一起铺开、挤掉强路共识项，所以**只在池子小于阈值时启用**，超出回退 RRF。
UNION_Q_DEFAULT = 4          # 每路取前 q 进并集
UNION_MAX_CANDIDATES = 200   # 候选池超过此规模则回退 RRF（小库才是并集的场合）


def union_fuse(ranked_ids, q=None, path_order=None):
    """配额式并集：每路取前 q，按「路内名次」逐轮交错，首次出现者定序。

    生效条件：ranked_ids 是 {路名: [nid, ...]}（已按本路名次排好序）。
    返回 (order, scores, prov)：
      order  = [(nid, path, rank)]，交错后的最终顺序；同 nid 只留首次出现的位次。
      scores = {nid: 1/(1+pos)}——严格递减，下游 `-score` 排序即等于本顺序。
      prov   = {nid: [{path, rank, union: True}]}，含该 nid 在**各路** q 窗口内的名次。
    不适用条件：不做分数级融合（并集只吃名次，不走 1/(K+rank) 加权）；
        单路输入时退化为该路前 q 的顺序，与 RRF 单路口径不同（融合口径按调用方选）。
    """
    q = int(UNION_Q_DEFAULT if q is None else q)
    if q <= 0:
        return [], {}, {}
    names = [n for n in (path_order if path_order is not None else list(ranked_ids))
             if ranked_ids.get(n)]
    order, seen = [], set()
    for r in range(q):
        for name in names:
            ids = ranked_ids[name]
            if r >= len(ids):
                continue
            nid = ids[r]
            if nid in seen:
                continue
            seen.add(nid)
            order.append((nid, name, r + 1))
    scores = {nid: 1.0 / (1.0 + i) for i, (nid, _p, _r) in enumerate(order)}
    prov = {}
    for nid, _name, _rank in order:
        entry = []
        for name in names:
            try:
                rr = ranked_ids[name].index(nid) + 1
            except ValueError:
                continue
            if rr <= q:
                entry.append({"path": name, "rank": rr, "union": True})
        prov[nid] = entry
    return order, scores, prov


def _tag_affinity(tags, query: str) -> float:
    """实体路的匹配强度（> 0 才算命中）。纯函数、可复算、零 IO。

    生效条件：tags 可迭代且 query 非空；命中口径与旧实现逐字一致
    （`len(t) >= 2` ∧ 「t 在 query 中 ∨ query 在 t 中」），只把布尔命中换成强度。
    不适用条件：不做语义等价/同义判断——词面之外一律不算命中（口径不变）。
    """
    q = str(query or "")
    affs = []
    for t in tags:
        t = str(t)
        if len(t) < 2 or not q:
            continue
        if t == q:
            affs.append(1.0)
        elif t in q:
            affs.append(0.5 + 0.5 * (len(t) / max(len(q), 1)))
        elif q in t:
            affs.append(0.5 * (len(q) / max(len(t), 1)))
    if not affs:
        return 0.0
    affs.sort(reverse=True)
    return affs[0] + TAG_AFFINITY_EXTRA * (len(affs) - 1)


DEFAULT_BUDGET = 40000  # 0.12.0 中文默认：20 条 × 2000 token
# recall 单条上限：超预算的条目按此截断纳入（而非丢弃），避免"逆向淘汰"。
# 0 = 关闭截断，回到"超大一律跳过"的旧行为。
DEFAULT_MAX_ITEM_TOKENS = 2000  # 0.12.0 中文默认单条证据上限

# ---- P3-temporal：时间路的核与口径（设计稿 §6.3，裁定 12）-------------------
# 核**必须**来自唯一权威 `md_cg/whitebox_kb/aeis_core/time_core.py::cred_factor`
# （该模块 docstring 逐字点名 `exp(-t/τ)` 为 bug）；本模块**不写任何指数核**。
#: γ（衰减率）可配 env —— 与 `MDCG_SPREAD_DECAY` 同款：缺失/非法即回落缺省。
TEMPORAL_GAMMA_ENV = "MDCG_TEMPORAL_GAMMA"
#: 半衰期真源 = `links.DECAY_DAYS`（30 天，`md_cg/links.py:53`）——不复制字面量，
#: 由 `temporal_gamma()` 现取；此处只写明「γ 缺省 = ln2 / 半衰期」这一换算。
#: 单位口径（**最易错处**）：γ 是「每天」的速率，故 Δt 必须**以天为单位**喂入。
TEMPORAL_DT_UNIT = "day"
#: 分数下限（floor）：`cred_factor(gamma, dt, floor, 1.0)` 的 floor。
#: 取值理由：0.5**10 ≈ 9.77e-4 < 1e-3 —— 30 天半衰期下 300 天（10 个半衰期）
#: 之后衰减已落到 1e-3 以下，继续区分无信息量；floor=1e-3 让**老节点/缺
#: created_at 的节点**仍带非零分进入本路，而不是被乘成 0 后不可召回
#:（读数见 `md_cg/test_time_core_lint.py` 的 G4 floor 组）。
TEMPORAL_SCORE_FLOOR = 0.001

#: 各路分数的**下限哨兵**：该路打分函数的下界。缺声明 ⇒ 本路不做 floor 判据。
#: 新增路只需在此登记其下限（若确有下限），判据即自动覆盖——不再需要维护路名名单。
#: 与 _RANK_ABSTAIN_PATHS 的本质区别：名单漏登记 ⇒ 该路**同族病理整体逃逸**；
#: 下限漏登记 ⇒ 只少一条判据，whole_tie 仍在，**不会误伤**（fail-safe 方向相反）。
PATH_SCORE_FLOORS = {"temporal": TEMPORAL_SCORE_FLOOR}


# 生效条件：scores 为**已按 (-score,-importance,id) 排好序**的本路分数序列（float 列表）；
# name 为该路名；floors 缺省取 PATH_SCORE_FLOORS。返回 None = 名次可信，否则返回
# 不可信的理由串（"whole_tie" / "floor_mass"）。
# 不适用条件：不判「分数是否有意义」（那需要 ground truth）；只判「名次是否由分数
# 决定」——即「同分块内部的相对名次是否只由兜底键（id）决定」。纯函数、零 IO、
# 零依赖、零训练、可复算（只读该路自己的分数序列）。
def rank_credibility(name, scores, floors=None):
    """该路本轮的名次是否可信（issue #197 / #205，与路名无关的性质判据）。

    动机（issue #130 追评的残留）：原判据是**硬编码路名名单**
    _RANK_ABSTAIN_PATHS = ("entity",)——用「路名」表达「名次不可信」这条
    **性质**，于是 ① 同一文件 :1966 的注释自认 temporal 同病、名单却没它，
    该路仍以全权重投票；② 新增检索路不会自动纳入（漏报风险）。

    本判据锚定**机制**而非**表象**（#205 §1.1）：
      · whole_tie：整路一个分数 ⇒ 路内序 = 兜底键序，名次零信息；
      · floor_mass：该路声明的分数下限被 **>=2 个**候选取到 ⇒ 该块内分数不可分辨
        （temporal 的退化形态：cred_factor 在 Δt 远大于 10 个半衰期后把分数夹在
        TEMPORAL_SCORE_FLOOR 上，块内年龄信息被**完全擦除**）。
    **不**把「存在同分块」当作不可信：lexical / chain / graph 也都含同分块
    且它们是健康的（#205 §1.2(d) 实测：_has_block 型判据把 MRR 从 0.3469 打到
    0.1306，-62%）——判据必须锚定「信息被擦除」这一机制，而不是「存在并列」。

    阈值取 >= 2（1 个下限候选时其名次由它相对其余候选的分数唯一决定，无歧义）。
    """
    if not scores:
        return None
    if len(set(scores)) == 1:
        return "whole_tie"          # 全路一个分数 ⇒ 路内序 = 兜底键序
    fl = (floors if floors is not None else PATH_SCORE_FLOORS).get(name)
    if fl is not None and sum(1 for s in scores if s == fl) >= 2:
        return "floor_mass"         # 下限被夹住 ⇒ 该块内分数不可分辨
    return None


# ==========================================================================
# W5 路线B · 路径指纹（path_fingerprint）：把「我走了哪条路」聚合成一个
# **单一、可命名、可指认、确定性可复算**的对象。
#
# 五标志之「路径感知」在全亮档要求「单一可命名、运行时可自述的路径对象」；
# 本仓既有路径读数分散（`docs/eval/W5_标志线与融合核对_v0.1.md` §一）：
#   · 选面 scanned/kept/truncated/comparable 与 L2 递归 trace/stopped_by
#     （`md_cg/consistency.py`）——**判定面**；
#   · 命中路 per_path/provenance（本模块 `search_rrf`）——**检索面**。
# 本函数把一次**检索决策**的路径聚合成三段（selection/recursion/paths）＋
# 一个稳定 hash，落在 `search_rrf`/`recall` 返回的 meta（新增 `path_fingerprint` 键）。
# 落**检索面**而非判定面的理由：命中路 provenance（每候选被哪几路捞到、排第几）
# **只在检索面存在**——落判定面将不得不凭空造「paths」段（无中生有，违反白箱纪律）；
# 检索面本身亦能自陈选面（scanned/gates/fused/judge_filtered）与递归展开
# （因果路多跳 depth/hops）。
#
# 纪律：**只增不改**——既有 meta 键一个不动；**纯聚合输出**，不改检索/判定行为；
# hash **确定性**（sha256 over 排序归一 JSON，不含时间戳/随机/uuid/对象地址）。
# ==========================================================================

PATH_FINGERPRINT_KEYS = ("selection", "recursion", "paths")


# 生效条件：selection/recursion/paths 三段任一可为 None（按空 dict 代入），返回 {"selection":…,"recursion":…,"paths":…,"hash":…}；hash=sha256(三段排序归一 JSON)[:16]，同一三段（键序无关、列表序保留）恒得同一 hash，不含时间戳/随机数/对象地址。不适用条件：把三段内容跨进程对齐时仍须各自归一，本函数只保证「同结构同 hash」，不改写任何语义。
def build_path_fingerprint(selection=None, recursion=None, paths=None) -> dict:
    """一次决策的路径指纹：三段（选面/递归/命中路）＋稳定 hash。

    **只增不改**的聚合器——不读盘、不写盘、不改任何既有返回值，只把调用方
    已算好的三段读数归一成单一对象。hash 用 sha256（非内置 hash()：后者有随机
    盐，跨进程不稳定），对 `json.dumps(..., sort_keys=True)` 的规范串取值——故
    **确定性**：同一三段恒得同一 hash，且**不含**时间戳/随机数/对象地址。
    """
    fp = {"selection": dict(selection or {}),
          "recursion": dict(recursion or {}),
          "paths": dict(paths or {})}
    canon = json.dumps(fp, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":"), default=str)
    fp["hash"] = hashlib.sha256(canon.encode("utf-8")).hexdigest()[:16]
    return fp


# 生效条件：environ（缺省 os.environ）里 TEMPORAL_GAMMA_ENV 为真值且 float() 可解析且 > 0 时返回该值；缺失/空串/不可解析/非正数一律回落 `math.log(2)/links.DECAY_DAYS`（缺省半衰期 30 天）。
def temporal_gamma(environ=None) -> float:
    """时间邻近度衰减率 γ（**每天**）的唯一读取点。"""
    raw = (environ or os.environ).get(TEMPORAL_GAMMA_ENV)
    if raw:
        try:
            g = float(raw)
        except (TypeError, ValueError):
            g = 0.0
        if g > 0:
            return g
    from .links import DECAY_DAYS      # 半衰期唯一真源（links.py:53，30 天）
    return math.log(2.0) / float(DECAY_DAYS)


def _tokens_from_counts(cjk: int, other: int) -> int:
    """Shared nonempty-text estimate, preserving the existing float formula."""
    return int(cjk * 0.6 + other / 4) + 1


# 生效条件：text 为假值（None/空串）时返回 0，否则按「CJK 0.6/字 + 其余 /4」计算并返回 int(cjk*0.6 + other/4) + 1。
def est_tokens(text: str) -> int:
    """确定性 token 估算：CJK 0.6/字 + 其余 /4（与白箱 adapter 口径一致）。"""
    if not text:
        return 0
    cjk = sum(1 for ch in text if 0x4e00 <= ord(ch) <= 0x9fff
              or 0x3040 <= ord(ch) <= 0x30ff)
    other = len(text) - cjk
    return _tokens_from_counts(cjk, other)


# 生效条件：text 非空且 max_tokens > 0 时返回 est_tokens 口径 ≤ max_tokens 的摘录，text 为空或 max_tokens ≤ 0 时返回空串 ''，est_tokens(text) ≤ max_tokens 时原样返回 text。
def excerpt_tokens(text: str, max_tokens: int) -> str:
    """按 est_tokens 口径截取正文前 max_tokens 的摘录（用于 recall 的单条上限）。

    定义在模块级而非类内：它被 MdCGOS.recall 的装包循环调用，放在任一类的内部
    都可能让另一处拿不到（同类错误曾导致 AttributeError）。
    预算按「正文前缀 + 省略号」整体估算，保留能够容纳的最长前缀。
    省略号属于其余字符；整体估算中的固定 +1 只计一次。
    """
    if not text or max_tokens <= 0:
        return ""
    if est_tokens(text) <= max_tokens:
        return text                      # 已足够小，原样返回（不放大）
    ellipsis = "…"
    cjk = other = keep = 0
    for index, char in enumerate(text):
        if 0x4e00 <= ord(char) <= 0x9fff or 0x3040 <= ord(char) <= 0x30ff:
            cjk += 1
        else:
            other += 1
        # rstrip removes trailing whitespace; an internal gap still counts
        # when a later nonspace character is admitted.
        if char.isspace():
            continue
        if _tokens_from_counts(cjk, other + 1) > max_tokens:
            break
        keep = index + 1
    return text[:keep] + ellipsis


# 生效条件：text 为可调用 .strip().encode("utf-8") 的字符串时，返回 hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:n]，n 默认 12 只决定摘要截取长度。
def _sig(text: str, n: int = 12) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:n]


# 公开别名：供 hive 侧引用，勿再直接引用私有名
sig = _sig


_SUBSTRING_CACHE_MAX_TERM = 64


def _contains_substring_at_length(term, text, length, substrings):
    """Test one length, reusing query-local pieces for ordinary-sized terms."""
    n = len(term)
    # Long terms use the same search without retaining their potentially
    # quadratic number of substrings. Nothing is cached by document/process.
    if substrings is None or n > _SUBSTRING_CACHE_MAX_TERM:
        for i in range(n - length + 1):
            if term[i:i + length] in text:
                return True
        return False
    pieces = substrings.get(length)
    if pieces is None:
        pieces = tuple(dict.fromkeys(term[i:i + length]
                       for i in range(n - length + 1)))
        substrings[length] = pieces
    for piece in pieces:
        if piece in text:
            return True
    return False


# 生效条件：term 与 text 均非空时，term 整词出现在 text 中返回 1.0；否则仅当 term 长度 n≥2 且存在长度 L 满足 2≤L<n 的最长命中子串时返回 0.5*L/n；term 或 text 为空、term 长度 <2、或无此类命中子串时返回 0.0。
def _term_degree(term: str, text: str, substrings=None) -> float:
    """词在文本中的分级命中（0~1）：整词出现 1.0；否则取最长命中子串的长度比 × 0.5。

    这是「模糊匹配」的最朴素形态——不要求整词命中，允许部分覆盖，
    但部分覆盖必须给出可解释的隶属度（命中越长越隶属）。
    部分命中额外打五折：**只有整词命中才可能 ≥ 0.5**，避免「红按钮 / 蓝按钮」
    这类共享后缀造成过高误配（模糊路的职责是补充线索，不是压倒词法路）。
    """
    if not term or not text:
        return 0.0
    if term in text:
        return 1.0
    n = len(term)
    if n < 3:
        return 0.0

    # The longest possible partial match has only two candidate substrings.
    # Check it directly so near-exact matches keep their constant probe count.
    if substrings is not None and n <= _SUBSTRING_CACHE_MAX_TERM:
        edges = substrings.get(n - 1)
        if edges is None:
            edges = (term[:-1], term[1:])
            substrings[n - 1] = edges
    else:
        edges = (term[:-1], term[1:])
    if edges[0] in text or edges[1] in text:
        return 0.5 * (n - 1) / n
    if n == 3:
        return 0.0

    # A partial match of length >= 2 necessarily contains a matching bigram.
    # Rejecting this common case first avoids testing every longer substring.
    if not _contains_substring_at_length(term, text, 2, substrings):
        return 0.0
    # Existence is monotone in length: a matching L-character substring also
    # contains a matching (L-1)-character substring. Binary search therefore
    # finds exactly the same longest partial match as the descending scan.
    low, high = 2, n - 2
    while low < high:
        middle = (low + high + 1) // 2
        if _contains_substring_at_length(term, text, middle, substrings):
            low = middle
        else:
            high = middle - 1
    return 0.5 * low / n


def _prepare_coverage(tw):
    """Prepare weights and lazy substring caches for a single query."""
    terms = []
    denominator = 0.0
    for term, weight in (tw or {}).items():
        if str(term).startswith("__") or weight <= 0:
            continue
        denominator += weight
        terms.append((str(term), weight, {}))
    return terms, denominator


# 生效条件：tw 为 {词: 权重} 映射（None 视作空），只累加 t 不以 "__" 开头且权重 w > 0 的项，返回 num/den；tw 无有效项（den 为 0）时返回 0.0，text 任意（转交 _term_degree）。
def _weighted_coverage(tw: dict, text: str, prepared=None) -> float:
    """词权 × 分级命中的加权覆盖率 ∈ [0,1]。"""
    num = 0.0
    if prepared is None:
        # One-off consistency/consolidation calls do not benefit from building
        # query caches. Keep their original single-pass weight accumulation.
        den = 0.0
        for t, w in (tw or {}).items():
            if str(t).startswith("__") or w <= 0:
                continue
            den += w
            num += w * _term_degree(str(t), text)
    else:
        terms, den = prepared
        for t, w, substrings in terms:
            num += w * _term_degree(t, text, substrings)
    return num / den if den else 0.0


# ---------------------------------------------------------------------------
# 条件空间结构化匹配（白箱语义路）——只读节点「声明的条件」，不读正文词面。
#
# 与 fuzzy 路的正交关系：
#   fuzzy     = 词表驱动（SYNONYM_GROUPS_WEIGHTED 隶属度 + 大域 IDF）→ 问「像不像」
#   semantic  = 条件结构驱动（CCG 生效条件 + condition_space 四槽）→ 问「条件满不满足」
# 理论依据：《认知过程》第五章「相似度可以产生候选，但不授予执行资格」；
# 条件空间重合率是《激活引擎》cond_match 已被认证的度量。
# ---------------------------------------------------------------------------

# 条件字段：只有这两个走「空值语义哨兵化」（见 _ccg_field 的收口范围说明）
_COND_FIELDS = ("生效条件", "不适用条件")


# 生效条件：value 为 None 或 str(value).strip() 去掉首尾空白与尾部句读（。.．,，;；、）后为空、或命中 nodefile.is_dep_sentinel、或整体被成对括号包裹（剥壳后）命中该哨兵表时返回 True，其余返回 False（不做语义猜测）。
def _is_null_condition(value) -> bool:
    """条件槽的「空值语义」判据（⑤ 单点）：该值是否只表示「没有这个条件」。

    委托 `nodefile.is_dep_sentinel`（仓内既有的「无值」哨兵表与判据单点，
    nodefile.py:180/:184——`无依赖/无/不适用/不需要/none/n/a/na/-/—` 及
    「哨兵 + 括号说明」形态），**不新造第二份哨兵表**（两份表必然漂移，与
    CCG 术语单点纪律同源）。本席只补三处等价形态，都属空值语义而非新词面：
      · 尾部句读：`无。` / `无.` → 去尾后命中哨兵表；
      · 整体括号包裹：`（无）` / `(无)` / `【无】` → 剥壳后命中哨兵表
        （`_md_cg_p0` 语料的 `non_applicable_conditions: ["（无）"]` 即此形态）；
      · `None` / 空串 / 纯空白 → 空值本身。
    反向守卫（防误判真实陈述）：`无法确定` / `无缓存场景` / `无持久化介质`
    这类**不**命中（哨兵表只认完全相等或「哨兵+括号说明」），故真条件一字
    不动——本判据不做任何语义猜测。
    """
    s = "" if value is None else str(value).strip()
    s = s.rstrip("。.．,，;；、 \t")
    if not s:
        return True
    # 大小写折叠只在本判据内做（`is_dep_sentinel` 按自身契约要求完全相等）：
    # `None` / `none` / `N/A` 同属空值语义，仍复用**同一张**哨兵表，不新造词表。
    def _hit(x):
        return nodefile.is_dep_sentinel(x) or nodefile.is_dep_sentinel(x.lower())
    if _hit(s):
        return True
    for lp, rp in (("（", "）"), ("(", ")"), ("【", "】"), ("[", "]"),
                   ("〈", "〉"), ("《", "》")):
        if s.startswith(lp) and s.endswith(rp) and len(s) > len(lp) + len(rp):
            if _hit(s[len(lp):-len(rp)].strip()):
                return True
    return False


# 生效条件：name 属 _COND_FIELDS 且该行值命中 _is_null_condition（空值语义哨兵）时返回空串（= 未声明该条件）；否则委托 nodefile.ccg_field_value（判据与取值单点）返回行值（缺行回落空串，非条件字段的取值面一字不动）。
def _ccg_field(content: str, name: str) -> str:
    """取 CCG 正文中 `# <name>` 那一行的值（确定性扫描，无正则回溯风险）。

    委托 `nodefile.ccg_field_value`（判据与取值单点，2026-09-28 收口径）：
    冒号可有可无——无冒号形态取标题后首个非空非标题行。返回契约保持 `str`
    （缺行仍回落空串），不动既有调用面。

    ⑤ 空值语义哨兵（2026-09-30，探针 P-5 挖出的报告外真缺陷）：**条件字段**
    的哨兵值（见 `_is_null_condition`）一律归零为空串——「不适用条件：无」是
    「没有负条件」的填充，不是一条真实条件。此前它被原样当成负条件词：单字词
    「无」是既有生效条件「…；约束：无」的子串 ⇒ `_weighted_coverage` 恒 1.0
    ≥ CLASH_HIGH(0.6) ⇒ **任意两个带该哨兵的节点无条件判 condition_clash**，
    连逐字相同的节点也判 DEFER 并建工单（探针实测 conflict_strength=1.0）。
    不许调阈值绕过：判据落在**取值**这一步（空值语义 vs 真实词面），阈值一字
    未动。

    收口范围（硬约束「单点优先，第二处委托调用」）：本函数是条件取值的唯一
    读点——`_declared_conditions`（既有节点侧）与 `consistency._new_terms`
    （新节点侧，经 `consistency._prims` :100 取用本函数）**都**从这里取条件行，
    故**这两行**的收口即两函数同步（⚠ 见本函数体首行的 #215 更正：条件**行**同源不等于「正条件的全部来源」同源）；`_new_terms` 所在的 consistency.py 不在本席改动面
    内，靠委托生效，不另写第二份判据。**只对 `_COND_FIELDS` 生效**：功能名/
    执行/子功能等非条件字段取值面一字不动（backfill/crosscheck/consolidate
    的条件改写与 `_slot_text` 的结论槽比对均不受影响）。
    """
    # ⚠ issue #215（2026-10-13 DSH 端）**更正上方声明的范围**：本函数收口的
    # 是**条件行**，不是「正条件的全部来源」。consistency._new_terms 在取完
    # 条件行之后**额外并入 condition_space 各槽值**（consistency.py 内实现，
    # 非经本函数），而 _declared_conditions **不读 condition_space**。
    # 故两侧口径**不同源**：
    #     新节点侧 pos = [条件行] + [槽值…]
    #     既有节点侧 pos = [条件行]（+ comment.生效条件 / fm 声明）
    # 原注释「故一处收口即两函数同步」**超出了本函数的收口范围**，据此判断
    # 「两侧已同源」是错的。该不同源正是 issue #215 报的 L1-c 静默失效的
    # 直接成因：默认落盘形态下 c3 实测 0.7455，恰在 SAME_COND_HIGH=0.75 之下
    # （对齐形态 0.7914），阈值一字未动。
    # 两侧**是否应**同源属设计裁定（见该 issue 回复）；本注释只登记**事实**。
    # 口径差经 consistency.check 的 cond_routes 字段回传，可供复核。
    val = nodefile.ccg_field_value(content, name) or ""
    if name in _COND_FIELDS and val and _is_null_condition(val):
        return ""
    return val


# 生效条件：当 fm 为 dict 且 content 为字符串时，返回从 CCG 正文、state_attributes.comment 与 non_applicable_conditions 三处合并去重后的 (生效条件列表, 不适用条件列表)。
def _declared_conditions(fm: dict, content: str):
    """节点声明的条件证据 → (生效条件列表, 不适用条件列表)。

    三处来源合并去重（保序）：
      1. CCG 正文 `# 生效条件：` / `# 不适用条件：`（哨兵已在 `_ccg_field` 归零）
      2. frontmatter.state_attributes.comment.生效条件 / .不适用条件（迁移语料形态）
      3. frontmatter.non_applicable_conditions

    ⑤（2026-09-30）：三处一律经 `_push` 过 `_is_null_condition`——fm 里的
    `non_applicable_conditions: ["无"]`（写入面 `mdcg.add` :1898 会把 CCG
    哨兵行结构化进 fm）与 comment 里的迁移形态同属空值语义，不得当真实条件
    参与比对（否则单字词「无」命中既有「约束：无」→ 无条件 condition_clash）。
    """
    pos, neg = [], []

# 生效条件：当 bucket 与 val 传入且 str(val).strip() 得到的 s 非空、未命中 _is_null_condition（空值语义哨兵）、且 s 尚不在 bucket 中时，将 s 追加到 bucket；s 为空/哨兵值/已存在时不追加；
    def _push(bucket, val):
        s = str(val).strip()
        if s and not _is_null_condition(s) and s not in bucket:
            bucket.append(s)

    _push(pos, _ccg_field(content, "生效条件"))
    _push(neg, _ccg_field(content, "不适用条件"))
    st = fm.get("state_attributes")
    comment = st.get("comment") if isinstance(st, dict) else None
    if isinstance(comment, dict):
        for k in ("生效条件", "适用条件"):
            for x in (comment.get(k) or []):
                _push(pos, x)
        for x in (comment.get("不适用条件") or []):
            _push(neg, x)
    for x in (fm.get("non_applicable_conditions") or []):
        _push(neg, x)
    return pos, neg


# 生效条件：neg_texts 非空且 tw 中存在长度 ≥ 2、权重 ≥ min_weight（默认 0.6）的词，其对该拼接 blob 的 _term_degree ≥ 0.5 时返回 True；neg_texts 为空或无此类词时返回 False。
def _neg_hit(tw: dict, neg_texts, min_weight: float = 0.6) -> bool:
    """不适用条件是否被查询词**整词**命中——条件级负路由。

    只认高置信词（权重 ≥ min_weight）且整词命中（_term_degree ≥ 0.5），
    避免「其它」「无需例外」这类泛化负条件把候选误杀。
    """
    if not neg_texts:
        return False
    blob = " ".join(str(x) for x in neg_texts)
    for t, w in (tw or {}).items():
        if w < min_weight or len(str(t)) < 2:
            continue
        if _term_degree(str(t), blob) >= 0.5:
            return True
    return False


# 生效条件：a 与 b 均为可取 a[0]、a[1]（b[0]、b[1]）并能 float() 的两元素窗口，否则（TypeError/ValueError/IndexError/KeyError）返回 0.0；交叠 hi > lo 时返回 min(1.0,(hi-lo)/span)，span ≤ 0 返回 1.0，hi ≤ lo 返回 0.0。
def _window_overlap(a, b) -> float:
    """两个时间窗 [t1,t2] 的交叠比（0~1）= 交叠长度 / 较短窗长度。"""
    try:
        a1, a2 = float(a[0]), float(a[1])
        b1, b2 = float(b[0]), float(b[1])
    except (TypeError, ValueError, IndexError, KeyError):
        return 0.0
    lo, hi = max(a1, b1), min(a2, b2)
    if hi <= lo:
        return 0.0
    span = min(a2 - a1, b2 - b1)
    return 1.0 if span <= 0 else min(1.0, (hi - lo) / span)


# 生效条件：cs 为映射；仅当 cs["observation_position"] 有值才把 q_domain 与它的 domain_similarity 以权重 2.0 计入，仅当 observation_tool/existence_constraint 有值才以 tw 取最佳 _term_degree 并按 1.0 计入，仅当 cs["time_window"] 与 ctx_tw 同时有值才按 1.0 计入 _window_overlap；缺信息槽不进分母，den 为 0 时返回 0.0，否则返回加权平均。
def _slot_overlap(tw: dict, cs: dict, q_domain=None, ctx_tw=None) -> float:
    """condition_space 四槽的加权重合度 ∈ [0,1]。

    只对**双方都有信息**的槽计分（缺失槽不进分母），避免「字段没填」被当成
    「条件不匹配」而系统性压低分数。position 权重 2（域是最强的条件证据）。
    """
    parts = []          # [(权重, 取值)]
    pos = cs.get("observation_position")
    if pos:
        sim = 0.0
        if q_domain:
            sim = routing.domain_similarity(
                routing.normalize_domain(pos),
                routing.normalize_domain(q_domain))
        parts.append((2.0, sim))
    for key in ("observation_tool", "existence_constraint"):
        v = cs.get(key)
        if v:
            best = max((_term_degree(str(t), str(v)) for t in tw), default=0.0)
            parts.append((1.0, best))
    win = cs.get("time_window")
    if win and ctx_tw:
        parts.append((1.0, _window_overlap(win, ctx_tw)))
    den = sum(w for w, _ in parts)
    return (sum(w * v for w, v in parts) / den) if den else 0.0


# 生效条件：cg 提供时，kw 为映射且 kw["session"] 真值则返回该值；否则返回 getattr(cg, "session", None)（MdCGSecure 由 principal.session 注入）；两者皆假值时返回 None。
def _writer_session(cg, kw=None):
    """写入方会话归属（H3 归属并列用）：显式声明优先，其次实例归属。

    与读面既有口径同源（`:3624` 的 `session or getattr(self, "session", None)`），
    不新造第二套取值口径。`MdCGSecure.__init__` 把 `principal.session` 注入
    `self.session`（经 mcp_server 的 `_normalize_session` 归一），故会话归属
    在写入侧可得——合并时把它并列落进目标 fm，召回侧即可识别「被哪些会话
    确认过」（跨会话合并的处置选择依据见 `forgetting.note_source`）。
    """
    return (kw or {}).get("session") or getattr(cg, "session", None)


# 生效条件：verify 为真值时返回 (norm, _sig(norm)) 二元组，norm 为 json.dumps(verify, sort_keys=True, ensure_ascii=False, separators=(",",":"), default=str)；verify 为假值（None/空）时返回 ('', '')。
def _verify_norm(verify):
    """判据规范化 + 指纹：判据由 propose 声明，指纹不一致即视为被改写。"""
    if not verify:
        return "", ""
    import json as _json
    norm = _json.dumps(verify, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":"), default=str)
    return norm, _sig(norm)


# 生效条件：无 required 形参；当 os.environ 中 MDCG_REDTEAM_REQUIRED 去空白小写后为 "1"/"true"/"yes" 时返回 True，否则返回 False。
def _redteam_required():
    return os.environ.get("MDCG_REDTEAM_REQUIRED", "").strip().lower() \
        in ("1", "true", "yes")


# 生效条件：无 required 形参；当 os.environ 中 MDCG_REVIEW_DUAL_CHECK 去空白小写后属 1/true/yes/on 时返回 True，否则 False（缺省关，避免升级即阻断既有裁决流程）。
def _dual_check_required():
    """裁决是否强制「反思单元 + 验证单元」双复核（2026-10-27 使用者裁定）。

    裁定原话：「裁决需要用反思单元和验证单元复核。」缺省**关**——与
    `MDCG_REDTEAM_REQUIRED` 同款：既有脚本/蜂巢流程不该因升级而中断，
    由部署方显式开启（DSH 端建议开）。
    """
    return os.environ.get("MDCG_REVIEW_DUAL_CHECK", "").strip().lower() \
        in ("1", "true", "yes", "on")


#: 复核单元名的中英文同义归一（判据只认两类 + 人工）。
REVIEW_UNIT_ALIASES = {
    "reflect": "reflect", "reflection": "reflect", "反思单元": "reflect",
    "反思": "reflect", "反思者": "reflect", "reflect_unit": "reflect",
    "verify": "verify", "verifier": "verify", "verification": "verify",
    "验证单元": "verify", "验证": "verify", "验证者": "verify", "verify_unit": "verify",
    "human": "human", "man": "human", "user": "human", "使用者": "human",
    "人工": "human", "人工裁定": "human", "human_review": "human",
}


# 生效条件：name 为假值时返回空串；否则 strip/lower 后查 REVIEW_UNIT_ALIASES，命中返回归一名，未命中原样返回小写值。
def _norm_review_unit(name):
    """复核单元名归一 → reflect / verify / human（未知名原样返回，便于报错点名）。"""
    raw = str(name or "").strip().lower()
    if not raw:
        return ""
    return REVIEW_UNIT_ALIASES.get(raw, raw)


class _VerifiedReviewers(tuple):
    """经服务端校验过的复核单元元组标记（仅由 _verify_reviewers 构造，区分于外部裸入参）。

    proof 仅包含经令牌验签或非 NullSigner 签章通过的单元映射（绝不含裸声明），
    target 绑定本次裁决的目标 node_id（防止跨节点复用）。
    """

    def __new__(cls, units=(), *, proof=None, target=None):
        obj = super().__new__(cls, units)
        obj.proof = dict(proof or {})
        obj.target = str(target or "").strip() or None
        return obj


# 生效条件：name 经 strip、剥离尾部中英文括号注记、去除全部空白并 casefold 后返回；空值返回 ""（与 review_evidence.norm_actor 同源）。
def _norm_review_actor(name) -> str:
    """复核主体名归一（与 ccgc._same_subject / review_evidence.norm_actor 同口径）。"""
    from .review_evidence import norm_actor as _na
    return _na(name)


# 生效条件：a/b 经 _norm_review_actor 归一后均非空且相等时返回 True，否则返回 False。
def _same_review_actor(a, b) -> bool:
    from .review_evidence import same_actor as _sa
    return _sa(a, b)


# 生效条件：pid/unit/actor/node_id 规范化为固定键排序的紧凑 UTF-8 JSON 字节串，供签章与验签同源使用。
def _review_attest_payload(pid: str, unit: str, actor: str, node_id: str = "") -> bytes:
    body = {
        "pid": str(pid or "").strip(),
        "node_id": str(node_id or "").strip(),
        "unit": _norm_review_unit(unit),
        "actor": str(actor or "").strip(),
    }
    return json.dumps(body, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


# 生效条件：unit 归一后属 reflect/verify/human 且 actor 去空白非空、且 pid 或 node_id 至少一个非空、且签名器非 NullSigner 时返回带 sig 的复核签章字典；否则抛 ValueError。
def sign_review_attestation(pid: str, unit: str, actor: str,
                            node_id: str = "", signer=None) -> dict:
    """签发一条绑定提案/节点的复核单元签章（供蜂巢/宿主/Tier-3 确认面使用）。

    human 单元 = 持有设计者令牌的主体，**可以是另一个 AI 实例**（2026-11-22 使用者澄清）：
    灵枢的设计目标是 AI 的真正自我维持，闸门要的是「独立于写入者的第二个持证主体」，
    而非自然人签名。
    """
    u = _norm_review_unit(unit)
    if u not in ("reflect", "verify", "human"):
        raise ValueError(f"未知复核单元：{unit!r}")
    actor_s = str(actor or "").strip()
    if not actor_s:
        raise ValueError("签章缺少复核主体 actor")
    pid_s = str(pid or "").strip()
    nid_s = str(node_id or "").strip()
    if not pid_s and not nid_s:
        raise ValueError("签章必须绑定 pid 或 node_id")
    from . import signer as _sg
    s = signer or _sg.get_signer()
    if getattr(s, "name", "") == "null" or isinstance(s, _sg.NullSigner):
        raise ValueError("NullSigner 不可用于复核签章（fail-closed）")
    payload = _review_attest_payload(pid_s, u, actor_s, nid_s)
    sig = s.sign(payload, ctx={"action": "review_attest"})
    out = {"unit": u, "actor": actor_s, "sig": sig}
    if pid_s:
        out["pid"] = pid_s
    if nid_s:
        out["node_id"] = nid_s
    return out


# 生效条件：raw 为任意入参项；若为 dict 则剔除 token/secret/sig 等凭据字段（仅留键存在标记与非敏感元数据），否则转为截断字符串，绝不泄露凭据明文。
def _sanitize_review_claim(raw):
    if isinstance(raw, dict):
        clean = {}
        for k in ("unit", "role", "name", "actor", "pid", "node_id"):
            v = raw.get(k)
            if v is not None and str(v).strip():
                clean[k] = str(v).strip()[:120]
        if raw.get("token"):
            clean["has_token"] = True
        if raw.get("sig"):
            clean["has_sig"] = True
        return clean
    return str(raw)[:120]


# ---- 审核队列裁决动作（治理层）· 2026-09-19 阶段一 ----------------------------
# **命名空间隔离**：`noop` 一词在 lifecycle.py / trust.py 中已被占用为**状态迁移
# 结果码**（`check`/`stamp` 返回的 code，语义「同状态、不写盘」）；这里的 noop 是
# **审核队列裁决动作**（语义「已评估、判定不改变任何现有记忆」）。沿用
# `lifecycle_state` 改名先例（同结构两义必生歧义）：两处**不共用常量、不互相
# import**，靠各自的常量名与返回体区分——迁移结果码出现在 `(ok, code, why)`，
# 裁决动作出现在 `review_decide` 的入参与 decisions.jsonl 的 `decision` 字段。
DECISION_ACCEPT = "accept"
DECISION_REJECT = "reject"
DECISION_EDIT = "edit"
DECISION_MERGE = "merge"
DECISION_NOOP = "noop"

#: 合法裁决动作全集——`review_decide` 的唯一校验源（原先硬编码在函数体，与
#: status 映射、工具面 schema、CLI 子命令三处各写一份，加动作必漏）。
DECISION_ACTIONS = (DECISION_ACCEPT, DECISION_REJECT, DECISION_EDIT,
                    DECISION_MERGE, DECISION_NOOP)

#: 终态裁决状态集（写进 decisions.jsonl 的 `status` 字段）：三者都把提案**关闭**。
#: `needs_reapproval` 刻意不在列——红队打回后仍待再审批，必须继续可见。
TERMINAL_DECISION_STATUS = ("accepted", "rejected", "noop")

#: 待审积压的年龄分桶（#71 治理面读数）：上界为**开区间**，超出末桶者归 AGE_BUCKET_TAIL。
AGE_BUCKETS = ((3600.0, "lt_1h"), (86400.0, "lt_1d"), (7 * 86400.0, "lt_7d"))
AGE_BUCKET_TAIL = "gte_7d"


# 生效条件：rec 支持 .get 时返回 str(rec.get("content") or rec.get("statement") or "")，否则返回 ""；恒不抛。
def pending_body(rec) -> str:
    """待审提案的**正文取数单点**（#69 契约面 · 本批唯一动作）。

    #69 的现行契约是**裁决甲**（`audit.py:72-78/124`：正文落 inbox 不脱敏＝刻意设计；
    普适判据「隐私是对外隐私；内部交流都以可追溯为标准」）。本函数是**唯一**读正文的入口：
    将来若维护者推翻甲改乙（入队按密级脱敏/加密）或丙（只存摘要+指针），**只改这一处**，
    摘要面、检索面、列表面随之收口——本批**不改语义、不动契约**。
    """
    try:
        return str((rec or {}).get("content") or (rec or {}).get("statement") or "")
    except AttributeError:
        return ""


# 生效条件：取 pending_body(rec) 后把换行替换为空格，按 width（缺省 66，负值按 0）切片，仅当原长 > width 时追加省略号，返回该串；恒不抛。
def pending_digest(rec, width: int = 66) -> str:
    """待审提案的**摘要取数单点**（与 `review_cli._brief` 逐位同形：换行压平 + 截断加省略号）。"""
    text = pending_body(rec).replace("\n", " ")
    w = max(0, int(width))
    return text[:w] + ("…" if len(text) > w else "")


# 生效条件：cg 有可调用的 _readable（MdCGSecure 的可见性单点，mdcos.py:4028）时返回 bool(判定结果)，判定抛异常返回 False（fail-closed）；cg 无该属性（纯 MdCGOS：无身份/密级模型，其 get/search/_candidates 亦不设读闸）时返回 True。
def _note_visible(cg, e) -> bool:
    """会话读数出口的可见性谓词（可选钩子口径，N202/N211，2026-09-28）。

    批次 68（2026-09-28）起本函数**委派**给跨层唯一实现
    `security.visible_to`（trust/provenance/evolution/forgetting 同批接线，
    口径必须是同一个，不能各写一份）；本名保留为既有调用方的兼容入口。

    语义：**有身份模型一律按单点判据**（MdCGSecure 是服务面，MCP server 用它），
    无身份模型则无「越权」可言（该实例的 get 本就不设闸）。判据异常按不可见
    （fail-closed：宁可少读，不可 fail-open 泄漏）。
    """
    return _security.visible_to(cg, e)


# 生效条件：cg 索引的 nodes 中该 nid 有条目且 lifecycle.is_archived(该条目) 为真时返回 True；条目缺失时把 None 交给 state_of ⇒ 返回 False（fail-open，与判据单点同语义）。
def _retired_by_id(cg, nid) -> bool:
    """退役判据在「**按 id 取**的节点」上的单点包装（会话续接包台账段用）。

    台账两段（goals / tasks）拿到的是 `_goal_entry` / `tasks._entry` 的**对外条目**
    （只有 id，没有索引条目本身），故此处按 id 回查索引再交判据单点
    `lifecycle.is_archived`——判据仍只此一份，不另立第二套口径。
    """
    e = ((getattr(cg, "index", None) or {}).get("nodes") or {}).get(nid)
    # #562：本函数叫 `_retired_by_id`，判据却只认 archived——superseded 漏过。
    return lifecycle.is_retired(e)


#: 会话续接包台账段（goals / tasks）的取数窗：取全量再过滤退役再截断
#: （`list_goals` 本就全表扫；`tasks.session_tasks` 内部本就先建全量列表再切片，
#: 故不增遍历成本），避免「窗口内的 archived 被剔后不足额」。
_LEDGER_WINDOW = 10 ** 6
#: 台账段每段最终回出的条数（与改动前的 limit=5 逐位一致）。
_PACK_ROWS = 5

#: 写归因三态第三态（2026-10-07 设计者裁定「会话身份三态」）：env → 请求声明
#: → 两者皆无时**显式** 'unattributed'——不再把不可辨认的进程自动随机
#: sess_<hex12> 写进写归因面（节点 fm.session / 入队 rec.session / 事件
#: meta.session / 会话要点）。解析单点在 `MdCGSecure._attributed_session`；
#: 本常量是字面量真源。
#:
#: 与插件侧 UNASSIGNED_SESSION='unassigned'（src/lib/session_state.ts）：语义
#: 同源（都表示「未获宿主/请求声明的显式占位」），**字面不同**——两端口径
#: 统一列入待裁（本次不动插件：其字面量被插件侧冻结守卫逐字钉死）。读面按
#: 字面取用，故两侧各成一个桶；统一前不得互相假设（勿做双值兼容——防第二
#: 真源）。
UNATTRIBUTED_SESSION = "unattributed"


# 生效条件：cg 有可调用的 _attributed_session（MdCGSecure 的写归因三态单点）时返回 hook(sens)；无该属性（纯 MdCGOS：无 principal/session_auto）时回落 getattr(cg, "session", None)（改动前语义）。
def _attribution_session_of(cg, sens=None):
    """写归因会话的**可选钩子**取用器（与 `_note_visible` 同款口径）。

    单点定义在子类 `MdCGSecure._attributed_session`（判据需要 principal 的
    session_auto 来源标记）；基类代码（propose / session_note）经本函数取用
    ——直调会让纯 MdCGOS 实例整段降级。无钩子时回落改动前语义。
    """
    hook = getattr(cg, "_attributed_session", None)
    if hook is None:
        return getattr(cg, "session", None)
    return hook(sens)


#: B1（2026-10-10 设计者裁定）：跨身份读的**可选采样**开关
#: （`MDCG_READ_FOREIGN_SAMPLE`）。跨身份读是**设计内隔离**，量大（在役库
#: 302 万条 `open_failed` 全属此类）——**默认不逐条记**（否则把 A2 刚修掉的
#: 「无界噪声」原样搬回来）；N>0 时每 N 次跨身份读记一条 `read_foreign`（N=1
#: 全记，供守卫/取证）。进程内计数恒完整、零 IO、零新增文件增长。
READ_FOREIGN_SAMPLE_ENV = "MDCG_READ_FOREIGN_SAMPLE"


# 生效条件：读 os.environ 的 MDCG_READ_FOREIGN_SAMPLE，能解析为 int 则返回该值，缺失/空/非法一律返回 0（关闭）。
def _read_foreign_sample_rate():
    try:
        return int(os.environ.get(READ_FOREIGN_SAMPLE_ENV, "0") or 0)
    except (TypeError, ValueError):
        return 0


# 生效条件：cg 为读方实例；**无条件**先把 cg._read_foreign_seen 自增 1（计数恒完整，与采样开关无关）再读采样率（见 _read_foreign_sample_rate），rate ≤ 0 时返回 False（不落审计）；否则返回「rate==1 或计数能被 rate 整除」的布尔结果。计数经 cg.crypto_status()['read_foreign_seen'] 可读。
def _read_foreign_sampled(cg):
    """跨身份读是否落一条 read_foreign（采样开关，默认关）。

    缺陷二修正（2026-10-10，DSH 端独立复核）：**计数恒完整、采样只决定是否落审计**。
    原实现在 `rate <= 0` 时**先 `return False`、后自增** ⇒ 默认配置下
    `cg._read_foreign_seen` 从不被创建 ⇒ 越权探测信号**完全丢失**（DSH 端实测：
    连读 3 次后 `hasattr` 仍 False）。现计数无条件增长（零 IO、零新增文件），
    默认「不落审计」的口径不变（隔离读是常态，在役库 `open_failed` 曾达 301 万条）。
    """
    cg._read_foreign_seen = getattr(cg, "_read_foreign_seen", 0) + 1
    rate = _read_foreign_sample_rate()
    if rate <= 0:
        return False
    return rate == 1 or cg._read_foreign_seen % rate == 0


# ---- issue #172（P1，路径穿越）：restore() 入口 node_id 校验单点（先拦后读）----
# 病象：restore() 曾对 node_id 零校验直接拼路径 os.path.join(self.trash_dir,
#       f"{node_id}.md")——`../secret` 拼出 trash 之外的路径，os.path.exists
#       通过后文件**被打开读取**，直到 self.add() 的 P0-1 白名单才拦下（先读后拦）。
# 处置：判据收口到本单点，restore 入口**先拦后读**——非法即返回：不读 deletions_log、
#       不 os.path.exists、不 open。判据与 add() 的 P0-1 白名单**同源**：同一
#       _NODE_ID_RE + 同一 '..' 禁令 + 同一类型/长度闸 + 同一 _NODE_ID_FORBIDDEN。
# 白名单字符类不含 斜杠/反斜杠/冒号/百分号，'..' 另判：`../`、绝对路径、盘符、
#       `..` 加反斜杠、URL 编码形态（%2e%2e%2f / ..%2f）一律拒；
# 合法 id（字母数字 _ . @ - 与 中文 与 逗号）行为不变。
def valid_node_id(node_id) -> bool:
    """node_id 是否为**形态合法**（可能存在的节点 id）——判据单点。

    issue #303 O5（2026-10-18）：读面此前对「格式非法」（穿越路径 / 绝对路径 /
    NUL / 超长）与「节点不存在」一律返回 null，调用方无法据此校正。判据必须与
    写面 `MdCG.add` 的 P0-1 白名单**同源**，否则读面会承认写面永远写不出的 id：
    同一 `_NODE_ID_RE`（1–128 字符、字符类白名单）+ 同一 '..' 禁令 +
    同一 `_NODE_ID_FORBIDDEN`。本函数是 `_restore_id_ok`（restore 先拦后读）
    与 MCP 读面 `invalid_node_id` 的共同实现，不另写第二份判据。
    """
    from .mdcg import _NODE_ID_RE, _NODE_ID_FORBIDDEN
    if not isinstance(node_id, str):
        return False
    if not node_id or len(node_id) > 128 or ".." in node_id:
        return False
    if node_id in _NODE_ID_FORBIDDEN:
        return False
    return bool(_NODE_ID_RE.match(node_id))


def _restore_id_ok(node_id) -> bool:
    """node_id 是否可进入 restore 的落盘路径拼接（fail-closed，判据同 add）。

    判据本体已收口到 `valid_node_id`（issue #303 O5 的读面判据与 restore 共用
    同一真源）；本函数只保留历史名字供既有调用点/守卫引用。
    """
    return valid_node_id(node_id)





# 生效条件：以任意 root 构造时按其拼接 audit_log/hippocampus/trash 等路径并 makedirs 创建 hippocampus 与 trash_dir（exist_ok=True），autoflush 透传父类、actor 存入 self.actor；
class MdCGOS(MdCG):
    """MdCG + 记忆 OS 七项能力。"""

    HIPPOCAMPUS = "hippocampus"
    TRASH = "trash"

# 生效条件：传入 root 时以 super().__init__(root, autoflush=autoflush) 初始化父类，把 actor 存入 self.actor，并按 root（及类常量 AUDIT_ARCHIVE/HIPPOCAMPUS/TRASH）拼出 audit_log/audit_archive/hippocampus/inbox_log/decisions_log/trash_dir 等路径，同时 makedirs(hippocampus/trash_dir, exist_ok=True)；读缓存装配走 readcache.install_default（#370：自动装配的唯一入口，基类已装则为幂等空操作，MDCG_READ_CACHE=0 时不装配）。
    def __init__(self, root: str, autoflush: int = 64, actor: str = "system",
                 async_flush=None):
        # async_flush 必须**显式转发**：本层用 **kw 之外的位置接参会让父类的
        # 同名握手断链（实测 TypeError: MdCGOS.__init__() got an unexpected
        # keyword argument 'async_flush'）。None = 随 env（含本层自有缺省）。
        super().__init__(root, autoflush=autoflush, async_flush=async_flush)
        # issue #1011-2：请求级身份作用域（线程局部）。基值仍在实例上，
        # `cg.principal = X` 改的是基值（旧调用方语义不变），`scoped_scope()` 只改本线程。
        self._scope_tls = threading.local()
        self.actor = actor
        self.audit_log = os.path.join(self.root, "_audit.jsonl")
        self.audit_archive = os.path.join(self.root, self.AUDIT_ARCHIVE)
        self.deletions_log = os.path.join(self.root, "_deletions.jsonl")
        self.hippocampus = os.path.join(self.root, self.HIPPOCAMPUS)
        self.inbox_log = os.path.join(self.hippocampus, "inbox.jsonl")
        self.decisions_log = os.path.join(self.hippocampus, "decisions.jsonl")
        # issue #1009 第 5 项（2026-11-22 使用者裁定）：reviewed_by 是**声明**不是证据。
        # 本字段存「代码授权」——由 review_decide 的双单元复核判定（_dual_review_verdict）
        # 在判 ok 时登记，键=目标节点 id、300s 内有效、用一次即作废。见 review_evidence.py。
        self._review_grant = None
        # ---------- 请求级身份作用域（issue #1011-2）----------
        # 病灶：`mcp_server.call_tool` 把 `cg.principal` / `cg.session` 就地改写再还原，
        # 而 `defer_s>0` 的后台检索线程在**同一个 cg 实例**上并发调 call_tool ⇒
        # 线程 A 的高权 scope 被线程 B 覆盖、finally 互相写脏（权限串台/会话泄漏）。
        # 处置：principal/session 做成属性，读优先本线程覆盖值，未覆盖回落实例基值。
        # 基值缺省 None（与旧行为一致：纯 MdCGOS 上 `principal` 原本不存在，
        # 由 MdCGSecure 显式赋值；mcp_server 对 None 走「不做请求级收窄」分支）。
        # **不得覆盖子类先设的值**：MdCGSecure.__init__ 在 super().__init__ **之前**
        # 就赋了 `self.principal`，此处无条件置 None 会把它清掉（S1 实测 AttributeError）。
        if "_principal_base" not in self.__dict__:
            self._principal_base = None
        if "_session_base" not in self.__dict__:
            self._session_base = None
        self._session_base = None
        self.trash_dir = os.path.join(self.root, self.TRASH)
        os.makedirs(self.hippocampus, exist_ok=True)
        os.makedirs(self.trash_dir, exist_ok=True)
        self._audit_writes = 0        # 旧进程内写入计数（现由巡转器自持，见下）
        self._audit_index = None      # 旧归档索引缓存（现由巡转器自持，见下）
        # 审计轮转的机制实现唯一收口到 md_cg.rotate.Rotator（A2，2026-10-10）；
        # 本实例只保留薄委托方法（口径/阈值仍读本类常量，守卫可原地改）。
        self._audit_rot = Rotator(
            root=self.root, basename="_audit",
            archive_name=self.AUDIT_ARCHIVE, index_name=self.AUDIT_INDEX,
            rotate_bytes=self.AUDIT_ROTATE_BYTES,
            keep_shards=self.AUDIT_KEEP_SHARDS,
            probe_every=self.AUDIT_PROBE_EVERY,
            count_max_bytes=self.AUDIT_COUNT_MAX_BYTES,
            counter=lambda p: count_jsonl(p),
            scale_reader=self._log_scale,
            mark_factory=lambda name, size, events, pruned, reason: {
                "t": time.time(), "op": "audit_rotate", "id": name,
                "actor": self.actor, "bytes": size, "events": events,
                "pruned": pruned, "reason": reason,
                "session": getattr(self, "session", None)},
            clock=lambda: time.time())
        # 审核队列增量对账缓存（issue #32）：inbox/decisions 均为 append-only
        # （写点全在 strict 锁内经 append_jsonl，无轮转/截断），propose 的
        # 幂等对账从「每条全量重读 O(M+D)」改为「stat 尾部增量」——跨进程
        # append 由 stat 自动并入，无需显式失效。
        self._inbox_idx = {}          # phash → [(pid, node_id)] 文件序
        self._inbox_idx_size = -1     # 已并入的 inbox 字节偏移（扫描水位）
        self._inbox_idx_mtime = -1
        self._pid_st = {}             # pid → 最新裁决记录
        self._pid_st_size = -1        # 已并入的 decisions 字节偏移
        self._pid_st_mtime = -1
        # review 治理面全记录增量缓存（issue #35）：review_stats/review_list/
        # review_decide/_cascade_dedup/verify_review_record 单次调用内曾各自
        # 全量重读同一 jsonl（inbox 2 遍 + decisions 1-4 遍）——改为 stat 尾部
        # 增量的全记录缓存（与 _pid_status 同款对账），调用方内存线性扫。
        # 注意：缓存列表为内部状态，调用方只读不得变更。
        self._inbox_recs = []         # inbox 全记录（文件序）
        self._inbox_recs_size = -1
        self._inbox_recs_mtime = -1
        self._dec_recs = []           # decisions 全记录（文件序）
        self._dec_recs_size = -1
        self._dec_recs_mtime = -1
        # 热缓存挂载（issue #28，2026-09-23）：读侧（search_rrf）与失效侧
        # （writepipe）早已接好，唯独无人调 attach——生产恒 None，重复 query
        # 无法命中。默认关（env 未设 → get(self) 恒 None，零变更纪律）；
        # MDCG_HOTCACHE=1 显式启用，容量经 MDCG_HOTCACHE_MAX_NODES/MAX_QUERIES
        # 可配（缺省 256 对 567 节点级库会持续 LRU 淘汰，大库请调大）。
        if os.environ.get("MDCG_HOTCACHE") == "1":
            from . import hotcache as _hc
            _hc.attach(self)
        # 检索读缓存挂载（issue #31 P2，批次 21）：MdStore 理论落地——节点
        # 文件解析产物常驻（567 池实测 572 次 open/查询 → 缓存后 ~0），写失
        # 效走 _dirty 代际哨兵（所有写路径必然标脏，无漏挂面）。
        # 默认**开**（issue #31 后续修复）：生产检索入口（本类 search →
        # _read_many）默认态每查询全池 open+2×realpath+frontmatter 解析，
        # 3300 池实测 ~602ms/查询、万级外推 ~2s+（O(n) 线性）；开关早已
        # 存在但默认关 → 生产恒不装配。MDCG_READ_CACHE=0 显式关闭（opt-out
        # 退出阀：跨进程改写须本进程立即可见 / 内存受限的部署回到旧行为）。
        # #370（2026-10-16 Lead 裁定）：装配单点已**下沉到基类 MdCG.__init__**
        # ——修前只在本类装配 ⇒ 以 `MdCG(root)` 直接打开的库（backfill/
        # migrate/build_postings 等全库扫描 CLI）全走无缓存路径（同库同查询
        # 4.9×）。本处保留的是对**同一入口**的调用（生产检索入口的显式声明；
        # 基类已装 ⇒ 幂等空操作，不丢弃已装条目），装配逻辑不再有第二份。
        from . import readcache as _rc
        _rc.install_default(self)

    # ================= 6. payload-free 审计 =================

# 生效条件：当 op 与 node_id 传入时，构造含 t/op/id/actor/session（session 经 _attribution_session_of(self, sens) 取用——纯 MdCGOS 无钩子时回落 getattr(self,"session",None)，与改动前逐位一致）并合并 meta 的记录，尝试轮转后追加到 self.audit_log；追加过程中的 OSError 被吞掉；
# ---------- 请求级身份作用域（issue #1011-2）----------
# 生效条件：读 `cg.principal` / `cg.session` 时——本线程有覆盖值则返回它，否则返回实例基值。
    @property
    def principal(self):
        tls = self.__dict__.get("_scope_tls")
        v = getattr(tls, "principal", None) if tls is not None else None
        return v if v is not None else self.__dict__.get("_principal_base")

    @principal.setter
    def principal(self, value):
        self.__dict__["_principal_base"] = value

    @property
    def session(self):
        tls = self.__dict__.get("_scope_tls")
        if tls is not None and getattr(tls, "session_set", False):
            return getattr(tls, "session", None)
        return self.__dict__.get("_session_base")

    @session.setter
    def session(self, value):
        self.__dict__["_session_base"] = value

# 生效条件：需要在一段代码内以某身份/会话执行时（并发安全的请求级收窄）——进入时写本线程覆盖，退出精确还原。
    def scoped_scope(self, principal=None, session=_SCOPE_UNSET):
        """请求级作用域：只影响**本线程**，不写实例基值、不需要加锁。"""
        return _ScopeCtx(self, principal, session)

    def _audit(self, op: str, node_id: str, sens=None, **meta):
        """只记事件与载荷哈希，绝不记录内容（payload-free）。

        sens：本次 op 的密级（写归因三态单点的输入，见
        `_attribution_session_of`）；缺省 None＝该 op 无密级维度。归因会话
        与写面同一单点取用；纯 MdCGOS 无 `_attributed_session` 钩子时回落
        `self.session`（改动前语义逐位不变）。sens 是**命名参数**、不进 meta
        （审计记录形状不变）。
        """
        rec = {"t": time.time(), "op": op, "id": node_id, "actor": self.actor,
               "session": _attribution_session_of(self, sens)}
        rec.update(meta)
        try:
            try:
                _audit_chain_link(self.audit_log, rec)
            except OSError:
                pass
            self._rotate_audit_if_needed()
            # issue #549：审计账本是**不可丢**的治理面（被 admission 等消费做状态
            # 推断；缺行使「发生过」与「没发生过」不可区分），而缺省 append_jsonl
            # 在 Windows 上多写者并发实测丢 29–39%。故此处走 durable=True ——
            # 把「判半截行 + 追加」收进 FileLock(strict=True) 临界区。
            # #326-④：同时显式消费返回值（不留裸调用，守卫 AST 钉子会抓）——
            # 失败源已记 fsutil.APPEND_FAILURES + 有界 stderr 告警（B 面单点）。
            _ok = append_jsonl(self.audit_log, rec, durable=True)
        except OSError:
            pass

# 生效条件：limit 为 None 时返回 audit_archive 各分片与 audit_log 依 paths 顺序 extend 的全部记录；limit 非 None（含 0）时从 reversed(paths) 读取并在 len(out) >= limit 时停止，返回 out[-limit:]（limit=0 时立即返回空列表）；
    def audit_records(self, limit: int = None):
        """审计记录读取——轮转后跨分片按时间序（旧片在前）合并。

        默认保持全量语义（既有调用方零改动）；limit=N 取尾部 N 条，供巡检使用
        ——有界日志不该被读成新的 O(n) 全量。
        """
        paths = [os.path.join(self.audit_archive, n) for n in self._audit_shards()]
        paths.append(self.audit_log)
        if limit is None:
            out = []
            for p in paths:
                out.extend(read_jsonl(p))
            return out
        out = []
        for p in reversed(paths):              # 从最新往回读，读满 limit 即停
            if len(out) >= limit:
                break
            out = list(read_jsonl(p)) + out
        return out[-limit:]

    # ---------- 审计日志分片轮转（治本：给无上界增长装上界） ----------

# 生效条件：无条件返回 self._audit_rot.shards()（archive 可列时给出 "<basename>." 开头/.jsonl 结尾的升序名；OSError 时 []）；机制在 md_cg.rotate.Rotator，本方法只作既有调用面的兼容入口。
    def _audit_shards(self):
        """归档分片名，序号零填充 ⇒ 字典序 == 时间序（委托 Rotator）。"""
        return self._audit_rot.shards()

# 生效条件：无条件返回 self._audit_rot.load_index()（首次读盘并过滤 dict 值、失败空起步并缓存，之后不重读）。
    def _load_audit_index(self) -> dict:
        return self._audit_rot.load_index()

# 生效条件：无条件委派 self._audit_rot.save_index(idx)（建目录 + 原子写 JSON，OSError 吞掉；缓存更新在 Rotator 内）。
    def _save_audit_index(self, idx: dict):
        self._audit_rot.save_index(idx)

# 生效条件：先把本类常量（AUDIT_ROTATE_BYTES/KEEP_SHARDS/PROBE_EVERY/COUNT_MAX_BYTES）同步进巡转器，再委派 maybe_rotate()——AUDIT_ROTATE_BYTES<=0、未到探测间隔或活动文件不足阈值时不动；本方法不再自持写入计数。
    def _sync_audit_rotator(self):
        """把本实例可变的类常量同步进巡转器（守卫/调用方可原地改阈值）。"""
        r = self._audit_rot
        r.rotate_bytes = self.AUDIT_ROTATE_BYTES
        r.keep_shards = self.AUDIT_KEEP_SHARDS
        r.probe_every = self.AUDIT_PROBE_EVERY
        r.count_max_bytes = self.AUDIT_COUNT_MAX_BYTES

# 生效条件：同步阈值后委派 self._audit_rot.maybe_rotate()；返回切分结果 dict 或 None。
    def _rotate_audit_if_needed(self):
        """写前闸门：活动日志达阈值即切分（委托 Rotator，stat 摊到 1/PROBE_EVERY）。"""
        self._sync_audit_rotator()
        return self._audit_rot.maybe_rotate()

# 生效条件：同步阈值后委派 self._audit_rot.rotate(reason)；FileLock 下 size>=阈值才切分（publish 归档 + 索引 + 剪枝 + 自述），返回 {"shard","bytes","events","pruned"} 或 None。
    def rotate_audit(self, reason: str = "size"):
        """把活动审计日志切分为归档分片（委托 Rotator，publish 原子，不重写字节）。"""
        self._sync_audit_rotator()
        return self._audit_rot.rotate(reason)

# 生效条件：同步阈值后委派 self._audit_rot.count_shard(path, size)；size 缺省则先 getsize，≤COUNT_MAX_BYTES 走 count_jsonl 精确、超限走 _log_scale 元数据口径 exact=False。
    def _audit_count_shard(self, path, size: int = None) -> dict:
        """分片条数读数（委托 Rotator）：有界分片精确，超大历史分片只给量级。"""
        self._sync_audit_rotator()
        return self._audit_rot.count_shard(path, size)

# 生效条件：无条件委派 self._audit_rot.next_seq()（遍历分片名取最大序号 +1）。
    def _next_shard_seq(self) -> int:
        return self._audit_rot.next_seq()

# 生效条件：同步阈值后委派 self._audit_rot.prune()；keep<=0 或未超保留数时返回 []。
    def _prune_audit_shards(self):
        """保留最近 AUDIT_KEEP_SHARDS 个分片、淘汰更旧的（委托 Rotator）。"""
        self._sync_audit_rotator()
        return self._audit_rot.prune()

# 生效条件：同步阈值后委派 self._audit_rot.scale()；返回 active 读数 + shards/shard_bytes/shard_events/oversized/total_bytes/total_events/total_exact/rotate_bytes/keep_shards。
    def audit_scale(self) -> dict:
        """审计面量级读数（委托 Rotator，O(1) 稳态：活动实时 + 分片索引缓存）。"""
        self._sync_audit_rotator()
        return self._audit_rot.scale()

    # ================= 2. role 分层索引 =================

# 生效条件：当 node_id 与 content 传入时，先若有 role 非 None 则放入 kw，调用父类 add 得 nid；仅当索引中 e 非 None 且 role 非 None 时把 role 写入索引并标记 dirty；随后记 audit（session 取与写面同一**有效会话**＝kw["session"]——显式声明优先、否则三态单点；sens 同 kw.get("sensitivity")）并返回 nid；
    # ---- #153（2026-10-12 DSH 端）：索引代际 + 通用失效单点（写路径热点，**禁全清**）----
    # 口径取证（不猜）：`mdcos.py:1746-1748` 的 P1b-2 注释自己写明——「旧索引代里
    # 缓存的命中结果对新写入不可见（**静默错答**）」，其现有对策只在**读面**
    # （`_maybe_reload_index()` 在查询前 + 重载时失效 hotcache/readcache），而
    # **写路径从不推进/失效查询缓存** ⇒ 同进程「写后读」会命中旧代结果。
    # 故这是**正确性缺陷**（缓存键未覆盖索引代际），不是密钥面问题。
    def _index_generation(self) -> int:
        """当前索引代际（惰性初始化，免改父类 __init__）。"""
        g = getattr(self, "_index_gen", None)
        if g is None:
            g = self._index_gen = 0
        return g + self._cache_generation()

    # 生效条件：索引突变后由 _set_index_entry 委派调用；代际 +1（O(1)）并对**该节点**做节点级失效；**不触碰 query 缓存**（全清会毁命中率，与 #154 性能面冲突）；异常一律吞掉，不得冒泡进写路径。
    def _on_index_mutation(self, node_id=None):
        """#153 通用失效单点（**索引突变**语义；与 #152 的密钥面单点分开）。"""
        self._index_gen = getattr(self, "_index_gen", 0) + 1
        try:
            from . import hotcache as _hc
            hc = _hc.get(self)
            if hc is not None and node_id:
                hc.invalidate_node(node_id)   # 节点级 O(1)，非 invalidate_node_and_queries
            # 工具层 query 缓存（mcp_server.mdcg_search）是**独立实例**，主缓存失效管不到它；
            # 索引一突变就整清——否则 forget 之后 TTL 内还能被同参 query 读回正文。
            _tool_hc = getattr(self, "_hotcache_tool", None)
            if _tool_hc is not None:
                _tool_hc.clear()
        except Exception:                                  # noqa: BLE001
            pass
        return self._index_gen

    # 生效条件：node_id 与 entry 给定；转调父类 _set_index_entry 后调用 _on_index_mutation——所有 `_stage` 调用点经 `self._set_index_entry` 汇流（mdcg.py:3223-3225），故本覆盖即覆盖**全部索引突变入口**，无需在 mdcg.py 另写第二份口径；
    def _set_index_entry(self, node_id, entry):
        super()._set_index_entry(node_id, entry)
        self._on_index_mutation(node_id)

# 生效条件：形参与父类 `MdCG._move_layer(node_id, to_layer, reason="", override=False)` 逐字一致；在**同一把 node 跨进程锁**内转调父类实现（父类内部依次做 get() 读旧位置 → protect 层闸/保护闸 → _write_node 写新层 → 删旧文件），故「读旧位置 → 写新层 → 删旧文件」对并发的同 id add 是原子的；异常与返回值语义全部由父类原样给出（本覆盖不加判据、不改错误类型）。
    def _move_layer(self, node_id, to_layer, reason="", override=False):
        """issue #322（复核补）：搬迁也是同 id 的读改写，必须与 add 共用一把锁。

        父类实现（`md_cg/mdcg.py:5436`）直接调 `self._write_node`，**不经 add**
        ⇒ 只锁 add 覆盖不到它：M 进程读到旧位置后慢写新层、A 进程同时 add 同 id，
        盘面最终只剩搬迁写下的旧正文，A 已应答的新值消失（探针
        `.tmp/u06/probe_move_add.py` 实测 3/3 轮新值不在盘）。本覆盖在库层收口，
        `MdCGSecure`（evolution/freshness/scrub 的降级路径）经继承一并覆盖；
        直接构造 `MdCG` 的调用方不走本覆盖（父类文件不在本单元写面，见 NEED_FILE）。
        """
        with node_write_lock(self, node_id):
            return super()._move_layer(node_id, to_layer, reason=reason,
                                       override=override)

    def add(self, node_id: str, content: str, layer: str = "knowledge",
            role: str = None, **kw) -> str:
        """在父类 add 之上：写入 role（frontmatter + 索引），默认 role=None（知识）。

        issue #322（P0，多实例共根）：**同一 node_id 的落盘必须跨进程串行**。
        本方法覆盖**经 add 落盘**的全部调用面——writepipe 链尾执行器、
        `mdcg_remember` 直写、审核 accept/edit、`remember_gated` 的 ACCEPT 支
        （`MdCGSecure.add` 经 super 调用同一实现，它自己另有一层锁，见该类）。
        不经 add 的同 id 读改写由本类的 `_move_layer` 覆盖（搬迁直接调
        `self._write_node`，见该方法的 docstring）。
        锁在**库层**而不是各调用点：调用点各写一次必然漏（本仓已两次教训），
        而 `fsutil.node_write_lock` 走 OS 级 FileLock、同线程重入按深度计数
        ——writepipe 已持同一把锁时这里不会再阻塞（见 writepipe.execute）。
        """
        # issue #322：整段写面持锁（细节见 docstring）。
        #
        # ★整段写面**不抽子函数**是**有意**的：既有守卫
        # `test_session_attribution_consistency`（该文件 :564）以
        # `inspect.getsource(MdCGOS.add)` 取「审计行传 session=…」那一句作变异锚；
        # 抽走函数体会让该锚命中 0 次 ⇒ 全量链新增一红（实测 rc=2 ANCHOR-MISS）。
        # 故锁用 `with` 包住原函数体，而非把函数体搬进独立子函数。
        with node_write_lock(self, node_id):
            # issue #980（2026-11-18）：hint 是**自评**，不再自动授权保护。
            # 写侧在这里给**设计者身份**的 hint 落独立确认位；protect 的按分分支
            # 只认带确认位的 hint（自评过线即自动 protected 的反例见 #980）。
            if kw.get("importance_source") == "hint":
                _pr = getattr(self, "principal", None)
                if str(getattr(_pr, "role", "") or "").lower() == "designer":
                    kw["importance_confirmed_by"] = str(getattr(_pr, "actor", "") or "designer")
            # #151（2026-10-12 DSH 端）：**有限性与取值范围守卫**（范式抄 `reach._ttl()`：
            # 非法值**回落文档缺省**，不抛、不改既有调用方语义）。
            # 病象：`importance`/`confidence` 直接落 frontmatter，而 JSON/上游可传入
            # `NaN`/`±Infinity`（Python `json.loads` 默认接受这三个非标准字面量）——
            # 一旦落盘，排序、权重相乘、衰减都会被污染成 NaN 并被静默持久化
            # （NaN 参与比较恒 False ⇒ 排序静默失序，且事后无法从读数区分）。
            # 注：报告里「-inf 节点永不入选」一条已被核验员驳倒（仍返回），**本件不做**。
            for _k, _dflt in (("importance", 0.5), ("confidence", 0.6)):
                _v = kw.get(_k)
                if _v is None:
                    continue
                try:
                    _f = float(_v)
                except (TypeError, ValueError):
                    _f = None
                if _f is None or not math.isfinite(_f) or not (0.0 <= _f <= 1.0):
                    kw[_k] = _dflt
            if role is not None:
                kw["role"] = role
            # 会话归属必须落 frontmatter：本文件 session 过滤的文档即写「frontmatter.session，
            # 写入时自动落盘」，但父类 add 的 fm 固定字典里没有该键、_stage 只把它放进索引 →
            # 实际只有索引带归属，任何 rebuild_index() 都会抹掉（实测 73 节点里 56 个无
            # frontmatter.session，而 _audit.jsonl 的 add 事件却 152/152 都记了 session：
            # 写入口径与落盘口径脱钩）。与 role 同款：显式给就尊重，否则取 self.session
            # （MdCGSecure 由 principal.session 注入，mcp_server 按请求切换 cg.session）。
            _sess = kw.get("session") or getattr(self, "session", None)
            if _sess and not kw.get("session"):
                kw["session"] = _sess
            # issue #550：同 id 覆写时，**调用方未提供的字段必须继承旧值**，
            # 不得因父类签名默认值而被重置（importance 0.7->0.5 会连带把
            # protected 从 true 降为 false：importance 同时是元数据与保护闸输入）。
            # 判据：用 `in kw` 判定「真未传」—— 本方法签名是 (node_id, content,
            # layer, role, **kw)，省略的字段不在 kw 里；显式传值/None 都是调用方意图。
            # 取旧值必须走 get() 返回的 **frontmatter 子字典**（实测 get() 返回
            # {content, frontmatter, id, path} 四键，字段在嵌套层）。
            try:
                _old = self.get(node_id)
            except Exception:                           # noqa: BLE001
                _old = None
            _ofm = (_old or {}).get("frontmatter") if isinstance(_old, dict) else None
            if isinstance(_ofm, dict) and _ofm:
                for _ik in ("importance", "confidence", "tags",
                            "verification_basis", "condition_space"):
                    if _ik in kw:
                        continue
                    _ov = _ofm.get(_ik)
                    if _ov is not None:
                        # #768：`condition_space.time_window` 是「**这次观测**发生在什么时候」，
                        # 不是节点的静态属性——#550 的「未传字段继承旧值」把它一起继承过来后
                        # 观测窗就被冻结在**首写时刻**（覆写旧节点 ⇒ 窗口落在过去），而
                        # mdcg.add 的默认窗口构造因为「cs 已带 time_window」整段跳过、
                        # 再也不刷新。故继承 cs 时剔除该键，让写面按本次写入重新定锚
                        # （显式回填 created_at 仍锚在给出的时刻，见 mdcg.add）。
                        if _ik == "condition_space" and isinstance(_ov, dict):
                            _ov = {k: v for k, v in _ov.items() if k != "time_window"}
                            if not _ov:
                                continue
                        kw[_ik] = _ov
            nid = super().add(node_id, content, layer=layer, **kw)
            with self._dirty_lock:
                e = self.index["nodes"].get(nid)
                if e is not None and role is not None:
                    e["role"] = role
                if e is not None and _sess:
                    e["session"] = _sess
                if e is not None and (role is not None or _sess):
                    self._dirty[nid] = e
            # 审计与写面同 sens（写归因三态，2026-10-07）：本节点 frontmatter.session
            # 由 `_attribution(kw, sens)` 落定，审计记录须经**同一 sens** 过三态单点，
            # 否则未声明档审计记进程随机、节点记 unattributed（字面分叉）。
            #
            # 审计与写面同「有效会话」（同族补齐，2026-10-07）：上面 830-832 行已把
            # 有效会话（显式声明优先、否则三态单点）落进 `kw["session"]`，而
            # `super().add(**kw)` 正是把它写进 frontmatter.session / 索引条目——
            # 故审计行取**同一个已算出的值**（`session=` 命名参数进 meta 后，
            # `MdCGSecure._audit` 的 setdefault 不再覆盖；与 `session_note` 同一手法）
            # 而不在 `_audit` 里再拼一次逻辑。修前只补了 sens 一维：显式 session 档下
            # 审计仍取三态单点 ⇒ 节点 fm.session 落 'X' 而审计行落单点值（未声明档
            # 'unattributed'／绑定档进程随机）——同一写入两处字面分叉
            # （`docindex.ingest_transcript` 的 `add(session=<token>)` 早已如此）。
            # 纯 MdCGOS（无 `_attributed_session` 钩子）同样由此受益：`session_note`
            # 的日期兜底值经 `add(session=…)` 落 fm 后，add 事件不再落 None。
            self._audit("add", nid, layer=layer, role=role,
                        payload_hash=_sig(content), sens=kw.get("sensitivity"),
                        session=kw.get("session"))
            # 【自述轮次登记】写时判一次（与查询无关），供 recall 读时注入；
            # 登记只是加速索引，失败不得影响写入成败（故整段吞异常）。
            try:
                from . import selfstmt as _ss
                if _ss.matches(content):
                    _ss.record(getattr(self, "root", ""), nid)
            except Exception:
                pass
            return nid

# 生效条件：在已用 root 构造的实例上遍历 index["nodes"]，恒剔除 layer 为 rejected/unresolved/goals 的节点，恒剔除 lifecycle.is_retired(e) 为真（archived ∪ superseded，#562）的节点（退役不参与默认检索；缺 lifecycle 键=active 照常，converged/demoted 仍参与），session 为真值而 e["session"] 不等于它时剔除，e["branch_id"] 不在 (None, branch) 时剔除（branch=None 时只留 branch_id 为 None 者），validity 为真值而 trust.is_expired(e) 为真时剔除（**只排已过期，not_yet 保留**），layer 为真值而 layer 不等时剔除，roles 不为 None 时仅留 role 落在 roles 内的节点；view 为真值时 role 维度裁决权移交 roleviews.matches（receipt=工作角色白名单须绕过默认剔除才可达，非法 view ValueError），view 为假值且 include_work 为假时剔除 WORK_ROLES 角色，时间算子启用时按 time_axis 轴过滤（效力轴不可判定 fail-open、观察轴不可判定 fail-closed 并入 self._time_filter_stat），其余收集进 out 返回。
    def _candidates(self, layer=None, roles=None, include_work=False,
                    session=None, branch=None, validity=None,
                    start_time=None, end_time=None, start_operator=None,
                    end_operator=None, time_axis=None, view=None, tags_any=None):
        """候选池：按层 + role 过滤。默认剔除工作角色（工具输出/命令/编辑）。

        session：会话归属过滤（frontmatter.session，写入时自动落盘）——
        多会话共用一个 root 时，按它区分「本会话记忆 / 其他会话记忆」。
        branch：分支可见性（记忆演化分支④）——None（默认）时分支实验
        节点全部隐身（实验不污染主支检索）；branch=<id> 时主支 + 该分支
        可见、其他分支仍隐身。
        validity：时效过滤（**显式启用**，缺省 None 不过滤）——真值时剔除
        **已过期**（valid_until 已过 / expired）节点；**未生效（valid_from
        未到 / not_yet）一律保留**，因其与「已失效」语义相反（scrub 纪律
        「valid_from 绝不并入 _EXPIRY_KEYS」），预约/计划类记忆在生效前仍可召回。
        判定走 trust.validity 唯一真源；时间轴缺失/端点不可解析 → 不过滤（不猜测）。
        start_time/end_time/start_operator/end_operator/time_axis：时间算子
        （阶段二 4.1，**显式启用**）——按 `time_axis` 轴把候选收敛到查询时间窗内。
        轴未指定 → 回落 `effective`；轴/算子非法、孤 operator、start>end 一律
        `ValueError`（fail-open 只针对**节点缺字段**，不针对**调用方误用**）。
        效力轴缺字段 fail-open（保留）；观察轴缺字段 fail-closed（剔除）。
        view：角色化读取视图（第四阶段 6.1，**显式启用**，缺省 None 零变更）
        ——roleviews.ROLE_VIEWS 规则表：main/verifier 声明 content_kind/
        layer 资格并沿用「剔除工作角色」默认口径；receipt=工作角色白名单
        （恰是默认候选池剔除的补集，须接管 role 维度裁决才可达）。非法
        view ValueError（fail-closed 只针对调用方误用）；roles 显式参数
        仍优先于 view。
        layer：限定层。**非法层名 fail-closed**（issue #275）——与同一签名里的
        view / time_axis 同处置（两者对非法值都 ValueError，而 layer 原先静默）。
        静默的后果是 search(layer="knowledg")（拼错）与「该层真的没有节点」
        **返回逐字节相同**（实测均为 ([], {reason: no_candidates, scanned: 0})），
        调用方无从自我纠正。校验口径**复用 add 侧既有实现**（未知层：…（允许：…）），
        不发明新机制；假值（None/空串）一律视为「未指定」，逐位保留原行为
        （原先 not layer 即不过滤）。本点是 MdCGOS 侧 search/search_rrf 的**共同**
        候选汇聚点，故校验置于此即可覆盖两个入口。
        """
        # issue #275：非法 layer 从「静默空结果」改为 fail-closed（与 view/time_axis
        # 同处置；口径与 add 侧校验逐字一致）。
        if layer and layer not in LAYERS:
            raise ValueError(f"未知层：{layer}（允许：{LAYERS}）")
        now = time.time() if validity else None
        out = []
        for e in list(self.index["nodes"].values()):
            if e.get("layer") in NEG_ROUTE_LAYERS:
                continue  # 负记忆走覆盖标记；目标只做定向，都不进正排
                          # （真源 mdcg.NEG_ROUTE_LAYERS，本处直接导入，不留第二份字面量）
            # #562：候选汇聚点按**退役面**剔除（archived ∪ superseded）——superseded
            # 已进 is_retired，但仍只认 archived 会让被取代的旧版本与新版本并列返回。
            if lifecycle.is_retired(e):
                continue  # lifecycle.py:42 标称兑现：退役不参与默认检索。
                          # 本处是 **cg 检索面单点**——`MdCGSecure._candidates`
                          # 经 super() 在此之上叠加读可见性，故全部**检索类**
                          # cg 读 op（search / search_rrf / recall / route…）经此
                          # 一处。cg 的读 op 并非全走候选池：`op=session` 的续接包
                          # 自持取数面，另在 `_session_notes` / `session_recall`
                          # 接同一判据（见 lifecycle.is_archived 的消费面清单）。
                          # 判据单点在 lifecycle.is_archived（fail-open：缺键=
                          # active 照常；只剔 archived——converged/demoted 是
                          # **降权轴**，仍参与默认检索）。
                          # 直读面（cg.get / op=audit / 库层 set_state 恢复路径）**不**
                          # 经本函数：退役不删除、可显式恢复。见 lifecycle.is_archived
            # '"*"' = 显式跨会话（读遍所有会话）；缺省 None 同义（见 stg.timeline）
            if session and session != "*" and e.get("session") != session:
                continue
            # 标签预筛（2026-11-14，目标②）：按「用途:」等标签在**候选生成阶段**收敛，
            # 避免 3.5 万节点全量打分（实测全库 24–29s，按层筛后 0.06s）。
            # 语义：tags_any 内任一标签即可（OR）；缺省 None = 不过滤（零行为变更）。
            if tags_any:
                _et = e.get("tags") or ()
                if not any(t in _et for t in tags_any):
                    continue
            if e.get("branch_id") not in (None, branch):
                continue
            if validity and trust.is_expired(e, now=now):
                continue
            if layer and e.get("layer") != layer:
                continue
            r = e.get("role")
            if roles is not None:
                if r not in roles:
                    continue
            elif view is not None:
                # 角色化读取视图（第四阶段 6.1）：view 非空时接管 role 维度
                # 裁决权（receipt=工作角色白名单，须绕过默认剔除才可达），
                # 并叠加 content_kind/layer 资格；非法 view ValueError。
                if not roleviews.matches(e, view):
                    continue
            elif not include_work and r in WORK_ROLES:
                continue
            out.append(e)
        # ---- 时间算子（阶段二 4.1）：候选层**唯一**过滤点 ----
        # 与 validity 各司其职，互不替代：validity=「是否已失效」（默认关、只排过期）；
        # 时间算子=「是否落在查询时间窗内」（轴 + 算子显式启用，双端可空=无界）。
        en, ax, why = trust.check_time_args(start_time, end_time, start_operator,
                                            end_operator, time_axis)
        # 该属性供调用方（search / search_rrf）取审计块；紧接调用后即读，
        # 无跨调用竞态（库按实例串行使用）。
        self._time_filter_stat = None
        if not en:
            if why:
                raise ValueError(why)      # fail-closed：误用不静默降级
            return out
        qs, qe = trust.parse_time(start_time), trust.parse_time(end_time)
        out, _dropped, _missing = trust.filter_by_time(
            out, ax, qs, qe, start_operator, end_operator)
        self._time_filter_stat = trust.time_filter_meta(
            axis=ax,
            mode="endpoint" if (start_operator or end_operator) else "overlap",
            start=qs, end=qe, start_operator=start_operator,
            end_operator=end_operator, dropped=_dropped,
            axis_missing=_missing, applied=True)
        return out

    # ================= 资格判定（legacy 记忆豁免） =================

    @staticmethod
# 生效条件：node_dict 的 frontmatter 中 ccg_exempt 为真且 content 去空白后非空时返回 DEFER 记录，否则以 (node_dict, query, context) 转 MdCG.judge_qualification；
    def judge_qualification(node_dict, query: str, context=None,
                             strict_conditions: bool = True, tags_any=None):
        """在父类四态之上支持 legacy 记忆（迁移进来的自由文本）。

        迁移进来的历史记忆没有 CCG 5 要素注释。若直接按父类判 BLINDSPOT，
        整库检索结果全是「停止猜测」，信息差 D 恒为 1、反思无意义。
        故对显式标记 `ccg_exempt=true` 且内容非空的节点判 **DEFER**
        （可检索、可继续补条件），并在 reason 里诚实说明缺什么。
        """
        fm = (node_dict or {}).get("frontmatter") or {}
        content = (node_dict or {}).get("content") or ""
        if fm.get("ccg_exempt") and content.strip():
            return {"state": STATE_DEFER,
                    "reason": "legacy 记忆（无 CCG 5 要素）：可检索；建议补生效条件/不适用条件/验证方式"}
        return MdCG.judge_qualification(node_dict, query, context, strict_conditions=strict_conditions)

    # ================= 检索（含 role 过滤 + 四路召回） =================

# 生效条件：当 terms 传入时，仅对 layer 为 rejected/unresolved 且 _read 返回 fm 为真、_open_content 后 content 含任一 term 的节点收集到 out；否则跳过；
    def _neg_coverage(self, terms):
        """负记忆覆盖：查询词是否已被 rejected/unresolved 覆盖。"""
        out = []
        for e in list(self.index["nodes"].values()):
            if e.get("layer") not in ("rejected", "unresolved"):
                continue
            fm, content = self._read(e)
            if not fm:
                continue
            content = self._open_content(fm.get("id"), fm, content)
            # issue #656：terms 已折叠、content 是原文；正文侧同样折叠才算同口径。
            if content and any(t and fold_accents(t) in fold_accents(content)
                               for t in terms):
                out.append(e)
        return out

# 生效条件：query strip 后为空即返回 ([], {"tier": None, "reason": "empty_query", "scanned": 0})；pool_cfg 由 pooling.resolve(pooling.from_env(pools)) 解析；_candidates 为空即返回 no_candidates；其余与 MdCG.search 同构（T0–T3 阶梯 + 资格判定），并按 roles/include_work 默认剔除工具输出与命令类 role，view 真值时移交 role 维度裁决权给 roleviews.matches（见 _candidates），validity 真值时候选层剔除已过期节点；
    # 生效条件：预筛（_prefilter_entries）生效且结果不足时——自动退回全量再查一次，
    # 保证「先试快路、不自信就退回」；命中充足时零额外成本。
    def search(self, *args, **kwargs):
        """检索外层：分层预筛 + 置信回退（2026-10-22）。

        背景：预筛把 26k 候选降到数百，代价是「标签不匹配就查不到」——实测已两次
        挡住自己的归档读回（写进去的节点按关键词搜不到，按 id 能读到）。
        这里加一道回退：预筛生效且（结果为空 或 条数不足 k）时，禁用预筛重查一次，
        并把 meta.prefilter_fallback=True 如实标出，便于事后核对。
        """
        res, meta = self._search_impl(*args, **kwargs)
        # 标签预筛的两道安全阀（2026-11-14，验证单元复核结论）：
        # ① 覆盖率闸：带标签节点占比过低时禁止过滤（否则 95% 节点永久不可达）；
        # ② 空结果回退：预筛后为空 ⇒ 自动回全库重查并标注 fallback，绝不静默报空。
        # 语义定稿（2026-11-14，据验证单元复核 + T2 全局档实测）：
        # tags_any 是**优先域**，不是硬过滤——有带标签的命中就优先给它们（实测 0.31s），
        # 过滤后为空时由检索内部的全局档兜底（保证不漏召回）。
        # 该兜底会绕过标签，故必须**显式标注**，避免调用方误以为在看限定范围。
        if kwargs.get("tags_any") and isinstance(meta, dict):
            meta["tags_scope"] = "preferred"
        if kwargs.get("tags_any") and isinstance(meta, dict):
            # 回退真相标注：带 tags_any 却走到全局扫描档（T2/T3）⇒ 说明预筛没兜住，
            # 结果来自回退而非预筛。记下来便于事后核对（不静默）。
            _tier = str(meta.get("tier") or "")
            if _tier.startswith(("T2", "T3")):
                meta["fallback"] = "tags_any_global_scan"
            # H-4(a) 纪律：从 index 取回的 nodes 先取快照再迭代
            _nodes = dict(self.index.get("nodes") or {})
            _total = len(_nodes) or 1
            _tagged = sum(1 for e in _nodes.values() if e.get("tags"))
            _cov = _tagged / float(_total)
            meta["tags_coverage"] = round(_cov, 4)
            try:
                from os import environ as _env
                _min_cov = float(_env.get("MDCG_TAGS_MIN_COVERAGE", "0.60"))
            except ValueError:
                _min_cov = 0.60
            if _cov < _min_cov:
                _kw = dict(kwargs); _kw.pop("tags_any", None)
                _r2, _m2 = self._search_impl(*args, **_kw)
                if isinstance(_m2, dict):
                    _m2["tags_any_disabled"] = "coverage_low"
                    _m2["tags_coverage"] = round(_cov, 4)
                return _r2, _m2
            if not res:
                _kw = dict(kwargs); _kw.pop("tags_any", None)
                _r2, _m2 = self._search_impl(*args, **_kw)
                # 无论回退结果空不空都要留痕：空=仍无结果，非空=来自回退。
                if isinstance(_m2, dict):
                    _m2["fallback"] = "tags_any_empty" if _r2 else "tags_any_empty_and_none"
                if _r2:
                    return _r2, _m2
        # 置信判据：预筛生效时，看**查询词在结果里的覆盖率**。
        # 实测：标签不匹配的查询会返回 5 条「格式对但内容不对」的结果（覆盖率 2/3、2/4），
        # 而真正命中的查询覆盖 3/3。故 < 75% 视为不自信 ⇒ 禁用预筛重查一次。
        if isinstance(meta, dict) and meta.get("prefilter"):
            try:
                q = args[0] if args else kwargs.get("query", "")
                terms = [t for t in re.split(r"[\s,，、;；]+", str(q or "")) if len(t) >= 2]
                blob = []
                for _item in (res or ()):
                    _n = _item[0] if isinstance(_item, tuple) else _item
                    if not isinstance(_n, dict):
                        continue
                    blob.append(str(_n.get("title") or ""))
                    _fm = _n.get("frontmatter") or {}
                    if isinstance(_fm, dict):
                        blob.append(str(_fm.get("tags") or ""))
                        blob.append(str(_fm.get("title") or ""))
                    blob.append(str(_n.get("tags") or ""))
                    blob.append(str(_n.get("content") or _n.get("snippet") or "")[:600])
                _text = " ".join(blob).lower()
                _need = max(1, int(len(terms) * 0.75 + 0.999))
                _hit = sum(1 for t in terms if t.lower() in _text)
                _weak = bool(terms) and _hit < _need
            except Exception:
                _weak = False
            if _weak:
                self._pf_off = True
                try:
                    res2, meta2 = self._search_impl(*args, **kwargs)
                finally:
                    self._pf_off = False
                if isinstance(meta2, dict):
                    meta2["prefilter_fallback"] = True
                    meta2["prefilter_skipped"] = meta.get("prefilter")
                    meta2["prefilter_coverage"] = "%d/%d" % (_hit, len(terms))
                return res2, meta2
        return res, meta

    def _search_impl(self, query: str, layer: str = None, k: int = 20,
               context=None, min_results: int = 1, record: bool = True,
               include_neg: bool = True, judge: bool = True,
               roles=None, include_work: bool = False, pools=None,
               session=None, branch=None, validity=None,
               start_time=None, end_time=None, start_operator=None,
               end_operator=None, time_axis=None, view=None,
               strict_conditions: bool = True, tags_any=None):
        """在父类语义之上加 role 过滤（默认剔除工具输出/命令/编辑）。

        返回 (results, meta)，与 MdCG.search 完全同构（T0–T3 阶梯 + 资格判定）。
        pools：§七 召回分池（None=关闭原行为 / True=内置表 / dict=自定义表）。
        validity：时效过滤（显式启用，缺省不过滤）。**只排「已过期」，不排「未生效」**
                  （名字容易读成「只给有效的」，实际是「别看已过期的」，见 issue #672）；
        view：角色化读取视图（第四阶段 6.1，显式启用，缺省 None 零变更）；
        详见 _candidates。
        """
        q = (query or "").strip()
        # 批次 15 统一口径（unify.py，2026-09-30 收窄作用域）：只译**英文内容**
        # → 标准原子序列，中文段逐字原样（不再整条归一）；与
        # MdCG.search/search_rrf 三入口同口径（归一层缺省关，显式 =1 才开）
        # issue #672：资产包 semantic 可被裁剪（分包/剪枝安装）——缺包时把归一层视为关
        # （归一层本就缺省关，跳过与关同语义），而不是在调用期抛 ImportError。
        # 接线形态保持 q = unify_query(q) 字面不变（防回退锚点 G4g/G4h 钉的是这行）。
        try:
            from .semantic.unify import unify_query
        except ImportError:
            unify_query = None
        if unify_query is not None:
            q = unify_query(q)
        if not q:
            return [], {"tier": None, "reason": "empty_query", "scanned": 0}
        self._maybe_reload_index()      # P1b-2：读面代际感知（route/read/search 链）
        pool_cfg = pooling.resolve(pooling.from_env(pools))
        entries = self._candidates(layer=layer, roles=roles, include_work=include_work,
                                   session=session, branch=branch, validity=validity,
                                   start_time=start_time, end_time=end_time,
                                   start_operator=start_operator,
                                   end_operator=end_operator, time_axis=time_axis,
                                   view=view, tags_any=tags_any)
        _tf = getattr(self, "_time_filter_stat", None)
        if not entries:
            _m = {"tier": None, "reason": "no_candidates", "scanned": 0}
            if _tf:
                _m["time_filter"] = _tf
            return [], _m

        terms = expand_query_terms(q)
        # qb 与 _score 文档侧口径对齐（文档侧已是 normalize_en 小写化），
        # 否则大小写断裂 → 词法分恒 0 → LIKE 层失效（p33 ⑤ 回归根因）；
        # + 英→中语素 bigram 补充（与 mdcg.search/_lexical 打分口径同步）
        qb = bigrams(normalize_en(q)) | en_zh_bigrams(q)
        # issue #672：时效口径透出——父类 _emit 据 stat["validity_on"] 落
        # meta.validity_scope（只排过期 / off），避免 validity 名字被读成「只给有效的」。
        stat = {"scanned": 0, "query": q, "validity_on": bool(validity)}
        # 时间算子审计（阶段二 4.1）：候选层过滤在 `_candidates` 已完成，此处把
        # 审计块交给父类 `_emit` 落进 meta —— 与 search_rrf 的 `stat["time_filter"]`
        # 同构。缺此步则过滤**确实生效但审计不可见**：调用方无法区分「未启用过滤」
        # 与「启用了、但候选全 fail-open 保留」，属静默（审计不可见即不可裁决）。
        # 仅在启用时落键，保默认关时 meta 键集合不变。
        if _tf:
            stat["time_filter"] = _tf
        route_bucket = None
        if context is not None:
            ctx = context if isinstance(context, dict) else {}
            route_bucket = routing.bucket_dir(routing.route_key(ctx, ctx.get("tags")))
            # 与 MdCG.search 同一纪律（X2）：无域信号时不施加桶约束，否则 route_key
            # 回落的 orphan 会被当成真桶，下面 T0/T1 阶段读到该桶并因 valid>=min_results
            # 直接 return，**全量阶梯永不执行** —— 标了 domain: 的节点整片不可见。
            # 本覆写才是生产路径（MdCGSecure → 本类）：缺此条则 MCP 端依旧丢召回。
            if route_bucket == routing.ORPHAN:
                route_bucket = None
        big_domain = routing.big_domain_classify(terms)
        big_scores = routing.big_domain_score_breakdown(terms)
        # S1/S1b/S2 收敛 + S4 审计——与 MdCG.search 共享同一实现（issue #25：
        # 本覆写此前完全不含门控，生产路径（MdCGSecure → 本类）从未生效——
        # 开关显式打开也不生效、gates 审计不出现、scanned 恒全表）。
        # 收敛在 _read_many 之前 → scanned 真实下降；gates 非空才落键
        # （默认关时 meta 键集合与改动前逐字节一致，零变更纪律）。
        entries, gates = apply_retrieval_gates(
            entries, terms, big_domain, context, min_results)
        if gates:
            stat["gates"] = gates
        neg_coverage = self._neg_coverage(terms) if include_neg else []
        # ---- 融合统一（2026-10-21）：BM25 并入默认检索阶梯的全局阶段 ----
        # 背景：默认读面走本函数（词法打分），BM25 只在 search_rrf 里作一路；
        # 使用者裁定「BM25+ 实测提精度，应当默认使用」。此处把 BM25 打分接到
        # 全局阶段（T1' reach / T2 / T3）的 scored 上——桶阶段（T0/T1）保持原口径，
        # 因为它们本就是「域桶内精确命中」，改它会让桶优先级语义漂移。
        # 失败一律回落原 _score（信息不足不得中断检索）。
        _bm_scored = None
        # 2026-10-21 回归：默认开时实测 19~27 秒/查询（真实库 26k 候选），
        # 而 bm25.search 直接调用第 2 次只需 0.02s ⇒ 每次 search 都重建块布局（
        # entries 对象每轮都新建，缓存键命中不了）。在修好这条缓存前，
        # 默认关（opt-in），避免检索面 20x 回退。
        if os.environ.get("MDCG_BM25", "0") == "1":
            try:
                from . import bm25 as _bm
                # 用**独立 stat**：bm25.search 会累加 scanned/build 计数，
                # 记进主 stat 会把「候选面收敛」的读数污染成「全库扫描」。
                _bm_scored, _bm_meta = _bm.search(self, q, entries, {"scanned": 0, "query": q})
            except Exception:
                _bm_scored = None
        _bm_by_path = {}
        for _d, _sc in (_bm_scored or ()):
            try:
                _bm_by_path[_d.get("path")] = _sc
            except Exception:
                break

        def _path_of(d):
            """docs 元素可能是 dict，也可能是 (doc, fm, content) 元组——两形都取 path。"""
            if isinstance(d, tuple):
                d = d[0] if d else {}
            return d.get("path") if isinstance(d, dict) else None

        def _bm_for(docs):
            """把 BM25 分数映射到本阶段的 docs 上（缺失按 0，保持长度一致）。

            docs 元素若为 (doc, fm, content) 元组形态则**不接管**——下游
            cut_by_relevance 期望 scored[i][0] 是 dict；形态不符时一律回落 _score。
            """
            if not _bm_by_path:
                return None
            if any(isinstance(d, tuple) for d in docs):
                return None
            return [(d, _bm_by_path.get(_path_of(d), 0.0)) for d in docs]

        def _score_bm(docs, *a, **kw):
            """全局阶段优先用 BM25 分数；无 BM25 结果时回落原 _score。"""
            _bm = _bm_for(docs)
            return _bm if _bm is not None else self._score(docs, *a, **kw)

# 生效条件：scored 为 None 时对 docs 调 self._score(docs, q, qb, pool_cfg)，非 None 时直接以之为打分结果；分数 >0 的条数达到（search 作用域内的）min_results 就返回 self._emit(scored, k, tier, stat, route_bucket, record, len(docs), ...)，否则返回 None。
        def try_stage(docs, tier, scored=None):
            # P2-4 回移（v7 N51 留档修复，缺陷迭代第 14 轮）：支持传入已打分
            # 结果——此前 T2/T3 均为「打分截断后又对 picked 重打」（600 池实测
            # _score 4 调 [0,0,600,500]=1100 文档，500/1100≈45% 冗余）。与基类
            # try_stage（mdcg.py P2-4，批次 31）同模板；_score 在单次 search 内
            # 是纯函数（docs/q/qb/pool_cfg 均不变），透传不改变任何分值与输出。
            if scored is None:
                scored = _score_bm(docs, q, qb, pool_cfg)
            valid = sum(1 for _, s in scored if s > 0)
            if valid >= min_results:
                return self._emit(scored, k, tier, stat, route_bucket, record,
                                  len(docs), judge, context, neg_coverage,
                                  big_domain, big_scores, pool_cfg,
                                  strict_conditions=strict_conditions)
            return None

        def _prescored(docs, scored_all):
            """P2-4 透传形态：按 node_id 键表把 docs 映射回已打分的
            (card, score) 原对（恰为 _score 对该 docs 的输出，picked 序）。

            键口径：scored 元素是 (card, score)，card["id"] = fm.get("id")
            or e["path"]，恰为 doc_key(doc)[0]（V21-6 取 [0] 作键同源）——
            **不可**对 scored 元素调 pooling.doc_key（其形参是 (entry, fm,
            content) 三元组；基类 reach 分支旧模板即此形态错误，MDCG_REACH=1
            时 KeyError: 1，见 mdcg.py 同修）。**不可**自组 (doc, score) 对
            （_emit 排序键读 x[0]["frontmatter"]，x[0] 须是 card dict）。
            docs 必为 scored_all 的子序列（cut_by_relevance 只选不造），
            键表必命中。
            """
            smap = {c.get("id"): (c, s) for c, s in scored_all}
            return [smap[pooling.doc_key(d)[0]] for d in docs]

        if route_bucket:
            in_bucket = [e for e in entries if e.get("bucket") == route_bucket]
            if in_bucket:
                docs = self._read_many(in_bucket, stat)
                # 语义资格（MDCG_SEMANTIC=1）：fm.semantic 节点无条件入池
                hits = [d for d in docs
                        if self._like(d[2], d[1], terms,
                                      index_key_hits(d[0], terms, q),
                                      entry=d[0],
                                      positive_body=self._positive_body,
                                      body_lower=self._like_body_lower)
                        or (semantic_on() and d[1].get("semantic"))]
                out = try_stage(hits, TIER_BUCKET_LIKE)
                if out:
                    return out
                out = try_stage(docs, TIER_BUCKET_SCAN)
                if out:
                    return out

        # T1'（reach）：大域收敛 → 条件门控 → 图扩散（2026-09-18 新增）。
        # 层级仍报 TIER_GLOBAL_LIKE（它就是「全量 LIKE」阶段的收敛实现，test_p0 契约
        # 「无 context 走全量阶梯」不因优化而变）；收敛与否由 meta.reach* 字段区分。
        # 收敛集是 LIKE 命中集与词法打分>0 集合的**超集**（必要条件倒排，见
        # md_cg/test_reach.py 包含性断言），故本阶段不可能丢召回；任一不适用条件
        # （MDCG_REACH 未开启 / 单字符 term / 索引不可用 / 收敛集为空）整段跳过，由下方全量阶段兜底。
        # 默认关（契约 §7「不在默认路径上启用新行为」）：整段不进入 → meta 键集合与改动前逐字节一致。
        reach_entries, _rstat = None, {}
        if reach.enabled():
            reach_entries, _rstat = reach.narrow(self, entries, terms, qb, context, q=q)
        if _rstat:
            stat.update(_rstat)
        if reach_entries is not None:
            _pre_scan = int(stat.get("scanned") or 0)   # 收敛阶段读盘基线（供回退审计）
            docs_r = self._read_many(reach_entries, stat)
            _dif = set(_rstat.get("reach_diffused_paths") or ())
            hits_r = [d for d in docs_r
                      if self._like(d[2], d[1], terms,
                                    index_key_hits(d[0], terms, q),
                                    entry=d[0],
                                    positive_body=self._positive_body,
                                    body_lower=self._like_body_lower)
                      or (semantic_on() and d[1].get("semantic"))
                      or d[0].get("path") in _dif]     # 图扩散补召回：无词面命中也放行进打分
            stat["pre_cap"] = len(hits_r)     # 与 T2 同序：截断**前**的候选数
            stat["cap"] = GLOBAL_CAP
            # 与 T2 **无条件**同序调用（不可按 cap 短路：cut_by_relevance 还会写
            # 池账 pool_taken/cands/lost，短路会让 meta.pools.taken 缺失 → test_p43(13) 红）
            scored_r = _score_bm(hits_r, q, qb, pool_cfg)
            hits_r, _rep = cut_by_relevance(hits_r, scored_r,
                                            GLOBAL_CAP, pools=pool_cfg,
                                            key_of=pooling.doc_key, stat=stat)
            pooling.record_audit(stat, _rep)
            # P2-4：打分结果经 scored 透传，不再对同一 hits_r 二次 _score
            # （与基类 reach 分支同模板）。
            out = try_stage(hits_r, TIER_GLOBAL_LIKE,
                            scored=_prescored(hits_r, scored_r))
            if out:
                return out
            # 收敛阶段未产出结果 → 继续走下方全量 T2/T3；此时必须**改写 reach 审计**，
            # 否则 meta.reach 谎报 converged、A3 也会把「收敛读+全量读」双计当成收敛（r14 复核取证）
            stat["reach"] = "reverted"          # 已回退：本次结果不是收敛路径产出的
            stat["reach_reverted"] = True
            # 收敛阶段确实读过盘 → 如实暴露其读盘量，A3 可据此扣减（**不**回滚 scanned：
            # 累计读盘是事实；也**不**清除 reach_build_docs：首建成本真实发生过，r16 复核取证）
            stat["reach_reverted_docs"] = int(stat.get("scanned") or 0) - _pre_scan
            for _k in ("reach_seed", "reach_diffused", "reach_hops", "reach_diffused_paths",
                       "reach_fresh_nodes"):
                stat.pop(_k, None)

        # 截断依据=相关度（同 MdCG.search：cap 值不变，改的是拿什么排序）
        # ---- 候选预筛（2026-10-21，使用者指出的分层检索）----
        # 现状：T2 无条件 _read_many(entries) 读全量正文（真实库 26k 文档 6.4 秒），
        # 这是「每进程首查 8 秒」的主因。既然**全局索引里已有元数据**（tags/桶），
        # 就先按索引元数据筛一轮：把词项与 tags/bucket_zh 命中的条目当候选，
        # 命中太少（默认 <50）再回退全量，并用 meta.prefilter 如实暴露是否筛过。
        # 只用**原始查询词**（>=2 字）：扩展词里有单字（库/记），substring 匹配会命中几乎所有 tag，等于没筛。
        _raw_terms = [t for t in re.split(r"[\s,，、;；]+", q or "") if len(t) >= 2]
        _pf_entries, _pf_meta = self._prefilter_entries(entries, _raw_terms)
        if _pf_entries is not None:
            stat["prefilter"] = _pf_meta
            entries = _pf_entries
        docs_all = self._read_many(entries, stat)
        # 语义资格（MDCG_SEMANTIC=1）：fm.semantic 节点无条件入池
        hits = [d for d in docs_all
                if self._like(d[2], d[1], terms,
                              index_key_hits(d[0], terms, q),
                              entry=d[0],
                              positive_body=self._positive_body,
                              body_lower=self._like_body_lower)
                or (semantic_on() and d[1].get("semantic"))]
        stat["pre_cap"] = len(hits)
        stat["cap"] = GLOBAL_CAP
        scored_h = _score_bm(hits, q, qb, pool_cfg)
        hits, _rep = cut_by_relevance(hits, scored_h,
                                      GLOBAL_CAP, pools=pool_cfg,
                                      key_of=pooling.doc_key, stat=stat)
        pooling.record_audit(stat, _rep)
        # P2-4：截断打分结果透传，T2 腿不再对 hits 二次 _score。
        out = try_stage(hits, TIER_GLOBAL_LIKE,
                        scored=_prescored(hits, scored_h))
        if out:
            return out

        stat["pre_cap"] = len(docs_all)
        stat["cap"] = GLOBAL_CAP
        scored_a = _score_bm(docs_all, q, qb, pool_cfg)
        picked, _rep = cut_by_relevance(docs_all, scored_a,
                                        GLOBAL_CAP, pools=pool_cfg,
                                        key_of=pooling.doc_key, stat=stat)
        pooling.record_audit(stat, _rep)
        # P2-4：T3 不再对 picked 重打（600 池实测此腿冗余 500 文档/查询，
        # GLOBAL_CAP=500 截断后 picked ⊆ docs_all，键表回填即得终榜打分）。
        scored = _prescored(picked, scored_a)
        return self._emit(scored, k, TIER_GLOBAL_SCAN, stat, route_bucket,
                          record, len(picked), judge,
                          context, neg_coverage, big_domain, big_scores, pool_cfg)

# 生效条件：当 query、entries、stat 传入时，先以 terms/qb 从 entries 读取文档并保留 LIKE 命中或（semantic_on 且 frontmatter.semantic）的项；若 hits 为空则按 importance/created_at 降序取前 GLOBAL_CAP 作为兜底；随后对 hits 打分并按相关度与 importance 降序排序，超过 GLOBAL_CAP 时截断并更新 stat，否则返回全部 scored；
    # 生效条件：terms 非空、entries 为候选条目列表；词项与条目的 tags / bucket_zh 有交集且命中数
    # 达到 MDCG_PREFILTER_MIN（默认 50）时返回（筛后条目, {"prefilter": "tags", ...}），否则返回 (None, None)
    # 表示「不筛、走全量」——命中太少说明索引元数据不足以支撑该查询，不能拿它当召回面。
    def _prefilter_entries(self, entries, terms):
        """按**索引元数据**预筛候选（分层检索的第二级：全局索引 → 正文）。

        为什么用它：T2 无条件读全量正文是真实库 26k 文档 6.4 秒的主因；
        而全局索引里已带 tags/bucket_zh，先按词项筛一轮通常能把候选降到数百。
        边界（诚实声明）：这是**召回取舍**——只在元数据命中足够多时启用，
        并把 prefilter 读数写进 meta，便于事后核对是否漏召回；显式 MDCG_PREFILTER=0 可关。
        """
        try:
            if getattr(self, "_pf_off", False):
                return None, None
            if os.environ.get("MDCG_PREFILTER", "0") != "1":
                return None, None
            try:
                need = int(os.environ.get("MDCG_PREFILTER_MIN", "50"))
            except ValueError:
                need = 50
            ts = [str(t).lower() for t in (terms or []) if t]
            if not ts:
                return None, None
            out = []
            for e in entries or ():
                blob = " ".join(str(x) for x in (e.get("tags") or ())).lower()
                blob += " " + str(e.get("bucket_zh") or "").lower()
                if any(t in blob for t in ts):
                    out.append(e)
            if len(out) < need:
                return None, None
            return out, {"prefilter": "tags", "matched": len(out),
                         "pool": len(entries or ()), "min": need}
        except Exception:
            return None, None

    def _lexical(self, query, entries, stat):
        """词法路径：LIKE 预筛 + 二元组相似度（口径见 mdcg.SCORE_MODE）。

        预筛命中集超 GLOBAL_CAP 时按**打分降序**截断（原为按插入序取前 CAP）：
        LIKE 命中集沿 entries（目录枚举序）排列，插入序截断会让本路候选池
        随写入顺序漂移、不可复算，并可能把与查询最相关的节点随机丢弃。
        LIKE 全空时兜底池改用 importance/created_at 序（与 search 主路径同口径），
        不再取插入序前 CAP。返回序**恒为相关度降序**——原实现仅在超 cap 时
        排序，≤cap 时直接返回 entries 枚举序，下游 seed/融合会拿到无语义依据
        的顺序。
        """
        terms = expand_query_terms(query)
        # qb 与文档侧 normalize_en 口径对齐（同 MdCGOS.search，防大小写断裂）
        # + 英→中语素 bigram 补充（跨语词法分恢复）
        qb = bigrams(normalize_en(query)) | en_zh_bigrams(query)
        full_entries = entries
        entries = rrf_candidates.narrow(self, entries, terms, "lexical", query)
        docs = self._read_many(entries, stat)
        # 语义资格（MDCG_SEMANTIC=1）：fm.semantic 节点无条件入池——
        # 语义摘要=检索面（设想核心），否则摘要层只在 LIKE 全空时生效
        hits = [d for d in docs
                if self._like(d[2], d[1], terms,
                              index_key_hits(d[0], terms, query),
                              entry=d[0],
                              positive_body=self._positive_body,
                              body_lower=self._like_body_lower)
                or (semantic_on() and d[1].get("semantic"))]
        if not hits:
            if entries is not full_entries:
                # Bigram candidates are a superset, so false positives may
                # produce no LIKE hits. The importance fallback must use the
                # original full pool, never the narrowed subset.
                docs = self._read_many(full_entries, stat)
                rrf_candidates.lexical_fallback(self, len(full_entries))
            # 兜底池（LIKE 全空 = 无相关度信号）：截断依据=importance/created_at
            # 序，确定可复算；此时 bigram 部分匹配不足以定序（共现噪声），
            # 故本路不做「先全量打分再截断」。
            hits = sorted(
                docs, key=lambda d: (-float(d[1].get("importance") or 0),
                                     -float(d[1].get("created_at") or 0),
                                     str(d[0].get("id") or ""))
            )[:GLOBAL_CAP]
            stat["cut_order"] = "importance_fallback"
        scored = self._score(hits, query, qb)
        # 恒按相关度排序（原实现仅超 cap 时排序 → ≤cap 时返回 entries 枚举序，
        # 下游 seed/融合拿到无语义依据的顺序，不可复算）
        scored.sort(key=lambda x: (-x[1],
                    -float(x[0]["frontmatter"].get("importance") or 0),
                    str(x[0].get("id") or "")))
        if len(scored) > GLOBAL_CAP:
            stat["pre_cap"] = len(scored)
            stat["cap"] = GLOBAL_CAP
            stat["cut_order"] = "relevance"
            return scored[:GLOBAL_CAP]
        return scored

# 生效条件：context 为 None 时返回 []；否则用 routing.bucket_dir(routing.route_key(ctx, ctx.get("tags"))) 取桶（context 非 dict 时 ctx 按 {} 处理），entries 中 bucket 等于该桶的经 self._read_many + self._score(docs, query, bigrams(query)) 返回，无命中则返回 []。
    def _path_bucket(self, query, entries, context):
        """条件桶路径：命中路由桶的节点优先。"""
        if context is None:
            return []
        ctx = context if isinstance(context, dict) else {}
        b = routing.bucket_dir(routing.route_key(ctx, ctx.get("tags")))
        # 「无域信号」等价于「没声明条件」：条件桶路此时必须**弃权**，不能把
        # route_key 回落的 orphan 当成一个真桶去硬过滤——否则凡是被标了 domain:
        # （因而落在 cond_* 目录）的节点，对这条查询就整片不可见。
        # 实测（带 context 但不含 domain / observation_position）：弃权前只扫
        # orphan 桶 10 个节点、目标节点召回丢失（T1_bucket_scan/scanned=10）；
        # 弃权后由词法/实体/图路正常召回（T2_global_like/scanned=75）。
        # 与上面 context is None 的既有早返回同构，也贴合 test_p0 的
        # 「桶路由平均 recall@10 ≥ 0.9（加 context 不丢召回）」不变量。
        if b == routing.ORPHAN:
            return []
        inb = [e for e in entries if e.get("bucket") == b]
        if not inb:
            # issue #871 断点 1/2：精确键失配时回落 scopeselect 的桶评分。
            # 原实现只做精确键路由（query 措辞一变就 0 命中）；而 scopeselect
            # 已按 bm25 + 汉字 2/3-gram 给桶打分。此处取最高分的 kind==bucket
            # （排除 day/session）再过滤，仍按 _(score) 排序。
            try:
                from . import scopeselect as _ss
                _picked = _ss.score_buckets(self, query)
            except Exception:
                _picked = []
            _bkeys = [k for kind, k, _s in _picked if kind == "bucket"]
            if not _bkeys:
                # 词表未必收录 bucket:* 词条（_bucketterms 由构建决定）；此处在
                # **条目自带的桶键**上做确定性词面匹配，避免整条路径依赖词表是否建全。
                try:
                    _toks = [t for t in _ss.terms(query) if len(t) >= 2]
                except Exception:
                    _toks = []
                _rank = []
                for _k in {e.get("bucket") for e in entries}:
                    if not isinstance(_k, str) or not _k:
                        continue
                    _parts = _k.split("_")
                    _zh = _parts[1] if len(_parts) >= 3 else _k
                    _hit = sum(1 for t in _toks if t in _zh)
                    if _hit:
                        _rank.append((-_hit, _k))
                _bkeys = [k for _h, k in sorted(_rank)]
            for _k in _bkeys:
                _cand = [e for e in entries if e.get("bucket") == _k]
                if _cand:
                    inb = _cand
                    b = _k
                    break
        if not inb:
            return []
        stat = {"scanned": 0}
        docs = self._read_many(inb, stat)
        return self._score(docs, query, bigrams(query))

# 生效条件：当 query 与 entries 传入时，仅当 entry 的 tags 中存在长度 >=2 且 t 在 query 中或 query 在 t 中的项时，读取并追加该节点及分数 1.0；否则跳过；返回 out；
    def _path_entity(self, query, entries):
        """实体路径：tags 命中。（返回节点字典，与 _lexical 同构）"""
        out = []
        for e in entries:
            tags = [str(t) for t in (e.get("tags") or [])]
            aff = _tag_affinity(tags, query)      # issue #130：布尔命中 → 匹配强度
            if aff > 0.0:
                fm, c = self._read(e)
                if c is None:
                    continue
                c = self._open_content(fm.get("id"), fm, c)
                if c is None:
                    continue
                out.append(({"id": fm.get("id") or e["path"], "frontmatter": fm,
                             "content": c, "path": e["path"]}, round(aff, 6)))
        return out

# 生效条件：当 seeds 非空时，仅取前 5 个种子，种子的 edges 取法为：其 id 在 entries 的 path 文件名映射（by_id）中时经 self._read(e_seed) 读 frontmatter（读缓存覆盖——get 裸 open 不在缓存包装面），不在映射中（fm.id≠文件名等形态）时回落 self.get(n["id"])（旧口径，冷路径）；从 edges 取 target（dict 取 target，否则 str(edge)），若 target 在 entries 映射中且不在 seed_ids 中则读取并追加分数 s*0.5；seeds 为空返回 []；depth 默认 1 但本段未使用；
    def _path_graph(self, query, entries, seeds, depth=1):
        """图扩展路径：从词法种子沿 edges 一跳扩展。"""
        if not seeds:
            return []
        seed_ids = {n["id"] for n, _ in seeds[:5]}
        by_id = {}
        for e in entries:
            nid = e["path"].split("/")[-1][:-3]
            by_id[nid] = e
        out = []
        for n, s in seeds[:5]:
            # 种子读改走 self._read（v9:92/v13 留档修复，缺陷迭代第 14 轮）：
            # get 裸 open+nodefile.loads，不在 readcache.install 的包装面
            #（只包 cg._read）——search_rrf 默认 paths 含 graph，每查询固定
            # ≤5 次盘读（40 池实测 Q2 增量恰 5，graph 零产出也在边循环前
            # 发生）；边目标（下方 self._read）早已同形。种子只要 frontmatter
            # 的 edges（content 不解封不用），种子来自 lexical（entries/
            # _candidates 派生，MdCGSecure._candidates 已过 _readable）——
            # 绕过 get 的读隔离门无损失，图路扩展产物本由
            # MdCGSecure.search_rrf 终态二次过滤兜底。by_id 不含（fm.id≠
            # 文件名等形态）回落 get 保旧口径。
            e_seed = by_id.get(n["id"])
            if e_seed is not None:
                fm_s, _c = self._read(e_seed)
                edges = (fm_s or {}).get("edges") or []
            else:
                node = self.get(n["id"])
                edges = ((node or {}).get("frontmatter") or {}).get("edges") or []
            for edge in edges:
                tid = edge.get("target") if isinstance(edge, dict) else str(edge)
                if tid in by_id and tid not in seed_ids:
                    e = by_id[tid]
                    fm, c = self._read(e)
                    if c is None:
                        continue
                    c = self._open_content(fm.get("id"), fm, c)
                    if c is None:
                        continue
                    out.append(({"id": fm.get("id") or tid, "frontmatter": fm,
                                 "content": c, "path": e["path"]}, s * 0.5))
        return out

# 生效条件：当 seeds 非空且 seed_map 非空时，用 relation_types 或 CHAIN_TYPES_DEFAULT、max_depth 或 MAX_DEPTH_DEFAULT、decay 调用 chain.expand_from_seeds，仅保留 best 中仍存在于 entries（按 id(e)）的节点，读取成功者加入 scored 并按分数降序返回 (scored, prov)；seeds/seed_map/best 为空返回 ([], {})；
    def _path_chain(self, query, entries, seeds, context=None,
                    relation_types=None, max_depth=None, decay=0.9):
        """关系链路径（= 设计稿 §6.2 的**因果路**）：沿 causal/sequential/
        applies_to 边**多跳**扩散。

        理论依据：`causal` = 条件依赖因果（A 是 B 成立的条件），
        `dex_chain` 沿 causal 边正向展开、每步标注条件，**链 = 条件序列**。
        所以本路的语义是「推理可达性」——与词法/模糊的「词面相似」正交：

            score = 种子分 × 链累积权重（Π 边权重） × decay^跳数

        与既有 `_path_graph` 的区别：graph 只走 1 跳且权重硬编码 0.5；
        本路按边类型权重（causal .85 / sequential .60 …）、逐跳乘边置信度、
        默认 5 跳、visited 剪枝——「检索使用关系链」的落地。

        **边类型集可配（P3-causal）**：relation_types 缺省不再写死
        `CHAIN_TYPES_DEFAULT`，而走 `chain.chain_types_from_env()`（env
        `MDCG_CHAIN_TYPES`，缺省仍 = `CHAIN_TYPES_DEFAULT`）。动因：叙事/
        文档语料（按章切出的 doc_ref 库）里**没有 causal 边**，只有
        `reference` 与父章节结构边 `part_of`——写死即本路在这类库上恒空。
        未登记进 `EDGE_WEIGHTS` 的形态被读取点剔除（不静默走未知边）。

        返回 (scored, prov)；prov[nid] 带该节点**最强链**的节点序列与条件序列，
        使「为什么召回它」可审计。
        """
        if not seeds:
            return [], {}
        seed_map = {}
        for n, s in seeds[:8]:
            nid = n.get("id")
            if nid and nid not in seed_map:
                seed_map[nid] = float(s)
        if not seed_map:
            return [], {}
        rels = (tuple(relation_types) if relation_types
                else chain.chain_types_from_env())
        depth = chain.MAX_DEPTH_DEFAULT if max_depth is None else max_depth
        allowed = {id(e) for e in entries}
        allowed_ids = {nid for nid, e in list(self.index["nodes"].items()) if id(e) in allowed}
        best = chain.expand_from_seeds(self, seed_map, relation_types=rels,
                                      max_depth=depth, decay=decay, allowed_ids=allowed_ids)
        if not best:
            return [], {}
        scored, prov = [], {}
        for nid, info in best.items():
            e = self.index["nodes"].get(nid)
            if e is None or id(e) not in allowed:
                continue
            fm, c = self._read(e)
            if c is None:
                continue
            c = self._open_content(fm.get("id"), fm, c)
            if c is None:
                continue
            out_id = fm.get("id") or nid
            scored.append(({"id": out_id, "frontmatter": fm,
                            "content": c, "path": e["path"]}, info["score"]))
            prov[out_id] = {"chain": info["chain"]["nodes"],
                            "conditions": info["conditions"],
                            "depth": info["depth"]}
        scored.sort(key=lambda x: (-x[1], str(x[0].get("id") or "")))
        return scored, prov

    def _path_temporal(self, entries, q_start, q_end, start_op, end_op,
                       now=None):
        """时间路（P3-temporal，设计稿 §6.3）：按**时间邻近度**排序的排名项。

        口径（§〇.3-12 已裁，逐条钉在此处）：

        * **核走唯一权威**：`time_core.cred_factor(gamma, dt, floor, 1.0)`
          ——本模块**不写任何指数核**（`exp(-t/τ)`、`×(1-factor)`、EMA 保持率
          均是 time_core docstring 点名的 bug 形态）。
        * **γ 缺省 = ln2 / 30 天**（半衰期 30 天，与 `links.py:53` 同刻度），
          env `MDCG_TEMPORAL_GAMMA` 可覆盖；唯一读取点 `temporal_gamma()`。
        * **Δt 取 `created_at`**（写入时刻，主链必有）。
        * **单位必须显式是「天」**：γ 是「每天」的速率，Δt 先除以 86400 再喂
          ——喂秒会让衰减快 86400 倍（守卫 `test_time_core_lint.py` G3 组有该反证）。
        * **加 floor**（`TEMPORAL_SCORE_FLOOR`）：老节点/缺 `created_at` 的节点
          不被乘成 0 而永不可召回。
        * **不做多跳扩散**：时间天然「1 跳」，本路是**排名项**（与 S4 层级加成
          同类），不是扩散路。
        * **种子不来自词法命中**：时间类问句常词面零重叠，故种子取
          **时间算子/区间命中集**——`entries`（已过 S1/S2 门控 ∧ 已过
          `trust.filter_by_time` 的索引标量过滤），**不 `_scan` 全库**、
          不读正文即可算分（`created_at` 在索引快照里）。

        ⚠ **理论边界标注**：理论原文 `exp(-γ·t)`（`docs/theory/智能论3.4.md:2122-2125`
        DEV-005）说的是 **confidence 衰减**；把它用于「时间邻近度」是**工程口径
        的类比迁移**，不是理论原话——同一核形状、不同语义（新近度权重）。
        """
        if not any(x is not None for x in (q_start, q_end, start_op, end_op)):
            return []          # 无时间算子/区间 → 本路不启用（默认查询零变更）
        from .whitebox_kb.aeis_core import time_core as _tc   # 懒导入（唯一权威）
        gamma = temporal_gamma()
        ref = q_end if q_end is not None else q_start
        if ref is None:
            ref = now if now is not None else time.time()
        out = []
        for e in entries:
            try:
                created = float(e.get("created_at") or 0.0)
            except (TypeError, ValueError):
                created = 0.0
            if created <= 0:
                # 写入时刻缺失：不猜测时刻，判「距参照无穷远」——floor 兜住
                #（仍可召回，不因缺字段整条消失）。
                dt_days = float("inf")
            else:
                # **单位=天**：86400 秒/天，显式换算（γ 是每天速率）
                dt_days = abs(created - float(ref)) / 86400.0
            score = _tc.cred_factor(gamma, dt_days, TEMPORAL_SCORE_FLOOR, 1.0)
            fm, c = self._read(e)
            if c is None:
                continue
            c = self._open_content(fm.get("id"), fm, c)
            if c is None:
                continue
            out.append(({"id": fm.get("id") or e["path"], "frontmatter": fm,
                         "content": c, "path": e["path"]}, round(score, 6)))
        out.sort(key=lambda x: (-x[1], str(x[0].get("id") or "")))
        return out

# 生效条件：MDCG_TIME_ANCHOR=="1" 且问句已解析出区间 parsed=((d0,d1), 规则 id) 时由 search_rrf 调用；对 entries 逐条取事件区间（timeanchor.node_interval：显式 temporal > 派生 temporal_anchor > 观测当日），与问句区间有交集者按 anchor_score 打分进本路；返回 (scored, meta, tier)，meta 只含区间/规则/命中数/来源分布（不含正文），tier 为 {节点 id: 0（显式/派生）| 1（观测当日推定）}。
    def _path_time_anchor(self, parsed, entries):
        """相对时间锚定路（查询侧，设计文档 docs/plans/相对时间锚定_设计_v0.1.md）。

        * 只在开关开 ∧ 问句含规则表内的日期写法时被调用——其余情况本函数零调用，
          `ranked` 不出现本路名，meta 与 path_fingerprint 逐位不变。
        * 候选面 = `entries`（已过 `_candidates` 资格与 S1/S2 门控），不另扫全库；
          派生字段不在索引快照里，故逐条 `_read` frontmatter（代价见设计文档「不适用条件」）。
        * 分数 = `timeanchor.anchor_score`：来源越具体、区间越窄分越高——显式/派生区间
          排在「观测当日推定」之前；同分由 RRF 既有兜底键 `(-importance, id)` 定序。
        * 融合后由 search_rrf 把**有交集的节点稳定前置**（问句点名的日期是约束，
          不是一路普通投票）：显式/派生区间（直接写了时间的证据）在前，仅凭观测当日
          推定的在后（推定 ≠ 证据）；无交集时本路为空、结果顺序不变。
        """
        (q0, q1), rid = parsed
        out, srcs, tier = [], {}, {}
        for e in entries:
            fm, c = self._read(e)
            if c is None or not isinstance(fm, dict):
                continue
            iv = _timeanchor.node_interval(fm, trust.parse_time)
            if iv is None or not _timeanchor.overlaps(iv[0], iv[1], q0, q1):
                continue
            c = self._open_content(fm.get("id"), fm, c)
            if c is None:
                continue
            srcs[iv[2]] = srcs.get(iv[2], 0) + 1
            tier[fm.get("id") or e["path"]] = 1 if iv[2] == _timeanchor.SRC_OBSERVED else 0
            out.append(({"id": fm.get("id") or e["path"], "frontmatter": fm,
                         "content": c, "path": e["path"]},
                        _timeanchor.anchor_score(iv[2], (iv[1] - iv[0]).days)))
        out.sort(key=lambda x: (-x[1], str(x[0].get("id") or "")))
        _names = {_timeanchor.SRC_EXPLICIT: "explicit", _timeanchor.SRC_DERIVED: "derived",
                  _timeanchor.SRC_OBSERVED: "observed"}
        return out, {"interval": [q0.isoformat(), q1.isoformat()], "rule": rid,
                     "overlap": len(out),
                     "sources": {_names[k]: v for k, v in sorted(srcs.items())}}, tier

# 生效条件：以 expand or expand_query_terms_weighted 作扩展函数并对 query 调用（结果为假值按 {} 处理），从其中 pop "__source__"（缺键为 "whitebox"）得 source，tw 为空返回 ([], source)，否则对 entries 中存在 _weighted_coverage>0 的条目按 0.6·cov+0.3·aff+0.1·ctx_aff（context 非 None 时以 route_key(ctx, ctx.get("tags")) 得 ctx_domain，context 非 dict 时用 {}）打分，返回 (out, source)。
    def _path_fuzzy(self, query, entries, context=None, expand=None):
        """模糊路径（分级隶属度）：返回 (scored, source)。

        与既有四路正交——词法路用二元组 Jaccard（同义词无权重），本路显式使用
        SYNONYM_GROUPS_WEIGHTED 的分级隶属度 + 大域 IDF 加权打分：
            score = 0.6·词权覆盖率 + 0.3·大域亲和 + 0.1·情境亲和
        expand 可注入 LLM 查询侧扩展（expand_query_terms_llm 的偏函数）；
        缺省走白箱加权扩展。source 标注扩展来源（llm/whitebox/…），进 meta 可审计。
        """
        expand_fn = expand or expand_query_terms_weighted
        tw = expand_fn(query) or {}
        source = tw.pop("__source__", "whitebox")
        if not tw:
            return [], source
        coverage = _prepare_coverage(tw)
        if math.isfinite(coverage[1]):
            entries = rrf_candidates.narrow(
                self, entries, [t for t, _w, _cache in coverage[0]], "fuzzy")
        dom_scores = routing.big_domain_score_weighted(tw)
        dom_total = sum(dom_scores.values()) or 1.0
        top_domains = sorted(dom_scores.items(),
                             key=lambda kv: (-kv[1], str(kv[0])))[:3]
        ctx_domain = None
        if context is not None:
            ctx = context if isinstance(context, dict) else {}
            ctx_domain = routing.route_key(ctx, ctx.get("tags"))
        stat = {"scanned": 0}
        out = []
        # Domain affinity depends on this query and the domain key, not on
        # each document. Reuse it within this call; no cross-query cache.
        domain_affinity = {}
        for e, fm, c in self._read_many(entries, stat):
            tags = " ".join(str(t) for t in (fm.get("tags") or []))
            # 负条件行不作召回键（反例命中应由 judge 走 REJECT，不该召回节点）。
            # N273：走 `_positive_body` 钩子（readcache 启用时 path 键控缓存
            # 版）——与 `_like` 侧同一条派生物缓存口径，不再是第二处直调。
            cov = _weighted_coverage(tw, f"{self._positive_body(e, c)} {tags}",
                                     coverage)
            if cov <= 0.0:
                continue
            e_dom = routing.route_key(None, e.get("tags"))
            if e_dom not in domain_affinity:
                aff = 0.0
                for d, s in top_domains:
                    aff = max(aff, routing.domain_similarity(e_dom, d) * (s / dom_total))
                ctx_aff = (routing.domain_similarity(e_dom, ctx_domain)
                           if ctx_domain else 0.0)
                domain_affinity[e_dom] = (aff, ctx_aff)
            aff, ctx_aff = domain_affinity[e_dom]
            score = min(1.0, 0.6 * cov + 0.3 * aff + 0.1 * ctx_aff)
            out.append(({"id": fm.get("id") or e["path"], "frontmatter": fm,
                         "content": c, "path": e["path"]}, round(score, 6)))
        return out, source

    def _path_semantic(self, query, entries, context=None, neg_gate: bool = True):
        """条件空间结构化匹配路径（白箱语义路，零依赖）。

        与 fuzzy 路正交：fuzzy 由「词表 + 大域」驱动（同义词组权重 + IDF），
        本路由「节点声明的条件结构」驱动，打分只读条件、不读正文词面：

            score = 0.6·生效条件覆盖率 + 0.3·条件空间槽位重合 + 0.1·情境亲和

        · 生效条件覆盖率：query 扩展词对节点 `# 生效条件：` 与
          `state_attributes.comment.生效条件` 的加权覆盖（复用 _weighted_coverage）。
        · 条件空间槽位重合：observation_position 域相似度、observation_tool、
          existence_constraint 的分级命中、time_window 与查询窗交叠比（_slot_overlap）。
        · 不适用条件被整词命中 → **直接剔除**：条件级负路由，对齐「资格由条件证据
          裁决」，即 MdCG 评分报告 P1 所指 CCG 28%→88% 的真正来源。

        默认不参与 RRF（与 fuzzy 同样显式传 paths 才启用），既有四路基线不受影响。
        """
        tw = expand_query_terms_weighted(query) or {}
        tw.pop("__source__", None)
        tw = {str(k): float(v) for k, v in tw.items() if not str(k).startswith("__")}
        if not tw:
            return []
        coverage = _prepare_coverage(tw)
        ctx = context if isinstance(context, dict) else {}
        ctx_domain = routing.route_key(ctx, ctx.get("tags")) if ctx else None
        ctx_tw = ctx.get("time_window") if ctx else None
        q_domain = routing.big_domain_classify_weighted(tw)
        stat = {"scanned": 0}
        out = []
        for e, fm, c in self._read_many(entries, stat):
            pos, neg = _declared_conditions(fm, c)
            if neg_gate and _neg_hit(tw, neg):
                continue                      # 条件级负路由：此查询下无资格
            cs = fm.get("condition_space") or {}
            eff_cov = _weighted_coverage(tw, " ".join(pos), coverage) if pos else 0.0
            slot = _slot_overlap(tw, cs, q_domain, ctx_tw)
            ctx_aff = (routing.domain_similarity(
                routing.route_key(cs, fm.get("tags")), ctx_domain)
                if ctx_domain else 0.0)
            score = min(1.0, 0.6 * eff_cov + 0.3 * slot + 0.1 * ctx_aff)
            if score <= 0.0:
                continue
            out.append(({"id": fm.get("id") or e["path"], "frontmatter": fm,
                         "content": c, "path": e["path"]}, round(score, 6)))
        return out

# 生效条件：当 query 与 entries 传入时，目标文本 gt 取 goal_text（非 None）或 self.goal_text()，goal_text 为空串则 gt 为空并返回 ([], "")；strip 后为空返回 ([], "")；扩展词表为空返回 ([], "")；否则跳过 goals 层节点，仅保留目标词覆盖 >0 的条目，按 0.7*cov+0.3*域亲和封顶 1.0 打分，返回 (out, gt)；
    def _path_goal(self, query, entries, context=None, goal_text=None):
        """目标定向路（白箱第 5 篇第 3 章「目标」）：用当前目标给召回定向。

        目标文本 → 加权词表 → 与节点正文/tags 的加权覆盖，叠加节点大域与
        目标大域的亲和度：
            score = 0.7·目标词覆盖 + 0.3·大域亲和

        goals 层节点本身**不参与本路排序**（目标是方向，不是答案）。
        返回 (scored, goal_used)：无活跃目标时返回 ([], "")，本路为空，
        因此显式启用也不改变其余路的融合结果。
        """
        gt = (goal_text if goal_text is not None else self.goal_text()) or ""
        gt = gt.strip()
        if not gt:
            return [], ""
        tw = expand_query_terms_weighted(gt) or {}
        tw.pop("__source__", None)
        tw = {str(k): float(v) for k, v in tw.items()
              if not str(k).startswith("__")}
        if not tw:
            return [], ""
        coverage = _prepare_coverage(tw)
        if math.isfinite(coverage[1]):
            entries = rrf_candidates.narrow(
                self, entries, [t for t, _w, _cache in coverage[0]], "goal")
        dom_scores = routing.big_domain_score_weighted(tw)
        dom_total = sum(dom_scores.values()) or 1.0
        top_domains = sorted(dom_scores.items(),
                             key=lambda kv: (-kv[1], str(kv[0])))[:3]
        stat = {"scanned": 0}
        out = []
        domain_affinity = {}
        for e, fm, c in self._read_many(entries, stat):
            if e.get("layer") == "goals":
                continue
            tags = " ".join(str(t) for t in (fm.get("tags") or []))
            cov = _weighted_coverage(tw, f"{c} {tags}", coverage)
            if cov <= 0.0:
                continue
            e_dom = routing.route_key(None, e.get("tags"))
            if e_dom not in domain_affinity:
                aff = 0.0
                for d, s in top_domains:
                    aff = max(aff, routing.domain_similarity(e_dom, d) * (s / dom_total))
                domain_affinity[e_dom] = aff
            aff = domain_affinity[e_dom]
            score = min(1.0, 0.7 * cov + 0.3 * aff)
            out.append(({"id": fm.get("id") or e["path"], "frontmatter": fm,
                         "content": c, "path": e["path"]}, round(score, 6)))
        return out, gt

# 生效条件：query 去空白为空→empty_query、候选为空→no_candidates；否则按 paths 各路召回后融合（fusion=="max" 取各路最大贡献、否则求和），recall_only 中的路只以 0 分补池不参与打分，judge 与 judge_ranking 同时为真时对 fused 前 max(k*2,10) 条做资格裁决（REJECT/BLINDSPOT 剔除、DEFER 降权 0.5），否则直接取 fused 前 k；validity 真值时候选层剔除已过期节点，且 query 缓存按 validity 分键不串口径。
    def search_rrf(self, query: str, k: int = 20, layer: str = None,
                   context=None, roles=None, include_work: bool = False,
                   judge: bool = True,
                   paths=("lexical", "bucket", "entity", "graph", "chain",
                          "temporal"),
                   record: bool = True, query_expand=None,
                   path_weights=None, recall_only=None, fusion: str = "sum",
                   union_q=None, union_max_candidates=None,
                   goal_text=None, judge_ranking: bool = False,
                   session=None, branch=None, validity=None,
                   early_stop_threshold=None,
                   start_time=None, end_time=None, start_operator=None,
                   end_operator=None, time_axis=None, view=None,
                   strict_conditions: bool = True, now=None):
        """并行多路召回 + RRF 融合。返回 (results, meta)。

        validity：**只排除「已过期」（expired），不排除「未生效」（not_yet）**。
            双时间轴四态 unknown / not_yet / active / expired 中，本参数只过滤 expired；
            要排「未来才生效」的条目请用 start_time / end_time 时间算子。
            meta["validity_scope"] 会显式给出当前口径（"expired_only" / "off"）。

        每路各自排序 → Reciprocal Rank Fusion：
            score(d) = Σ_path w_path / (RRF_K + rank_path(d))
        多路共同确认的记忆排在单路命中之前（对齐 noema 的 Fusion Recall）。
        meta 含 per_path（各路的候选数与来源），可审计。

        paths: 基线四路（词法/条件桶/实体/图扩展）+ 增量路：
            "fuzzy"    词表驱动（同义词组分级隶属度 + 大域 IDF）
            "semantic" 条件结构驱动（CCG 生效条件 + condition_space 四槽；
                       不适用条件被整词命中即从本路剔除——条件级负路由）
            "goal"     目标定向（第 5 篇第 3 章）：以活跃目标文本（或显式
                       goal_text）扩展查询，给「与当前目标相关」的记忆加权；
                       无活跃目标时本路为空，等价于未启用。
            "chain"    **因果路**（P3-causal，设计稿 §6.2）：以词法/实体命中为
                       种子沿 edges 多跳扩散（复用 `md_cg/chain.py`：14 类边权、
                       MAX_DEPTH 5、decay 0.9）。**代价口径（P3 遗留 ⑥ 如实
                       降级，2026-10-01）：不读正文，但邻接构建为 O(N) 索引
                       条目级**（`chain.adjacency` 遍历全部索引节点；冷建代价
                       读数见 `scripts/p2p4_probe.py` R7）——原表述「不走全表」
                       与实测不符，已改正。
            "temporal" **时间路**（P3-temporal，设计稿 §6.3）：按时间邻近度排序
                       的**排名项**，核走 `time_core.cred_factor`；无时间算子/
                       区间时恒空。
            缺省 = ("lexical","bucket","entity","graph","chain","temporal")
            —— 后两路按裁定 9「全进默认检索」进缺省集；**每路可单独关**：
            显式传不含该路的 paths 即关（既有调用方口径一字不变）。
            两条新路在**无 edges / 无时间参数**的库上自然为空（零多算），
            故纯词法查询的返回与改动前一致。
        path_weights: {路名: 权重}；缺省全部 1.0 → 与既有等权 RRF 完全一致。
            用于压低**同质路**的贡献：等权融合下，两路对同一批候选给出不一致
            排序时，RRF 会双重奖励「两路都靠前」的干扰项，把强路的 top-1 挤掉。
        recall_only: 路名集合，这些路**不参与打分**，只把未出现在打分结果里的
            节点以 0 分补进候选池（纯召回扩展、零稀释）；k 足够大时才可见。
        fusion: "sum"（默认，等权求和，即经典 RRF）或 "max"（取各路最高贡献）。
            sum 奖励「多路共识」，但会系统性低估**单路独有**候选：当强路漏掉目标、
            弱路捞到时，目标的单路贡献必然低于任何「两路都有排名」的干扰项。
            max 只认「最好的一次排名」，不奖励共识，适合「任一路捞到即可」的召回。
            因果路是**单路独有召回型**，MCP 面（`mdcg_recall`）按其缺省 max
            （先例 `mcp_server.py` 的 fuzzy/semantic/goal 同款表达式）。
        judge_ranking: 白箱终排（证据防火墙，显式启用）。融合排序只产生候选
            （语义负责「不要漏」），资格裁决决定最终优先级（白箱负责「不要错」）：
            REJECT / BLINDSPOT 剔除，DEFER 降权 ×0.5，ACCEPT 保位。候选池取
            fused 前 max(k*2,10) 再裁决补位。语义联系可以是认知噪声（等权 RRF
            双重奖励「多路都靠前」的干扰项），唯有条件证据可授予优先级。
        validity: 时效过滤（显式启用，缺省不过滤）。**只排「已过期」，不排「未生效」**——
                  名字读作「只给有效的」会误解，实际是「别看已过期的」（issue #672）；未生效
            （valid_from 未到）保留——两者语义相反（scrub 纪律「valid_from 绝不
            并入 _EXPIRY_KEYS」）。详见 _candidates。
        start_time/end_time/start_operator/end_operator/time_axis：时间算子
            （阶段二 4.1，显式启用；语义与 fail-closed 规则见 _candidates）。
            启用时**绕过热路径缓存**（缓存键不含时间参数，复用会串味）。
        view：角色化读取视图（第四阶段 6.1，显式启用，缺省 None 零变更）。
            view **进热路径缓存键**（不同视图候选资格不同，不入键会跨视图
            串结果）；候选层语义与 search 一致，详见 _candidates。
        门控（S1 域收敛 / S1b 桶收敛 / S2 条件硬槽 / S4 层级审计，契约
            docs/hive/检索路径与认知结构契约_v0.1.md §3）：总开关
            `MDCG_RETRIEVAL_PIPELINE=1` 时本入口与 `MdCGOS.search` /
            `MdCG.search` **共用同一实现** `apply_retrieval_gates`——候选面在
            四路候选生成之前收敛，`meta["gates"]` 与 `search` 逐位相同。
            默认（总开关未设）该函数是恒等变换且 **不落 gates 键**（零变更）。
            S3 spread / S7 postings 属 `search` 的候选生成段（新 tier），
            本入口的对应物是 reach——不在本函数内。
        """
        q = (query or "").strip()
        # 批次 15 统一口径（unify.py，2026-09-30 收窄作用域）：只译**英文内容**
        # → 标准原子序列（中文段逐字原样）；归一后的 q 进热路径缓存键
        # （归一确定 → 缓存不串味）
        # issue #672：资产包 semantic 可被裁剪（分包/剪枝安装）——缺包时把归一层视为关
        # （归一层本就缺省关，跳过与关同语义），而不是在调用期抛 ImportError。
        # 接线形态保持 q = unify_query(q) 字面不变（防回退锚点 G4g/G4h 钉的是这行）。
        try:
            from .semantic.unify import unify_query
        except ImportError:
            unify_query = None
        if unify_query is not None:
            q = unify_query(q)
        if not q:
            return [], {"tier": None, "reason": "empty_query", "paths": {}}
        # 相对时间锚定（MDCG_TIME_ANCHOR=1，缺省关 ⇒ 不解析、不入键、零变更）：日期从
        # **原问句**解析（unify 会改写英文词形）；解析结果进缓存键（相对写法随「今天」变）。
        _ta_q = _timeanchor.parse_query_detail(query) if _timeanchor.enabled() else None
        # P1b-2：读面代际感知——必须在热路径 query 缓存查询**之前**：旧索引
        # 代里缓存的命中结果对新写入不可见（静默错答），重载成功时
        # _maybe_reload_index 已顺带失效 hotcache/readcache。
        self._maybe_reload_index()
        # 热路径：query 结果缓存命中即返回（不改 RRF 核心）
        # 显式时间算子绕行；validity 的缓存改按候选全池的下一时间端点失效，
        # 保留稳定期间命中，并在失效后重新排序补足 Top-K。
        _time_on = any(x is not None for x in (start_time, end_time,
                                              start_operator, end_operator))
        from . import hotcache as _hc
        hc = _hc.get(self)
        _validity_clock = time.time() if validity and hc is not None else None
        _query_window = None
        # 口径参数**整体入键**（v14 缺陷 C 修复）：include_work/roles 改变候选
        # 资格、paths/fusion/judge_ranking/goal_text 等改变排序——不入键会让
        # 默认查询命中工作角色口径的缓存（资格泄漏），方向与时间算子同属
        # 「静默错答」。清单真源 = hotcache._KEYED_EXTRA。
        from . import bm25 as _bm25_access
        _cache_extra = {
            "include_work": bool(include_work), "roles": roles,
            "paths": tuple(paths or ()), "path_weights": path_weights,
            "recall_only": recall_only,
            # union/auto 的 q 与阈值同样改排序 ⇒ 一并入键（否则两种 q 互相命中缓存）。
            "fusion": (fusion if fusion not in ("union", "auto") else
                       (fusion, union_q, union_max_candidates)),
            "judge": bool(judge), "judge_ranking": bool(judge_ranking),
            "strict_conditions": bool(strict_conditions),
            "goal_text": goal_text, "context": context,
            "early_stop_threshold": early_stop_threshold,
            # 进程级开关也改口径（v14 只补了参数面）：MDCG_SEMANTIC /
            # MDCG_EN_ATOMS / MDCG_UNIFY_QUERY 等不入键即跨口径命中（2026-09-24 修复）。
            "env_switch": _hc.env_switch_key(),
            # 身份与密钥态（principal + DEK + can_admin + expiry）所有检索路一律入键
            # （不限于 bm25 路）：防止非-bm25 默认/中文路径跨身份命中 HotCache，
            # 杜绝 Admin→Guest 经 meta.provenance 泄漏密级节点/边条件明文，及 Guest→Admin
            # 缓存投毒压制 secret/private 结果。
            "bm25_access": _bm25_access.access_key(self),
            # #153：**索引代际进键**——写路径推进代际 ⇒ 旧代缓存命中自然失配
            # （无需全清；命中率只在代际变化时受影响，其余查询照常命中）。
            "index_gen": self._index_generation(),
        }
        if _ta_q is not None:
            _cache_extra["time_anchor"] = (_ta_q[0][0].isoformat(),
                                           _ta_q[0][1].isoformat(), _ta_q[1])
        # 不可稳定进键的参数（自定义可调用 query_expand）：非默认即**绕行**
        # 缓存（读+写双侧闭合）——fail-closed，宁可不用缓存也不串味。
        _bypass = query_expand is not None
        if hc is not None and not _time_on and not _bypass:
            cached = hc.get_query(q, k=k, layer=layer, session=session,
                                  branch=branch, validity=validity, view=view,
                                  extra=_cache_extra)
            if cached is not None:
                _results, _meta = cached
                _meta["cached"] = True
                return _results, _meta
        candidate_fn = self._candidates
        if "bm25" in paths:
            from . import bm25
            candidate_fn = lambda **options: bm25.candidate_pool_view(self, **options)
        entries = candidate_fn(layer=layer, roles=roles, include_work=include_work,
                               session=session, branch=branch, validity=validity,
                               start_time=start_time, end_time=end_time,
                               start_operator=start_operator,
                               end_operator=end_operator, time_axis=time_axis,
                               view=view)
        _tf = getattr(self, "_time_filter_stat", None)
        if not entries:
            _m = {"tier": None, "reason": "no_candidates", "paths": {}}
            if _tf:
                _m["time_filter"] = _tf
            return [], _m

        if validity and hc is not None and not _time_on and not _bypass:
            _query_window = _hc.validity_window(entries, _validity_clock)
            if _query_window is None:
                _bypass = True

        # S1/S1b/S2 收敛 + S4 审计——**与 MdCGOS.search / MdCG.search 同一实现**
        # （C-8：本入口此前整段不含门控——gates 键不出现、scanned 恒全表；同一
        # 开关下两条生产读路径的候选面分裂：`cg(op=read, query)` 经 search 收敛，
        # `mdcg_recall`（budget_tokens 分支 → 本函数）不收敛。收敛点在
        # `_candidates` 之后、四路候选生成之前，与 MdCGOS.search 插入点同构——
        # lexical/bucket/entity/graph/chain 各路均以 entries 为候选投影面
        # （_path_chain 的 allowed={id(e)}、_path_graph 的 by_id 都取自 entries），
        # 故收敛对整条融合链一致生效，不存在「部分路收敛、部分路不收敛」）。
        # min_results 传 1：本函数无 min_results 形参，与 MdCGOS.search 的缺省
        # 一致（任一收敛命中不足即回退不收敛，召回安全不变量不变）。
        # gates 非空才落键：默认关时 meta 键集合与改动前逐字节一致（零变更纪律）。
        terms = expand_query_terms(q)
        big_domain = routing.big_domain_classify(terms)
        entries, gates = apply_retrieval_gates(
            entries, terms, big_domain, context, 1)

        stat = {"scanned": 0}
        if _tf:
            stat["time_filter"] = _tf
        _tf_meta = {"time_filter": _tf} if _tf else {}
        _gates_meta = {"gates": gates} if gates else {}
        ranked = {}          # path -> [(node, score)]
        _index_meta = rrf_candidates.begin(self)
        fuzzy_source = None
        chain_prov = {}
        # P3-temporal：时间路的参照窗（与 `_candidates` 同一真源 `trust.check_time_args`
        # /`trust.parse_time`；未启用时留 None → 本路恒空，默认查询零变更）。
        # 只读索引标量（created_at 在索引快照里），不 `_scan` 全库、不读正文。
        _t_en, _t_ax, _t_why = trust.check_time_args(
            start_time, end_time, start_operator, end_operator, time_axis)
        _t_qs, _t_qe = ((trust.parse_time(start_time), trust.parse_time(end_time))
                        if _t_en else (None, None))
        if "lexical" in paths:
            ranked["lexical"] = self._lexical(q, entries, stat)
        if "bm25" in paths:
            from . import bm25
            ranked["bm25"], _index_meta["bm25"] = bm25.search(self, q, entries, stat)
        if "bucket" in paths:
            ranked["bucket"] = self._path_bucket(q, entries, context)
        if "entity" in paths:
            ranked["entity"] = self._path_entity(q, entries)
        if "graph" in paths:
            ranked["graph"] = self._path_graph(
                q, entries, ranked.get("lexical") or ranked.get("bm25") or [])
        if "chain" in paths:
            seeds = (ranked.get("lexical") or ranked.get("bm25") or []) + (ranked.get("entity") or [])
            ranked["chain"], chain_prov = self._path_chain(q, entries, seeds, context)
        if "temporal" in paths:
            # P3-temporal：时间路（排名项）。时间算子/区间未启用时恒空——默认
            # 查询（无时间参数）零变更；启用时种子取「已过 S1/S2 门控 ∧ 已过
            # 时间算子过滤」的 entries（索引标量直读，不 _scan 全库）。
            ranked["temporal"] = self._path_temporal(
                entries, _t_qs, _t_qe, start_operator, end_operator)
        if "fuzzy" in paths:
            ranked["fuzzy"], fuzzy_source = self._path_fuzzy(
                q, entries, context, expand=query_expand)
        if "semantic" in paths:
            ranked["semantic"] = self._path_semantic(q, entries, context)
        goal_used = None
        if "goal" in paths:
            ranked["goal"], goal_used = self._path_goal(
                q, entries, context, goal_text=goal_text)
        _ta_meta, _ta_tier = {}, {}
        if _ta_q is not None:
            ranked["time_anchor"], _ta_info, _ta_tier = self._path_time_anchor(_ta_q, entries)
            _ta_meta = {"time_anchor": _ta_info}

        # 排序 + RRF 融合
        rrf, prov = {}, {}
        union_info = None
        per_path = {}
        ro = set(recall_only or ())
        no_rank_signal = []          # 名次不可信的路（分数无判别力，见循环内判据）
        _cred_detail = {}            # issue #197：性质判据的逐路理由（仅开关开时填充）
        # 契约的**生效条件**：只在「多路竞争」时启用（≥2 路实际产出候选）。
        # 单路时该路的名次就是唯一排序依据——没有别的路会被它挤掉，此时
        # `(-score, -importance, id)` 兜底序是**既有契约**：守卫
        # `test_bm25.test_top50_boundary_ties_and_no_zero_score_padding` 逐字要求
        # 「单路 bm25 全同分时 importance 高者居首」⇒ 单路不得被本契约改写。
        _active_paths = [n for n, s in ranked.items() if s and n not in ro]
        _gate_on = len(_active_paths) >= 2
        for name, scored in ranked.items():
            # 终键 nid：此处 rank 直接进 RRF（w/(K+rank)），并列若回落输入序
            # 会改变融合分——同分同 importance 必须由 nid 定序才可复算。
            scored = sorted(scored, key=lambda x: (-x[1],
                            -float(x[0]["frontmatter"].get("importance") or 0),
                            str(x[0].get("id") or "")))
            # RRF assigns one rank/vote per node per path. Graph convergence
            # and repeated edges may produce several copies of a node; keep
            # its strongest occurrence before rank assignment and path caps.
            unique = {}
            for row in scored:
                unique.setdefault(row[0]["id"], row)
            scored = list(unique.values())
            ranked[name] = scored
            per_path[name] = len(scored)
            if name in ro:
                continue
            # 名次可信度契约（issue #130）：RRF 吃的是**名次**，其隐含前提是该路
            # 的排序携带相关性信息。一路若对 ≥2 个候选给出**同一个分数**，其序
            # 只由 `(-score, -importance, id)` 的兜底键决定＝枚举序（写入序）——
            # 此时以 w/(K+rank) 全额投票就是「常量分冒充名次」（entity 旧实现
            # 恒 1.0；temporal 超视界被 floor 夹成同值，同一类缺陷）。
            # 契约：这类路**本轮不参与打分**，退回 recall_only 语义（只补候选池、
            # 不改排序），并在 meta.no_rank_signal / path_fingerprint 留痕可审计。
            _scores = [float(_s) for _n, _s in scored]
            # issue #130 追评：仅「整路同分」拦不住实体路——只要有一个离群分数
            # （如某节点多命中一个 tag -> `_tag_affinity` 给 base+0.05）就把 set
            # 撑到 >=2，门失效，整路仍按写入序 w/(K+rank) 全额投票，同分块内部的
            # 写入序照样冒充名次（实测真命中被压 24 位：26 -> 50）。
            # 故对**名次不可信路**（`_RANK_ABSTAIN_PATHS`：分数是粗粒度 tag 亲和、
            # 块内大量并列者）加严：只要出现**同分块**（同一分数出现 >=2 次）即整路
            # 弃权投票（退回 recall_only 语义：只补候选池、不改排序），可审计留痕于
            # meta.no_rank_signal。按真实打分排序的路（lexical 等）**逐位不变**。
            _whole_tie = len(set(_scores)) == 1
            _has_block = len(set(_scores)) < len(_scores)
            # issue #197 / #205：**与路名无关的性质判据**（缺省关）。开关关时
            # _cred 恒 None、rank_credibility 一次都不被调用 ⇒ 门与 HEAD
            # 逐位相同（_RANK_ABSTAIN_PATHS 分支原文保留，两条判据**并存**：
            # 名单管「已知同族」、新判据管「按性质可判」，是刻意的冗余）。
            _cred = None
            if os.environ.get("MDCG_RANK_CREDIBILITY") == "1" and len(_scores) >= 2:
                _cred = rank_credibility(name, _scores)
                if _cred is not None:
                    _cred_detail[name] = _cred
            if _gate_on and len(_scores) >= 2 and (
                    _whole_tie
                    or (_has_block and name in _RANK_ABSTAIN_PATHS)
                    or _cred is not None):
                no_rank_signal.append(name)
                ro.add(name)
                continue
            w = float((path_weights or {}).get(name, 1.0))
            for rank, (node, _s) in enumerate(scored[:RRF_PATH_TERM_CAP], 1):
                nid = node["id"]
                contrib = w / (RRF_K + rank)
                if fusion == "max":
                    rrf[nid] = max(rrf.get(nid, 0.0), contrib)
                else:
                    rrf[nid] = rrf.get(nid, 0.0) + contrib
                entry = {"path": name, "rank": rank}
                if name == "chain" and nid in chain_prov:
                    entry["chain"] = chain_prov[nid]["chain"]
                    entry["conditions"] = chain_prov[nid]["conditions"]
                prov.setdefault(nid, []).append(entry)
        # 配额并集（issue #1005 补充②）：每路取前 q 后按路内名次交错，**替换** RRF 分。
        # 只在 ≥2 路有候选时启用（单路没有可稀释的竞争，落回既有口径）；候选池
        # 超过阈值则回退 RRF——大库上并集会把长尾一起铺开、挤掉强路共识项。
        # "auto" = 按库规模自动选：池 ≤ 阈值走并集、超出走 RRF（测评端建议的
        # 「小库默认」形态；本仓缺省仍是既有的 sum/max，不静默翻默认）。
        if fusion in ("union", "auto"):
            _u_ids = {n: [nd["id"] for nd, _s in lst]
                      for n, lst in ranked.items() if n not in ro and lst}
            _u_pool = sum(len(v) for v in _u_ids.values())
            # 阈值与 q 只走**参数面**（不读环境变量）：本仓的 env 读取面有登记门禁
            # （scripts/test_check_config_env_registry.py），未登记的新 env 即 FAIL；
            # 要开成环境变量须同时补登记表/校验器/文档三处，交由需要时再提。
            _u_max_raw = (UNION_MAX_CANDIDATES if union_max_candidates is None
                          else union_max_candidates)
            try:
                _u_max = int(_u_max_raw)
            except (TypeError, ValueError):
                _u_max = UNION_MAX_CANDIDATES
            # 显式 0 不得被 or 吞成缺省（函数层 q<=0 返回空是**有意的**判据）；
            # 非法 q（0/负数/非数字）一律**不启用并集**：fail-safe 回退既有 RRF。
            # 照搬 q 去清空 rrf/prov 会得到「配置笔误 ⇒ 静默空结果」。
            _u_q_raw = UNION_Q_DEFAULT if union_q is None else union_q
            try:
                _u_q = int(_u_q_raw)
            except (TypeError, ValueError):
                _u_q = 0
            if _u_q < 1:
                union_info = {"enabled": False, "reason": "invalid_q",
                              "q": _u_q_raw, "pool": _u_pool, "max": _u_max}
            elif len(_u_ids) >= 2 and _u_pool <= _u_max:
                _u_order, _u_scores, _u_prov = union_fuse(_u_ids, q=_u_q)
                rrf.clear()
                rrf.update(_u_scores)
                prov.clear()
                prov.update(_u_prov)
                union_info = {"enabled": True, "q": _u_q,
                              "paths": sorted(_u_ids), "size": len(_u_order),
                              "pool": _u_pool}
            else:
                union_info = {"enabled": False,
                              "reason": ("single_path" if len(_u_ids) < 2
                                         else "pool_too_large"),
                              "pool": _u_pool, "max": _u_max}
        for name in ro:                     # 仅召回：补候选，不改排序
            for rank, (node, _s) in enumerate((ranked.get(name) or [])[:RRF_PATH_TERM_CAP], 1):
                nid = node["id"]
                if nid in rrf:
                    continue
                rrf[nid] = 0.0
                prov.setdefault(nid, []).append({"path": name, "rank": rank,
                                                 "recall_only": True})

        node_by_id = {}
        for scored in ranked.values():
            for node, s in scored:
                node_by_id.setdefault(node["id"], (node, s))
        fused_all = sorted(rrf.items(), key=lambda kv: (-kv[1], kv[0]))
        if _ta_tier:
            # 时间锚定：问句点名的日期是约束——区间有交集者**稳定前置**（组内保持融合序）：
            # 档 0 = 显式/派生区间有交集，档 1 = 仅「观测当日」推定有交集，档 2 = 其余
            fused_all.sort(key=lambda kv: _ta_tier.get(kv[0], 2))

        # 温路径早停判据（2026-09-19 热温冷分层）：
        # top-1 RRF 分 >= threshold 且 top-k 全部来自 >=2 路共识 → 提前返回
        # 不改 RRF 核心算法，只在融合后判断
        # 结构重排需要**先超取再截断**：实测（476 题）在 k=10 的池子里重排，gold@3 不动；
        # 在 2×k 池子里重排再截到 k，gold@3 71.9%→85.5%。池子宽窄决定这条信号有没有用。
        _struct_on = (int(os.environ.get("MDCG_STRUCT_BOOST", "0")) > 0)
        # 注意：**不要**复用 `_time_on`——那是上面「时间算子启用」的既有变量，
        # 覆盖它会让「时间算子查询绕开热缓存」失效（实测：默认查询被污染成 11 条）。
        _timeboost_on = (int(os.environ.get("MDCG_TIME_BOOST", "0")) > 0)
        # 时间重排的时钟：**复用**本函数内既有的唯一 time 调用点（#111 契约：打分层时钟恰 1 处），
        # 新增 time.time() 会直接让契约守卫转红（实测：新增后「时钟调用 2 次」）。
        # 故这里只派生，不取时钟：`_validity_clock` 未启用时由 _candidates 侧时钟兜底（见下）。
        # `now` 由调用方显式给（缺省回落既有唯一时钟点）；None ⇒ 时间重排不启用（不猜「今天」）。
        _rerank_now = now if now is not None else _validity_clock
        _k_fetch = min(k * 2, 200) if ((_struct_on or _timeboost_on) and k) else k
        early_stopped = False
        if early_stop_threshold is not None and len(fused_all) >= k:
            top1_score = fused_all[0][1]
            if top1_score >= early_stop_threshold:
                # 检查 top-k 是否全部来自多路共识（prov 中 >=2 路）
                topk_ids = [nid for nid, _ in fused_all[:k]]
                multi_consensus = all(
                    len({p["path"] for p in prov.get(nid, [])}) >= 2
                    for nid in topk_ids
                )
                if multi_consensus:
                    early_stopped = True

        quals = {}
        filtered = 0
        if early_stopped:
            # 早停：直接取 top-k，不做 judge_ranking
            fused = fused_all[:_k_fetch]
            judge = False  # 早停时跳过资格判定
            judge_ranking = False
        elif judge and judge_ranking:
            # 证据防火墙：语义/词法融合产生候选（不要漏），资格授予优先级（不要错）
            kept = []
            for nid, fs in fused_all:
                # Qualification never raises a score above max(fs, fs * .5).
                # Inspect candidates until none can beat the current kth
                # qualified result (including the deterministic id tie).
                # A fixed oversampling window can run out of safe candidates.
                upper = max(fs, fs * 0.5)
                if (_k_fetch > 0 and len(kept) == _k_fetch
                        and (-upper, nid) >= (-kept[-1][1], kept[-1][0])):
                    break
                node, s = node_by_id[nid]
                qual = self.judge_qualification(
                    node, q, context, strict_conditions=strict_conditions)
                quals[nid] = qual
                st = qual.get("state")
                if st in (STATE_REJECT, STATE_BLINDSPOT):
                    filtered += 1
                    continue
                kept.append((nid, fs if st == STATE_ACCEPT else fs * 0.5))
                kept.sort(key=lambda x: (-x[1], x[0]))
                if _k_fetch > 0:
                    kept = kept[:_k_fetch]
            kept.sort(key=lambda x: (-x[1], x[0]))
            if _ta_tier:
                kept.sort(key=lambda x: _ta_tier.get(x[0], 2))   # 稳定排序：交集者前置
            fused = kept[:_k_fetch]
        else:
            fused = fused_all[:_k_fetch]

        results = []
        # P2-2（§5.2）：默认召回路径上的**拒绝域双语义**——与 `MdCG._emit` 同款
        # 接线（同一个判据函数 `MdCG.judge_with_boundary`，此处不另写一份）：
        # 边界命中 ⇒ 卡片带 `boundary_hit` 标记（可召回可展示）；资格不受影响；
        # 边界命中数与资格 REJECT 数**分开计数**（boundary_counts）。
        boundary_counts = {"hit": 0, "terms": 0,
                           "counts": {"accept": 0, "reject": 0, "defer": 0,
                                      "blindspot": 0}}
        # issue #654：MDCG_MIN_SCORE 此前只活在 MdCG._emit 内，而默认读路径
        # （cg(op=read) 默认 bm25=True → search_rrf）**从不经过 _emit**，开关静默失效。
        # 这里按同一环境变量、同一语义在融合面补一刀：过滤发生在资格判定之前，
        # 被滤掉的不参与 boundary_counts（否则统计会把已丢弃条目算成命中）。
        # issue #659 F26-06/F26-12：与 mdcg._emit 共用同一解析单点（nan/inf 不再把结果滤空）。
        _rrf_min, _rrf_status = parse_min_score(os.environ.get("MDCG_MIN_SCORE", "0"), 0.0)
        _rrf_dropped = 0
        if _rrf_status == "invalid":
            _rrf_note = {"min_score_input": "invalid"}
        else:
            _rrf_note = None
        if _rrf_min > 0:
            _kept = []
            for _nid, _fs in fused:
                if float(_fs) >= _rrf_min:
                    _kept.append((_nid, _fs))
                else:
                    _rrf_dropped += 1
            fused = _kept
        for nid, fs in fused:
            node, s = node_by_id[nid]
            if quals.get(nid):
                # judge_ranking（白箱终排）已算过资格 → 不重复判定，边界标记
                # 单独取（同一个 P0-4 判据函数 `MdCG.boundary_hit`）
                qual = quals[nid]
                _b = boundary_mark(node, q, context)
                _c = {"accept": 0, "reject": 0, "defer": 0, "blindspot": 0}
                _st = str(qual.get("state") or "").lower()
                if _st in _c:
                    _c[_st] = 1
                if _b.get("hit"):
                    boundary_counts["hit"] += 1
                    boundary_counts["terms"] += len(_b.get("terms") or [])
                    node["boundary_hit"] = True
                    node["boundary_marker"] = _b.get("marker")
                    node["boundary_terms"] = list(_b.get("terms") or [])
                for _k in _c:
                    boundary_counts["counts"][_k] += _c[_k]
            elif judge:
                _jw = MdCG.judge_with_boundary(
                node, q, context, strict_conditions=strict_conditions)
                qual = dict(_jw["qualification"])
                _b = boundary_mark(node, q, context)
                if _b.get("hit"):
                    boundary_counts["hit"] += 1
                    boundary_counts["terms"] += len(_b.get("terms") or [])
                    node["boundary_hit"] = True
                    node["boundary_marker"] = _b.get("marker")
                    node["boundary_terms"] = list(_b.get("terms") or [])
                for _k in ("accept", "reject", "defer", "blindspot"):
                    boundary_counts["counts"][_k] += int(
                        (_jw.get("counts") or {}).get(_k) or 0)
            else:
                qual = {"state": None, "reason": "judge_disabled"}
            results.append((node, round(fs, 6), qual, prov.get(nid, [])))
        _bnd_meta = ({"boundary": boundary_counts}
                     if boundary_counts["hit"] else {})
        # W5 路线B · 路径指纹（**只增不改**：纯聚合输出，不改任何既有键/行为）。
        #   selection＝本次检索的选面（扫描量 / 生效门控 / 融合数 / 裁决读数）；
        #   recursion＝本次检索实际发生的**递归展开**（因果路多跳：命中节点数、
        #             最大深度、最大跳数）——检索面的「递归压力」可指认面；
        #   paths＝命中路面（各路候选数 per_path ＋ 候选级 provenance，与既有
        #          meta 的 "paths"/"provenance" 两键同源、逐位对得上）；
        #   hash＝三段排序归一后的确定性摘要（同输入同 hash）。
        _chain_depths = [int(v.get("depth") or 0) for v in chain_prov.values()]
        _chain_hops = [max(0, len(v.get("chain") or []) - 1)
                       for v in chain_prov.values()]
        _fp_recursion = {"chain": {
            "enabled": "chain" in paths,
            "nodes": len(chain_prov),
            "depth_max": max(_chain_depths) if _chain_depths else 0,
            "hops_max": max(_chain_hops) if _chain_hops else 0}}
        _fp_paths = {
            "per_path": dict(per_path),
            "used": sorted({str(p.get("path")) for _lst in prov.values()
                            for p in _lst}),
            "multi": sum(1 for _lst in prov.values()
                         if len({p.get("path") for p in _lst}) >= 2),
            "provenance": prov}
        # issue #197：逐路理由**仅在开关开时**落键——否则 path_fingerprint.hash
        # 会变，破坏「关闭时逐位不变」。
        _cred_meta = ({"rank_credibility": dict(sorted(_cred_detail.items()))}
                      if _cred_detail else {})
        # issue #1005 补充②：并集口径**仅在显式 fusion="union" 时落键**——
        # 缺省路径的 meta 与 path_fingerprint 逐位不变（既有对拍不受影响）。
        _union_meta = ({"union": union_info} if union_info is not None else {})
        _fp_selection = {
            "scanned": stat["scanned"],
            "gates": sorted((gates or {}).keys()) or None,
            "fused": len(results),
            "judge_ranking": bool(judge and judge_ranking),
            "judge_filtered": filtered,
            "early_stopped": early_stopped,
            "no_rank_signal": sorted(no_rank_signal), **_cred_meta, **_union_meta}
        _path_fp = build_path_fingerprint(selection=_fp_selection,
                                          recursion=_fp_recursion,
                                          paths=_fp_paths)
        # issue #139 R-2 审计（**只增不改**，先例 path_fingerprint）：把「每路能贡献
        # 多少候选」的单一真源显式报账——candidates=本路产出候选总数（与 meta.paths
        # 同源）、used=实际进入融合的名额（= min(candidates, RRF_PATH_TERM_CAP)，即融合
        # / 仅召回两处切片的长度）、dropped=被 cap 挡在融合之外的候选数。纯聚合读数：
        # 不改任何既有键，也不改 meta.paths 的值类型（仍是 int）。
        path_truncation = {
            name: {"candidates": int(n),
                   "used": int(min(n, RRF_PATH_TERM_CAP)),
                   "dropped": int(max(0, n - RRF_PATH_TERM_CAP))}
            for name, n in per_path.items()}
        if record and results:
            self.record_access([r[0]["id"] for r in results], "RRF")
        # 热路径：写 query 结果缓存 —— **同样受 `_time_on` 约束**。
        # 缓存键不含时间参数，把被时间过滤的结果写进去，会让后续**默认查询**
        # 命中那个子集（串味方向与「读」相反，但同样是静默错答：少了 4 条
        # 却看不出原因）。绕行必须读+写双侧闭合。
        if hc is not None and results and not _time_on and not _bypass:
            hc.put_query(q, results, {"tier": "RRF", "scanned": stat["scanned"],
                         "paths": per_path, "fused": len(results),
                         "judge_ranking": bool(judge and judge_ranking),
                         "judge_filtered": filtered,
                         "early_stopped": early_stopped,
                         "no_rank_signal": sorted(no_rank_signal), **_cred_meta,
                         **_union_meta,
                         "expand_source": fuzzy_source,
                         "goal_used": goal_used,
                         "provenance": prov,
                         "path_truncation": path_truncation,
                         "path_fingerprint": _path_fp, **_tf_meta,
                         **_gates_meta, **_bnd_meta, **_index_meta, **_ta_meta},
                         k=k, layer=layer,
                         session=session, branch=branch, validity=validity,
                         view=view, extra=_cache_extra, clock_window=_query_window)
        if _rrf_dropped:
            stat["min_score"] = _rrf_min
        # ===== 结构信号重排（章节路由 + 元素覆盖）：bench 读数驱动，缺省关 =====
        # 读数（六元素判断题 476，gold=evidence 行号）：gold@1 49.6→52.5 / @3 71.9→85.7 / @10 92.0→96.2。
        # 只在**已召回候选集内**重排（不改候选集、不过滤）⇒ 无召回损失风险；
        # 与 recent_tail 的顺序无关（tail 是 0 分补尾，重排在补尾之前更干净）。
        _struct_boosted = False
        try:
            if (int(os.environ.get("MDCG_STRUCT_BOOST", "0")) > 0
                    and results and q):
                from . import structboost as _sb      # noqa: PLC0415
                results = _sb.rerank(results, q)
                _struct_boosted = True
        except Exception:            # noqa: BLE001 —— 重排失败回退原序，绝不拖崩检索
            _struct_boosted = False
        # ===== 时间桶重排（主库「章节=写入日期」）：缺省关，超取路径与 struct 共用 =====
        # 读数（主库 k=20 池）：同日期在 top-5 的占比 10% → 37.5%；池内含该日期时有候选的日期到 100%。
        # 边界（实测）：候选里**没有**那天的节点时重排无效——那需要「按日期二次召回」，
        # 当前实现（timeboost.scoped_recall）在主库实测 2–17 秒且只有 0–4/6 命中，**未接线**。
        _time_boosted = False
        try:
            if _timeboost_on and results and q and _rerank_now:
                from . import timeboost as _tb      # noqa: PLC0415
                results = _tb.rerank(results, q, _rerank_now, k=k)
                _time_boosted = True
        except Exception:            # noqa: BLE001
            _time_boosted = False
        if (_struct_boosted or _time_boosted) and k:
            results = results[:k]        # 超取 → 重排 → 截回 k（对外语义不变）
        # issue #814 后续 / Ornn8 测评建议②（读取策略立项单 A 之外的最小项）：
        # **cutoff 邻近保障**——检索完成后，把「最近 N 条用户轮次」中与 query
        # 有词法交集、且尚未出现在结果里的事件，按 0 分追加到结果**尾部**。
        # 动机（测评 turn16/75/25 漏检）：相关但「不相似」的最近事实会被多路排序挤掉；
        # 它们是用户刚刚说过的话，即使 RRF 排不进 k，也必须可见。
        # 设计约束：**不进热路径缓存**（每轮 recent 不同，缓存键无法表达）；
        # **不参与打分**（score=0.0，打乱正排等于换算法）；meta 记 recent_tail 计数。
        _recent_tail_n = 0
        try:
            _rt_n = int(os.environ.get("MDCG_RECENT_TAIL", "6"))
            if _rt_n > 0 and results:
                _have_ids = {r[0].get("id") for r in results}
                _q_terms = [t.lower() for t in re.split(r"[\s,，、;；]+", q or "")
                            if len(t) >= 2]
                _tail = []
                _have_texts = [str(r[0].get("content") or "") for r in results]
                for _ev in self.recent_events(limit=max(20, _rt_n * 4),
                                               roles=["user"]):
                    if len(_tail) >= _rt_n:
                        break
                    _txt = str(_ev.get("text") or "")
                    if not _txt or _ev.get("id") in _have_ids:
                        continue
                    # 判重边界（B10 修订裁定）：补尾**只按事件 id 查重**，不做内容级判重。
                    # 理由：「（轮20）灯箱已经报价」与正排命中的「灯箱已报价」是同一事实的
                    # 不同措辞，词面判重（子串/分词覆盖）都会**漏判或误判**——语义判重
                    # 属于跨层职责（将来可由 memory 层的 dup 信号提供），不进检索面。
                    # 代价接受：同一事实可能正排一次 + 补尾一次（≤2 次出现，有 recent_event
                    # 标记可识别）。宁可重复可见，不可静默丢失——与 #802/#811 的「不过滤
                    # 就显式」是同一条哲学。
                    _low = _txt.lower()
                    if _q_terms and not any(t in _low for t in _q_terms):
                        continue
                    _tail.append({
                        "id": _ev.get("id"),
                        "frontmatter": {"tags": _ev.get("tags") or [],
                                        "recent_event": True},
                        "content": _txt,
                        "path": "_recent.jsonl#" + str(_ev.get("id")),
                        "recent_event": True,
                    })
                for _node in _tail:
                    # issue #111 契约：打分层内 "state" 键字面量恰 1 处（取值=judge 结果）——
                    # recent_tail 不自造 state（由 judge 面给），只给 reason。
                    results.append((_node, 0.0,
                                    {"reason": "recent_tail"},
                                    []))
                    _recent_tail_n += 1
        except Exception:                # noqa: BLE001 —— 保障面不拖崩主检索
            _recent_tail_n = 0
        # issue #672：把生效的时效口径如实透出——调用方看名字容易以为「只给有效的」，
        # 读 meta 一眼可辨（只排过期 / 未启用）。
        _validity_meta = ({"validity_scope": "expired_only"} if validity
                          else {"validity_scope": "off"})
        return results, {"tier": "RRF", "scanned": stat["scanned"], **_validity_meta,
                         **({"min_score": _rrf_min, "min_score_dropped": _rrf_dropped}
                            if _rrf_min > 0 else {}),
                         **(_rrf_note or {}),
                         "paths": per_path, "fused": len(results),
                         "recent_tail": _recent_tail_n,
                         "struct_boost": _struct_boosted,
                         "time_boost": _time_boosted,
                         "judge_ranking": bool(judge and judge_ranking),
                         "judge_filtered": filtered,
                         "early_stopped": early_stopped,
                         "no_rank_signal": sorted(no_rank_signal), **_cred_meta,
                         "expand_source": fuzzy_source,
                         "goal_used": goal_used,
                         "provenance": prov,
                         "path_truncation": path_truncation,
                         "path_fingerprint": _path_fp, **_tf_meta,
                         **_union_meta,
                         **_gates_meta, **_bnd_meta, **_index_meta, **_ta_meta}

    # ================= 7. budget-driven pack =================

# 生效条件：query（配合 use_rrf 取 items）逐条按 budget_tokens 与 max_item_tokens 装包：若 used+t > budget_tokens，则 max_item_tokens 为真且 room=budget_tokens-used 不小于 min_excerpt（max_item_tokens 为真时取 max(1, min(50, max_item_tokens // 5))，否则为 0）时按 keep=min(max_item_tokens, room) 摘录，摘录后 est_tokens<=0 则该条以 excerpt_empty 进 skipped 并 continue；否则以 oversize_or_over_budget 进 skipped 并 continue；未超预算则计入 used 并 append，include_recent 为真时再按 left=budget_tokens-used 追加 recent_limit 条近期事件（逐条 est_tokens 不超过 left 才计入），最终返回含 pack/tokens_used/budget/skipped/recent/meta 的 dict；validity 真值时向候选层透传时效过滤（只排已过期）。
    def _topic_aggregates(self, pack, query, min_members: int = 2,
                          max_groups: int = 5) -> list:
        """跨轮状态聚合（读取策略 A 项）：把同话题的命中条目排成状态时间线。

        动机（Ornn8 终局报告）：答案状态常**散在多轮**里（轮9 报价 + 轮20 未安排制作），
        search 只按单轮相关性交付，调用方拼不出完整状态。本方法**不改排序**，
        只在装包后给一个「同话题 → 时间线」的聚合视图。

        聚合键：优先用 tags 与 query 的亲和（`_tag_affinity`，与 entity 路同源），
        无命中的条目归到 `__untagged__` 组（不输出，避免噪声）。
        `state` 只读**既有字段**（qual 结果 / verification 状态），不自造——
        遵守 issue #111「打分层不自造 state」的同一条纪律。
        """
        from .topicagg import aggregate as _agg      # noqa: PLC0415 —— 聚合实现单点
        return _agg(pack, query, min_members=min_members, max_groups=max_groups)

    @staticmethod
    def _entry_timestamp(fm):
        """解析条目时间戳（received_at → created_at → valid_from），兼容 epoch 数值与 ISO 字符串。"""
        if not isinstance(fm, dict):
            return None
        for key in ("received_at", "created_at", "valid_from"):
            val = fm.get(key)
            if val is None or val == "":
                continue
            try:
                num = float(val)
                if math.isfinite(num):
                    return num
            except (TypeError, ValueError):
                parsed = trust.parse_time(val)
                if parsed is not None and math.isfinite(parsed):
                    return parsed
        return None

    @staticmethod
    def card_of(node, content=None):
        """把一条记忆压成**标题卡**（issue #1005 补充①）。

        生效条件：`recall(..., card_mode=True)`（缺省关，行为逐位不变）。
        卡内只放定位信息——标题（正文首个非空行）/ 标签 / 日期 / 正文体量 / 取用方式；
        **不判定内容是否相关**（那是检索面的事），也**不截断事实**（正文按需取）。
        返回卡的正文；调用方据此计 token 并装包。
        """
        text = (content if content is not None else (node.get("content") or "")).strip()
        title = ""
        for line in text.splitlines():
            line = line.strip().lstrip("#").strip()
            if line:
                title = line[:CARD_TITLE_MAX]
                break
        fm = node.get("frontmatter") or {}
        tags = fm.get("tags") or []
        if isinstance(tags, str):
            tags = [tags]
        date = ""
        if fm.get("created_at_date"):
            date = str(fm["created_at_date"])[:10]
        else:
            _ts = MdCGOS._entry_timestamp(fm)
            if _ts is None and fm.get("t") not in (None, ""):
                _ts = MdCGOS._entry_timestamp({"received_at": fm.get("t")})
            if _ts is not None:
                try:
                    date = time.strftime("%Y-%m-%d", time.localtime(_ts))
                except (TypeError, ValueError, OSError, OverflowError):
                    date = ""
            elif fm.get("t"):
                date = str(fm["t"])[:10]
        parts = ["【卡】" + (title or "(无标题)")]
        if tags:
            parts.append("标签: " + ", ".join(str(x) for x in list(tags)[:6]))
        if date:
            parts.append("日期: " + date)
        parts.append("正文 %d token，取用：cg(op=get, node_id=%s)"
                     % (est_tokens(text), node.get("id")))
        return "\n".join(parts)

    def recall(self, query: str, budget_tokens: int = DEFAULT_BUDGET, k: int = 20,
               layer: str = None, context=None, roles=None,
               include_work: bool = False, judge: bool = True, use_rrf: bool = True,
               paths=None, query_expand=None, fusion=None,
               goal_text=None, include_recent=False, recent_limit: int = 10,
               judge_ranking: bool = False, session=None, branch=None,
               validity=None, max_item_tokens: int = DEFAULT_MAX_ITEM_TOKENS,
               start_time=None, end_time=None, start_operator=None,
               end_operator=None, time_axis=None, view=None,
               excerpt_strategy: str = "prefix", now=None, card_mode: bool = False,
               person_assist=None):
        """按 token 预算装包：装到预算花完为止。

        装包策略（2026-09-14 调整）：
        · 条目超预算时，**若开启 max_item_tokens（默认 2000）则纳入该条前 N token 的摘录**
          （返回体标注 truncated=True），而不是直接丢弃；
        · 仅当剩余预算不足以放下一份最小摘录时，才跳过并继续尝试更小的条目（原行为）；
        · 传 max_item_tokens=0 可显式关闭截断，回到"超大一律跳过"的旧行为。
        · excerpt_strategy="query" 显式启用查询相关原文片段选择；只改变原本需要
          截断的条目，返回 excerpt.spans 原文字符位置。缺省 prefix 保留前缀策略。
        动机：旧策略是「跳过超大、继续试更小的」——预算紧张时形成**逆向淘汰**，
        越有价值的详实条目越容易被排除（实测 budget=1500 时 16 条被刷、只装 2 条）。

        paths/query_expand 缺省时行为 = 既有四路 ＋ P3 两条图检索路（chain/temporal，
        按裁定 9 进缺省集；无 edges / 无时间参数时自然为空）；
        显式传 paths 才启用第 5/6 路，例如
            ("lexical","bucket","entity","graph","fuzzy")            词表驱动
            ("lexical","bucket","entity","graph","semantic")         条件结构驱动
            (… 八路全开 )                                             叠加
        include_recent=True 时，把近期事件窗口（第 5 篇第 3 章）附在包后，
        保证当前任务的连续性；它不参与 RRF 正排，但计入 token 预算。
        返回 {pack: [...], tokens_used, budget, skipped: [...], recent: [...], meta}
        validity：时效过滤（显式启用，缺省不过滤）——只排已过期，未生效保留。
        start_time/end_time/start_operator/end_operator/time_axis：时间算子
        （显式启用）——按 time_axis 轴把候选收敛到查询时间窗内；轴未指定回落
        effective；误用 fail-closed（ValueError）；节点缺字段按轴策略处置。
        view：角色化读取视图（第四阶段 6.1，显式启用，缺省 None 零变更），
        透传 search_rrf/search 候选层。
        """
        if excerpt_strategy not in ("prefix", "query"):
            raise ValueError("excerpt_strategy must be prefix or query")
        _strict_person_route = False
        if use_rrf:
            kw = dict(k=k, layer=layer, context=context, roles=roles,
                      include_work=include_work, judge=judge, session=session,
                      view=view)
            if paths is not None:
                kw["paths"] = tuple(paths)
            if query_expand is not None:
                kw["query_expand"] = query_expand
            if fusion is not None:
                kw["fusion"] = fusion
            if goal_text is not None:
                kw["goal_text"] = goal_text
            kw["judge_ranking"] = judge_ranking
            if branch is not None:
                kw["branch"] = branch
            if validity:
                kw["validity"] = validity
            for _k, _v in (("start_time", start_time), ("end_time", end_time),
                           ("start_operator", start_operator),
                           ("end_operator", end_operator),
                           ("time_axis", time_axis)):
                if _v is not None:        # 时间算子透传（None = 未启用，不入参）
                    kw[_k] = _v
            _slot_cards = []          # issue #1005：槽位卡独立通道（不占常规名额）
            results, meta = self.search_rrf(query, **kw)
            # 【外测诊断 2026-11-12】实测「同一 query：search 把资料卡排第 1（0.564），
            # recall 的候选集里却 0 条（paths.lexical=1）」——断点在**候选生成**，不在过滤。
            # 故按**实体标签直取**资料卡并入候选：确定性、与词法切词无关，卡不再依赖 lexical 命中。
            try:
                _elig_now = now if now is not None else time.time()
                _en_t, _ax_t, _why_t = trust.check_time_args(
                    start_time, end_time, start_operator, end_operator, time_axis)
                _qs_t = trust.parse_time(start_time) if _en_t else None
                _qe_t = trust.parse_time(end_time) if _en_t else None
                _has_readable = hasattr(self, "_readable")

                def _recall_eligible(_node):
                    if not isinstance(_node, dict):
                        return False
                    _nid = _node.get("id")
                    _rec = (self.index.get("nodes") or {}).get(_nid)
                    _fm = _node.get("frontmatter") or {}
                    _eff = dict(_rec) if isinstance(_rec, dict) else {}
                    for _fk, _fv in _fm.items():
                        if _fv is not None:
                            _eff[_fk] = _fv
                    if _eff.get("layer") in NEG_ROUTE_LAYERS:
                        return False
                    if lifecycle.is_retired(_eff) or (
                            isinstance(_rec, dict) and lifecycle.is_retired(_rec)):
                        return False
                    if _eff.get("branch_id") not in (None, branch):
                        return False
                    if layer and _eff.get("layer") != layer:
                        return False
                    if _has_readable:
                        if not self._readable(_eff, session=session):
                            return False
                    elif session and session != "*" and _eff.get("session") != session:
                        return False
                    if validity and trust.is_expired(_eff, now=_elig_now):
                        return False
                    _r = _eff.get("role")
                    if roles is not None:
                        if _r not in roles:
                            return False
                    elif view is not None:
                        if not roleviews.matches(_eff, view):
                            return False
                    elif not include_work and _r in WORK_ROLES:
                        return False
                    if _en_t:
                        _m, _miss = trust.window_matches_node(
                            _eff, _ax_t, _qs_t, _qe_t,
                            start_operator, end_operator)
                        if _miss:
                            if _ax_t == "observed":
                                return False
                        elif not _m:
                            return False
                    return True

                _base_results = list(results)
                _person_navigation_ids = []
                _person_evidence_ids = []
                _person_hot_ids = []
                _classification = None
                _person_mode = False
                try:
                    _person_flag = person_assist if person_assist is not None else os.environ.get(
                        "MDCG_PERSON_PROFILE_ASSIST", "0")
                    _person_mode = str(_person_flag).strip().lower() in ("1", "true", "yes", "on")
                except Exception:
                    _person_mode = False
                if _person_mode:
                    try:
                        from .person_route import classify_query
                        _visible = self._profile_visible_ids(
                            session=session, branch=branch, layer=layer, roles=roles, view=view,
                            validity=validity, start_time=start_time, end_time=end_time,
                            start_operator=start_operator, end_operator=end_operator,
                            time_axis=time_axis, include_work=include_work, now=now,
                            eligible_fn=_recall_eligible)
                        _catalog = self._profile_catalog(visible_ids=_visible)
                        _classification = classify_query(
                            query, profile_names=_catalog.get("profile", {}),
                            role_names=_catalog.get("role", {}),
                            place_names=_catalog.get("place", {}),
                            self_role_names=_catalog.get("self_role", {}))
                        if _classification.get("route") == "profile_assist":
                            _allowed = set(_classification.get("profile_ids") or ())
                            _allowed.update(_classification.get("place_ids") or ())
                            _nav = self._profile_candidates(
                                query, classification=_classification, session=session,
                                branch=branch, layer=layer, roles=roles, view=view,
                                validity=validity, start_time=start_time, end_time=end_time,
                                start_operator=start_operator, end_operator=end_operator,
                                time_axis=time_axis, allowed_profile_ids=_allowed,
                                scope_visible_ids=_visible)
                            _nav = [it for it in _nav if _recall_eligible(it[0])]
                            _person_navigation_ids = [str(n.get("id")) for n, *_ in _nav
                                if str(n.get("id") or "").startswith("profile-")]
                            _sources = self._profile_source_nodes(
                                _nav, limit=8, visible_ids=_visible, query=query,
                                classification=_classification)
                            _sources = [it for it in _sources if _recall_eligible(it[0])]
                            from . import coverage as _person_coverage
                            _sources = [it for it in _sources if not _person_coverage.is_derived({
                                "id": str(it[0].get("id") or ""),
                                "frontmatter": it[0].get("frontmatter") or {},
                                "metadata": it[0].get("metadata") or {}})]
                            _hot_extra = []
                            try:
                                from . import hottier as _hottier
                                _hot = _hottier.load(getattr(self, "root", ""))
                                if _hot:
                                    _hot_out = _hottier.search(
                                        self, query, k=min(12, max(1, int(k))), hot=_hot,
                                        visible_fn=lambda _nid, _rec: str(_nid) in _visible)
                                    _identity_anchors = tuple(str(x).casefold() for x in
                                        (_classification.get("identity_hits") or
                                         _classification.get("person_hits") or ()))
                                    for _hi in (_hot_out.get("items") or ()):
                                        _hid = str(_hi.get("id") or "")
                                        if not _hid or _hid.startswith("profile-") or _hid not in _visible:
                                            continue
                                        _hn = self.get(_hid)
                                        if not _hn or not _recall_eligible(_hn):
                                            continue
                                        if _person_coverage.is_derived({
                                                "id": _hid,
                                                "frontmatter": _hn.get("frontmatter") or {},
                                                "metadata": _hn.get("metadata") or {}}):
                                            continue
                                        _body = str(_hn.get("content") or "").casefold()
                                        if not any(term and term in _body
                                                   for term in _identity_anchors):
                                            continue
                                        _hs = float(_hi.get("hot_score") or 0.0)
                                        _hot_extra.append((_hn, min(0.05, 0.01 + _hs * 0.001),
                                            {"path": "person_hot", "hot_score": _hs},
                                            [{"path": "person_hot", "hot_score": _hs}]))
                                        _person_hot_ids.append(_hid)
                            except Exception:
                                _hot_extra = []
                                _person_hot_ids = []
                            _person_evidence_ids = [str(n.get("id")) for n, *_ in _sources]
                            _person_evidence_ids.extend(_person_hot_ids)
                            _seen = {r[0].get("id") for r in results if r and r[0]}
                            for _n, _sc, _q, _prov in list(_nav) + _hot_extra + list(_sources):
                                _nid = str(_n.get("id") or "")
                                if _nid.startswith("profile-"):
                                    continue
                                if _nid not in _seen and _recall_eligible(_n):
                                    results.append((_n, _sc, _q, _prov))
                                    _seen.add(_nid)
                            _strict_results = []
                            for _r in results:
                                _rn = _r[0] if _r and _r[0] else {}
                                _rid = str(_rn.get("id") or "")
                                if _rid.startswith("profile-") or _person_coverage.is_derived({
                                        "id": _rid,
                                        "frontmatter": _rn.get("frontmatter") or {},
                                        "metadata": _rn.get("metadata") or {}}):
                                    continue
                                if _recall_eligible(_rn):
                                    _strict_results.append(_r)
                            results = _strict_results
                            _strict_person_route = True
                    except Exception:
                        _strict_person_route = False
                        results = _base_results
                        _person_navigation_ids = []
                        _person_evidence_ids = []
                        _person_hot_ids = []
                        if isinstance(meta, dict):
                            meta["person_route_fallback"] = True
                if isinstance(meta, dict) and _person_mode:
                    if _classification is not None:
                        meta["person_route"] = _classification
                    meta["person_hot_ids"] = sorted(set(_person_hot_ids))
                    meta["profile_navigation_ids"] = sorted(set(_person_navigation_ids))
                    meta["profile_evidence_ids"] = sorted(set(_person_evidence_ids))
                    if _strict_person_route and _person_evidence_ids:
                        _original = []
                        for _eid in _person_evidence_ids:
                            _enode = self.get(str(_eid))
                            _original.append(bool(_enode) and _recall_eligible(_enode) and
                                not _person_coverage.is_derived({
                                    "id": str(_eid),
                                    "frontmatter": (_enode or {}).get("frontmatter") or {},
                                    "metadata": (_enode or {}).get("metadata") or {}}))
                        meta["profile_evidence_is_original"] = all(_original)
                if not _strict_person_route:
                    _prof_cands = [it for it in self._profile_candidates(query)
                                   if _recall_eligible(it[0])]
                    # 【外测 2026-11-12】34/39 个值「原轮次没进 pack」；而资料卡每条事实带「来源 <id>」
                    # ⇒ 把**被注入卡的源轮次**一并拉进候选：卡给属性、源轮次给原句。
                    _extra = list(_prof_cands)
                    _extra += [it for it in self._profile_source_nodes(_prof_cands, limit=4)
                               if _recall_eligible(it[0])]
                    # 【外测 2026-11-12 实验】自述轮次通例召回：值覆盖 12.8%→35.9%、题级全命中 1/19→6/19。
                    # 零模型、与题目无关；读时只 load 小索引（写时登记），不扫全库。
                    _extra += [it for it in self._selfstmt_nodes(limit=6)
                               if _recall_eligible(it[0])]
                    if _extra:
                        _seen = {r[0].get("id") for r in results if r and r[0]}
                        _slot_seen = set()
                        _injected = 0
                        for _n, _sc, _q, _p in _extra:
                            _nid = _n.get("id")
                            # issue #1005（2026-11-24 二次修正）：**槽位卡不参与候选竞争**。
                            # 测评端带卡复测：卡进候选池会挤掉原话轮次，救回 3 题、赔掉 17 题
                            # （P17-CASE-025 四道全灭）。故槽位卡单独收集，装包后按独立配额追加。
                            if str(_p or "") == "profile_slot":
                                if _nid not in _slot_seen:
                                    _slot_seen.add(_nid)
                                    _slot_cards.append((_n, _sc, _q, _p))
                                continue
                            if _nid not in _seen:
                                _seen.add(_nid)
                                results.append((_n, _sc, _q, _p))
                                _injected += 1
                        if isinstance(meta, dict):
                            meta["profile_injected"] = _injected
                            meta["profile_slot_cards"] = len(_slot_cards)
            except Exception:            # noqa: BLE001 —— 注入面不拖崩召回
                pass
            items = [(r[0], r[1], r[2], r[3]) for r in results]
            # issue #1005 二次修正：槽位卡**从常规候选里剔除**——它们只走「装包后追加」通道。
            # 否则卡照样会通过 search 的层加权（knowledge 1.2 > contextual 1.0）排进前几名，
            # 把原话轮次挤掉：实测 12 条原话 + 1 张卡时，开/关槽位卡 pack 完全一样（卡占首位、
            # 原话 9 条），说明「追加」那条路从未触发。要真的配额外，就必须先剔除。
            if _slot_cards:
                _slot_ids = {str(_sn.get("id") or "") for _sn, *_sr in _slot_cards}
                items = [it for it in items if str(it[0].get("id") or "") not in _slot_ids]
        else:
            res, meta = self.search(query, layer=layer, k=k, context=context,
                                    judge=judge, session=session, branch=branch,
                                    validity=validity,
                                    start_time=start_time, end_time=end_time,
                                    start_operator=start_operator,
                                    end_operator=end_operator, time_axis=time_axis,
                                    view=view)
            items = [(r[0], r[1], r[2], []) for r in res]

        # ===== issue #1005 ③：raw 保底（2026-11-24 修正版）=====
        # 病灶（issue 原文第 3 条）：原话轮次与派生材料（档案/摘要/状态卡）共用同一份预算，
        # 实测出现过「卡进了 pack、源轮次没进」——答案因此缺原句。
        # 第一版把原话**提到队首**，实测有害：3 张高分档案卡被 2 条低分原话挤到第 3 位起
        # （179 题复测：四子集全负，降分集中在依赖档案/派生的题）。故改为**只在完全缺失时补位**：
        # pack 里一条原话都没有时才补（追加到末尾，预算不足则替换最低分派生条目），
        # 已经在 pack 里的条目**顺序一律不动**。raw_min 缺省 2，`MDCG_RAW_MIN=0` 关。
        raw_min_applied = 0
        pack, skipped, used = [], [], 0
        # 单条最小摘录下限：剩余预算低于此值就不值得再放一条残缺内容
        min_excerpt = max(1, min(50, max_item_tokens // 5)) if max_item_tokens else 0
        for node, score, qual, prov in items:
            content = node.get("content") or ""
            if card_mode:
                # 标题卡：先压成卡再计 token ⇒ 同一预算能装进更多条目（issue #1005 补充①）。
                content = self.card_of(node, content)
            t = est_tokens(content)
            truncated = False
            excerpt = None
            if used + t > budget_tokens or (max_item_tokens and t > max_item_tokens):
                # 超预算：优先纳入"前 N token 摘录"，而不是直接丢弃。
                # 旧行为（跳过超大、继续试更小的）在预算紧张时会把最有价值的
                # 详实条目系统性排除，因此这里改为截断纳入。
                room = budget_tokens - used
                if max_item_tokens and room >= min_excerpt:
                    keep = min(max_item_tokens, room)
                    if excerpt_strategy == "query":
                        from .query_excerpt import select
                        excerpt = select(content, query, keep)
                        content = excerpt["content"]
                    else:
                        content = excerpt_tokens(content, keep)
                    t = est_tokens(content)
                    if t <= 0:
                        skipped.append({"id": node["id"], "tokens": 0,
                                        "reason": "excerpt_empty"})
                        continue
                    truncated = True
                else:
                    skipped.append({"id": node["id"], "tokens": t,
                                    "reason": "oversize_or_over_budget"})
                    continue          # 关闭截断或预算不足：跳过，继续尝试更小的
            # issue #637：**召回面可配最低分**（MDCG_RECALL_MIN_SCORE，默认 -1 = 关）。
            # 默认关的理由：test_validity_filter ⑤⑦ 依赖 RRF 旁系低分条目可见；
            # 需要「只装相关记忆」的部署设 0.01 即启用（零分条目连同 reason 记账跳过）。
            # issue #659 F26-12：此处原为 >=0、另一处为 >0，两处开关判据相反
            # （=0 时一处关、一处开；-0.0 >= 0 为真会开闸）。统一成 >0 一个判据，
            # 且解析走同一单点（nan/inf 回落默认 -1 = 关）。
            _rmin, _rmin_status = parse_min_score(os.environ.get("MDCG_RECALL_MIN_SCORE", "-1"), -1.0)
            if _rmin > 0 and score < _rmin:
                skipped.append({"id": node["id"], "tokens": t,
                                "reason": "below_min_score", "score": score})
                continue
            used += t
            # Only summarize already available qualification/frontmatter data;
            # query suitability and persistent verification are distinct states.
            fm = node.get("frontmatter") or {}
            metadata = {"state": qual.get("state"),
                        "reason": qual.get("reason"),
                        trust.STATE_FIELD: trust.state_of(fm)}
            for field in ("verification_basis", nodefile.CHECK_STRENGTH_FIELD,
                          "derived_from", "derived_relation", "source"):
                if field in fm and fm[field] is not None:
                    metadata[field] = fm[field]
            entry = {"id": node["id"], "score": score, "state": qual.get("state"),
                     "tokens": t, "content": content,
                     "frontmatter": node.get("frontmatter"),
                     "provenance": prov, "metadata": metadata}
            if card_mode:
                entry["card"] = True
            if truncated:
                entry["truncated"] = True
            if excerpt is not None:
                entry["excerpt"] = {key: value for key, value in excerpt.items()
                                    if key != "content"}
            pack.append(entry)
        # 近期事件（第 5 篇第 3 章）：只作上下文尾巴，不参与 RRF 正排；
        # 计入 token 预算（诚实口径：附了就是占了）。
        recent, left = [], budget_tokens - used
        if include_recent:
            for ev in self.recent_events(limit=recent_limit):
                t = est_tokens(ev.get("text") or "")
                if t > left:
                    continue
                left -= t
                used += t
                recent.append({"role": ev.get("role"), "t": ev.get("t"),
                               "text": ev.get("text"), "tokens": t,
                               "tags": ev.get("tags") or []})
        # ===== 桶作用域召回（日期 + 会话是默认坐标；会话优先，日桶按日期倒排）=====
        # 使用者口径（2026-11-09）：这两类是**默认开启**的通用设置，不是可选优化；
        # 「条件才是筛选方式」，故桶召回只按查询词面筛选 + 时间降序，**不改正排名次**（score=0）。
        # 关闭：MDCG_BUCKET_SCOPE=0。预算从同一包预算里扣（诚实口径：附了就是占了）。
        _bucket_scope_n = 0
        try:
            if (os.environ.get("MDCG_BUCKET_SCOPE", "1") != "0"
                    and pack is not None and not _strict_person_route):
                from . import bucketscope as _bs      # noqa: PLC0415
                # 【#843】validity 必须透传：桶补召回在候选检索**之后**追加，
                # 不传就会把调用方显式排除的过期记忆重新装回 pack（issue #843 复现）。
                # 【外测 2026-11-11 卡点 2】时钟必须从**最外层 API** 透传：
                # 早先这里只认内部 _rerank_clock / time.time()，宿主或外部复测走 recall 时
                # 逻辑时间被真实时钟覆盖（resolved_dates 返回真实今天）。与 #111 同纪律。
                _scope_now = (now if now is not None else
                              (_rerank_clock if '_rerank_clock' in dir() else time.time()))
                _extra = _bs.scope_recall(self, query, session, _scope_now,
                                          validity=bool(validity))
                _have = {e.get("id"): e for e in pack}
                for _node, _score, _qual, _prov in _extra:
                    _existing = _have.get(_node.get("id"))
                    if _existing is not None:
                        # 正排已命中时保留其正文和分数，只补桶归因。
                        _existing["metadata"]["bucket"] = _qual.get("bucket")
                        continue
                    _txt = str(_node.get("content") or "")
                    _t = est_tokens(_txt)
                    _limit = min(max_item_tokens, budget_tokens - used) if max_item_tokens else 0
                    _truncated = False
                    if used + _t > budget_tokens or (max_item_tokens and _t > max_item_tokens):
                        if not _limit or _limit < min_excerpt:
                            continue
                        _txt = excerpt_tokens(_txt, _limit)
                        _t = est_tokens(_txt)
                        if not _t:
                            continue
                        _truncated = True
                    fm = _node.get("frontmatter") or {}
                    # 【外测 v2.1】metadata 必须带上 resolved_dates：早先只复制 state/reason/bucket，
                    # 调用方在 pack 里取不到解析出的绝对日期，第 3 条建议等于没生效。
                    _bm = {"state": (_qual or {}).get("state"),
                           "reason": "bucket_scope",
                           "bucket": (_qual or {}).get("bucket")}
                    if (_qual or {}).get("resolved_dates"):
                        _bm["resolved_dates"] = _qual["resolved_dates"]
                    if (_qual or {}).get("fallback"):
                        _bm["fallback"] = _qual["fallback"]
                    pack.append({"id": _node.get("id"), "score": 0.0,
                                 "state": (_qual or {}).get("state"),
                                 "tokens": _t, "content": _txt,
                                 "frontmatter": fm, "provenance": _prov or [],
                                  "metadata": _bm, **({"truncated": True} if _truncated else {})})
                    used += _t
                    _bucket_scope_n += 1
                    if _bucket_scope_n >= _bs.DEFAULT_CAP:
                        break
        except Exception:            # noqa: BLE001 —— 桶召回失败不拖崩装包
            _bucket_scope_n = 0
        # ===== 检索裁定：结论必须由确定性规则裁决（structural: mem_ruling_vector_ref_deterministic）=====
        # 向量/语义相似度只提供候选参考；**最终名次由词法·时间·空间·交互四类可数信号重排**，
        # 且必须确定性可回放。纯后处理：不改 pack 内容、不改 fused 分数，只调整交付顺序。
        # 缺省关（MDCG_DET_RERANK=0）；开启后 meta 透出 det_reranked 与时钟来源。
        det_reranked = False
        _rerank_clock = (meta.get('clock') if isinstance(meta, dict) else None) or time.time()
        _clock_source = ('search_meta' if (isinstance(meta, dict) and meta.get('clock'))
                         else 'recall_local')
        try:
            if int(os.environ.get('MDCG_DET_RERANK', '0')) > 0 and len(pack) >= 2:
                from . import detrerank as _dr      # noqa: PLC0415
                _items = [({'id': e.get('id'),
                           'content': e.get('content'),
                           'frontmatter': e.get('frontmatter')},
                           float(e.get('score') or 0.0), {}, []) for e in pack]
                # 模式可配（bench 用）：tiebreak（缺省，零风险）/ window（有界上浮）/ replace（v1，已被读数否决）
                _mode = (os.environ.get('MDCG_DET_MODE') or 'tiebreak').strip().lower()
                _ranked = _dr.rerank_v2(_items, query, _rerank_clock,
                                        mode=_mode, session=session)
                _order = {it[0][0]['id']: i for i, it in enumerate(_ranked)}
                pack.sort(key=lambda e: _order.get(e.get('id'), len(pack)))
                # 四信号读数随包透出（可审计：谁因为什么排在前面）
                _sig_by_id = {it[0][0]['id']: it[2] for it in _ranked}
                for e in pack:
                    sig = _sig_by_id.get(e.get('id'))
                    if sig is not None:
                        e['det'] = {'signals': sig, 'score': _dr.score(sig)}
                det_reranked = True
        except Exception:                # noqa: BLE001 —— 重排失败回退原序，绝不拖崩装包
            det_reranked = False
        if isinstance(meta, dict):
            meta["det_reranked"] = det_reranked
            if det_reranked:
                meta["det_clock_source"] = _clock_source
                meta["det_mode"] = _mode
        # 【情景层 v0.1 / 档1 验收主因】资料卡配额：外测实测每题 pack 里挤进 16–30 张 profile 卡，
        # 把 30 条名额吃光，**正确的那张反而被挤掉**（这是档 1 未涨分的第一机制，比错名更普遍）。
        # 故对 profile-* 单独设上限（缺省 3，`MDCG_PROFILE_CARDS` 可调），按已有 score 取前 N。
        _prof_cap = 3
        try:
            _prof_cap = int(os.environ.get("MDCG_PROFILE_CARDS", "3"))
        except ValueError:
            _prof_cap = 3
        _profs = [(i, e) for i, e in enumerate(pack or [])
                  if str(e.get("id") or "").startswith("profile-")]
        if _prof_cap >= 0 and len(_profs) > _prof_cap:
            # 配额内**优先保留非 event 卡**：event 卡一天一张、数量最多，按纯 score 排会把
            # role/person 卡挤掉（外测实证 ②=0 的直接成因）。
            def _rank(it):
                _nid = str(it[1].get("id") or "")
                _is_ev = 1 if _nid.startswith("profile-event-") else 0
                return (_is_ev, -(float(it[1].get("score") or 0.0)))
            _keep = set()
            # 【外测 ③ 回退 4→2】配额不能把「score 最高的那张」也按类型筛掉：
            # 给 1 个豁免位，其余再按类型优先补足。
            _by_score = sorted(_profs, key=lambda x: -(float(x[1].get("score") or 0.0)))
            if _by_score and _prof_cap > 0:
                _keep.add(_by_score[0][0])
            for _i, _e in sorted(_profs, key=_rank):
                if len(_keep) >= _prof_cap:
                    break
                _keep.add(_i)
            _kept_pack = []
            for i, e in enumerate(pack):
                if i in _keep or not str(e.get("id") or "").startswith("profile-"):
                    _kept_pack.append(e)
                else:
                    used = max(0, used - int(e.get("tokens") or 0))
            pack = _kept_pack
        # ===== issue #1005 二次修正：槽位卡「配额外增量追加」=====
        # 测评端带卡复测（2026-11-24）：槽位卡若进候选池参与名额竞争，救回 3 题、赔掉 17 题
        # （P17-CASE-025 四道全灭）——它挤掉了原本靠原话轮次拿到的证据。
        # 故改为：**不参与常规名额**，装包（含 raw 保底）之后才追加；预算不够就**不加**
        # （卡绝不抢原话的预算）。独立上限 MDCG_SLOT_CARDS，缺省 2，0 关闭。
        slot_cards_added = 0
        try:
            _slot_cap = max(0, int(os.environ.get("MDCG_SLOT_CARDS", "2") or 0))
            _slot_cards = locals().get("_slot_cards") or []
            if _slot_cap and _slot_cards:
                _have4 = {e.get("id") for e in pack}
                for _n4, _sc4, _q4, _p4 in _slot_cards:
                    if slot_cards_added >= _slot_cap:
                        break
                    if _n4.get("id") in _have4:
                        continue
                    _txt4 = str(_n4.get("content") or "")
                    _t4 = est_tokens(self.card_of(_n4, _txt4)) if card_mode else est_tokens(_txt4)
                    if _t4 <= 0 or used + _t4 > budget_tokens:
                        continue          # 预算不够就不加：卡不抢原话预算
                    _fm4 = _n4.get("frontmatter") or {}
                    pack.append({"id": _n4.get("id"), "score": _sc4,
                                 "state": (_q4 or {}).get("state"),
                                 "tokens": _t4,
                                 "content": self.card_of(_n4, _txt4) if card_mode else _txt4,
                                 "frontmatter": _fm4,
                                 "provenance": _p4 or [],
                                 "metadata": {"state": (_q4 or {}).get("state"),
                                              "reason": "slot_card",
                                              "slot_card": True}})
                    used += _t4
                    _have4.add(_n4.get("id"))
                    slot_cards_added += 1
        except Exception:            # noqa: BLE001 —— 卡注入面绝不拖崩装包
            slot_cards_added = 0
        # ===== issue #1005 ①②：随包下发判读合同 + 如实报覆盖缺口 =====
        # ① 合同计入预算（不从预算外额外送）：按合同自身 token 数从**尾部**（最低分）
        #    裁掉等量条目，保证「材料 + 合同」总量不超 budget_tokens。
        # ② 缺口只看装包结果自带信号（不额外检索、不读盘）：缺什么如实说，
        #    未认证 ≠ 错，只表示「调用方该自己判断材料够不够」。
        policy_text, coverage_gaps, coverage_certified, miss_slots = "", [], True, []
        try:
            from . import reading_policy as _policy
            policy_text = _policy.payload()
            if policy_text:
                _ptok = est_tokens(policy_text)
                if used + _ptok <= budget_tokens:
                    used += _ptok
                else:
                    # 只裁「材料尾巴」（保底留 1 条）：合同是判读约束，不是拿来把材料挤空的。
                    # 裁之前先算可行性——裁到只剩 1 条仍装不下，就把尾巴**原样放回**再丢合同，
                    # 不许出现「合同没进包、材料却少了」这种两头空（budget_tokens=20 就是这样）。
                    _back = []
                    while pack and len(pack) > 1 and used + _ptok > budget_tokens:
                        _tail = pack.pop()
                        _back.append(_tail)
                        used -= int(_tail.get("tokens") or 0)
                    if used + _ptok > budget_tokens:
                        for _tail in reversed(_back):
                            pack.append(_tail)
                            used += int(_tail.get("tokens") or 0)
                        # 不装作写进了预算：丢掉合同，并把这件事记在 meta 里（可审计）。
                        meta["reading_policy_skipped"] = "budget_too_small"
                        policy_text = ""
                    else:
                        used += _ptok
        except Exception:            # noqa: BLE001 —— 合同面不拖崩装包
            policy_text = ""
        # ===== issue #1005 ③ 修正：raw 保底只在「原话缺失」时补位 =====
        # 位置很关键：必须放在**所有裁剪之后**（尤其是给判读合同腾预算那一段，它从尾部
        # 按最低分裁条目）。严守 budget_tokens 硬上限：先腾派生位（必要时按
        # max_item_tokens 摘录），仍装不下则原子回滚已腾条目，绝不超预算。
        try:
            from . import coverage as _coverage
            try:
                _raw_min2 = max(0, int(os.environ.get("MDCG_RAW_MIN", "2") or 0))
            except ValueError:
                _raw_min2 = 2
            if _raw_min2 and pack:
                _raw_cnt2 = sum(1 for e in pack if not _coverage.is_derived(e))
                if _raw_cnt2 < _raw_min2:
                    _have2 = {e.get("id") for e in pack}
                    for _n2, _sc2, _q2, _pv2 in items:
                        if _raw_cnt2 >= _raw_min2:
                            break
                        _nid2 = _n2.get("id")
                        if _nid2 in _have2 or _coverage.is_derived(_n2):
                            continue
                        _txt2 = str(_n2.get("content") or "")
                        _content2 = self.card_of(_n2, _txt2) if card_mode else _txt2
                        _t22 = est_tokens(_content2)
                        if _t22 <= 0:
                            continue
                        _evicted = []
                        _trunc2 = False
                        _excerpt2 = None
                        if used + _t22 > budget_tokens:
                            _derived_toks = sum(
                                int(e.get("tokens") or 0) for e in pack
                                if _coverage.is_derived(e))
                            _can_fit_full = (used - _derived_toks + _t22 <= budget_tokens)
                            if _can_fit_full:
                                while used + _t22 > budget_tokens:
                                    _victim2 = None
                                    for _i2 in range(len(pack) - 1, -1, -1):
                                        if _coverage.is_derived(pack[_i2]):
                                            _victim2 = _i2
                                            break
                                    if _victim2 is None:
                                        break
                                    _v_item = pack.pop(_victim2)
                                    _evicted.append((_victim2, _v_item))
                                    used -= int(_v_item.get("tokens") or 0)
                            elif not max_item_tokens:
                                continue
                            else:
                                while budget_tokens - used < max_item_tokens:
                                    _victim2 = None
                                    for _i2 in range(len(pack) - 1, -1, -1):
                                        if _coverage.is_derived(pack[_i2]):
                                            _victim2 = _i2
                                            break
                                    if _victim2 is None:
                                        break
                                    _v_item = pack.pop(_victim2)
                                    _evicted.append((_victim2, _v_item))
                                    used -= int(_v_item.get("tokens") or 0)
                            if used + _t22 > budget_tokens:
                                _room2 = budget_tokens - used
                                if max_item_tokens and _room2 >= min_excerpt:
                                    _keep2 = min(max_item_tokens, _room2)
                                    if excerpt_strategy == "query":
                                        from .query_excerpt import select
                                        _excerpt2 = select(_content2, query, _keep2)
                                        _content2 = _excerpt2["content"]
                                    else:
                                        _content2 = excerpt_tokens(_content2, _keep2)
                                    _t22 = est_tokens(_content2)
                                    _trunc2 = True
                            if _t22 <= 0 or used + _t22 > budget_tokens:
                                for _v_idx, _v_item in reversed(_evicted):
                                    pack.insert(_v_idx, _v_item)
                                    used += int(_v_item.get("tokens") or 0)
                                continue
                        _fm22 = _n2.get("frontmatter") or {}
                        _entry2 = {"id": _nid2, "score": _sc2,
                                   "state": (_q2 or {}).get("state"),
                                   "tokens": _t22,
                                   "content": _content2,
                                   "frontmatter": _fm22,
                                   "provenance": _pv2 or [],
                                   "metadata": {"state": (_q2 or {}).get("state"),
                                                "reason": (_q2 or {}).get("reason"),
                                                "raw_quota": True}}
                        if card_mode:
                            _entry2["card"] = True
                        if _trunc2:
                            _entry2["truncated"] = True
                        if _excerpt2 is not None:
                            _entry2["excerpt"] = {
                                _ek: _ev for _ek, _ev in _excerpt2.items()
                                if _ek != "content"}
                        pack.append(_entry2)
                        used += _t22
                        _have2.add(_nid2)
                        _raw_cnt2 += 1
                        raw_min_applied += 1
        except Exception:            # noqa: BLE001 —— raw 保底不拖崩装包
            pass
        # 辅助通路同样遵守单条上限，且扣回裁去的正文预算。
        if max_item_tokens and max_item_tokens > 0:
            for _entry in pack:
                if _entry["tokens"] <= max_item_tokens:
                    continue
                _clipped = excerpt_tokens(_entry["content"], max_item_tokens)
                _new_tokens = est_tokens(_clipped)
                used -= _entry["tokens"] - _new_tokens
                _entry.update(content=_clipped, tokens=_new_tokens, truncated=True)
        # 【2026-11-12 外测】对**终态 pack**（含主装包 / bucket_scope / slot_cards / raw_min）
        # 统一补 `created_at_date`（YYYY-MM-DD）与 `content_dated`（相对日期内联换算）。
        for _e in pack or []:
            _fm = _e.get("frontmatter") or {}
            _ts = self._entry_timestamp(_fm)
            _d = None
            if _ts is not None:
                try:
                    _d = time.strftime("%Y-%m-%d", time.localtime(_ts))
                except (TypeError, ValueError, OSError, OverflowError):
                    _d = None
            _e["created_at_date"] = _d
            try:
                _e["content_dated"] = reldate.annotate(_e.get("content") or "", _ts)
            except Exception:            # noqa: BLE001 —— 标注失败不拖崩装包，退化为原文
                _e["content_dated"] = _e.get("content")
        # ===== 读取策略改造 · A 项：跨轮状态聚合（对终态 pack 生成，避免与裁剪/补位脱节）=====
        aggregates = []
        try:
            if int(os.environ.get("MDCG_TOPIC_AGG", "1")) > 0 and len(pack) >= 2:
                aggregates = self._topic_aggregates(pack, query)
        except Exception:            # noqa: BLE001 —— 聚合面不拖崩装包
            aggregates = []
        timeline = self._pack_timeline(pack)
        timeline_groups = self._pack_timeline_groups(pack)
        try:
            from . import coverage as _coverage
            coverage_gaps, coverage_certified = _coverage.gaps(
                pack, skipped, used, budget_tokens, query=query,
                baseline=1.0 / (RRF_K + 1))
            # issue #1005（2026-11-24）：槽位级「这项没材料」——与 coverage_gaps 分开报。
            miss_slots = _coverage.slot_gaps(pack, query)
        except Exception:            # noqa: BLE001 —— 判读面不拖崩装包
            coverage_gaps, coverage_certified, miss_slots = [], True, []
        if isinstance(meta, dict):
            # issue #1005 ③：raw 保底是否真的动手（0 = 队列前段已是原话/无原话，未改序）
            meta["raw_min_applied"] = raw_min_applied
            meta["slot_cards_added"] = slot_cards_added
        return {"pack": pack, "tokens_used": used, "budget": budget_tokens,
                "skipped": skipped, "recent": recent, "meta": meta,
                "aggregates": aggregates, "timeline": timeline,
                "timeline_groups": timeline_groups,
                "reading_policy": policy_text,
                "coverage_gaps": coverage_gaps,
                "coverage_certified": coverage_certified,
                "miss_slots": miss_slots}





    # 生效条件：pack 为装好的条目；返回按「主题轴」归并的序列 [{"topic","items":[{date,id,head}]}]
    def _pack_timeline_groups(self, pack):
        """把时间线按**主题轴**归并（廉价版「七维图」的归并层，不用抽取器）。

        为什么需要：外测实测「原文+timeline」已把 B 类 19 题从 2 救到 15，
        但剩 4 题是「改期终态 / 多要素合成」——它们要的是**同一主题下的序列**
        （最终值是什么、哪几个要素同时在场），而不是所有主题混在一张表里。

        主题轴取已有字段，按优先级：
          ① `frontmatter.bucket`（条件桶 `cond_<topic>_<hash>`，本身就是主题分组）；
          ② 首个 `tag`（如 `domain:*` / 项目名）；
          ③ 都缺 ⇒ "未分组"。
        这是**启发式**：同一条件桶未必同主题，覆盖不全时仍有 timeline 兜底。
        """
        groups: dict = {}
        for e in pack or []:
            fm = e.get("frontmatter") or {}
            # issue #1005（2026-11-25）：时间戳一律按「收到」算（同 pack 渲染口径）
            ts = self._entry_timestamp(fm)
            date = ""
            if ts is not None:
                try:
                    date = time.strftime("%Y-%m-%d", time.localtime(ts))
                except (TypeError, ValueError, OSError, OverflowError):
                    date = ""
            head = ""
            for line in str(e.get("content") or "").splitlines():
                s0 = line.strip()
                if not s0 or s0.startswith("#"):
                    continue
                head = s0[:80]
                break
            topic = fm.get("bucket")
            if not topic:
                tags = fm.get("tags") or []
                topic = tags[0] if isinstance(tags, (list, tuple)) and tags else "未分组"
            groups.setdefault(str(topic), []).append(
                {"date": date, "id": e.get("id"), "head": head})
        out = []
        for topic, items in groups.items():
            items.sort(key=lambda x: (x["date"] or "9999-99-99", str(x.get("id") or "")))
            out.append({"topic": topic, "items": items})
        out.sort(key=lambda g: (-len(g["items"]), g["topic"]))
        return out


    #: 注入分类型配额（外测实证：event 卡一天一张、天数多、分高，会把 role/person 卡挤光，
    #: 而 event 卡对「姓名/年龄/职业」这类属性题没有帮助）。
    _PROFILE_INJECT_QUOTA = (('role', 2), ('person', 2), ('place', 1))

    #: **槽位触发词表**（issue #1005，2026-11-24）。动机来自测评端实测：11 道稳定失败里
    #: 7 道是槽位型提问（「我全名咋写」「爸妈退休前各干什么」「我住哪个城市」），**不含日期/
    #: 数字/专名**——所以按「实体抽取」做的缺口判据在 179 题上命中 0/179，永远不会触发。
    #: 正确形状不是「报告缺口」，而是**按槽位词直取档案卡**：命中即注入，绕过分类配额。
    #: 判据故意窄：只认「问这件事」的词，不认泛泛的话题词。
    # 词表单一真源在 md_cg/coverage.py::SLOT_TRIGGERS（三列：槽位 / 触发词 / 卡种类）——
    # 这里只做别名，避免两份词表漂移（同一天里已经因为两份词表踩过一次）。
    from .coverage import SLOT_TRIGGERS as _SLOT_TRIGGERS

    # 生效条件：无参；返回自述轮次节点（写时登记的小索引，limit 控制注入量）
    def _selfstmt_nodes(self, limit=None, visible_ids=None):
        """自述轮次注入：零模型、与题目无关（外测实证 12.8%→35.9% 的那条规则）。

        写时登记、读时 load 小索引 —— 不做每查询全库扫（2k 节点 ≈ 2s 不可接受）。
        只注入**已存在**的节点；去重；受 limit 约束防淹没。
        """
        if limit is None:
            try:
                limit = int(os.environ.get("MDCG_SELFSTMT_LIMIT", "20"))
            except ValueError:
                limit = 20
        try:
            from . import selfstmt as _ss
            ids = _ss.load(getattr(self, "root", ""))
        except Exception:
            return []
        # 【外测 2026-11-12】原实现 `reversed(ids)` + limit=6（最新优先）把**早期自述轮次**全滤掉：
        # P16 的「我最早在江北…学徒」、P17 的「我叫谈书宁…」都排不进最近 6 ⇒ 收益被吃掉
        # （实验全量注入 35.9%，实现 12.8%）。改为：**按信息密度降序**，限量放宽到 20（登记总量 3–16/库）。
        scored = []
        for _pos, nid in enumerate(ids):
            node = self.get(nid)
            if not node:
                continue
            scored.append((-_ss.density(node.get("content") or ""), -_pos, node))
        scored.sort(key=lambda x: (x[0], x[1]))
        out, seen = [], set()
        for _d, _p, node in scored:
            nid = str(node.get("id") or "")
            if visible_ids is not None and nid not in visible_ids:
                continue
            if len(out) >= limit:
                break
            if nid in seen:
                continue
            seen.add(nid)
            out.append((node, 0.85, {"path": "self_stmt", "density": -_d}, "self_stmt"))
        return out

    # 生效条件：cards 为已注入的资料卡候选；返回其事实行里「来源 <id>」指向的源节点
    def _profile_catalog(self, visible_ids=None):
        # role/person 是不同来源的树卡；不按同一显示名推定为同一身份。
        # 同名对应多个 distinct node_id、别名指针冲突时交给分类器 fail-closed。
        raw = {"role": {}, "person": {}, "place": {}, "objects": {}}
        source_to_cards = {}
        import re as _re
        visible = None if visible_ids is None else {str(x) for x in visible_ids}
        for nid, rec in list(((self.index or {}).get("nodes") or {}).items()):
            sid = str(nid or "")
            if not sid.startswith("profile-") or (visible is not None and sid not in visible):
                continue
            for tag in (rec or {}).get("tags") or ():
                tag = str(tag)
                for kind in ("role", "person", "place", "obj"):
                    prefix = kind + ":"
                    if tag.startswith(prefix) and tag[len(prefix):]:
                        name = tag[len(prefix):]
                        key = "objects" if kind == "obj" else kind
                        raw[key].setdefault(name, []).append(sid)
            card = self.get(sid) or {}
            for source_id in _re.findall(r"（来源\s*([^）\s]+)\s*）", str(card.get("content") or "")):
                source_to_cards.setdefault(str(source_id), set()).add(sid)
        out = {"profile": {}, "role": {}, "person": {}, "self_role": {},
               "place": {}, "objects": {}}
        for name in set(raw["role"]) | set(raw["person"]):
            ids = sorted(set(raw["role"].get(name, []) + raw["person"].get(name, [])))
            if ids:
                out["profile"][name] = tuple(ids)
            role_ids = tuple(sorted(set(raw["role"].get(name, []))))
            person_ids = tuple(sorted(set(raw["person"].get(name, []))))
            if role_ids:
                out["role"][name] = role_ids
            if person_ids:
                out["person"][name] = person_ids
        for name, ids in raw["place"].items():
            out["place"][name] = tuple(sorted(set(ids)))
            out["profile"][name] = tuple(sorted(set(out["profile"].get(name, ()) + tuple(ids))))
        for name, ids in raw["objects"].items():
            out["objects"][name] = tuple(sorted(set(ids)))
        # 只解析已确认别名；从全量 append-only 记录聚合，避免 quick_index 的覆盖写丢歧义。
        try:
            from . import entities as _entities
            idx = _entities.quick_index(self.root)
            alias_entities = {}
            for row in _entities._load(self.root, _entities.F_ALIAS):
                if not row.get("confirmed_by"):
                    continue
                surface = str(row.get("surface") or "").strip()
                entity_id = str(row.get("entity_id") or "")
                if not surface or not entity_id:
                    continue
                alias_entities.setdefault(surface, set()).add(entity_id)
            for surface, entity_ids in alias_entities.items():
                linked = set()
                for entity_id in entity_ids:
                    for ptr in (idx.get("pointers") or {}).get(entity_id, ()):
                        source_id = str(ptr.get("node_id") or "")
                        linked.update(source_to_cards.get(source_id, ()))
                if linked:
                    out["profile"][surface] = tuple(sorted(
                        set(out["profile"].get(surface, ())) | linked))
        except Exception:
            pass
        # 自指只允许显式配置的 user role；多角色目录不应导致“我”绑定到任意人。
        user_name = str(os.environ.get("MDCG_ROLE_USER") or "").strip()
        if user_name and out["role"].get(user_name):
            out["self_role"][user_name] = out["role"][user_name]
        return out



    def _profile_visible_ids(self, *, session=None, branch=None, layer=None, roles=None,
                             view=None, validity=None, start_time=None, end_time=None,
                             start_operator=None, end_operator=None, time_axis=None,
                             include_work=False, now=None, eligible_fn=None):
        try:
            entries = self._candidates(layer=layer, roles=roles, include_work=include_work,
                                       session=session, branch=branch, validity=validity,
                                       start_time=start_time, end_time=end_time,
                                       start_operator=start_operator, end_operator=end_operator,
                                       time_axis=time_axis, view=view)
        except Exception:
            return set()
        out = set()
        for e in entries:
            nid = e.get("id")
            if not nid:
                path = str(e.get("path") or "")
                nid = path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
                if nid.endswith(".md"):
                    nid = nid[:-3]
            if nid:
                sid = str(nid)
                node = self.get(sid)
                if not node:
                    continue
                if eligible_fn is not None and not eligible_fn(node):
                    continue
                out.add(sid)
        return out

    # 生效条件：cards 为资料卡候选；严格模式只返回可见原文节点且资料卡片段可唯一回指。


    def _profile_source_nodes(self, cards, limit=4, visible_ids=None, *, query=None,
                              classification=None):
        """资料卡只导航，原始可见 node_id 才能作为人物证据。

        严格模式由 visible_ids/classification 启用：必须同范围可见、非派生，
        且资料卡的截取事实片段在原文中唯一出现；按查询事件/关系/名词/属性关联。
        旧调用不传严格参数时保留原有补位行为。
        """
        if not cards:
            return []
        import re as _re
        strict = classification is not None
        if not strict:
            out, seen = [], set()
            for node, *_rest in cards:
                body = (node or {}).get("content") or ""
                for nid in _re.findall(r"（来源\s*([^）\s]+)\s*）", body):
                    if nid in seen or len(out) >= limit:
                        continue
                    seen.add(nid)
                    source = self.get(nid)
                    if source:
                        out.append((source, 0.9, {"path": "profile_source", "source_id": nid}, "profile_source"))
                        if len(out) >= limit:
                            return out
            return out
        rows, seen = [], set()
        cls = classification or {}
        q = str(query or "")
        q_compact = _re.sub(r"\s+", "", q).casefold()
        event_terms = tuple(str(x) for x in cls.get("event_hits") or ())
        relation_terms = tuple(str(x) for x in cls.get("relation_hits") or ())
        object_terms = tuple(str(x) for x in cls.get("object_hits") or ())
        person_terms = tuple(str(x) for x in cls.get("person_hits") or ())
        required_terms = event_terms + relation_terms + object_terms
        slot_terms = []
        if strict and q:
            try:
                from . import coverage as _coverage
                for slot, triggers, _kind in _coverage.SLOT_TRIGGERS:
                    if any(str(t) in q for t in triggers):
                        slot_terms.extend(_coverage.ATTR_EVIDENCE.get(slot, ()))
            except Exception:
                slot_terms = []
        ordinal = 0
        for card, *_rest in cards:
            body = str((card or {}).get("content") or "")
            pat = r"(?m)^\s*-\s*[^|\n]+\|\s*(.*?)（来源\s*([^）\s]+)\s*）\s*$"
            for m in _re.finditer(pat, body):
                snippet, nid = m.group(1).strip(), str(m.group(2))
                ordinal += 1
                if nid in seen or nid.startswith("profile-"):
                    continue
                if visible_ids is not None and nid not in visible_ids:
                    continue
                src = self.get(nid)
                if not src or str(src.get("id") or "").startswith("profile-"):
                    continue
                score = 0
                if strict:
                    from . import coverage as _coverage
                    fm = src.get("frontmatter") or {}
                    if _coverage.is_derived({"id": nid, "frontmatter": fm,
                                             "metadata": src.get("metadata") or {}}):
                        continue
                    src_compact = _re.sub(r"\s+", "", str(src.get("content") or "")).casefold()
                    snip_compact = _re.sub(r"\s+", "", snippet).casefold()
                    if len(snip_compact) < 6 or src_compact.count(snip_compact) != 1:
                        continue
                    for term in person_terms:
                        if term.casefold() in snip_compact:
                            score += 3
                    for terms in (event_terms, relation_terms, object_terms, tuple(slot_terms)):
                        if any(str(t).casefold() in snip_compact for t in terms if str(t)):
                            score += 2
                    if required_terms or slot_terms:
                        if score <= 0:
                            continue
                    elif score <= 0 and q_compact and q_compact not in snip_compact:
                        continue
                rows.append((score, ordinal, src, nid))
                seen.add(nid)
        rows.sort(key=lambda x: (-x[0], x[1]))
        return [(src, 0.9 + min(0.08, score * 0.01),
                 {"path": "profile_source", "source_id": nid,
                  "span_validated": bool(strict)}, "profile_source")
                for score, _ord, src, nid in rows[:max(0, int(limit))]]

    # 生效条件：query 非空；返回按实体标签命中的资料卡候选 [(node, score, qual, prov)]


    def _profile_candidates(self, query, limit=6, *, classification=None, session=None,
                            branch=None, layer=None, roles=None, view=None, validity=None,
                            start_time=None, end_time=None, start_operator=None,
                            end_operator=None, time_axis=None, allowed_profile_ids=None,
                            scope_visible_ids=None):
        """资料卡候选。

        classification 非空时进入人物增强的严格路径：必须通过 profile_assist，
        卡和源节点均按 _candidates 的可见性过滤；classification 为空时保留旧
        槽位/标签行为，兼容历史直接调用与现有守卫。
        """

        q = str(query or "")
        if not q:
            return []
        out = []
        _scope_visible_ids = scope_visible_ids
        if classification is not None and _scope_visible_ids is None and any(x is not None for x in (
                session, branch, layer, roles, view, validity, start_time,
                end_time, start_operator, end_operator, time_axis)):
            _scope_visible_ids = self._profile_visible_ids(
                session=session, branch=branch, layer=layer, roles=roles, view=view,
                validity=validity, start_time=start_time, end_time=end_time,
                start_operator=start_operator, end_operator=end_operator,
                time_axis=time_axis)
        if classification is not None:
            # 严格人物路径：分类失败、歧义或不可见资料卡一律回退普通召回。
            if str((classification or {}).get("route") or "") != "profile_assist" or \
                    bool((classification or {}).get("ambiguous")):
                return []
            visible_ids = (_scope_visible_ids if _scope_visible_ids is not None else
                           self._profile_visible_ids(
                               session=session, branch=branch, layer=layer, roles=roles, view=view,
                               validity=validity, start_time=start_time, end_time=end_time,
                               start_operator=start_operator, end_operator=end_operator,
                               time_axis=time_axis))
            allowed = {str(x) for x in (allowed_profile_ids or ()) if str(x)}
            if not allowed:
                allowed = {str(x) for x in (classification or {}).get("profile_ids") or () if str(x)}
                allowed.update(str(x) for x in (classification or {}).get("place_ids") or () if str(x))
            nodes = list(((self.index or {}).get("nodes") or {}).items())
            event_terms = tuple(str(x) for x in (classification or {}).get("event_hits") or ())
            person_terms = tuple(str(x) for x in (classification or {}).get("person_hits") or ())
            q_lower = q.casefold()
            for nid, rec in nodes:
                sid = str(nid or "")
                if not sid.startswith("profile-") or sid not in visible_ids:
                    continue
                kind = sid.split("-", 2)[1] if len(sid.split("-", 2)) >= 3 else ""
                tags = [str(x) for x in (rec or {}).get("tags") or ()]
                is_allowed = sid in allowed
                # 事件卡只作导航：日期/人物词面命中时可加入，但不改变源节点时点。
                if kind == "event" and event_terms:
                    node0 = self.get(sid)
                    body0 = str((node0 or {}).get("content") or "")
                    # 事件卡必须同时关联查询人物；事件词本身不能把别人的事件
                    # 带入人物证据包。日期/事件词只作导航，不替代 source record time。
                    person_link = any(t.casefold() in body0.casefold() for t in person_terms)
                    event_link = any(t.casefold() in q_lower for t in tags if t.startswith("event:"))
                    event_link = event_link or any(t.casefold() in body0.casefold() for t in event_terms)
                    is_allowed = is_allowed or (person_link and event_link)
                if not is_allowed:
                    continue
                node = self.get(sid)
                if node:
                    out.append((node, 1.0, {"path": "profile_assist",
                                             "navigation_only": True,
                                             "profile_id": sid},
                                "profile_assist"))
                if len(out) >= max(1, int(limit)):
                    break
            return out
        # 【外测 2026-11-12】16/19 题是**第一人称提问**（「我全名咋写 / 多大来着 / 我住哪个城市」），
        # query 里没有实体名 ⇒ 按字面匹配永远命中不了。语言上「我」就指向 speaker，
        # 故：query 含自指且配置了 MDCG_ROLE_USER 时，优先注入该角色卡（确定性，不猜）。
        import os as _os
        _me = (_os.environ.get("MDCG_ROLE_USER") or "").strip()
        if _me and any(w in q for w in ("我", "咱", "本人")):
            _self_id = "profile-role-" + _me
            _self_node = (self.get(_self_id) if _scope_visible_ids is None
                          or _self_id in _scope_visible_ids else None)
            if _self_node:
                out.append((_self_node, 1.0, {"path": "profile_self"}, "profile_self"))
        # issue #1005：**槽位触发**——命中槽位词即注入对应种类的卡，绕过分类配额。
        # 与自指触发互补：自指管「我」，槽位词管「问的是哪一项」（姓名/爸妈/城市/年龄…）。
        _slots_hit = [(s, k) for s, words, k in self._SLOT_TRIGGERS
                      if any(w in q for w in words)]
        if _slots_hit:
            _slot_kinds = {k for _s, k in _slots_hit}
            _have_ids = {str(n.get("id") or "") for n, *_r in out}
            for nid, rec in list(((self.index or {}).get("nodes") or {}).items()):
                if not str(nid).startswith("profile-"):
                    continue
                if _scope_visible_ids is not None and str(nid) not in _scope_visible_ids:
                    continue
                _parts = str(nid).split("-", 2)
                _kind = _parts[1] if len(_parts) >= 3 else ""
                if _kind not in _slot_kinds or str(nid) in _have_ids:
                    continue
                node = self.get(nid)
                if node:
                    out.append((node, 1.0,
                                {"path": "profile_slot",
                                 "slots": [s for s, k in _slots_hit if k == _kind]},
                                "profile_slot"))
                    _have_ids.add(str(nid))
                if len(out) >= limit * 2:
                    break
        _quota = dict(self._PROFILE_INJECT_QUOTA)
        _taken = {k: 0 for k in _quota}
        # G1a：从 cg.index 取回的 nodes 必须**先取快照**（并发写会 dictionary changed size）。
        for nid, rec in list(((self.index or {}).get("nodes") or {}).items()):
            if not str(nid).startswith("profile-"):
                continue
            if _scope_visible_ids is not None and str(nid) not in _scope_visible_ids:
                continue
            _parts = str(nid).split("-", 2)
            _kind = _parts[1] if len(_parts) >= 3 else ""
            if _kind not in _taken:
                continue          # 非 role/person/place（含 event）**不参与注入**
            if _taken[_kind] >= _quota[_kind]:
                continue
            tags = (rec or {}).get("tags") or []
            hit = False
            for t in tags:
                for pre in ("person:", "role:", "place:"):
                    if str(t).startswith(pre) and str(t)[len(pre):] in q:
                        hit = True
                        break
                if hit:
                    break
            if not hit:
                continue
            node = self.get(nid)
            if node:
                out.append((node, 1.0, {"path": "profile_entity"}, "profile_entity"))
                _taken[_kind] += 1
            if len(out) >= limit:
                break
        return out

    # 生效条件：pack 为 recall 装好的条目列表；返回按 created_at **升序**的时间线 [{"date","id","head"}]


    def _pack_timeline(self, pack):
        """把装好的条目压成「日期 | 事件首句」时间线（issue：模型无法从片段做时序归纳）。

        为什么必须由算法给：实测同一道「最早那次」题两次跑给出不同锚点 —— 说明模型没有
        确定性依据在多个同主题候选里挑最早的。日期与事件首句都是**已有字段**，
        压成表零成本；模型只需读表，不必排序。

        只取首句（≤80 字）并跳过 CCG 头（`# 功能名：` 等六要素行），避免把元数据当事件。
        """
        out = []
        for e in pack or []:
            fm = e.get("frontmatter") or {}
            # issue #1005（2026-11-25）：时间戳一律按「收到」算（同 pack 渲染口径）
            ts = self._entry_timestamp(fm)
            date = None
            if ts is not None:
                try:
                    date = time.strftime("%Y-%m-%d", time.localtime(ts))
                except (TypeError, ValueError, OSError, OverflowError):
                    date = None
            body = ""
            for line in str(e.get("content") or "").splitlines():
                s0 = line.strip()
                if not s0 or s0.startswith("#"):
                    continue
                body = s0[:80]
                break
            out.append({"date": date or "", "id": e.get("id"), "head": body})
        out.sort(key=lambda x: (x["date"] or "9999-99-99", str(x.get("id") or "")))
        return out


    # ================= 1. Fix pairs 自动挖掘 =================

# 生效条件：当 events 传入时，兼容显式 {error,fix} 对与含 text 的事件序列；后者在错误行长度 >= min_len 后向后 lookahead 条内寻找 _FIX_RE 命中的行配对并 break；去重后为每对产出修复知识（as_proposals 为假→add 直写 knowledge 层；为真→propose 入审核队列，判据指纹随提案落盘，knowledge_ids 为空、pids 收提案 id 并附 as_proposals=True）与 add_rejected 负记忆，返回 pairs/rejected_ids/knowledge_ids（提案模式另附 pids）；
    def mine_fix_pairs(self, events, lookahead: int = 4, min_len: int = 6,
                       as_proposals: bool = False):
        """从行为日志挖掘「错误 → 修复」对。

        events: [{"role": ..., "text": ...}] 或 [{"error":..., "fix":...}]（显式对）
        返回 {"pairs": [...], "rejected_ids": [...], "knowledge_ids": [...]}

        as_proposals=False（默认，显式调用语义）：正记忆直写 knowledge 层——
        调用方是有意图的显式动作（如 mdcg_mine_fix_pairs 工具直调）。
        as_proposals=True（自动管线语义）：正记忆改走 propose 审核队列——
        自动产物不经收口不入知识层（§5.5 系统纪律化，zcode 外评 break#2）；
        判据指纹随提案落盘，复核者只能按原判据裁决不能放宽；payload_hash
        幂等（重试与崩溃恢复无害）。负记忆一律直写 rejected 层（隔离层，
        不存在 knowledge 污染问题）。

        产出：
          · knowledge/<fix_xxx>.md 或审核队列提案 —— 可路由的修复知识（CCG 5 要素）
          · rejected/<rej_xxx>.md  —— 负记忆「此错误不必深挖根因」（防重复踩坑）
        """
        pairs = []
        # 显式对
        for ev in events or []:
            if isinstance(ev, dict) and ev.get("error") and ev.get("fix"):
                pairs.append((str(ev["error"]), str(ev["fix"])))
        # 序列扫描：错误后 lookahead 条内出现命令/编辑 → 配对
        seq = [e for e in (events or []) if isinstance(e, dict) and "text" in e]
        for i, ev in enumerate(seq):
            txt = str(ev.get("text") or "")
            if not _ERROR_RE.search(txt):
                continue
            err_line = next((l.strip() for l in txt.splitlines()
                             if _ERROR_RE.search(l)), txt.strip())
            if len(err_line) < min_len:
                continue
            for j in range(i + 1, min(i + 1 + lookahead, len(seq))):
                cand = str(seq[j].get("text") or "")
                if _FIX_RE.search(cand):
                    fix = next((l.strip() for l in cand.splitlines()
                                if _FIX_RE.search(l)), cand.strip())
                    pairs.append((err_line, fix))
                    break

        # 去重
        seen, uniq = set(), []
        for err, fix in pairs:
            k = _sig(err + "\x00" + fix)
            if k in seen:
                continue
            seen.add(k)
            uniq.append((err, fix))

        rej_ids, kno_ids, pids = [], [], []
        for err, fix in uniq:
            # 1) 可路由的修复知识
            kid = "fix_" + _sig(err + "\x00" + fix)
            content = (
                f"# 功能名：修复「{err[:60]}」\n"
                f"# 生效条件：{err}\n"
                f"# 子功能：执行修复命令\n"
                f"# 执行：{fix}\n"
                f"# 验证方式：行为日志（后续同类错误不再出现）\n"
                f"# 不适用条件：与「{err[:30]}」不同的错误\n\n"
                f"错误：{err}\n修复：{fix}\n")
            if as_proposals:
                # 自动管线：入审核队列（判据指纹随提案落盘，复核者不能放宽；
                # payload_hash 幂等——同内容重试返回原 pid）
                pid = self.propose(
                    kid, content, layer="knowledge", tags=["fix_pair"],
                    verify={"kind": "data",
                            "assertions": ["error/fix 均非空且来自真实行为日志",
                                           "与既有 fix_pair 知识不重复"]})
                pids.append(pid)
            else:
                self.add(kid, content, layer="knowledge", tags=["fix_pair"],
                         verification_basis="data", importance=0.7)
                kno_ids.append(kid)
            # 2) 负记忆：这个错误不是死路（防止重复深挖）
            rid = self.add_rejected(
                hypothesis=f"「{err[:60]}」需要深挖根因（无现成解法）",
                reason=f"已有修复：{fix[:80]}",
                verification_basis="data", tags=["fix_pair"])
            rej_ids.append(rid)
        result = {"pairs": [{"error": e, "fix": f} for e, f in uniq],
                  "rejected_ids": rej_ids, "knowledge_ids": kno_ids}
        if as_proposals:
            result["as_proposals"] = True
            result["pids"] = pids
        return result

    # ================= 4. 审核队列（inbox → decisions） =================

# 生效条件：当 node_id 与 content 传入时，先取**有效会话**单点 _eff_session＝kw["session"]（显式声明优先）or _attribution_session_of(self, kw.get("sensitivity"))（写归因三态：env/请求声明→原值；未声明的进程自动随机→unattributed；纯 MdCGOS 回落原语义），在 strict 锁内按 payload_hash（dedup_key 非空时以它为对账键、否则 _sig(content)）查重；命中同键提案（无论 pending/accepted/rejected，已裁决优先 break）时幂等返回既有 pid（info=True 返回 dedup 字典）且 propose_dedup 审计取同一 _eff_session，未命中则生成新 pid 入队并返回 pid（info=True 返回 dedup False 字典）；rec 顶层 session 取 _eff_session、propose 审计亦取同一 _eff_session（审计 == rec.session == accept 落盘节点）；kind 非空时原样落 rec 顶层 kind 键（缺省不落键 = 存量条目形状逐位不变）；
    def propose(self, node_id: str, content: str, layer: str = "knowledge",
                tags=None, condition_space=None, verify=None,
                info: bool = False, kind: str = None, dedup_key: str = None,
                **kw):
        """把一个候选记忆放入海马体 inbox，等待审核（不直接持久化）。

        verify —— 验收判据（内联声明，裁决阶段只读），形如：
            {"kind": "code", "assertions": ["pytest -k foo 通过"], "cmd": "..."}
        判据指纹随提案落盘，复核者只能按原判据裁决，不能放宽标准。

        幂等对账（两段式）：入队动作在 strict 锁内「查重 → 入队」原子完成。
        对账键 = payload_hash（内容签名 _sig(content)），同内容提案若已存在
        （无论 pending 还是已裁决 accepted/rejected）→ 幂等返回既有 pid，
        不再入队。语义：重试与崩溃恢复无害——入队落盘成功而响应丢失时
        （MCP 客户端超时重试的真正机制），重试对账命中既有记录并返回原 pid。

        kind / dedup_key（三档自治批次②，设计 §四 两个**可选**槽，缺省即
        存量行为逐位不变）：
          · `kind` = 队列条目**类型字段**（"proposal" 存量 / "mutation" 变更单）。
            缺省 None **不落键**——存量与新普通提案的 rec 形状一字不变；读取方
            经 `autonomy_modes.order_kind(rec)` 判类型，缺键一律视为 proposal
            （零迁移）。
          · `dedup_key` = 幂等对账键的**显式覆盖**（缺省 None → 原 `_sig(content)`）。
            变更单必须覆盖：内容签名不带目标，「同一份新正文并入节点 X / 并入
            节点 Y」会撞成同一条（`autonomy_modes.mutation_dedup_key` 把动作类与
            目标并进键面）。键仍是 sha1 十六进制——`_inbox_phash_index` 与
            `_cascade_dedup` 只做字符串比对，无需认识构造。

        返回值：info=False（默认）返回 pid 字符串（保形，存量调用零变化）；
        info=True 返回 {"pid", "dedup", "dup_of", "dup_status"}。
        """
        # 入队也须满足落盘编号契约。即使命中历史正文，也不能给无效目标返回旧 pid。
        if not valid_node_id(node_id):
            raise ValueError("invalid_node_id")
        phash = dedup_key or _sig(content)
        # 有效会话**单一计算点**（2026-10-07 同族补齐）：显式声明优先、否则写归因
        # 三态单点——与 `MdCGSecure._attribution` 的 `kw.setdefault("session",
        # self._attributed_session(sens))`、`session_note` 的 `session or
        # _attribution_session_of(self)` 是**同一取值口径**（不新造第三套）。
        # 修前 rec.session 只走三态单点，显式 `session="X"` 只落 `rec.extra.session`
        # （后者经 review_decide 的 `**extra` 透传给 accept 的 add）⇒ 同一份声明在
        # **同一条 rec 上留下两个相异的 session 键**（rec.session=单点、extra.session=X），
        # 且与 add / session_note / `_writer_session`「显式声明优先」的兄弟口径相反。
        # 本值既落 rec.session、又喂 propose / propose_dedup 两条审计行（同 add 手法：
        # 审计取写面刚算出的同一有效会话），使「审计 == 入队记录 == accept 落盘节点」同值。
        _eff_session = (kw.get("session")
                        or _attribution_session_of(self, kw.get("sensitivity")))
        with FileLock(self.inbox_log, strict=True):
            # 增量对账（issue #32）：原实现每条全量 read_jsonl(inbox) +
            # read_jsonl(decisions)（锁内 O(M+D)/条、批量 O(M²)，旧格式行
            # 逐条重算 sha1）；改走 stat 尾部增量索引——文件序与覆盖语义
            # 与原全量扫描逐位一致（同 phash 按文件序取，已裁决优先 break）。
            ph_idx = self._inbox_phash_index()
            st = self._pid_status()
            dup = None
            for pid, nid in ph_idx.get(phash, ()):
                s = st.get(pid) or {}
                dup = {"pid": pid,
                       "status": s.get("status") or "pending",
                       "node_id": nid}
                if dup["status"] in ("accepted", "rejected"):
                    break          # 已裁决的最有信息量，优先返回
            if dup:
                self._audit("propose_dedup", node_id, dup_of=dup["pid"],
                            dup_status=dup["status"], payload_hash=phash,
                            sens=kw.get("sensitivity"), session=_eff_session)
                if info:
                    return {"pid": dup["pid"], "dedup": True,
                            "dup_of": dup["pid"], "dup_status": dup["status"]}
                return dup["pid"]
            # 唯一性取证（2026-09-16）：旧式 _sig(node_id + time.time()) 只带
            # 「节点 id + 时间戳」，无进程熵——多 worker 在同一时刻用相同
            # node_id 入队即产生 pid 碰撞（test_review_conformance【8】「pid
            # 互不重复」偶发红，4 进程同用 w-node-K 时命中）。幂等由
            # payload_hash 对账保证、与 pid 取值无关，故此处补熵是
            # 只增不减契约（20 条互异由 test_review_conformance【8c】守卫）。
            pid = "prop_" + _sig(node_id + str(time.time())
                                 + uuid.uuid4().hex)
            _norm, vhash = _verify_norm(verify)
            rec = {"t": time.time(), "pid": pid, "id": node_id, "content": content,
                   "layer": layer, "tags": list(tags or []),
                   "condition_space": condition_space or {},
                   "payload_hash": phash,
                   # N201（2026-09-28）：密级**落 rec 顶层**（与节点 frontmatter /
                   # 索引条目同形状）——读侧判据（审核队列的读可见性过滤）免挖
                   # extra；`extra` 内原键保留不动（存量读取方零变化）。
                   "sensitivity": kw.get("sensitivity"),
                   "verify": verify or {}, "verify_hash": vhash,
                   "extra": kw, "actor": self.actor,
                   # 有效会话（2026-10-07，P1「inbox 现场」收口点 ＋ 同族补齐）：
                   # 显式声明优先、否则写归因三态钩子解析——env/请求声明→原值；
                   # 未声明的自动随机→ UNATTRIBUTED_SESSION（纯 MdCGOS 无钩子时
                   # 回落 self.session）。此前该值恒取三态单点（入队即落
                   # sess_0804baa32949 ≠ 请求声明值，见交接单 mem_1790416361175），
                   # 显式 `session=` 只落 extra.session ⇒ 同一 rec 两个 session 键
                   # 相异。取值移到上方单点 `_eff_session`，与审计同源。
                   "session": _eff_session}
            # 三档自治批次②（设计 §四）：类型字段**只在显式给定时落键**——
            # 缺省不落，存量与新普通提案的 rec 形状逐位不变（零回归），
            # 读取方按「缺键 = proposal」判（零迁移）。
            if kind:
                rec["kind"] = str(kind)
            # issue #426-C（U06 槽内回触 U05 面）：入队行**不能丢**——修前不读返回值，
            # 落盘失败仍返回 pid +「已入审核队列——不需要重试」（谎报成功）。strict=True：
            # 失败先记账（fsutil._note_append_failure）再上抛 ⇒ 回执根本构造不出来。
            append_jsonl(self.inbox_log, rec, strict=True)
        # 审计与入队 rec 同「有效会话」（写归因三态 ＋ 同族补齐）：rec.session 取上方
        # 单点 `_eff_session`（显式声明优先、否则三态单点），审计行取**同一个值**
        # （`session=` 命名参数进 meta 后 `MdCGSecure._audit` 的 setdefault 不再覆盖，
        # 与 add / session_note 逐字同款）——否则显式档下 rec 落 'X' 而审计落单点值
        # （未声明档 'unattributed'／绑定档进程随机）⇒ 同一写入两处字面分叉。
        self._audit("propose", node_id, pid=pid, layer=layer,
                    payload_hash=phash, verify_hash=vhash,
                    sens=kw.get("sensitivity"), session=_eff_session)
        if info:
            return {"pid": pid, "dedup": False,
                    "dup_of": None, "dup_status": None}
        return pid

# 生效条件：stat decisions_log 失败（OSError）时把 _pid_st 置空 dict、两扫描键置 -1 并返回空 dict；size 与 mtime_ns 均与缓存键一致时直接返回 _pid_st（零解析）；缓存键为 -1（首装）或当前 size 小于已扫描偏移（外部非合作重写/回退）时经 read_jsonl_tail(path, 0) 全量重建 _pid_st，否则经 read_jsonl_tail 从已扫描偏移起增量并入，逐条把 r.get("pid") 为真值的记录写入 _pid_st（后并入覆盖先并入）；水位存 read_jsonl_tail 返回的已提交完整行偏移（end 为 None 时回落 stat size），mtime_ns 存读前 stat 值，返回 _pid_st。
    def _pid_status(self):
        """pid → 最新一条裁决记录（多轮再审批时取最后一轮）。

        增量缓存（issue #32）：原实现每调用全量 read_jsonl(decisions_log)
        （json.loads 逐条），propose 对账每条 O(D)、批量 O(M×D)。append-only
        契约下改为 stat 尾部对账：size/mtime 未变零解析；size 增长只解析
        新增字节；size 回退/首装全量重建兜底。mtime 单变 size 不变（touch
        类）走增量窗口=0 行，结果不变。跨进程 append 由 stat 自动并入。
        水位口径（竞态修复）：存 read_jsonl_tail 返回的**已提交完整行偏移**，
        不存读前 stat 的 size——stat→read 窗口内的并发 append 本轮已并入，
        水位偏小会让下一轮重读同一段（本缓存是 dict 后写覆盖不受损，但与
        列表型缓存共用同一口径）。
        边界（与检索读缓存同款诚实声明）：外部**非 append 形态**重写文件
        （同 size 改内容）不在合作写者协议内，不保证可见。
        """
        try:
            sti = os.stat(self.decisions_log)
            size, mtime = sti.st_size, sti.st_mtime_ns
        except OSError:
            self._pid_st, self._pid_st_size, self._pid_st_mtime = {}, -1, -1
            return self._pid_st
        if size == self._pid_st_size and mtime == self._pid_st_mtime:
            return self._pid_st                    # 无新内容（零解析）
        full = self._pid_st_size < 0 or size < self._pid_st_size
        if full:
            self._pid_st = {}
        src, end = read_jsonl_tail(self.decisions_log,
                                   0 if full else self._pid_st_size)
        for r in src:
            if r.get("pid"):
                self._pid_st[r["pid"]] = r
        self._pid_st_size = size if end is None else end
        self._pid_st_mtime = mtime
        return self._pid_st

# 生效条件：stat inbox_log 失败（OSError）时把 _inbox_idx 置空 dict、两扫描键置 -1 并返回空 dict；size 与 mtime_ns 均与缓存键一致时直接返回 _inbox_idx（零解析）；缓存键为 -1（首装）或当前 size 小于已扫描偏移时经 read_jsonl_tail(path, 0) 全量重建，否则经 read_jsonl_tail 增量并入，逐条以 r.get("payload_hash") 或（缺键时）_sig(r.get("content") or "") 为 ph 把 (r.get("pid"), r.get("id")) 追加进 _inbox_idx[ph]（文件序）；水位存 read_jsonl_tail 返回的已提交完整行偏移（end 为 None 时回落 stat size），mtime_ns 存读前 stat 值，返回 _inbox_idx。
    def _inbox_phash_index(self):
        """inbox 的 phash → [(pid, node_id)]（文件序）增量索引（propose 对账用）。

        与 _pid_status 同款 stat 尾部对账（issue #32）。存量旧格式行
        （无 payload_hash）在**并入时**现算一次 _sig（此后常驻，不再
        每条 propose 重算——旧路径每条重算 M 次 sha1）。
        水位口径（竞态修复，同 _pid_status）：存已提交完整行偏移，不存读前
        stat 的 size——窗口内并发 append 不得在下轮重复并入。
        """
        try:
            sti = os.stat(self.inbox_log)
            size, mtime = sti.st_size, sti.st_mtime_ns
        except OSError:
            self._inbox_idx, self._inbox_idx_size, self._inbox_idx_mtime = \
                {}, -1, -1
            return self._inbox_idx
        if size == self._inbox_idx_size and mtime == self._inbox_idx_mtime:
            return self._inbox_idx                    # 无新内容（零解析）
        full = self._inbox_idx_size < 0 or size < self._inbox_idx_size
        if full:
            self._inbox_idx = {}
        src, end = read_jsonl_tail(self.inbox_log,
                                   0 if full else self._inbox_idx_size)
        for r in src:
            ph = r.get("payload_hash") or _sig(r.get("content") or "")
            self._inbox_idx.setdefault(ph, []).append(
                (r.get("pid"), r.get("id")))
        self._inbox_idx_size = size if end is None else end
        self._inbox_idx_mtime = mtime
        return self._inbox_idx

# 生效条件：stat inbox_log 失败（OSError）时把 _inbox_recs 置空列表、两扫描键置 -1 并返回它；size 与 mtime_ns 均与缓存键一致时直接返回 _inbox_recs（零解析）；缓存键为 -1（首装）或当前 size 小于已扫描偏移时以 read_jsonl_tail(path, 0) 全量重建，否则以 read_jsonl_tail(offset) 结果 extend 增量并入；水位存 read_jsonl_tail 返回的已提交完整行偏移（end 为 None 时回落 stat size），mtime_ns 存读前 stat 值，返回 _inbox_recs（内部缓存，调用方只读不得变更）。
# 生效条件：node_id 为非空字符串时，遍历 inbox 全记录（`_inbox_records` 缓存）取
# `rec["id"] == node_id` 且其 pid **尚未被终态裁决关闭**的记录（`_pid_status` 缓存；
# needs_reapproval 仍待再审批，与 _closed_pids/review_list 使用同一终态闭集），
# 按文件序返回最多 limit 个 pid；node_id 为空/无匹配返回空列表。只读、零写、不抛。
    def pending_proposals(self, node_id, limit: int = 5) -> list:
        """该节点在审核队列里**待裁决**的提案 id（读面标注用，issue #561 第①项）。

        语义边界：DEFER/CONFIRM 不冒充接受（智能论 3.4 四态），但**读者必须能看见
        「这个节点有新值待复核」**——否则只读到旧值，把「待复核」误当成「最新」。
        本函数只回答「有没有、是哪几条」，不改裁决、不改排序、不落盘。
        """
        out = []
        if not isinstance(node_id, str) or not node_id:
            return out
        try:
            decided = self._pid_status()
        except Exception:                     # noqa: BLE001 —— 读不到就按无裁决记录
            decided = {}
        for rec in self._inbox_records():
            if str(rec.get("id") or "") != node_id:
                continue
            pid = rec.get("pid")
            if (not pid or (decided.get(pid) or {}).get("status")
                    in TERMINAL_DECISION_STATUS):
                continue
            out.append(pid)
            if len(out) >= int(limit or 5):
                break
        return out

    def _inbox_records(self):
        """inbox 全记录（文件序）增量缓存——review 治理面单次调用共用一次解析。

        与 _pid_status 同款 stat 尾部对账（issue #35）：原 review_decide 线性
        扫 inbox 找 pid、_cascade_dedup 再全量读一遍（2 遍/调用）；改走本
        缓存后稳态零解析，调用方在内存列表上线性扫（万条 ~1ms 级，无 IO）。
        水位口径（竞态修复）：存 read_jsonl_tail 返回的**已提交完整行偏移**，
        不存读前 stat 的 size——stat→read 窗口内的并发 append 本轮已并入，
        水位偏小会让下一轮 extend 重读同一条（review_list 重复 pid、
        _cascade_dedup 连写两条 reject），且稳态 size 只增、永不自愈。
        """
        try:
            sti = os.stat(self.inbox_log)
            size, mtime = sti.st_size, sti.st_mtime_ns
        except OSError:
            self._inbox_recs, self._inbox_recs_size, self._inbox_recs_mtime = \
                [], -1, -1
            return self._inbox_recs
        if size == self._inbox_recs_size and mtime == self._inbox_recs_mtime:
            return self._inbox_recs                    # 无新内容（零解析）
        full = self._inbox_recs_size < 0 or size < self._inbox_recs_size
        if full:
            self._inbox_recs = []
        src, end = read_jsonl_tail(self.inbox_log,
                                   0 if full else self._inbox_recs_size)
        self._inbox_recs.extend(src)
        self._inbox_recs_size = size if end is None else end
        self._inbox_recs_mtime = mtime
        return self._inbox_recs

# 生效条件：stat decisions_log 失败（OSError）时把 _dec_recs 置空列表、两扫描键置 -1 并返回它；size 与 mtime_ns 均与缓存键一致时直接返回 _dec_recs（零解析）；缓存键为 -1（首装）或当前 size 小于已扫描偏移时以 read_jsonl_tail(path, 0) 全量重建，否则以 read_jsonl_tail(offset) 结果 extend 增量并入；水位存 read_jsonl_tail 返回的已提交完整行偏移（end 为 None 时回落 stat size），mtime_ns 存读前 stat 值，返回 _dec_recs（内部缓存，调用方只读不得变更）。
    def _decisions_records(self):
        """decisions 全记录（文件序）增量缓存——review 治理面单次调用共用一次解析。

        issue #35：原 review_stats 全量读 decisions 统计、verify_review_record
        全量线性扫找单条 pid（每调用 1 遍整文件 json.loads）；改走本缓存后
        稳态零解析，调用方内存线性扫。与 _pid_status（pid→最新）互补：
        本缓存保全量记录（多轮裁决历史、by_decision 统计口径）。
        水位口径（竞态修复，同 _inbox_records）：存已提交完整行偏移——窗口内
        并发 append 不得在下一轮重复 extend（review_stats 计数虚高/翻倍、
        永不自愈）。
        """
        try:
            sti = os.stat(self.decisions_log)
            size, mtime = sti.st_size, sti.st_mtime_ns
        except OSError:
            self._dec_recs, self._dec_recs_size, self._dec_recs_mtime = \
                [], -1, -1
            return self._dec_recs
        if size == self._dec_recs_size and mtime == self._dec_recs_mtime:
            return self._dec_recs                    # 无新内容（零解析）
        full = self._dec_recs_size < 0 or size < self._dec_recs_size
        if full:
            self._dec_recs = []
        src, end = read_jsonl_tail(self.decisions_log,
                                   0 if full else self._dec_recs_size)
        self._dec_recs.extend(src)
        self._dec_recs_size = size if end is None else end
        self._dec_recs_mtime = mtime
        return self._dec_recs

# 生效条件：实例已构建（内部先读 _pid_status()）；返回其 status ∈ TERMINAL_DECISION_STATUS（accepted/rejected/noop）的 pid 集合，status=="needs_reapproval" 视为未关闭、不计入；
    def _closed_pids(self):
        """已被终态裁决关闭的 pid（needs_reapproval 仍视为打开）。"""
        return {pid for pid, r in self._pid_status().items()
                if r.get("status") in TERMINAL_DECISION_STATUS}

# 生效条件：默认等价 review_list()（基类不做密级/会话收窄）；隔离层（MdCGSecure）覆写为按读可见性过滤的计数面。
    def _review_list_visible(self):
        """内部计数面的待审视图（health_os 等）：默认=全量。

        N201（2026-09-28）：与 review_list() 分开是**有意的**——review_list 是
        「取正文」面（隔离层加了 op 闸：无 review op 即拒），而 health_os 是只读
        体检面（`mdcg_health` 只要求 op=read），若体检面直接走 review_list 的
        op 闸，record/reflect/output/sustain/guest 的 health 会被打成
        AccessDenied（次生面：修读面反把体检面打死）。故内部计数走本方法：
        隔离层在此按读可见性收窄（计数随身份，不泄露正文），但不设 op 闸。
        """
        return self.review_list()

# 生效条件：在已用 root 构造的实例上遍历 self.inbox_log 记录，其 pid 在 _pid_status() 中 status ∈ TERMINAL_DECISION_STATUS 时跳过，其余复制该记录并写入 status=s.get("status") or "pending"、round=int(s.get("round") or 0)、issues=list(s.get("issues") or []) 后返回 out。
    def review_list(self):
        """待审核候选（含被红队打回、待再审批的条目）。"""
        st = self._pid_status()
        out = []
        # issue #35：走全记录增量缓存（稳态零解析）——review_stats 链路单次
        # 调用共用一次解析；rec=dict(r) 复制，不改内部缓存。
        for r in self._inbox_records():
            s = st.get(r.get("pid")) or {}
            if s.get("status") in TERMINAL_DECISION_STATUS:
                continue
            rec = dict(r)
            rec["status"] = s.get("status") or "pending"
            rec["round"] = int(s.get("round") or 0)
            rec["issues"] = list(s.get("issues") or [])
            out.append(rec)
        return out

# 生效条件：实例已构建（内部读 decisions_log、_pid_status()、review_list()、_closed_pids()）；返回 records=decisions 记录总数、by_decision=按 decision 值分组计数（decision 为假值时归入 "unknown"）、proposals=有裁决记录的 pid 数、pending=review_list() 长度、closed=_closed_pids() 长度、noop=by_decision 中 noop 计数（缺省 0）、terminal_status=终态状态集清单；
    def review_stats(self):
        """裁决动作分布统计（含 NOOP）。

        存在意义：NOOP（已评估、判定不改变任何现有记忆）若只落在 jsonl 里、
        没有统计出口，则「这条候选被评估过」在治理面不可见——与「静默忽略」
        等价。口径=decisions.jsonl 逐条记录（权威源，不另建统计文件）；队列
        视图复用 review_list/_closed_pids，避免在此复制第二份终态判定逻辑。
        """
        by = {}
        # issue #35：走全记录增量缓存（稳态零解析）——原每次全量逐行
        # json.loads，与 review_list/_closed_pids 链路重复解析同一文件。
        for r in self._decisions_records():
            d = str(r.get("decision") or "").strip() or "unknown"
            by[d] = by.get(d, 0) + 1
        return {"records": sum(by.values()), "by_decision": by,
                "proposals": len(self._pid_status()),
                "pending": len(self.review_list()),
                "closed": len(self._closed_pids()),
                "noop": by.get(DECISION_NOOP, 0),
                "terminal_status": list(TERMINAL_DECISION_STATUS)}

# 生效条件：恒返回只读汇总 {"pending","oldest_age_s","oldest_pid","by_age","by_sensitivity","by_layer","by_kind","by_source","now"}——样本取 _review_list_visible()（隔离层已按读可见性收窄 ⇒ 低权者看不到越权条目的计数）；now 为假值时取 time.time()。
    def review_backlog(self, now: float = None) -> dict:
        """待审积压的**分级汇总**（#71：积压可观测＝条数 + 最老龄 + 分桶）。

        口径（为什么这样取）：① 样本走 `_review_list_visible()`——与 `cg(op=info)` 的
        `review_pending` 同一可见性面（N201：计数随身份）；② 字段全部来自**元数据**
        （t/sensitivity/layer/session/actor/kind）⇒ **不读正文** ⇒ 与 #69 保留契约**解耦**
        （将来改乙/丙，本函数零改动）；③ 只读、恒不抛、无副作用。
        """
        from . import autonomy_modes as _am
        now = float(now if now is not None else time.time())
        rows = list(self._review_list_visible() or [])
        by_age = {label: 0 for _ub, label in AGE_BUCKETS}
        by_age[AGE_BUCKET_TAIL] = 0
        by_sens, by_layer, by_kind, by_source = {}, {}, {}, {}
        oldest_age, oldest_pid = 0.0, None
        for r in rows:
            try:
                age = max(0.0, now - float(r.get("t")))
            except (TypeError, ValueError):
                age = None
            if age is not None:
                for ub, label in AGE_BUCKETS:
                    if age < ub:
                        by_age[label] += 1
                        break
                else:
                    by_age[AGE_BUCKET_TAIL] += 1
                if age > oldest_age:
                    oldest_age, oldest_pid = age, r.get("pid")
            for bucket, value in ((by_sens, r.get("sensitivity")),
                                  (by_layer, r.get("layer")),
                                  (by_kind, _am.order_kind(r)),
                                  (by_source, r.get("session") or r.get("actor"))):
                k = str(value or "?")
                bucket[k] = bucket.get(k, 0) + 1
        return {"pending": len(rows), "oldest_age_s": round(oldest_age, 3),
                "oldest_pid": oldest_pid, "by_age": by_age,
                "by_sensitivity": by_sens, "by_layer": by_layer,
                "by_kind": by_kind, "by_source": by_source, "now": now}

# 生效条件：按 older_than_s/kind/sensitivity 过滤 _review_list_visible() 后返回 {"would": [...]（截断 limit）、"counts"、"total"、"filter"、"dry_run": True}；**恒不写 decisions、不改盘**。
    def review_preview(self, *, older_than_s: float = None, kind: str = None,
                       sensitivity: str = None, limit: int = 50,
                       now: float = None) -> dict:
        """批量处置的 **dry-run / preview**（#71）。

        **本批只做 dry-run**：批量 accept/reject 需要 `can_admin`（授权面），属维护者决策；
        dry-run 让「积压可处置」先变成**可观测**，且**零权限变更、零副作用**。
        样本同样走 `_review_list_visible()`（低权者看不到越权条目）。
        """
        from . import autonomy_modes as _am
        now = float(now if now is not None else time.time())
        rows, counts, out = [], {}, []
        for r in (self._review_list_visible() or []):
            k = str(_am.order_kind(r) or "proposal")
            if kind and k != kind:
                continue
            if sensitivity and str(r.get("sensitivity") or "?") != sensitivity:
                continue
            try:
                age = max(0.0, now - float(r.get("t")))
            except (TypeError, ValueError):
                age = None
            if older_than_s is not None and (age is None or age < float(older_than_s)):
                continue
            rows.append(r)
            counts[k] = counts.get(k, 0) + 1
            if len(out) < max(0, int(limit)):
                out.append({"pid": r.get("pid"), "kind": k,
                            "age_s": None if age is None else round(age, 3),
                            "sensitivity": r.get("sensitivity"),
                            "digest": pending_digest(r)})
        return {"would": out, "counts": counts, "total": len(rows),
                "filter": {"older_than_s": older_than_s, "kind": kind,
                           "sensitivity": sensitivity}, "now": now,
                "dry_run": True}

# 生效条件：query 为真值时在 _review_list_visible() 的**摘要面**（pending_digest(rec,80) + pid/id/layer/tags/kind）做大小写不敏感子串匹配，返回 {"hits": [...],"scanned","query"}（截断 limit；include_content 为真时附 content）；query 为假值返回空 hits；只读、恒不抛。
    def review_search(self, query: str, *, limit: int = 20,
                      include_content: bool = False, now: float = None) -> dict:
        """**受门禁的待审检索入口**（#71 选项 2：显式 opt-in + 权限）。

        为什么是独立入口：pending 不在索引里；把它并进 `cg.search` 会改动**全仓最广的默认
        读面**（本会话多次栽在「改默认语义的连带面」）⇒ 本入口只在 `cg(op=review,
        action=search)` 显式调用时生效，样本走 `_review_list_visible()`（review op 门禁 +
        读可见性过滤）。匹配面走 `pending_digest`（#69 单点）⇒ 契约改乙/丙时只换取数点。
        **摘要面检索**（非全文）：默认只搜摘要 + 元数据，`include_content=True` 才附正文。
        """
        from . import autonomy_modes as _am
        q = str(query or "").strip().lower()
        rows = list(self._review_list_visible() or [])
        if not q:
            return {"hits": [], "scanned": len(rows), "query": query}
        now = float(now if now is not None else time.time())
        hits = []
        for r in rows:
            hay = " ".join([pending_digest(r, 80), str(r.get("pid") or ""),
                            str(r.get("id") or ""), str(r.get("layer") or ""),
                            " ".join(str(t) for t in (r.get("tags") or [])),
                            str(_am.order_kind(r) or "")]).lower()
            if q not in hay:
                continue
            try:
                age = round(max(0.0, now - float(r.get("t"))), 3)
            except (TypeError, ValueError):
                age = None
            item = {"pid": r.get("pid"), "id": r.get("id"), "layer": r.get("layer"),
                    "sensitivity": r.get("sensitivity"),
                    "kind": _am.order_kind(r), "age_s": age,
                    "digest": pending_digest(r, 80)}
            if include_content:
                item["content"] = pending_body(r)
            hits.append(item)
            if len(hits) >= max(0, int(limit)):
                break
        return {"hits": hits, "scanned": len(rows), "query": query}

# 生效条件：当 pid 传入时，从 decisions_log 读取并仅保留 r.get("pid")==pid 的记录，映射为含 round/decision/status/redteam/issues/t/actor/record_node_id/record_hash 的列表返回；
    def review_rounds(self, pid: str):
        """某提案的裁决轮次历史（红队打回 → 修复 → 再审批，可追溯）。"""
        return [{"round": r.get("round"), "decision": r.get("decision"),
                 "status": r.get("status"),
                 "redteam": r.get("redteam_verdict"),
                 "issues": r.get("issues") or [], "t": r.get("t"),
                 "actor": r.get("actor"),
                 "record_node_id": r.get("record_node_id"),
                 "record_hash": r.get("record_hash")}
                for r in read_jsonl(self.decisions_log) if r.get("pid") == pid]

    # ---------- 裁决记录的 md 审计节点（供其他来源审计） ----------

    AUDIT_ROLE = "tool-output"   # 审计记录默认不进正排（不稀释召回）
    AUDIT_TAG = "review-record"

    @staticmethod
# 生效条件：从 rec 取 pid/round/decision/status/redteam_verdict/issues/verify_hash/reason/actor/t 十键（缺键回落 None）做 sort_keys 紧凑 JSON 序列化后返回 sha1 hexdigest；
    def _record_hash(rec):
        """裁决记录指纹：外部审计方按同规则重算即可验证未被篡改。"""
        keys = ("pid", "round", "decision", "status", "redteam_verdict",
                "issues", "verify_hash", "reason", "actor", "t")
        payload = {k: rec.get(k) for k in keys}
        norm = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), default=str)
        return hashlib.sha1(norm.encode("utf-8")).hexdigest()

    @staticmethod
# 生效条件：对任意 pid 取其 '_' 分段末段、round_no 经 int() 转换后拼成 f"rev_{末段}_r{轮次}"；
    def _audit_node_id(pid: str, round_no) -> str:
        return f"rev_{pid.split('_')[-1]}_r{int(round_no)}"

# 生效条件：当 rec 提供 record_node_id/record_hash/pid/round/decision/status/redteam_verdict 等键时（缺键会 KeyError），构造审核裁决 body，并调用 self.add 以 layer="self"、override=True、role=AUDIT_ROLE、sensitivity=DEFAULT_SENSITIVITY（issue #522：审计件保护级由件类型固定，不随裁决者 clearance 漂移）等写入，返回 nid；
    def _write_review_record(self, rec, reviewers=None):
        """把一轮裁决写成 md 记忆节点（**structural 层**）——外部来源可读、可复核。

        2026-10-18 改（方案 A）：此前硬编码 layer="self"，后果实测为——
        self 层 780 条中 769 条（98.6%）是这类裁决审计记录，真正的自我锚点只剩 11 条。
        而 self 层属层保护（layer∈{self,anchor} ⇒ is_protected 恒真），于是 769 条
        sensitivity=secret 的裁决日志被"不可遗忘"永久占用自我层，任何按 layer=self
        做的自我认知分析都会被淹没。

        审计痕迹的语义是「结构事件」而非「扮演依据」，故改落 structural。
        存量 769 条不迁移（带 record_hash 与加密正文、可能被引用，另行裁定）。
        """
        nid = rec["record_node_id"]
        rh = rec["record_hash"]
        body = (
            f"# 功能名：审核裁决记录 {rec['pid']} 第 {rec['round']} 轮\n"
            f"# 生效条件：提案 {rec['pid']} 第 {rec['round']} 轮裁决发生时\n"
            f"# 子功能：记录 decision/status/红队裁决/判据指纹，供外部来源复核\n"
            f"# 执行：读 hippocampus/decisions.jsonl 中同 pid+round 记录，"
            f"按 _record_hash 规则重算并比对 record_hash\n"
            f"# 验证方式：data（重算哈希比对；不一致即视为记录被篡改）\n"
            f"# 不适用条件：提案不存在时；本轮无裁决记录时\n\n"
            f"- 提案：{rec['pid']}（目标节点 {rec.get('target_id') or '-'}）\n"
            f"- 轮次：{rec['round']}　裁决：{rec['decision']}"
            f"　状态：{rec['status']}\n"
            f"- 红队：{rec['redteam_verdict']}"
            f"　问题数：{len(rec.get('issues') or [])}\n"
            f"- 判据指纹：{rec.get('verify_hash') or '-'}\n"
            f"- 记录指纹：{rh}\n"
            f"- 裁决人：{rec.get('actor')}　时间："
            f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(rec['t']))}\n"
        )
        # issue #522：审计件的保护级由**件类型**决定，不随写入者权限漂移——
        # 本方法 docstring 承诺「外部来源可读、可复核」；若取裁决者 clearance
        # （private/secret），审计件会落成密文 + 会话绑定，复核 API 对非裁决者
        # 直接 node_not_found，恰好在该最需要外部复核的场景失效。显式声明
        # DEFAULT_SENSITIVITY（仍照走 _check_sensitivity_landing 的「声明↔落盘」
        # 闸）；不交给 _write_sensitivity 继承，否则存量 private 审计件重写时
        # 会继续 private、问题原地保留。
        extra = {"sensitivity": DEFAULT_SENSITIVITY}
        # 2026-10-18（重放，此前被 11a15098 的 merge 覆盖）：layer 由 self 改
        # structural —— self 层属层保护（is_protected 恒真），实测 self 层 780 条里
        # 769 条是这类裁决审计记录（98.6%），把真正的自我锚点挤到只剩 11 条。
        # 审计痕迹的语义是「结构事件」，不属「扮演依据」。
        # 同时打 audit_trace 标签——它是 self_surface 过滤的判据单点。
        # issue #708（2026-10-28）：裁决审计节点写 structural 层，而 structural 属 2 档
        # （需 reflect + verify）。此前这里**不传 reviewers** ⇒ enforce 档下审计节点被
        # 同一个闸挡住（jsonl 还在、可复核的 md 节点没了）。
        # 修法（报告人建议 3）：把**本次裁决已经取得的** reviewed_by 一并带进写入——
        # 它本来就是「本次裁决的复核单元」，不是凭空自证。
        self.add(nid, body, layer="contextual", override=True, role=self.AUDIT_ROLE,
                 reviewed_by=reviewers,
                 tags=["audit", "audit_trace", self.AUDIT_TAG, "用途:跑审计",
                       "项目:" + str(rec.get("project") or "未登记"),
                       f"pid:{rec['pid']}",
                       f"round:{rec['round']}"],
                 importance=0.2, verification_basis="data",
                 pid=rec["pid"], round=rec["round"], decision=rec["decision"],
                 status=rec["status"],
                 redteam_verdict=rec["redteam_verdict"],
                 verify_hash=rec.get("verify_hash"), record_hash=rh,
                 issues_count=len(rec.get("issues") or []),
                 audit_source="hippocampus/decisions.jsonl", **extra)
        return nid

# 生效条件：当 pid/item/decision/status/reason/round_no/rt_verdict/issues/vhash/result 传入时，构造 rec 并写 record_hash，把 result 中 ok/node_id/error/state 保留（result.mutation 为 dict 时另落 rec["mutation"]＝变更单执行时点载荷，proposal 链无此键、rec 形状逐位不变）；在 strict 锁内追加 decisions_log；随后尝试写 md 审核记录，成功补 record_node_id/record_hash，异常则补 record_error 并 audit review_record_failed；最后 audit review_decide 并返回 result；
    def _record_decision(self, pid, item, decision, status, reason, round_no,
                         rt_verdict, issues, vhash, result, reviewers=None,
                         review_audit=None):
        """落盘一轮裁决：jsonl（权威）+ md 审计节点（可复核、供外部审计）。"""
        t = time.time()
        _auth_actor = self._authenticated_actor() or self.actor
        rec = {"t": t, "pid": pid, "decision": decision, "status": status,
               "round": round_no, "redteam_verdict": rt_verdict or "absent",
               "issues": issues, "verify_hash": vhash, "reason": reason,
               "actor": _auth_actor, "target_id": item.get("id"),
               "record_node_id": self._audit_node_id(pid, round_no)}
        rec["record_hash"] = self._record_hash(rec)
        rec["result"] = {k: v for k, v in result.items()
                         if k in ("ok", "node_id", "error", "state")}
        if isinstance(review_audit, dict):
            if review_audit.get("decided_by_claimed"):
                rec["decided_by_claimed"] = review_audit["decided_by_claimed"]
            if review_audit.get("claimed_reviewed_by"):
                rec["claimed_reviewed_by"] = review_audit["claimed_reviewed_by"]
            if review_audit.get("verified_reviewers"):
                rec["verified_reviewers"] = review_audit["verified_reviewers"]
        # 三档自治③（设计 §四）：变更单的**执行时点载荷**（含前像/影响面/
        # 回滚命令）随裁决记录落盘——回滚 CLI 的读取源（rec["mutation"]）。
        # proposal 链 result 无 mutation 键 ⇒ rec 形状逐位不变；record_hash
        # 只算固定十键（_record_hash），不受本键影响。
        _mut = result.get("mutation")
        if isinstance(_mut, dict):
            rec["mutation"] = _mut
        # 裁决记录不能丢：strict 锁内追加（并发裁决不交错；
        # 丢一条裁决会让提案回 pending → 重复落盘，比让裁决者等一下代价大）
        with FileLock(self.decisions_log, strict=True):
            # issue #426-C：紧邻注释自称「裁决记录不能丢」，修前却不读返回值 ⇒ 现走 strict。
            append_jsonl(self.decisions_log, rec, strict=True)
        # md 审计节点写失败不影响裁决（jsonl 仍是权威来源）
        try:
            self._write_review_record(rec, reviewers=reviewers)
            result["record_node_id"] = rec["record_node_id"]
            result["record_hash"] = rec["record_hash"]
        except Exception as exc:  # noqa: BLE001
            result["record_error"] = f"{type(exc).__name__}: {exc}"
            self._audit("review_record_failed", item.get("id", ""), pid=pid,
                        round=round_no, error=type(exc).__name__)
        self._audit("review_decide", item.get("id", ""), pid=pid,
                    decision=decision, status=status, round=round_no,
                    redteam=rt_verdict or "absent", issue_count=len(issues),
                    record_node=rec["record_node_id"])
        return result

# 生效条件：当 pid、phash、decision 传入且 phash 非空时，在 strict 锁内对 inbox_log 中同 phash、非自身、且 _pid_status 尚无记录的纯 pending 兄弟提案写入 rejected 裁决，返回 closed 列表；phash 为空返回 []；
    def _cascade_dedup(self, pid: str, phash: str, decision: str):
        """主提案终态裁决后，同 payload_hash 的其余纯 pending 提案自动出清。

        兄弟提案多为超时重试的重复入队产物（存量账本里已有实例）：主提案已
        裁决后，兄弟再走一遍裁决只会重复落盘/重复入库。只在 decisions 锁内
        「查兄弟最新状态 → 未有任何裁决记录才出清」，与并发裁决互斥，不会
        覆盖兄弟自己的 accept。needs_reapproval 的兄弟有独立红队轮次历史，
        不动（留人工处置）。级联裁决的权威源同为本文件（jsonl），
        不写 md 审计节点（可能批量，self 层只留 jsonl + audit 簿记）。
        """
        if not phash:
            return []
        closed = []
        with FileLock(self.decisions_log, strict=True):
            st = self._pid_status()
            # issue #35：走全记录增量缓存（稳态零解析）——原与 review_decide
            # 开头的找 pid 扫描重复全量读同一 inbox（2 遍/调用）。
            for r in self._inbox_records():
                bpid = r.get("pid")
                if not bpid or bpid == pid or bpid in st:
                    continue     # 自己 / 已有裁决记录（含 needs_reapproval）跳过
                rh = r.get("payload_hash") or _sig(r.get("content") or "")
                if rh != phash:
                    continue
                rec = {"t": time.time(), "pid": bpid, "decision": "reject",
                       "status": "rejected", "round": 1,
                       "redteam_verdict": "absent", "issues": [],
                       "verify_hash": r.get("verify_hash") or "",
                       "reason": f"cascade_dedup: 同内容提案已由 {pid} "
                                 f"{decision}（自动出清重复入队，无需再裁决）",
                       "actor": self.actor, "target_id": r.get("id"),
                       "record_node_id": self._audit_node_id(bpid, 1)}
                rec["record_hash"] = self._record_hash(rec)
                # issue #426-C：级联出清同属裁决面——第三个静默点一并收口（strict）。
                append_jsonl(self.decisions_log, rec, strict=True)
                closed.append(bpid)
        for b in closed:
            self._audit("review_cascade", b, cascade_of=pid, decision=decision)
        return closed

# 生效条件：遍历 self.index["nodes"]；仅取 layer=="self" 且 tags 含 AUDIT_TAG 的节点，pid 为真值时再要求 tags 含 f"pid:{pid}"；按 (created_at, id) 升序返回不含正文的条目；
    def review_records(self, pid: str = None):
        """列出裁决记录节点（**按 AUDIT_TAG 识别**），供外部来源审计。

        2026-10-18：判据从「layer == self」改为「带 AUDIT_TAG」——审计件的**语义**
        是「结构事件」，其层位是承载细节。此前写面已把审计记录移到 structural 层
        （self 层 769/780 是这类记录，把真自我锚点挤到 11 条），若这里仍钉 self，
        写面与读面就会各说一套（实测：review_records 命中 0 条、三条复核面守卫转红）。
        标签是**单一真源**：写面与读面共用同一个 `AUDIT_TAG`。
        """
        out = []
        for nid, e in list(self.index["nodes"].items()):
            tags = e.get("tags") or []
            if self.AUDIT_TAG not in tags:
                continue
            if pid and f"pid:{pid}" not in tags:
                continue
            out.append({"id": nid, "path": e.get("path"), "tags": tags,
                        "created_at": e.get("created_at")})
        out.sort(key=lambda r: (r.get("created_at") or 0, r["id"]))
        return out

# 生效条件：当 node_id 传入时，若 self.get(node_id) 无节点返回 ok False error node_not_found；否则从 frontmatter 取 pid/round，在 decisions_log 找 pid 且 int(round or 0) 匹配的记录；找不到返回 source_record_missing；找到则用 _record_hash(src) 与 frontmatter.record_hash 比较，返回 ok=bool(expected) and actual==expected 及明细；
    def verify_review_record(self, node_id: str):
        """复核一条裁决记录节点：重算 record_hash 与 decisions.jsonl 比对。

        外部来源只需读 md 节点 + decisions.jsonl 即可独立完成复核，
        不依赖本系统运行：不一致 → 记录被改写。
        """
        node = self.get(node_id)
        if not node:
            return {"ok": False, "error": "node_not_found"}
        fm = node.get("frontmatter") or {}
        pid, rnd = fm.get("pid"), fm.get("round")
        # issue #35：走全记录增量缓存后内存线性扫（稳态零解析）——原每次
        # 全量逐行 json.loads 整份 decisions 只为找一条 pid+round。
        src = next((r for r in self._decisions_records()
                    if r.get("pid") == pid
                    and int(r.get("round") or 0) == int(rnd or 0)), None)
        if not src:
            return {"ok": False, "error": "source_record_missing",
                    "pid": pid, "round": rnd}
        actual = self._record_hash(src)
        expected = fm.get("record_hash")
        return {"ok": bool(expected) and actual == expected,
                "node_id": node_id, "pid": pid, "round": rnd,
                "expected": expected, "actual": actual,
                "decision": src.get("decision"), "status": src.get("status"),
                "verify_hash": src.get("verify_hash"),
                "source": "hippocampus/decisions.jsonl"}

# 生效条件：item 为 kind=mutation 的队列记录时先经 rollback.preimage 在**执行时点**留前像（目标在位时拍快照 + 采影响面 + 生成回滚命令；目标缺失返回 None 走既有错误路径；拍摄失败抛 PreimageError 被专捕成 preimage_unavailable 错误体），再按载荷 extra.mutation 分派——B：primitive 为 "converge_into" 走 writelimit.converge_into、否则走 forgetting.reinforce（两者都以 rec.actor 为动作发起者、载荷 meta 的 session/override 复现原槽）；C：目标经 forgetting.prior_node 判定——目标已不存在即返回 {"ok": False, "error": "target_missing", ...}（fail-closed，不重建节点、不记 accepted），存在才 self.add(目标, 后像, layer=rec.layer, sensitivity=rec.sensitivity, override, **载荷 meta) 覆写落盘；D：self.forget(目标, override) 软删；动作类不在 {B,C,D} 或原语返回失败（ok 为 False / None / target_missing）时返回 {"ok": False, "error": "mutation_execute_failed"/"mutation_action_unknown", ...} 且**不改动任何节点**；成功返回 {"ok": True, "mutation": <执行时点载荷：原载荷 + kind/executed + before/impact/rollback>, "node_id": ...}；
    def _mutation_execute(self, item, reason: str = "", override: bool = False):
        """变更单 accept 的执行桥：**显式越过确认判定**，直调对应动作的底层原语。

        为什么这样就是「越过」（而不是绕过闸门）：三档自治的确认判定只长在
        **热路径入口**（写链 `writepipe._gate_autonomy`、遗忘合并闸
        `_autonomy_gate_merge`、工具面 `forget_gated`）；本桥调的是
        `MdCG.add` / `forgetting.reinforce` / `writelimit.converge_into` /
        `MdCGOS.forget`——即**库层原语**，它们历来不含档位判定（设计 §三 硬约束
        「直调库层不接线，保持库层语义不变」）。故「已确认」这件事由调用点
        （本桥）保证，不靠传一个 `already_confirmed=True` 之类的旗标穿透各层
        （旗标会变成可被伪造的旁路）。

        保护闸不绕：`add`/`reinforce`/`converge_into` 内部的
        `protect.guard_write|guard_overwrite` 与 `forget` 的 `guard_forget`
        仍是落盘必经之路——受保护节点在确认后依然被拦（拦下即返回失败、
        裁决不落盘、提案保持 pending）。

        失败语义（如实）：动作未发生 ⇒ 返回 ok=False 且**不记裁决**；调用方
        （`review_decide`）据此提前返回，提案维持 pending 可见。

        补强（2026-10-02，复核观察 3）：**C 改写的目标在 accept 时已消失**此前
        走 `self.add` 的 upsert——静默把「改写」落地成「新增同 id 节点」并记
        accepted（单子声称 C、盘面却是 A，前像被清空且无失败信号）。现与 B/D
        同口径：目标不存在 ⇒ `{"ok": False, "error": "target_missing"}`，
        **不重建节点**、不记裁决、提案保持 pending。判据复用存在性单点
        `forgetting.prior_node`（与出单时的 C/A 判定同一单点）。

    批次③（2026-10-02，设计 §四）——**执行时点三字段补全**：动作落盘**之前**
        经 `rollback.preimage()` 拍前像（`protect.snapshot_preimage`，写
        `_protected_history` 同面）+ 采影响面（边/索引条目/聚合行）+ 生成回滚
        命令；成功返回的 `mutation` 是**补全后的执行时点载荷**
        （`autonomy_modes.mutation_executed`），由 `_record_decision` 随裁决
        落进 decisions.jsonl 的 `rec["mutation"]`（回滚 CLI 的读取源）。
        前像**必须**是执行时点（不是提议时点）：从提议到 accept 之间目标可能
        被第三方改动，回滚只撤销本变更本身（设计 §四 明文）。拍摄失败
        （目标在位而快照未落）⇒ `preimage_unavailable` fail-closed，不执行
        ——「一切破坏性动作先留前像」（设计 §六 义务）。
        """
        from . import autonomy_modes as _am
        from . import rollback as _rb
        try:
            slot = (item.get("extra") or {}).get(_am.MUTATION_SLOT) or {}
        except AttributeError:
            slot = {}
        act = str(slot.get("action") or "").strip().upper()
        tgt = slot.get("target") or item.get("id")
        after = slot.get("after")
        if after is None:
            after = item.get("content") or ""
        meta = dict(slot.get("meta") or {})
        meta.pop("reviewed_by", None)
        actor = item.get("actor") or getattr(self, "actor", None)
        session = meta.pop("session", None)
        _ovr = bool(meta.pop("override", False)) or bool(override)
        layer = item.get("layer") or "knowledge"
        sens = item.get("sensitivity")
        pre = None
        try:
            # ---- 执行时点补全（三档自治③ · 设计 §四）----
            # 前像（执行时点快照引用）+ 影响面 + 回滚命令——在**动作落盘之前**：
            # 从提议到 accept 之间目标可能被第三方改动，前像必须反映「执行前
            # 一刻」的盘面，回滚才只撤销本变更本身。目标不存在时返回 None
            # （动作不会发生，走既有 target_missing/not_found 错误路径）；
            # 目标在位而拍摄失败 ⇒ PreimageError ⇒ 下方专捕 fail-closed。
            pre = _rb.preimage(self, act, tgt, pid=item.get("pid"),
                               reason="变更单执行时点前像（%s→%s，pid=%s）"
                                      % (act, tgt, item.get("pid") or "?"))
            if act == _am.B_MERGE:
                # issue #348-B：B 合并原语的读改写（get → aggregate → 覆写）必须整段
                # 在跨进程锁内（fsutil.merge_rmw_lock 单点），否则并发合并同一目标时
                # 后写者用旧正文整份覆盖前者刚追加的聚合行。
                if str(slot.get("primitive") or "") == "converge_into":
                    with merge_rmw_lock(self):
                        res = writelimit.converge_into(self, tgt, after,
                                                       override=_ovr,
                                                       actor=actor,
                                                       session=session,
                                                       sensitivity=sens)
                else:
                    # #148（2026-10-12）：reinforce 落盘前的降密级 fail-closed 已就绪
                    # （forgetting.py:552-558），此处必须把 incoming 密级接上，否则
                    # 该路径拿不到 sensitivity ⇒ 判据失效、MERGE 降密级仍会落盘。
                    # #417（2026-10-16）**落点更正**：本处（票据链 accept → B_MERGE）
                    # **不记** merge_source_ids —— ① 本路径没有未结清的两段式意图
                    # （`_gate_gated` 在 verdict=CONFIRM 时已把意图 commit 成 aborted），
                    # 恢复期不会走到本笔，记了也无用；② 本函数里没有「来源 id」可用
                    # （`item["id"]` 是**目标**票据 id，记它＝记「目标把内容并入了自己」，
                    # **静默错**——A09 票据链③就是钉这一条的）。真正的 gated-MERGE
                    # 落点在 `remember_gated`（见其 reinforce 调用处的 src_id 槽）。
                    with merge_rmw_lock(self):
                        res = forgetting.reinforce(self, tgt, override=_ovr,
                                                   actor=actor, content=after,
                                                   session=session,
                                                   sensitivity=sens)
                node_id = tgt
            elif act == _am.C_REWRITE:
                # 补强（2026-10-02，复核观察 3）：C 的**目标节点在 accept 执行时
                # 已不存在** ⇒ fail-closed，**不得**静默 `self.add` upsert 成
                # 新增。旧形态：目标出单后被删除，重放把「改写」落成「同名新
                # 节点」并记 accepted——变更单声称执行了 C 改写，盘面却凭空多出
                # 一个节点（前像被清空，且无任何失败信号）。
                # 判据复用**存在性单点** `forgetting.prior_node`（与出单时的
                # C/A 判定同一单点），错误名与 B/D 原语同口径
                # （`writelimit.converge_into` 的 {"ok": False,
                # "error": "target_missing"}）。
                if forgetting.prior_node(self, tgt) is None:
                    return {"ok": False, "error": "target_missing",
                            "kind": _am.KIND_MUTATION, "action": act,
                            "target": tgt,
                            "detail": "变更单 C 改写：目标节点在 accept 执行时"
                                      "已不存在（出单后被删除/移走）——"
                                      "fail-closed 未执行任何动作、未重建节点。",
                            "hint": "目标节点 %s 已不存在：C 改写不得静默转成"
                                    "「新增同 id 节点」。请核对目标是否已被删除"
                                    "（trash/ 可 restore）后重新提议——裁决"
                                    "**未落盘**，提案保持 pending。" % tgt}
                node_id = self.add(tgt, after, layer=layer, sensitivity=sens,
                                   override=_ovr, **meta)
                res = {"ok": True, "node_id": node_id}
            elif act == _am.D_DELETE:
                res = self.forget(tgt, reason=reason or slot.get("reason") or "",
                                  override=_ovr)
                node_id = tgt
            else:
                return {"ok": False, "error": "mutation_action_unknown",
                        "kind": _am.KIND_MUTATION, "action": act or None,
                        "detail": "变更单载荷的动作类缺失或不在 %s——fail-closed"
                                  "未执行任何动作、提案保持 pending。"
                                  % "/".join(_am.ACTION_CLASSES)}
        except _rb.PreimageError as exc:
            # 执行时点前像未落盘（目标在位而快照失败）——「一切破坏性动作先留
            # 前像」（设计 §四/§六），fail-closed 不执行：动作**未发生** ⇒
            # 如实返回失败，不落裁决、提案保持 pending。
            return {"ok": False, "error": "preimage_unavailable",
                    "kind": _am.KIND_MUTATION, "action": act, "target": tgt,
                    "detail": str(exc),
                    "hint": "变更单未执行：执行时点前像未落盘（设计 §四：一切"
                            "破坏性动作先留前像）——裁决**未落盘**，提案保持 "
                            "pending；排查 _protected_history 目录可写性后"
                            "重新裁决。"}
        except Exception as exc:            # noqa: BLE001
            # 保护闸（ProtectionError/AccessDenied）、冲突闸（ConsistencyError）、
            # 路径闸（ValueError）等一律走这里：动作**未发生** ⇒ 如实返回失败，
            # 不落裁决、提案保持 pending（把异常原样抛给 CLI 会让裁决进程崩在
            # 「已执行一半」的歧义态上，且提案去向不可见）。
            return {"ok": False, "error": "mutation_execute_failed",
                    "kind": _am.KIND_MUTATION, "action": act, "target": tgt,
                    "detail": "%s: %s" % (type(exc).__name__, exc),
                    "hint": "变更单未执行：目标节点 %s 的动作被既有闸门拦下或原语"
                            "失败——裁决**未落盘**，提案保持 pending；"
                            "受保护节点/冲突需先按既有通道处置（override 或"
                            "修文）后重新裁决。" % tgt}
        if not isinstance(res, dict) or res.get("ok") is False:
            return {"ok": False, "error": "mutation_execute_failed",
                    "kind": _am.KIND_MUTATION, "action": act, "target": tgt,
                    "detail": res,
                    "hint": "变更单未执行：目标节点 %s 的动作原语未成功"
                            "（受保护/目标缺失/同 id 冲突等）——裁决**未落盘**，"
                            "提案保持 pending，修好后可重新裁决。" % tgt}
        # 执行时点载荷（**唯一补全点**，autonomy_modes.mutation_executed）：
        # 原载荷（动作类/目标/后像/理由/primitive/meta）+ kind/executed +
        # before/impact/rollback/after_hash——_record_decision 随裁决落
        # decisions.jsonl 的 rec["mutation"]（回滚 CLI 据此读回前像与动作类）。
        # after_hash（#352-A，2026-10-15）：**执行落盘之后**的盘面指纹，前像
        # 快照拍不到它（前像采在动作之前）。回滚入口据它判「执行之后目标是否
        # 又被写过」——不等的回滚会用执行时点前像整体覆写，把执行之后的写入
        # （另一张合并单追加的聚合行、删除后同 id 的重建、新加的 immutable
        # 标记）一并抹掉（设计 §四：回滚只撤销本变更本身）。取指纹失败按
        # None 计（缺键 ⇒ 回滚退化为 decisions.jsonl 次序判据），不把读面
        # 异常升级成执行失败——载荷补全失败不得反过来阻断已成功的动作。
        try:
            _after_hash = _rb.node_fingerprint(self.get(tgt))
        except Exception:                  # noqa: BLE001
            _after_hash = None
        mpay = _am.mutation_executed(
            slot, before=(pre or {}).get("before"),
            impact=(pre or {}).get("impact"),
            rollback=(pre or {}).get("rollback"),
            after_hash=_after_hash)
        return {"ok": True, "node_id": node_id, "mutation": mpay}

# 生效条件：优先取 self.principal.actor（非空去空白），缺失时回落 self.actor；两者皆空返回 ""。
    def _authenticated_actor(self) -> str:
        p = getattr(self, "principal", None)
        who = getattr(p, "actor", None) if p is not None else None
        if not str(who or "").strip():
            who = getattr(self, "actor", None) or ""
        return str(who or "").strip()

# 生效条件：untrusted_review 为真（如 MCP 入参）或 self.principal.auth_mode 不属 direct/local-cli/test 时返回 True（要求凭据/签章校验复核单元）；裸 MdCGOS 或本地直调返回 False。
    def _review_requires_proof(self, untrusted_review: bool = False) -> bool:
        if untrusted_review:
            return True
        p = getattr(self, "principal", None)
        if p is None:
            return False
        mode = str(getattr(p, "auth_mode", "") or "").strip().lower()
        return mode not in ("direct", "local-cli", "test")

# 生效条件：将 reviewed_by 逐项校验并产出 (_VerifiedReviewers, audit_dict)；trusted=False 时忽略裸字符串与未签名字典，仅采信 tokens.verify_token 验签通过且非提案者/写入者的 reflect/verify 令牌及非 NullSigner 绑定 pid/node_id 的有效签章，并禁止同一主体冒充多单元；trusted=True 时兼容内部直调的单元名声明（但不将裸声明记入 proof）。
    def _verify_reviewers(self, item, reviewed_by, *, trusted: bool = False,
                          node_id: str = ""):
        if isinstance(reviewed_by, _VerifiedReviewers):
            return reviewed_by, {"verified": [], "unverified": [], "unknown": []}
        if reviewed_by is None:
            return _VerifiedReviewers(), {"verified": [], "unverified": [], "unknown": []}
        if isinstance(reviewed_by, (str, bytes, dict)):
            entries = [reviewed_by]
        else:
            try:
                entries = list(reviewed_by)
            except TypeError:
                entries = [reviewed_by]

        forbidden_actors = []
        if isinstance(item, dict):
            for k in ("proposer", "compiled_by", "actor"):
                v = item.get(k)
                if v:
                    forbidden_actors.append(v)
        writer_actor = MdCGOS._authenticated_actor(self)
        if writer_actor:
            forbidden_actors.append(writer_actor)
        expected_pid = (str(item.get("pid") or "").strip()
                        if isinstance(item, dict) else "")
        expected_nid = str(
            node_id or (item.get("id") if isinstance(item, dict) else "") or ""
        ).strip()
        expected_tenant = getattr(getattr(self, "principal", None), "tenant", None)

        units = []
        proof_map = {}
        seen_actors = {}
        verified_audit = []
        unverified_audit = []
        unknown = []

        for raw in entries:
            # 1. 令牌凭据：{"token": "mdcg1...", ...}
            if isinstance(raw, dict) and str(raw.get("token") or "").strip():
                tok = str(raw.get("token")).strip()
                claimed = _norm_review_unit(
                    raw.get("unit") or raw.get("role") or raw.get("name") or "")
                try:
                    from . import tokens as _tk
                    rp = _tk.verify_token(tok, tenant=expected_tenant)
                except Exception as exc:  # noqa: BLE001
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "reason": f"token_invalid:{type(exc).__name__}",
                    })
                    continue
                role_unit = _tk.normalize_role(getattr(rp, "role", ""))
                if role_unit not in ("reflect", "verify"):
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "actor": getattr(rp, "actor", ""),
                        "role": getattr(rp, "role", ""),
                        "reason": "role_not_reviewer_unit",
                    })
                    continue
                if claimed and claimed != role_unit:
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "actor": getattr(rp, "actor", ""),
                        "role": getattr(rp, "role", ""),
                        "reason": "claimed_unit_role_mismatch",
                    })
                    continue
                rp_actor = str(getattr(rp, "actor", "") or "").strip()
                if not rp_actor or any(_same_review_actor(fa, rp_actor) for fa in forbidden_actors):
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "actor": rp_actor, "unit": role_unit,
                        "reason": "proposer_self_attest_forbidden",
                    })
                    continue
                na = _norm_review_actor(rp_actor)
                if na in seen_actors and seen_actors[na] != role_unit:
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "actor": rp_actor, "unit": role_unit,
                        "reason": "duplicate_reviewer_actor",
                    })
                    continue
                seen_actors[na] = role_unit
                if role_unit not in units:
                    units.append(role_unit)
                proof_entry = {
                    "unit": role_unit, "actor": rp_actor, "via": "token",
                    "token_id": getattr(rp, "token_id", None),
                }
                proof_map[role_unit] = dict(proof_entry)
                verified_audit.append(proof_entry)
                continue

            # 2. 签章凭据：{"unit": ..., "actor": ..., "sig": "hmac1..."}
            if isinstance(raw, dict) and str(raw.get("sig") or "").strip():
                sig = str(raw.get("sig")).strip()
                u = _norm_review_unit(
                    raw.get("unit") or raw.get("role") or raw.get("name") or "")
                actor_s = str(raw.get("actor") or "").strip()
                if u not in ("reflect", "verify", "human"):
                    if u:
                        unknown.append(u)
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "reason": "unknown_review_unit",
                    })
                    continue
                if not actor_s or any(_same_review_actor(fa, actor_s) for fa in forbidden_actors):
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "actor": actor_s, "unit": u,
                        "reason": "proposer_self_attest_forbidden",
                    })
                    continue
                raw_pid = str(raw.get("pid") or "").strip()
                raw_nid = str(raw.get("node_id") or "").strip()
                if expected_pid:
                    if raw_pid and raw_pid != expected_pid:
                        unverified_audit.append({
                            "claim": _sanitize_review_claim(raw),
                            "reason": "pid_mismatch",
                        })
                        continue
                    if raw_nid and expected_nid and raw_nid != expected_nid:
                        unverified_audit.append({
                            "claim": _sanitize_review_claim(raw),
                            "reason": "node_id_mismatch",
                        })
                        continue
                    v_pid, v_nid = expected_pid, raw_nid
                else:
                    if not expected_nid or (raw_nid and raw_nid != expected_nid) or raw_pid:
                        unverified_audit.append({
                            "claim": _sanitize_review_claim(raw),
                            "reason": "node_id_mismatch",
                        })
                        continue
                    v_pid, v_nid = "", expected_nid
                try:
                    from . import signer as _sg
                    s = _sg.get_signer()
                    if getattr(s, "name", "") == "null" or isinstance(s, _sg.NullSigner):
                        raise ValueError("null_signer_disallowed")
                    payload = _review_attest_payload(v_pid, u, actor_s, v_nid)
                    ok_sig = bool(s.verify(payload, sig, ctx={"action": "review_attest"}))
                except Exception as exc:  # noqa: BLE001
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "actor": actor_s, "unit": u,
                        "reason": f"sig_error:{type(exc).__name__}",
                    })
                    continue
                if not ok_sig:
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "actor": actor_s, "unit": u,
                        "reason": "sig_invalid",
                    })
                    continue
                na = _norm_review_actor(actor_s)
                if na in seen_actors and seen_actors[na] != u:
                    unverified_audit.append({
                        "claim": _sanitize_review_claim(raw),
                        "actor": actor_s, "unit": u,
                        "reason": "duplicate_reviewer_actor",
                    })
                    continue
                seen_actors[na] = u
                if u not in units:
                    units.append(u)
                proof_entry = {
                    "unit": u, "actor": actor_s, "via": "sig",
                    "signer": getattr(s, "name", "unknown"),
                }
                if v_pid:
                    proof_entry["pid"] = v_pid
                if v_nid:
                    proof_entry["node_id"] = v_nid
                proof_map[u] = dict(proof_entry)
                verified_audit.append(proof_entry)
                continue

            # 3. 裸字符串/未签名字典：非受信任面一律仅作审计记录，不参与权限判定；
            #    受信任面仅允许记入单元名以兼容直调双审，绝不写入 proof_map。
            if isinstance(raw, dict):
                name = raw.get("unit") or raw.get("role") or raw.get("name") or ""
            else:
                name = raw
            unit = _norm_review_unit(name)
            if not trusted:
                unverified_audit.append({
                    "claim": _sanitize_review_claim(raw),
                    "unit": unit or None,
                    "reason": "unverified_self_attestation",
                })
                continue
            if not unit:
                continue
            if unit not in ("reflect", "verify", "human"):
                unknown.append(unit)
                continue
            if unit not in units:
                units.append(unit)
            verified_audit.append({"unit": unit, "via": "direct"})

        return _VerifiedReviewers(units, proof=proof_map, target=expected_nid), {
            "verified": verified_audit,
            "unverified": unverified_audit,
            "unknown": unknown,
        }

# 生效条件：item 为 inbox 记录、decision 属 DECISION_ACTIONS；裁决者身份固定取已鉴权 self.principal.actor / self.actor（忽略入参 decided_by，仅作审计记录），缺失或命中提案者（经 _same_review_actor 归一）即返回 self_review_forbidden；MCP/令牌面下 reviewed_by 须经凭据/签章校验，返回 {"ok":True,"reviewed_units":[...],"decided_by":...} 或 {"ok":False,"error":...}（dual_check_required / self_review_forbidden / unknown_review_unit）。
    def _dual_review_verdict(self, item, decision, decided_by=None,
                             reviewed_by=None, *,
                             _untrusted_review: bool = False,
                             _preverified=None):
        """裁决前双单元复核判定（反思单元 + 验证单元；**裁决者不得自证**）。

        归一口径见 `_norm_review_unit`（reflect/verify/human 三类）。两条判据：
          1. 裁决者身份必须取已鉴权的 `self.principal.actor` / `self.actor`
             （调用方传入的 `decided_by` 降级为审计声明，绝不覆盖身份），经
             `_same_review_actor` 归一后不得与提案者相同（与 ccg 的 E041 同源）；
          2. `reviewed_by` 必须**同时**含 reflect 与 verify（同一类重复不算——
             两个反思单元仍然没有验证，正是「同侧互证」的盲区）；MCP / 令牌面下
             未签名的裸字符串声明仅作审计记录、不授予复核资格。

        只在 `MDCG_REVIEW_DUAL_CHECK=1` 时被调用；关闭时本方法不参与任何路径。
        """
        who = MdCGOS._authenticated_actor(self)
        proposers = [item.get("proposer"), item.get("compiled_by"), item.get("actor")]
        claimed_by = str(decided_by).strip() if decided_by is not None else ""
        if not who:
            return {"ok": False, "error": "self_review_forbidden",
                    "pid": item.get("pid"), "decided_by": "",
                    "decided_by_claimed": (claimed_by or None),
                    "detail": "缺少已鉴权裁决者身份（self.actor 为空），禁止以入参 decided_by 自证"}
        if any(_same_review_actor(p, who) for p in proposers if p):
            return {"ok": False, "error": "self_review_forbidden",
                    "pid": item.get("pid"), "decided_by": who,
                    "decided_by_claimed": (claimed_by or None),
                    "detail": "裁决者不得是提案者本人（同侧互证不构成复核）"}

        if _preverified is not None:
            vr, audit_info = _preverified
        else:
            needs_proof = MdCGOS._review_requires_proof(self, _untrusted_review)
            vr, audit_info = MdCGOS._verify_reviewers(
                self, item, reviewed_by, trusted=not needs_proof)
        have = set(vr)
        unknown = sorted(set(audit_info.get("unknown") or ()))
        unverified = list(audit_info.get("unverified") or ())

        missing = [u for u in ("reflect", "verify") if u not in have]
        if missing:
            detail = ("裁决须经反思单元与验证单元复核（2026-10-27 裁定）："
                      "缺 %s。请带上 reviewed_by 重试，例如 "
                      "reviewed_by=[\"反思单元\", \"验证单元\"]。"
                      % "/".join(missing))
            if unverified:
                detail += "（未签名的 reviewed_by 声明仅作审计记录，不参与权限判定）"
            out = {"ok": False, "error": "dual_check_required",
                   "pid": item.get("pid"), "decision": decision,
                   "missing": missing, "reviewed_units": sorted(have),
                   "detail": detail}
            if unverified:
                out["unverified_reviewed_by"] = unverified
            return out
        if unknown:
            return {"ok": False, "error": "unknown_review_unit",
                    "pid": item.get("pid"), "unknown": unknown,
                    "detail": "复核单元只认 reflect/verify/human（含中文同义）"}
        out = {"ok": True, "reviewed_units": sorted(have), "decided_by": who}
        if claimed_by and str(claimed_by) != str(who):
            # 只留痕不授权：声明与实名不符时把两者都记下来，供审计追溯（不改判定结果）。
            out["decided_by_claimed"] = claimed_by
            out["identity_mismatch"] = True
        return out

# 生效条件：decision 须为 DECISION_ACTIONS（"accept"/"reject"/"edit"/"merge"/"noop"）之一（否则 raise ValueError），inbox_log 中须有 pid 匹配记录（否则 {'ok': False, 'error': 'pid_not_found'}），且 pid 不在 self._closed_pids() 中（否则 'already_decided'）；edits 为真值且含 "verify"、或 redteam 为真值且含 "verify" 时返回 'verify_readonly'；last_status=="needs_reapproval" 时须 redteam.verdict 归一化为 "pass" 且 round_no>last_round（否则 'reapproval_required' / 'round_not_advanced'）；rt_v=="reject" 或（decision=="reject" 且 rt_issues 非空）时记 needs_reapproval 不落节点；decision=="accept" 且 rt_v 为空且 _redteam_required() 为真时返回 'redteam_required'；其余 accept/edit 按 item（edit 时用 edits.get 覆盖 content/tags/layer）add+flush 落节点，merge 须 merge_into 或 item.extra.merge_into 指向的节点存在（否则 'merge_target_not_found'），且写入前经与 add 同款双闸（N131，2026-09-25：principal 在位先 require_layer_write(目标层, 目标敏感度)——与 MdCGSecure.add 同序同错型；再 protect.guard_write(override=override)——self/anchor 层、immutable 标记，拒绝抛 ProtectionError/AccessDenied 且提案留 pending 不落库）后追加内容并定向索引 upsert（_node_entry 同源条目写入 index/_dirty）+flush，reject 与 noop 只记裁决（status 分别为 "rejected"/"noop"）；kind=mutation 的变更单（三档自治批次②）不走上述分支——accept 经 _mutation_execute 执行对应动作（失败即返回错误、不记裁决、提案保持 pending）、reject 只留痕，其余裁决 fail-closed 返回 mutation_decision_unsupported；最后统一 _record_decision + _cascade_dedup + flush 后返回 result。
    def review_decide(self, pid: str, decision: str, edits: dict = None,
                      merge_into: str = None, reason: str = "",
                      redteam: dict = None, issues=None,
                      override: bool = False,
                      reviewed_by=None, decided_by: str = None,
                      *, _untrusted_review: bool = False):
        """审核裁决：accept / reject / edit / merge / noop。

        accept  → 按 inbox 原样写入
        reject  → 丢弃（只记裁决，不落节点）
        edit    → 用 edits 覆盖 content/tags/layer 后写入
        merge   → 合并进已有节点 merge_into（内容追加 + 不适用条件并集）
        noop    → 已评估、判定**不改变任何现有记忆**：只留痕（decisions.jsonl +
                  审计记录节点）并关闭提案，不落业务节点、不进负记忆

        noop 与 reject 的区别是语义而非路径：reject 是「否掉这条候选」，noop 是
        「评估过了、无需改动」。二者都不写目标节点，故 noop 不可借道绕过 accept
        的写入门控（它根本不写）。此处 noop 是**裁决动作**，与 lifecycle/trust 中
        同名的**状态迁移结果码**分属两层（见模块常量区注释）。

        **变更单**（`kind=mutation`，三档自治批次② · 设计 §四）：本批只定义
        accept/reject——accept = 执行对应动作（B 合并原语 / C 覆写落盘走既有
        add / D 软删走既有 forget），reject = 原样留痕不执行；edit/merge/noop
        对变更单**未定义** ⇒ fail-closed 报错带 hint（不静默当已处理）。
        执行失败 ⇒ **不记裁决**、提案保持 pending（与 merge 的
        `merge_target_not_found` 同款：不落一条「accepted 而动作没做」）。
        存量 `kind` 缺键的提案（= proposal）在本方法里**逐位不变**。

        两条验证纪律（借自任务分级协议的验证端）：
          1. 判据只读：verify 由 propose 声明，裁决阶段传入不同判据 → verify_readonly。
          2. 红队门控 + 再审批：redteam.verdict=reject（或带 issues 的 reject）不落库，
             该 pid 转 needs_reapproval；修复后必须带 round 递增的 pass 再审批。
        """
        if decision not in DECISION_ACTIONS:
            raise ValueError(f"未知裁决：{decision}")
        # issue #35：走全记录增量缓存后内存线性扫（稳态零解析）——原每次
        # 全量逐行 json.loads 整份 inbox 只为找一条 pid。
        item = next((r for r in self._inbox_records()
                     if r.get("pid") == pid), None)
        if not item:
            return {"ok": False, "error": "pid_not_found"}
        if pid in self._closed_pids():
            return {"ok": False, "error": "already_decided"}

        expect = item.get("verify_hash") or ""
        if (edits and "verify" in edits) or (redteam and "verify" in redteam):
            return {"ok": False, "error": "verify_readonly",
                    "expected_hash": expect,
                    "detail": "判据由 propose 声明，裁决阶段不可修改"}

        st = self._pid_status().get(pid) or {}
        last_status, last_round = st.get("status"), int(st.get("round") or 0)
        last_issues = list(st.get("issues") or [])
        rt = dict(redteam or {})
        rt_v = str(rt.get("verdict") or "").strip().lower()
        rt_v = rt_v if rt_v in ("pass", "reject") else ""
        rt_issues = [str(x) for x in (issues or rt.get("issues") or [])
                     if str(x).strip()]
        round_no = int(rt.get("round") or (last_round + 1))

        # 再审批义务：上一轮被红队打回 → 必须 pass 且轮次严格递增
        if last_status == "needs_reapproval":
            if rt_v != "pass":
                return {"ok": False, "error": "reapproval_required",
                        "last_round": last_round, "last_issues": last_issues,
                        "detail": "上一轮被红队打回，修复后必须带 "
                                  "redteam.verdict=pass 再审批"}
            if round_no <= last_round:
                return {"ok": False, "error": "round_not_advanced",
                        "last_round": last_round,
                        "detail": "再审批轮次必须严格递增"}
        # 红队打回：本轮不落库，转待再审批
        if rt_v == "reject" or (decision == "reject" and rt_issues):
            return self._record_decision(
                pid, item, "reject", "needs_reapproval", reason, round_no,
                rt_v or "reject", rt_issues or ["红队打回"], expect,
                {"ok": True, "state": "needs_reapproval", "round": round_no,
                 "issues": rt_issues or ["红队打回"]})
        # 硬门控（可选）：accept 必须带红队 pass
        if decision == "accept" and not rt_v and _redteam_required():
            return {"ok": False, "error": "redteam_required",
                    "detail": "MDCG_REDTEAM_REQUIRED=1：accept 必须带红队 pass"}

        # issue #1009 第 5 项（统一三源口径：proof ∪ ledger ∪ grant）：
        # 剥离未信任 MCP/令牌面的裸字符串与未签名字典，仅保留经凭据/签章验签通过的复核单元；
        # 原始 decided_by / reviewed_by 仅脱敏留作审计元数据，绝不覆盖 self.actor，也不进 grant。
        _raw_reviewed_by = reviewed_by
        _needs_proof = self._review_requires_proof(_untrusted_review)
        _verified_rev, _rev_audit = self._verify_reviewers(
            item, reviewed_by, trusted=not _needs_proof)
        _rev_meta = {}
        if decided_by is not None and str(decided_by).strip():
            _rev_meta["decided_by_claimed"] = str(decided_by).strip()
        if _raw_reviewed_by is not None:
            if isinstance(_raw_reviewed_by, (str, bytes, dict)):
                _raw_list = [_raw_reviewed_by]
            else:
                try:
                    _raw_list = list(_raw_reviewed_by)
                except TypeError:
                    _raw_list = [_raw_reviewed_by]
            if _raw_list:
                _rev_meta["claimed_reviewed_by"] = [
                    _sanitize_review_claim(x) for x in _raw_list]
        if _rev_audit.get("verified"):
            _rev_meta["verified_reviewers"] = list(_rev_audit["verified"])
        if not _rev_meta:
            _rev_meta = None

        # Issue #1113：受保护 contextual→knowledge 升层若显式 override，
        # override 只跳过可回滚的写保护，不能把「一个验签 token」变成真实升层复核。
        # 该组合须有非 token proof、既有可核验 review ledger 或受信 grant；
        # 否则即使 dual-check 缺省关闭，也拒绝 token-only promotion。
        _old_node = self.get(item.get("id")) if isinstance(item, dict) else None
        _old_fm = (_old_node or {}).get("frontmatter") or {}
        _target_layer = str(item.get("layer") or "knowledge").strip().lower() if isinstance(item, dict) else "knowledge"
        _old_layer = str(_old_fm.get("layer") or "").strip().lower()
        try:
            _old_importance = float(_old_fm.get("importance", 0) or 0)
        except (TypeError, ValueError):
            _old_importance = 0.0
        _protected_promotion = bool(override and _old_layer == "contextual"
                                    and _target_layer == "knowledge"
                                    and _old_importance >= 0.7)
        if _protected_promotion:
            _token_units = {u for u, meta in (_verified_rev.proof or {}).items()
                            if isinstance(meta, dict) and meta.get("via") == "token"}
            if _token_units:
                _ledger_or_non_token = False
                try:
                    from . import review_evidence as _re_promote
                    _claims = [u for u in _verified_rev if u in ("reflect", "verify")]
                    _raw_grant = getattr(self, "_review_grant", None)
                    _ev = _re_promote.verify_claims(
                        _claims, ledger_path=self.decisions_log,
                        actor=self._authenticated_actor(), node_id=item.get("id"),
                        grant=_raw_grant, proof={})
                    _ledger_or_non_token = bool(_ev.get("accepted"))
                except Exception:
                    _ledger_or_non_token = False
                if not _ledger_or_non_token:
                    return {"ok": False, "error": "promotion_review_required",
                            "detail": "受保护 contextual→knowledge 升层不能只凭验签 token + override；"
                                      "需要非 token proof、可核验 review ledger 或受信 grant"}

        # 双单元复核闸（可选，MDCG_REVIEW_DUAL_CHECK=1）：**裁决须经反思单元与
        # 验证单元复核**（2026-10-27 使用者裁定）。与上面的红队闸正交——红队是
        # 「打回/再审批」，本闸是「谁复核过」。缺省关，开启后缺任一方即拒。
        if _dual_check_required():
            _chk = self._dual_review_verdict(
                item, decision, decided_by, reviewed_by,
                _untrusted_review=_untrusted_review,
                _preverified=(_verified_rev, _rev_audit))
            if _chk.get("ok") is not True:
                return _chk

        # 下游 add / _finish_decision 仅消费校验后的 _VerifiedReviewers（未传 reviewed_by
        # 时保持 None 由 security.py 读部署 env MDCG_REVIEWERS 兜底；MCP 面剥离后为空
        # _VerifiedReviewers()，绝不授予未验证声明权限）。
        reviewed_by = None if _raw_reviewed_by is None else _verified_rev

        # 代码授权 grant（仅受信任直调路径且含 reflect+verify 时发一张限时、绑目标、
        # 一次性授权给紧随其后的落盘 add()；MCP/令牌面的已验签凭据已直接进 proof，
        # 不给裸声明发 grant；human 永不走 grant，须非 NullSigner 签章凭据）。
        _grant_payload = None
        if not _needs_proof and _verified_rev:
            _grant_units = tuple(
                u for u in _verified_rev if u in ("reflect", "verify"))
            if {"reflect", "verify"} <= set(_grant_units):
                _grant_payload = {"units": _grant_units,
                                  "pid": pid, "target": item.get("id"),
                                  "t": time.time(),
                                  "dual_checked": bool(_dual_check_required())}

        # 三档自治批次②（设计 §四）：**变更单**（kind=mutation）走**独立执行桥**
        # ——在既有前置闸（已判/verify_readonly/再审批/红队门控）之后、既有
        # accept/edit/merge/noop 链之前。proposal（含存量无 kind 条目）一律不
        # 进此支，下面整条链对它逐位不变。
        if autonomy_modes.order_kind(item) == autonomy_modes.KIND_MUTATION:
            # issue #709 连带：变更单桥也要把本次裁决的复核单元带下去（审计节点用它过闸）
            if decision == DECISION_ACCEPT and _grant_payload is not None:
                self._review_grant = _grant_payload
            try:
                return self._decide_mutation(pid, item, decision, reason, override,
                                            round_no, rt_v, rt_issues, expect,
                                            review_audit=_rev_meta,
                                            reviewers=reviewed_by)
            finally:
                self._review_grant = None

        result = {"pid": pid, "decision": decision, "round": round_no,
                  "redteam": rt_v or "absent"}
        if decision == DECISION_NOOP:
            # 已评估、判定不改变任何现有记忆：不落业务节点、不进负记忆，唯一产物
            # 是下面 _record_decision 写的留痕（jsonl + 审计记录节点）。放在最前，
            # 免得将来有人往 accept/edit 分支加副作用时把它卷进去。
            result["ok"] = True
        elif decision == "reject":
            result["ok"] = True
        elif decision in ("accept", "edit"):
            # issue50-c F1 对口（2026-10-01，本分支**零行为改动**）：accept 早就是
            # 「队列记录 → 节点 fm」的映射通道（`rec.tags` / `rec.condition_space`
            # / `**extra`，下方 :2553/:2573）。`remember_gated` 的 DEFER 出口把调用方
            # 声明的 meta 随入队一并落进这三槽之后，DEFER→accept 与直接 ACCEPT 的
            # 节点 fm 即等价——映射不需要新增第二套实现，本分支职责与判据不变。
            content = item["content"]
            tags = list(item.get("tags") or [])
            layer = item.get("layer") or "knowledge"
            if decision == "edit" and edits:
                content = edits.get("content", content)
                tags = list(edits.get("tags", tags))
                layer = edits.get("layer", layer)
            extra = dict(item.get("extra") or {})
            extra.pop("reviewed_by", None)
            # issue #1107：BLINDSPOT 入队的是普通提案，不经过 mutation 执行桥。
            # 提案 extra 里的 override 不能替代裁决者本次显式授权；否则普通
            # proposal 的 accept 无法把 contextual→knowledge 的受保护迁移传到 add。
            extra.pop("override", None)
            # issue #186（C 兜底）：以提案记录**顶层** rec["sensitivity"] 兜底
            # （extra 有则用 extra，没有则回落顶层）——即使将来某个入队点漏把密级
            # 放进 extra，accept 也不会把已记录在提案顶层的密级丢掉（顶层 sensitivity
            # 由 propose 恒落，见 rec["sensitivity"]）。
            if extra.get("sensitivity") is None and item.get("sensitivity"):
                extra["sensitivity"] = item["sensitivity"]
            # session **不是**声明透传要素，而是**归因维**（同 writer / reviewer）：
            # 2026-10-07 三态裁定——accept 落盘的会话归属一律取**裁决者**面
            # （显式 --session > 环境 MDCG_SESSION > unattributed），**不得**被提案里
            # 写入者的会话覆盖。故此处主动丢弃 extra 里的 session（提案侧写入者的
            # 会话仍完整保留在 inbox 记录的 rec["session"] 上，可追溯），让 add 的
            # _eff_session 走裁决者单点。issue #186 修复一度把 session 与 sensitivity
            # 同等当作「声明透传要素」回落顶层，导致 review_cli 的 --session 失效
            # （md_cg/test_review_cli_attribution.py ①④⑤⑥ 转红）——两者语义不同，
            # 不可同法处置。
            # 取值序（2026-10-07 三态裁定的完整落地，本仓两条既有判据的交集）：
            #   ① 裁决者的**有效会话**（_attribution_session_of：env / 显式 --session /
            #      库层显式构造）非 unattributed ⇒ 用它（md_cg/test_review_cli_attribution ①④⑤）；
            # session **不做任何兜底**：extra["session"] 就是提案侧**显式声明**的
            # 会话（_proposal_extras 的 a.get("session")；未声明则该键值为 None、
            # 在 _proposal_extras 里被过滤掉、不落键）。三条既有判据的交集唯此一解：
            #   · 声明了 ⇒ 经 **extra 透传落盘（test_session_attribution_consistency
            #     B10：rec.session == fm.session == add 审计）；
            #   · 未声明 ⇒ extra 无此键，落盘走 add 的归因单点（裁决者面：env /
            #     显式 --session / unattributed）——这正是 review_cli ①④⑤⑥ 的判据；
            #   · **不得**用 inbox 记录顶层 rec["session"] 兜底：那是**写入者**面
            #     （principal 显式构造），兜底会让「裁决者两者皆缺省」时冒出写入者的
            #     会话（review_cli ⑥ 必须落 unattributed）。
            if item.get("verify"):
                extra["verify"] = item["verify"]
                extra["verify_hash"] = expect
            # 归因保留（P1，2026-09-26，DSH 端在役实测：5 个裁决节点 writer 全被
            # designer-cli 覆盖、会话 id 各自随机）：提案记录的 actor 是 propose
            # 时库端快照的原始写入者身份（见 propose rec 的 "actor"/"session" 字段，
            # 非裁决期客户端输入，不可伪造面）。accept/edit 落盘若不显式带上，
            # _attribution 的 setdefault 会把 writer 缺省成裁决者——原始写入者
            # 就此不可追溯。writer 保留原值（提案 extra 里已带 writer 的存量提案
            # 不覆盖，向后兼容）；裁决者身份不丢失，改记 reviewer 字段。
            if item.get("actor"):
                extra.setdefault("writer", item["actor"])
                extra.setdefault("reviewer", self._authenticated_actor() or self.actor)
            # --- issue #165：加密级正文按**提案原始写入者**封装 ---------------
            # 裁决者（如 review_cli 的 designer-cli）与提案者不同时，若按裁决者的
            # DEK + AAD 封装，frontmatter 的 writer 仍写着提案者、密文却只有裁决者
            # 能解 —— 提案者从此 get / recall 静默 not_found（下游症状）。取不到
            # 提案者已登记的信封 ⇒ fail-closed：不落盘，提案保持 pending。
            # 非加密级（internal/public）返回 None ⇒ _seal_override=None ⇒ 原路径，
            # 既有行为逐位不变。
            _seal_as = None
            _psi = getattr(self, "_proposer_seal_identity", None)
            if _psi is not None:
                try:
                    _seal_as = _psi(
                        item.get("actor"),
                        extra.get("sensitivity") or item.get("sensitivity"))
                except crypto.LockedError as e:
                    return {"ok": False, "error": "proposer_key_unavailable",
                            "pid": pid, "writer": item.get("actor"),
                            "detail": str(e)[:200],
                            "hint": "加密级提案须按原写入者身份封装，但取不到"
                                    "其数据密钥；未落盘，提案保持 pending。可由"
                                    "原写入者身份裁决。"}
            self._seal_override = ((item["id"],) + _seal_as) if _seal_as else None
            self._review_grant = _grant_payload
            try:
                # issue #709 连带发现（2026-10-28）：accept 落业务节点时，把**本次裁决已取得的**
                # reviewed_by 一并带入。此前只在审计节点传了、这里没传 ⇒ enforce 下裁决本身
                # 能过 dual_check，落盘却被同一个闸拒（「批了但写不进去」）。
                # 层白名单与密级检查照常；dual_check 仍在 accept 之前，复核不被削弱。
                nid = self.add(item["id"], content, layer=layer, tags=tags,
                               condition_space=item.get("condition_space"),
                               reviewed_by=reviewed_by, override=override, **extra)
            finally:
                self._seal_override = None
                self._review_grant = None
            # 索引增量收尾（2026-09-16 取证）：add 只把条目放进本进程内存 _dirty，
            # 未达 autoflush(64) 阈值时进程退出即永久丢失——裁决进程（review_cli /
            # MCP op=review）通常只写 1~2 条，不 flush 则「节点在盘上但索引无条目」，
            # 其他进程与重载后的长驻进程都检索不到，只能靠某次全量 rebuild 偶然救回。
            # merge 分支同样直写节点文件，其收尾已改为同款定向 upsert+flush
            # （issue #34，见 else 分支注释）。
            self.flush()
            result.update(ok=True, node_id=nid)
        else:  # merge
            # issue #348-B（2026-10-17 U06）：本分支也是「读目标 → 拼接正文 → 整份
            # 覆写」的读改写（B.4 点名的 :3073/:3081 落点），此前与 reinforce/
            # converge_into 同病、全程无跨进程锁：两个裁决进程同时 merge 到同一目标
            # 时，后写者用自己读到的旧正文整份覆盖前者刚并入的提案正文。锁与另两个
            # 落点共用同一把（merge_rmw_lock 按根一把），整段（含 flush）在锁内。
            with merge_rmw_lock(self):
                target = merge_into or (item.get("extra") or {}).get("merge_into")
                tgt = self.get(target) if target else None
                if not tgt:
                    return {"ok": False, "error": "merge_target_not_found"}
                # 写保护（N131，2026-09-25）：merge = 对目标节点的一次**覆写**
                # （_write_node 追加正文），与 accept/edit 的 add 落点同受写保护——
                # 此前直写绕过双闸，orchestr forbidden「anchor/self/goals/knowledge
                # 层」被打穿。与 add 同序同错型：principal 层写闸在先（对照
                # MdCGSecure.add），引擎级 guard_write 在后（对照基类 add :1311）；
                # 闸必须在 _record_decision 之前抛出——审计节点写入本就在其
                # try/except 内，闸放那里会被吞成 record_error 形同虚设。
                _p = getattr(self, "principal", None)
                _e = (self.index.get("nodes") or {}).get(target) or {}
                if _p is not None and hasattr(_p, "require_layer_write"):
                    _p.require_layer_write(
                        _e.get("layer") or tgt["frontmatter"].get("layer")
                        or tgt["path"].split("/")[0],
                        _e.get("sensitivity") or DEFAULT_SENSITIVITY)
                protect.guard_write(self, target, override=override,
                                    actor=getattr(self, "actor", None))
                # issue #359（2026-10-16 DSH 端）：merge 是第四个「incoming 并入
                # target、按 target 档可见」的合并落点——#148/#243 已在另外三处判
                # 「incoming 密级高于 target 即 fail-closed」，此处漏接 ⇒ private
                # 提案正文以明文并入 internal 节点、无令牌访客可读。且本分支默认
                # 裁决者能读到提案，实际无处检查（N201 的可见性过滤只在
                # review_list）⇒ orchestr 凭 pid 也能 merge 后读回。两步都在拼接
                # 之前、_record_decision 之前（闸放后面会被审计 try/except 吞掉）。
                _prop_sens = (item.get("sensitivity")
                              or (item.get("extra") or {}).get("sensitivity")
                              or DEFAULT_SENSITIVITY)
                              # 未记录时按缺省档（internal）：报告建议的 "secret" 会让
                              # 「提案未声明密级」的普通 merge 全部被拒（实测 n131 G1a/G1b
                              # 转 red）——而 #148 的语义是判「incoming 高于 target」，
                              # unknown 视同缺省档即可挡住报告的攻击（private 已被记录）。
                _tgt_sens = (_e.get("sensitivity")
                             or tgt["frontmatter"].get("sensitivity")
                             or DEFAULT_SENSITIVITY)
                if hasattr(self, "_readable") and not self._readable(
                        {"sensitivity": _prop_sens,
                         "session": item.get("session")}):
                    return {"ok": False, "error": "proposal_not_visible",
                            "proposal_sensitivity": _prop_sens}
                if _security.merge_downgrades(_tgt_sens, _prop_sens):
                    return {"ok": False, "error": "merge_downgrade_refused",
                            "target_sensitivity": _tgt_sens,
                            "incoming_sensitivity": _prop_sens}
                fm = dict(tgt["frontmatter"])
                merged_content = (tgt["content"].rstrip() + "\n\n" +
                                  item["content"].strip() + "\n")
                # 不适用条件并集（保序去重）
                neg = list(fm.get("non_applicable_conditions") or [])
                for x in (item.get("extra") or {}).get("non_applicable_conditions") or []:
                    if x not in neg:
                        neg.append(x)
                fm["non_applicable_conditions"] = neg
                self._write_node(target, os.path.join(self.root, tgt["path"]),
                                 fm, merged_content)
                # 定向索引 upsert（issue #34）：merge 只改一个目标节点，原
                # rebuild_index 收尾是 _scan_nodes 全库 O(N) 逐文件扫描
                # （1500 池实测 ~97-247ms/次），与 accept/edit 的 add+flush
                # O(1) 增量收尾不对称。改为：单文件条目重算（_node_entry 与
                # _scan_nodes 同源唯一真源——字段集零漂移）+ 内存索引/增量
                # 日志定向写入 + flush。不走 _stage：目标已在索引，_stage 会
                # 虚增 bucket 计数；merge 不改 tags/目录，bucket 不变。
                # _dirty 置数同时推进 readcache 代际（写盘后同实例不陈旧）。
                try:
                    tp = os.path.join(self.root, tgt["path"])
                    with open(tp, encoding="utf-8") as f:
                        fm2, c2 = nodefile.loads(f.read())
                    e2 = self._node_entry(tp, tgt["path"].split("/")[0], fm2, c2)
                    with self._dirty_lock:
                        self.index["nodes"][target] = e2
                        self._dirty[target] = e2
                except OSError:
                    pass    # 单文件重读失败（极罕见）：条目留旧值，下次 rebuild 对账
                self.flush()
                result.update(ok=True, node_id=target)

        return self._finish_decision(pid, item, decision, reason, round_no,
                                     rt_v, rt_issues, expect, result,
                                     review_audit=_rev_meta,
                                     reviewers=reviewed_by)

# 生效条件：result 为已定好的裁决返回体时，按其 pid/item/decision/reason/round_no/rt_v/rt_issues/expect 调 _record_decision（status 映射统一出口：reject→"rejected"、noop→"noop"、其余→"accepted"）落盘 jsonl + 审计节点，再按 item 的 payload_hash（缺失时 _sig(content)）调 _cascade_dedup 级联出清（有 closed 时写 result["cascade_closed"]），最后 flush 并返回 result；
    def _finish_decision(self, pid, item, decision, reason, round_no, rt_v,
                         rt_issues, expect, result, reviewers=None,
                         review_audit=None):
        """裁决**统一收尾**（单点）：proposal 链与变更单执行桥共用同一收尾。

        为何抽出来：三档自治批次② 的变更单走独立执行桥（`_decide_mutation`），
        但「落 decisions.jsonl + 写审计节点 + 级联出清 + flush」这几步必须与原
        路径**同一条实现**——各写一份必然漂移（本仓已两次教训）。
        """
        # status 映射统一出口：reject→"rejected"、noop→"noop"（同为终态，见
        # TERMINAL_DECISION_STATUS）、其余→"accepted"。
        result = self._record_decision(
            pid, item, decision,
            {DECISION_REJECT: "rejected", DECISION_NOOP: DECISION_NOOP}
            .get(decision, "accepted"),
            reason, round_no, rt_v, rt_issues, expect, result,
            reviewers=reviewers, review_audit=review_audit)
        # 级联出清：主提案已终态，同内容兄弟提案（重复入队产物）自动关闭
        casc = self._cascade_dedup(
            pid, item.get("payload_hash") or _sig(item.get("content") or ""),
            decision)
        if casc:
            result["cascade_closed"] = casc
        # 裁决链路统一收尾（2026-09-16 取证）：上面 accept/edit 分支的 flush 只覆盖
        # 目标节点，而 `_record_decision → _write_review_record → add` 在这里又写了一个
        # **审计记录节点**（self 层），reject 路径更是**只**写它——两者同样停留在内存
        # `_dirty` 中。不在此收尾则「审计记录在盘上但索引无条目」，复核方与其它进程都
        # 检索不到（与目标节点同因，只是漏点不同）。flush 幂等（`_dirty` 空即返回）。
        self.flush()
        return result

# 生效条件：item 为 kind=mutation 的队列记录——decision 为 accept 时经 _mutation_execute 执行对应动作（返回 ok=False 时**原样返回该错误**、不落裁决、提案保持 pending），为 reject 时只置 ok=True 留痕；decision 非此二者时返回 {"ok": False, "error": "mutation_decision_unsupported", ...} 带 hint（fail-closed，不落裁决）；通过者交 _finish_decision 收尾后返回其结果；
    def _decide_mutation(self, pid, item, decision, reason, override, round_no,
                         rt_v, rt_issues, expect, reviewers=None,
                         review_audit=None):
        """变更单的裁决分派（三档自治批次② · 设计 §四）：accept 执行 / reject 留痕。

        本批只定义 accept/reject 两态；其余裁决（edit/merge/noop）**fail-closed
        报错带 hint**，不静默当作已处理——否则一条被 noop 的变更单会伪装成
        「评估过、无需改动」，而实际动作从未发生过（设计 §三 硬约束③ 的同精神：
        没发生的事不许汇报成发生了）。
        """
        if decision not in (DECISION_ACCEPT, DECISION_REJECT):
            return {"ok": False, "error": "mutation_decision_unsupported",
                    "kind": autonomy_modes.KIND_MUTATION,
                    "decision": decision,
                    "hint": "变更单（kind=mutation）本批只定义 accept/reject："
                            "accept=执行对应动作（B reinforce/converge、"
                            "C 覆写落盘、D 软删），reject=原样留痕不执行；"
                            "edit/merge/noop 对变更单未定义——fail-closed "
                            "未处理，提案保持 pending（未静默关闭）。"}
        result = {"pid": pid, "decision": decision, "round": round_no,
                  "redteam": rt_v or "absent"}
        if decision == DECISION_ACCEPT:
            mres = self._mutation_execute(item, reason=reason, override=override)
            if not mres.get("ok"):
                # 执行失败 = 动作未发生：**不落裁决**（提案保持 pending，与 merge
                # 分支的 merge_target_not_found 同款——落一条 accepted 而动作没做，
                # 就是「汇报不实」）。
                return mres
            result.update(mres)
        else:
            result["ok"] = True
        return self._finish_decision(pid, item, decision, reason, round_no,
                                     rt_v, rt_issues, expect, result,
                                     reviewers=reviewers,
                                     review_audit=review_audit)

# 生效条件：无输入形参；调用即返回 list(read_jsonl(self.decisions_log))，记录内容取决于 decisions_log 可读结果；
    def decisions(self):
        return list(read_jsonl(self.decisions_log))

    # ================= 5. tombstone + 恢复时删除检查 =================

# 生效条件：当 node_id 传入且索引中存在该节点时，先经 protect.guard_forget(override=override) 保护检查，随后尝试把源路径 os.replace 到 trash_dir/{node_id}.md；OSError 返回 ok False error 字符串；成功则写 deletions_log、_unstage、缓存失效、audit，并返回 ok True/id/tombstone；索引无此节点返回 not_found；
    def _forget_qualify(self, node_id: str, override: bool = False):
        """删除的**既有资格前置闸**（单点）：索引代际感知 → not_found → 写保护。

        为什么抽出来：三档自治（设计 §三 硬约束②「判定必须在既有资格闸通过
        之后」）需要在**不重复、不重排、不放宽**这三道既有判据的前提下，先让
        资格闸跑完再问档位。判据只此一份——`forget`（库层原路径）与
        `forget_gated`（工具面档位路径）共用，不各写一份必然漂移。

        返回 (entry, None) 表示资格通过（entry = 索引条目）；(None, err) 表示
        资格未过（err 即既有 forget 的返回体；保护闸抛出的异常照旧外抛，不在
        此吞掉——调用方看到的语义与改动前逐位一致）。
        """
        # N195（2026-09-28）：删除面与写面同源，先做索引代际感知。此前直读
        # 本进程内存索引——他进程刚写入的 anchor/self 节点在本进程索引中
        # 不存在 → 直接走 not_found 静默返回（既不删、也不拦），保护闸与
        # 删除可见性双双失效。签名未变时只有一次 stat（微秒级）。
        self._maybe_reload_index()
        e = self.index["nodes"].get(node_id)
        if not e:
            return None, {"ok": False, "error": "not_found"}
        protect.guard_forget(self, node_id, override=override, actor=self.actor)
        return e, None

    def forget(self, node_id: str, reason: str = "", override: bool = False):
        """软删除：节点文件移入 trash/，写入删除清单（payload-free）。

        写保护：受保护节点（self/anchor 层、protected 标记、importance≥0.7）
        不可遗忘——需显式 override=True，且旧版本先快照、动作全程留痕。

        **库层语义不变**（三档自治批次②边界）：本方法不读档位、不出变更单——
        档位判定在工具面 `forget_gated`（MCP `cg(op=forget)` / `mdcg_forget`），
        脚本通道（`scripts/dsh_log_index.py` 等直调本方法）现状逐位不变。
        """
        e, err = self._forget_qualify(node_id, override=override)
        if err is not None:
            return err
        return self._forget_apply(node_id, e, reason)

# 生效条件：e 为 _forget_qualify 通过后的索引条目时执行既有软删体（os.replace 进 trash_dir、写 deletions_log、_unstage、缓存失效、audit）；publish 抛 OSError 时返回 {"ok": False, "error": 异常字符串}；成功返回 {"ok": True, "id", "tombstone"}；
    def _forget_apply(self, node_id: str, e: dict, reason: str = ""):
        """软删**执行体**（单点）：与改动前的 `forget` 体逐位一致。"""
        src = os.path.join(self.root, e["path"])
        fm, content = self._read(e)
        h = _sig(content or "", 16)
        dst = os.path.join(self.trash_dir, f"{node_id}.md")
        try:
            publish(src, dst)
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        append_jsonl(self.deletions_log, {"t": time.time(), "id": node_id,
                                          "hash": h, "reason": reason,
                                          "actor": self.actor,
                                          "trash": os.path.relpath(dst, self.root)
                                                   .replace("\\", "/")})
        # issue143-FIX(item3)：软删也进遗忘审计——forget 是唯一不可逆动作，此前
        # 只写 _deletions.jsonl，_forgetting.jsonl 零增长（docstring 承诺「一切裁决
        # 都写进 _forgetting.jsonl」未兑现）。新增第五态 verdict="FORGET"，summary()
        # 的 by_verdict 为任意键计数，无需改动；既有行形状不变。
        forgetting.log(self, {"t": time.time(), "node_id": node_id,
                              "layer": e.get("layer"),
                              "verdict": "FORGET", "reason": reason,
                              "actor": self.actor, "tombstone": h,
                              "ledger": "_deletions.jsonl"})
        # 摘索引必须**落盘**（写删除记录）：只 pop 内存会让条目在下次启动
        # 重放 _index_log 时复活成幽灵条目（索引有条目、文件已进 trash/）。
        self._unstage(node_id)
        subgraph.invalidate_cache(self)
        chain.invalidate_cache(self)
        self._audit("forget", node_id, reason=reason, payload_hash=h)
        return {"ok": True, "id": node_id, "tombstone": h}

# 生效条件：先跑既有资格前置闸 _forget_qualify（未过即原样返回其 err，含 not_found 与 protect.guard_forget 抛出）；资格通过后以 autonomy_modes.decide(D_DELETE) 判定——ALLOW 走 _forget_apply 软删并返回其原返回体；FORBID 返回 ok=False/moved_to="autonomy_forbidden" 终态；CONFIRM 经 autonomy_modes.propose_mutation 出变更单（目标 node_id、后像为空、复现参数 override 入载荷）并返回 ok=True/committed=False/deleted=False/moved_to="review_queue" 的终态（**不软删**）；
    def forget_gated(self, node_id: str, reason: str = "", override: bool = False):
        """软删的**档位路径**（三档自治批次② · 设计 §三 D 删除）：MCP 工具面专用。

        位置（硬约束②「纯加严」）：`protect.guard_forget` 等既有资格判据跑完
        之后才问档位——档位**不参与**资格判定、也**不放宽**任何判据：受保护
        节点在这里照旧被 `ProtectionError` 拦下（不是先出单再拦）。

        边界（如实）：脚本通道直调 `MdCGOS.forget`（库层原路径）**不接**本档位
        ——本批只覆盖 MCP 工具面两个落点（`cg(op=forget)` / `mdcg_forget`）。
        """
        e, err = self._forget_qualify(node_id, override=override)
        if err is not None:
            return err
        dec = autonomy_modes.decide(autonomy_modes.D_DELETE)
        if dec["decision"] == autonomy_modes.ALLOW:
            return self._forget_apply(node_id, e, reason)
        aut = {"mode": dec["mode"], "action": dec["action"],
               "action_name": dec["action_name"], "decision": dec["decision"]}
        if dec["decision"] == autonomy_modes.FORBID:
            # 协议 gate_short_circuit：WRITE_TRIO + moved_to + verdict + hint
            # （此前缺 committed 与 verdict——同族缺口，本批补齐；本路径无校验裁决故 None）
            return {"ok": False, "id": node_id, "committed": False, "deleted": False,
                    "moved_to": "autonomy_forbidden", "verdict": None,
                    "error": "autonomy_forbid",
                    "autonomy": aut, "hint": dec["hint"]}
        pay = autonomy_modes.mutation_payload(
            autonomy_modes.D_DELETE, node_id, after="",
            reason=reason or "删除（MCP forget 工具面）", primitive="forget",
            meta={"override": bool(override)})
        # 删除账本条数作为 generation：首次删除为 0；恢复后再次删除至少为 1，
        # 不会与已经裁决的旧删除单复用幂等键。
        generation = sum(1 for row in read_jsonl(self.deletions_log)
                         if row.get("id") == node_id)
        pr = autonomy_modes.propose_mutation(
            self, autonomy_modes.D_DELETE, node_id, payload=pay,
            layer=e.get("layer") or "knowledge",
            sensitivity=e.get("sensitivity"), info=True,
            dedup_generation=generation)
        # 协议 gate_short_circuit：补 verdict 键（无校验裁决 ⇒ None，与写链面同口径）
        # issue #426-A：入队回执透出 dedup 归因（同键既有单时不再只回 pid）。
        return autonomy_modes.apply_dedup(
            {"ok": True, "id": node_id, "committed": False, "deleted": False,
             "moved_to": "review_queue", "verdict": None,
             "pid": pr["pid"], "mutation": pay,
             "autonomy": aut,
             "hint": "%s 本次未删除（节点原样在位）：变更单已入审核队列"
                     "（pid=%s，目标 %s）。" % (dec["hint"], pr["pid"], node_id)}, pr)

# 生效条件：无输入形参；调用即返回 list(read_jsonl(self.deletions_log))，记录内容取决于 deletions_log 可读结果；
    def deletions(self):
        return list(read_jsonl(self.deletions_log))

# 生效条件：当 node_id 传入时，返回 deletions_log 中是否存在 r.get("id")==node_id 的布尔值；
    def is_tombstoned(self, node_id: str):
        return any(r.get("id") == node_id for r in read_jsonl(self.deletions_log))

# 生效条件：node_id 非法（不经 _restore_id_ok）返回 invalid_id（先拦后读，不触文件系统）；deletions_log 中存在该 id 且 force=False 返回 tombstoned 拒绝；trash_dir/{node_id}.md 不存在返回 not_in_trash；【#426-E】同 id 已有在位节点且 overwrite_live=False 返回 live_node_exists（不覆写），overwrite_live=True 时先 protect.snapshot 留副本再覆写；文件含坏字节（非 UTF-8）无法解析时返回 error=corrupt 且 trash 源原样保留（不删不移）；可打开则读取并以 add(override=True) + trash frontmatter 元数据全量透传（显式形参逐项传，其余键经 **extra 回写；lifecycle_state 仅在 active→该态合法迁移时透传）恢复、移除 trash 源、audit，返回 ok True/id/forced=bool(force)；
    def restore(self, node_id: str, force: bool = False,
                overwrite_live: bool = False):
        """恢复：若在删除清单中且未 force → 拒绝（恢复时删除检查）。

        overwrite_live（issue #426-E，2026-10-17 U05c）：同 id 已有**在位节点**时，
        恢复会用回收站旧版整份覆写它（trash/`_protected_history`/各 jsonl 都没有现行版）。
        故默认（False）拒绝并给 `live_node_exists`；显式传 True 才覆写，且覆写前
        `protect.snapshot` 给在位版本留副本。**不复用 force**：force 的既有语义是
        「忽略前置条件」，不是「允许覆写同 id 在位节点」——复用会让既有调用方
        的 force=True 静默改变行为（属「显式声明静默失效」的反面：静默新增语义）。
        """
        # issue #172（P1，路径穿越）：入口**先拦后读**——node_id 非法即返回，
        # **不触碰文件系统**（不读 deletions_log、不 os.path.exists、不 open）。
        # 合法 id 行为不变；判据单点见模块级 _restore_id_ok（与 add 的 P0-1 白名单同源）。
        if not _restore_id_ok(node_id):
            return {"ok": False, "error": "invalid_id"}
        tomb = [r for r in read_jsonl(self.deletions_log) if r.get("id") == node_id]
        if tomb and not force:
            return {"ok": False, "error": "tombstoned",
                    "reason": tomb[-1].get("reason", ""), "t": tomb[-1].get("t")}
        src = os.path.join(self.trash_dir, f"{node_id}.md")
        if not os.path.exists(src):
            return {"ok": False, "error": "not_in_trash"}
        try:
            with open(src, encoding="utf-8") as f:
                fm, content = nodefile.loads(f.read())
        except UnicodeDecodeError:
            # trash 源损坏：返回结构化失败，源文件原样保留（不删不移）
            return {"ok": False, "error": "corrupt",
                    "reason": "trash 文件非 UTF-8（损坏），恢复中止；"
                              "源文件原样保留"}
        layer = fm.get("layer", "knowledge")
        # 恢复 = 原样放回：add 是**全量重建 fm**，只传个位数字段会把 edges/
        # depends_on/验证态/生命周期/created_at/语义摘要/证据计数等元数据永久
        # 抹掉（下方 os.remove 删 trash 源后不可再恢复）。故 add 显式形参对应
        # 的键逐项透传；其余键（created_at/evidence_*/protected/temporal/
        # derived_relation…）经 **extra 回写（fm.update 通道覆盖默认值）。
        # _skip 必须覆盖 add 全部显式形参名——**extra 撞形参名直接 TypeError。
        _skip = ("id", "layer", "tags", "condition_space", "importance",
                 "confidence", "verification_basis", "edges",
                 "non_applicable_conditions", "derived_from", "relation",
                 "semantic", "depends_on", "valid_from", "valid_until",
                 "effective_from", "effective_until", "believed_at",
                 "verification_state", "override", "consistency",
                 "on_conflict", "state", "sensitivity", "derived_relation",
                 "content", "node_id")
        _extra = {k: v for k, v in fm.items()
                  if k not in _skip and v not in (None, "", [], {})}
        # 生命周期状态走迁移裁决：restore 时节点已摘索引、按新节点（active）
        # 起判，active→archived 跳级会被拒——不可迁移时不透传（落 active），
        # 不让罕见 corner case 阻断恢复主流程。
        from . import lifecycle as _lc
        from . import provenance as _prov
        _ls = fm.get(_lc.STATE_FIELD)
        if _ls and _lc.can_transition("active", _ls):
            _extra[_lc.STATE_FIELD] = _ls
        # 验证态同样按新节点（unverified）起判：非法值透传会被 require_transition
        # 直接拒掉，过滤为 None（落 unverified）保证恢复不被脏数据卡死。
        _vs = fm.get("verification_state")
        # issue #426-E：同 id 在位节点判据（闸放在 add 之前——拒绝时零副作用：
        # 不写盘、不动 trash、不改索引）。N196 同口径：闸前先探活重载一次，
        # 「本进程索引陈旧」与「真无在位节点」两态才可区分（一次 stat 级开销）。
        self._maybe_reload_index()
        _live = node_id in (self.index.get("nodes") or {})
        if _live and not overwrite_live:
            return {"ok": False, "error": "live_node_exists", "id": node_id,
                    "hint": "同 id 已有在位节点；恢复会整份覆写它。确认后传 overwrite_live=true，或先 forget 在位版本。"}
        if _live:
            protect.snapshot(self, node_id)      # 覆写前给在位版本留副本
        self.add(node_id, content, layer=layer, tags=fm.get("tags") or [],
                 override=True, sensitivity=fm.get("sensitivity"),
                 condition_space=fm.get("condition_space"),
                 importance=fm.get("importance", 0.5),
                 confidence=fm.get("confidence", 0.6),
                 verification_basis=fm.get("verification_basis"),
                 edges=fm.get("edges"),
                 non_applicable_conditions=fm.get("non_applicable_conditions"),
                 semantic=fm.get("semantic"),
                 depends_on=fm.get("depends_on"),
                 valid_from=fm.get("valid_from"),
                 valid_until=fm.get("valid_until"),
                 effective_from=fm.get("effective_from"),
                 effective_until=fm.get("effective_until"),
                 believed_at=fm.get("believed_at"),
                 verification_state=(_vs if _vs in trust.STATES else None),
                 derived_from=fm.get("derived_from"),
                 relation=fm.get("derived_relation") or _prov.DEFAULT_RELATION,
                 **_extra)
        os.remove(src)
        self._audit("restore", node_id, forced=bool(force))
        return {"ok": True, "id": node_id, "forced": bool(force)}

    # ================= 会话层（P0 会话三件套：note / recall / compact） =================
    #
    # 定位：hook 缺失时的**库侧替代**。载体侧 hook 负责「何时自动做」，
    # 库侧只保证「一次调用就够用」——把原本由 hook 自动注入的内容打包返回，
    # 从而降低对载体引导机制的依赖（见 docs/灵枢82工具 §五 ③-4「自动注入不对等」）。
    # 诚实边界：本层是「库侧可缓解」，不等于载体侧 hook 已闭合。

    SESSION_TAG = "session"

    @staticmethod
# 生效条件：对任意 session 与 summary（None 分别按空串处理，summary 另去首尾空白）取 sha1 前 12 位拼成 "sess_{sig}"，同 (session, summary) 得同 id；
    def _session_node_id(session, summary):
        """会话要点节点 id：同 (session, summary) → 同 id（幂等覆盖，不新增）。"""
        sig = hashlib.sha1(
            f"{session or ''}|{(summary or '').strip()}".encode("utf-8")
        ).hexdigest()[:12]
        return f"sess_{sig}"

    @staticmethod
# 生效条件：content 中「执行」字段真值时返回其前 500 字符，否则返回首个非空行去空白后前 500 字符，全空或无行时返回空串；
    def _session_digest(content):
        """从会话节点正文取一行摘要（`# 执行：` 优先，否则首个非空行）。"""
        v = _ccg_field(content, "执行")
        if v:
            return v[:500]
        for ln in (content or "").splitlines():
            if ln.strip():
                return ln.strip()[:500]
        return ""

# 生效条件：当 summary 传入且 strip 后非空时，session 按显式入参、_attribution_session_of(self, sensitivity)（写归因三态：env/请求声明→原值；未声明的进程自动随机→unattributed；sens 达 private 档豁免保持随机；纯 MdCGOS 回落 self.session）——该算出值既作 SESSION_TAG 与 session 标签、又经 add(session=session) 转发给写路径（同 sens、同单点、同口径，与 add(sensitivity=sensitivity) 成对），使返回体 session ＝ tags 里的 session ＝ 节点 fm.session ＝ 审计记录 session；日期兜底；conditions 为假值时回落默认条件；返回含 ok/id/session/layer/basis/tokens 的字典；summary 为空则 raise ValueError；
    def session_note(self, summary, session=None, tags=None, layer="contextual",
                     importance=0.6, sensitivity=None, conditions=None,
                     basis="data"):
        """会话要点写入：把一段会话的要点落成可续接的 contextual 节点。

        幂等：同 (session, summary) 重复写入 → 覆盖同一节点，不新增。
        CCG 齐备：生效条件 / 验证方式自动补齐，避免「只可检索、不可判定」。
        """
        summary = (summary or "").strip()
        if not summary:
            raise ValueError("summary 不能为空")
        # 会话身份缺省：显式入参 > 写归因三态会话（env/请求声明→原值；未声明的
        # 进程自动随机→'unattributed'，见 `_attribution_session_of` >
        # 日期兜底。会话只作切片与归因，不参与权限判定。
        # **sens 必须与落盘同传**（2026-10-07，写归因三态）：节点 fm.session 由
        # 下面的 add(sensitivity=sensitivity) 经 `_attribution(kw, sens)` 落定；
        # 此处不传 sens 时绑定档（sensitivity 达 private）会算出 'unattributed'，
        # 而节点 fm.session 是进程随机——返回体 / tags 与 fm.session 分叉，按
        # tag 过滤找不到该节点真实归属。传同一 sensitivity 后三处同一单点取值。
        # **显式 session 必须转发给 add**（2026-10-07，同族补齐）：下行的
        # add(session=session) 使 `_attribution` 的 setdefault 不覆盖该值、
        # `MdCGOS.add` 的 `_sess` 取到它 → 节点 fm.session 落**这个算出值**
        # （显式入参优先）。此前只传 sens 不传 session，显式档下返回体 / tags /
        # 审计均为该显式值而 fm.session 落单点值（未声明档='unattributed'、
        # 声明档=权威值）——同一写入四处口径分叉。转发后四处同值（未声明进程 ＋
        # 显式 session='X' → 全为 'X'）。
        session = ((session or "").strip()
                   or (_attribution_session_of(self, sensitivity) or "").strip()
                   or time.strftime("%Y%m%d"))
        nid = self._session_node_id(session, summary)
        cond = conditions or f"续接会话 {session}、或查询命中该会话要点关键词时"
        content = (
            f"# 功能名：会话要点（{session}）\n"
            f"# 生效条件：{cond}\n"
            f"# 子功能：会话要点记录（可续接 / 可检索）\n"
            f"# 执行：{summary}\n"
            f"# 验证方式：{basis}\n"
            f"# 不适用条件：其它会话的要点；与本次会话无关的查询\n\n"
            f"{summary}\n"
        )
        tg = [self.SESSION_TAG, f"session:{session}"] + list(tags or [])
        self.add(nid, content, layer=layer, tags=tg,
                 importance=float(importance),
                 condition_space={"observation_position": "session"},
                 verification_basis=basis,
                 non_applicable_conditions=["其它会话"],
                 sensitivity=sensitivity, session=session)
        self._audit("session_note", nid, session=session)
        return {"ok": True, "id": nid, "session": session, "layer": layer,
                "basis": basis, "tokens": est_tokens(content)}

# 生效条件：当 session 传入且为真时仅保留 tags 含 f"session:{session}" 的项；恒剔除 lifecycle.is_retired(e) 为真（archived ∪ superseded，#562）的条目（退役不参与默认注入，判据单点在 lifecycle.py）；保留 tags 含 SESSION_TAG 或任一以 "session:" 开头的索引节点，且该索引条目经可见性单点 _readable 判为可见，_read 的 content 为 None 则跳过；按 created_at 降序后返回前 max(1, int(limit or 5)) 条，limit 为假值（含 0/None）按 5 处理；
    def _session_notes(self, session=None, limit=5):
        """按时间倒序取会话要点（索引过滤 + 可见性闸 + 惰性回读摘要）。只读，不写盘。"""
        out = []
        for nid, e in list((self.index.get("nodes") or {}).items()):
            # #562：注入面同样按退役面（archived ∪ superseded）剔除。
            if lifecycle.is_retired(e):
                continue               # 退役剔除（判据单点 lifecycle.is_retired，
                                       # 与 cg 检索面 `_candidates`、stg 面
                                       # `_scan_one` 同一份）：会话续接包是「把节点
                                       # **内容摘要**回给调用方」的注入面，archived
                                       # 不再参与默认注入（与 §5.2 退役纪律同口径）；
                                       # fail-open：缺键/非法值=active 照常。
            tags = list(e.get("tags") or [])
            if self.SESSION_TAG not in tags and not any(
                    str(t).startswith("session:") for t in tags):
                continue
            if session and f"session:{session}" not in tags:
                continue
            # N202（2026-09-28，legacy）：可见性单点接线——本条此前**只**按 tag
            # 过滤就回读正文，而 `content is None` 只在**文件缺失/读失败**时成立
            # （_read 见 mdcg.py:2445-2454）：restricted 档按设计不加密、盘上明文
            # （test_read_scope_b27.py:215），故「身份不可读」永远不会走下面那条
            # continue。于是 restricted 会话要点正文经 session_recall（① 段）与
            # 工具面 `cg(op=session,action=recall)` 明文回给处置链路之外的身份
            # （record/reflect/output/sustain 的 ops_allow 含 session），而同一节点
            # 经 get/search 已被 _readable 正确拒绝——同一库两条出口口径矛盾。
            # 此处接同一个 _readable（判据：clearance × sensitivity ∧ 会话绑定，
            # restricted 走处置链路角色集），与 get/search/list_goals 同源，
            # 两侧口径**必然一致**；fail-closed：不可见即视为不存在。
            # 取用走 `_note_visible`（可选钩子）而非直调 self._readable：单点定义
            # 在子类 MdCGSecure 上，直调会让纯 MdCGOS 实例整段降级（见该函数注）。
            if not _note_visible(self, e):
                continue               # 不可见（密级/会话绑定/处置链路）→ 视为不存在
            fm, content = self._read(e)
            if content is None:
                continue               # 读盘失败（文件缺失/不可解析）→ 视为不存在
            out.append({
                "id": nid, "session": (fm or {}).get("session") or "",
                "created_at": float(e.get("created_at") or 0),
                "layer": e.get("layer"), "tags": tags,
                "summary": self._session_digest(content),
            })
        out.sort(key=lambda n: (-n["created_at"], str(n.get("id") or "")))
        return out[:max(1, int(limit or 5))]

# 生效条件：limit 经 max(1,min(int(limit or 5),50))、budget_tokens 经 max(200,int(budget_tokens or 1200)) 归一后逐段取数（include_state 为真才取 self_state；会话要点段、未解问题段与台账两段（goals/tasks）恒剔除 lifecycle.is_archived 条目——退役不参与默认注入；台账段取全量窗过滤后再截断 `_PACK_ROWS` 条，`tasks.active_total/done_total` 取剔除后的全窗计数；③ recent 段按会话过滤（issue #65）：session 为真值且 str(session).strip() != "*" 时只保留 (r.get("meta") or {}).get("session") == session 的事件（严格相等；缺 meta.session 者丢弃——最坏空窗口），显式 "*" 不过滤（跨会话汇总），falsy 会话（None/""）退回全局窗口；会话要点段的 tags 过滤与台账段的不过滤口径不变），每段异常只把段名追加进 degraded，再由 while 循环按预算交替裁 recent/notes 尾部、任务段最后才裁并置 tasks_truncated。
    def session_recall(self, session=None, limit=5, recent_limit=10,
                       budget_tokens=1200, include_state=True):
        """按需恢复：一次调用返回「可续接的上下文包」（替代 hook 自动注入）。

        内容 = 最近会话要点 + 活跃目标 + **任务台账（进行中 + 近期完成）** + 近期事件
        + 未解问题 (+ 自我状态卡)。纯只读、无副作用；返回体受 budget_tokens 约束
        （超出即裁剪并显式上报）。无 hook 的载体应在会话开始时显式调用本 op 一次。

        任务段（2026-09-16 新增）是「忘记已实现的工程」的直接解药：新会话开机即见
        「还在做的」与「刚做完的」，不必先想到去查。任务属结构层、跨会话稳定，
        故**不按 session 过滤**——工程台账跟着工程走，不跟着会话走。

        **会话口径（issue #65，2026-10-07 修）**：③ recent 段跟会话走——`session`
        为真值且非 `"*"` 时只回 `meta.session` 与本会话**严格相等**的事件（缺
        `meta.session` 者被丢弃：最坏是空窗口，绝不把别的会话的报文塞进本会话
        上下文——宿主把 recent 当用户输入处理，混入即静默污染，且可被压缩检查点
        记入）；显式 `"*"` = 跨会话汇总（与 stg 面 `view_session` 的 `"*"` 同款
        语义）；`session` 为 None/空串（falsy）时退回旧的全局窗口行为。口径分工：
        ① 会话要点段本就按 `session:{sid}` tag 过滤；目标段与任务段是**有意跨
        会话**的工程面（见上段），不在此列。

        **退役口径（本包统一）**：本 op 是**注入面**（内容直接回给调用方/进上下文），
        故四个取数段（notes / goals / tasks［active/done 两清单］/ unresolved；合计
        五个清单）一律剔除
        `lifecycle_state=archived`（判据单点 `lifecycle.is_archived`）——「退役不参与
        默认注入」。`recent` 段是**事件窗口**（非节点）、`self_state` 是只读快照卡，
        两者不含节点条目，不涉及退役。**管理查询面不受限**：`cg(op=goal, action=list)`
        与 `cg(op=task, action=list)` 直读台账、archived 期间照常可达（两处不冲突：
        同一份台账，注入面剔除、管理面直读）。
        """
        limit = max(1, min(int(limit or 5), 50))
        budget = max(200, int(budget_tokens or 1200))
        pack = {"ok": True, "session": session, "source": "session_recall",
                "notes": [], "goals": [],
                "tasks": {"active": [], "done": [], "active_total": 0,
                          "done_total": 0},
                "recent": [], "unresolved": [],
                "degraded": []}
        # ① 会话要点
        try:
            pack["notes"] = self._session_notes(session=session, limit=limit)
        except Exception:                                  # noqa: BLE001
            pack["degraded"].append("notes")
        # ② 活跃目标（检索定向的默认来源）
        # 退役剔除（判据单点 lifecycle.is_archived，经 `_retired_by_id` 按 id 取）：
        # 续接包是**注入面**，archived 不参与默认注入（同 ① 与 ④）。取数窗取
        # **全量**（limit=None）再过滤再截断——否则窗口内的 archived 被剔后不足额，
        # 本该补位的在役目标补不上（`list_goals` 本就是全表扫，无额外成本）。
        # 管理查询面 `cg(op=goal, action=list)` **不受限**（不经本函数、直读台账）。
        try:
            pack["goals"] = [{"id": g["id"], "goal": g["goal"],
                              "priority": g["priority"]}
                             for g in self.active_goals(limit=None)
                             if not _retired_by_id(self, g.get("id"))
                             ][:_PACK_ROWS]
        except Exception:                                  # noqa: BLE001
            pack["degraded"].append("goals")
        # ②.5 任务台账（structural 层）——见 docstring：不按 session 过滤
        # 退役剔除（同上，台账段是同一注入面的子段）：列表剔 archived、`*_total`
        # 随之取**剔除后**的全窗计数（列表是它的前 `_PACK_ROWS` 条，两者同源自洽）；
        # 管理查询面 `cg(op=task, action=list)` 仍直读台账、**不受限**。
        try:
            from . import tasks as _tasks
            ts = _tasks.session_tasks(self, active_limit=_LEDGER_WINDOW,
                                      done_limit=_LEDGER_WINDOW)
            _act = [t for t in ts["active"]
                    if not _retired_by_id(self, t.get("id"))]
            _done = [t for t in ts["done"]
                     if not _retired_by_id(self, t.get("id"))]
            pack["tasks"] = {
                "active": [{"id": t["id"], "name": t["name"], "status": t["status"],
                            "plan": (t.get("plan") or "")[:300],
                            "updated_at": t.get("updated_at")}
                           for t in _act[:_PACK_ROWS]],
                "done": [{"id": t["id"], "name": t["name"], "status": t["status"],
                          "result": (t.get("result") or "")[:300],
                          "updated_at": t.get("updated_at")}
                         for t in _done[:_PACK_ROWS]],
                "active_total": len(_act), "done_total": len(_done)}
        except Exception:                                  # noqa: BLE001
            pack["degraded"].append("tasks")
        # ③ 近期事件（原始滚动窗口）
        try:
            # issue #712（2026-10-30 使用者裁定方案 C）：**取窗顺序**修正——需要按会话
            # 收窄时**先取全量、再过滤、最后截**。修前是先截末 N 条（本行）再由下方
            # 4656 过滤 ⇒ 多会话并发时本会话消息被别会话挤出窗口，`session="A"` 可能
            # 拿到**空 recent**（过滤器没错，窗口错了；false-negative，极难被现有测试
            # 发现）。选 `limit=0`（全量）而非 `recent_limit×K`：① 本函数 ② goals 段
            # 已是「全量取数 → 过滤 → 截断」形态（`active_goals(limit=None)` 后切
            # `[:_PACK_ROWS]`），倍数窗会成为本文件里的第二种形态；② 外部会话条数无
            # 上界，倍数窗只是把失败概率变小；③ `MdCGSecure.recent_events` 内部本就
            # `super().recent_events(limit=0, …)` 再 `keep[:limit]`，故此处传 0
            # **不新增读盘量**。
            _win = max(1, int(recent_limit or 10))
            _sess_arg = session if (session and str(session).strip() != "*") else None
            # issue #712 D 项：分档会话读权限。仅当 `sessions_read` 是集合且不含
            # "*" 时收窄（None = 与历史逐位相同）。can_admin 不在此处特殊处理——
            # 它按 issue #35 定稿本就全读，本判据只做「减法」。
            _sr = getattr(getattr(self, "principal", None), "sessions_read", None)
            _sr_narrow = isinstance(_sr, tuple) and bool(_sr) and "*" not in _sr
            _narrow = bool(_sess_arg) or _sr_narrow
            evs = self.recent_events(limit=0 if _narrow else _win)
            # issue #65（外部报告 by ducc239，对 v0.7.5 实测，本 workflow 修前复现）：
            # 本段此前**不传会话**，而 `MdCGSecure.recent_events` 无 session 形参
            # （只有 private/secret 档做会话归属判断、默认档全放行）⇒ recent 恒为
            # 全进程窗口：多窗口/多会话并发时 A 的续接包里混入 B 的报文（宿主把
            # recent 当用户输入处理，可被压缩检查点记入——静默污染，不报错）。
            # 语义矩阵（与 `session_compact` 的 `if session:` 过滤同族对齐，那边已有正确形态）：
            #   真值且非 "*" → 只回本会话（`meta.session` **严格相等**；缺
            #     `meta.session` 的事件被丢弃——最坏空窗口，杜绝错块）；
            #   显式 "*" → 不过滤（跨会话汇总合法用法，与 stg 面 `view_session`
            #     的 "*" 同款语义）；
            #   falsy（None/""）→ 退回旧行为（全局窗口，存量调用面零迁移）。
            # `strip()` 防空白包裹的 "*"（" * " 也按汇总处理）。
            if _sess_arg:
                evs = [r for r in evs if (r.get("meta") or {}).get("session") == session]
            if _sr_narrow:
                evs = [r for r in evs if (r.get("meta") or {}).get("session") in _sr]
            if _narrow:
                evs = evs[:_win]
            if not session:
                # issue #712 C 项：falsy 会话**不再静默退回全局窗口**——把「你正在读
                # 全局窗口」放进 degraded，让调用方/工具面看得见（只写日志等于没留痕，
                # #708 的教训）。
                pack["degraded"].append("recent_global_window")
            # issue #712 B 项：注入面恢复**四要素**（会话/时间/身份/id）。
            # 修前只留 role/text/t，模型因此无法判断「这条是哪个会话说的、私有还是
            # 共有、谁说的」——「跨窗口串台」的用户侧困惑正源于此。
            # 取值一律防御式（meta 可能缺失/非 dict），与上一段的既有写法同款。
            # 宪章第十五条（复读污染）· 注入过滤：给重复事件**加标注**（不折叠、不删条目——
            # 用户可能真的把同一句话说两遍，实测库里就有一条 x7 的是真发的）。
            # 只标不折：条数不变，模型能看到「这条重复了 N 次」。（history 去重
            # `repeat_guard.dedupe` 留给显式要求折叠的调用方，本段不用它。）
            from . import repeat_guard as _rg
            evs = _rg.annotate(evs)
            pack["recent"] = [{"role": r.get("role"),
                               "text": (r.get("text") or "")[:300],
                               "t": r.get("t"),
                               "id": r.get("id"),
                               "session": (r.get("meta") or {}).get("session"),
                               "sensitivity": (r.get("meta") or {}).get("sensitivity"),
                               "actor": (r.get("meta") or {}).get("actor"),
                               # 2026-10-30 理论《身份与人格》：归因三维（编号/职业身份/汇报线）。
                               # 只透出**归因必需**的，不透权限快照（理由见 remember_event 注释）。
                               "token_id": (r.get("meta") or {}).get("token_id"),
                               "identity_role": (r.get("meta") or {}).get("identity_role"),
                               "parent": (r.get("meta") or {}).get("parent"),
                               # 宪章第十五条：复读标注（只在命中时有键，未命中不占位）
                               **(dict(repeat=r["repeat"]) if isinstance(r.get("repeat"), dict) else {})}
                              for r in evs]
        except Exception:                                  # noqa: BLE001
            pack["degraded"].append("recent")
        # ④ 未解问题（驱动主动补全）
        try:
            for nid, e in list((self.index.get("nodes") or {}).items()):
                if e.get("layer") != "unresolved":
                    continue
                if lifecycle.is_retired(e):   # #562：unresolved 段同口径
                    continue           # 退役剔除（同 ① 会话要点：本条是续接包里
                                       # 「未解问题正文片段回给调用方」的第二处注入
                                       # 子面，判据仍是 lifecycle.is_archived 单点；
                                       # fail-open 同上）
                # N211（2026-09-28，本族第二出口，原树内并号 N209 按 v24 裁定改判）：与 ① 会话要点同根——此处也
                # 是「只按 layer 过滤 → 回读正文 → 抽出 `# 问题：`」的直读出口，
                # 无 _readable。实测：restricted 档未解问题的正文经 session_recall
                # 明文回给处置链路之外的身份（record 等 ops_allow 含 session 者），
                # 而同一节点 get/search 已正确拒绝。接同一判据（可选钩子口径）。
                if not _note_visible(self, e):
                    continue           # 不可见（密级/会话绑定/处置链路）→ 视为不存在
                _fm, content = self._read(e)
                if content is None:
                    continue
                pack["unresolved"].append(
                    {"id": nid, "question": (_ccg_field(content, "问题") or "")[:300]})
        except Exception:                                  # noqa: BLE001
            pack["degraded"].append("unresolved")
        # ⑤ 自我状态卡（只读快照，不触发 refresh 写盘）
        if include_state:
            try:
                from . import self_state as _ss
                pack["self_state"] = _ss.summary(self, session=session)
            except Exception:                              # noqa: BLE001
                pack["degraded"].append("self_state")
        # ⑥ 预算裁剪：交替丢 recent / notes 尾部；任务段**最后才让位**
        #    （任务台账是结构性结论，事件流水是易失过程——先丢过程），
        #    被裁的事实在 tasks_truncated 里显式上报，不静默丢。
        tasks_trimmed = False
        pack["tokens"] = est_tokens(json.dumps(pack, ensure_ascii=False))
        while pack["tokens"] > budget and (pack["recent"] or pack["notes"]
                                           or pack["tasks"]["active"]
                                           or pack["tasks"]["done"]):
            if pack["recent"] and len(pack["recent"]) >= len(pack["notes"]):
                pack["recent"].pop()
            elif pack["notes"]:
                pack["notes"].pop()
            elif pack["tasks"]["done"] or pack["tasks"]["active"]:
                (pack["tasks"]["done"] or pack["tasks"]["active"]).pop()
                tasks_trimmed = True
            else:
                pack["recent"].pop()
            pack["tokens"] = est_tokens(json.dumps(pack, ensure_ascii=False))
        pack["budget_tokens"] = budget
        pack["truncated"] = pack["tokens"] > budget
        pack["tasks_truncated"] = tasks_trimmed
        pack["note"] = ("只读上下文包：会话要点 + 目标 + 任务台账（进行中/近期完成）"
                        "+ 近期事件 + 未解问题（+自我状态卡）。库侧替代 hook 自动注入；"
                        "会话开始时显式调用本 op 一次即可续接。")
        return pack

# 生效条件：以 self.recent_events(limit=max(1, int(limit or 40))) 取事件（limit 为 0/None/"" 等假值时回落 40，异常时 evs=[]），session 为真值时按 (r.get("meta") or {}).get("session")==session 过滤，正文按行去重收集长度≥8 的要点、user 行优先排序后取前 max(1, int(max_points or 8))（max_points 假值时回落 8）拼 summary，note 为真值时再调 session_note 写入并在 out 附 written_id。
    def session_compact(self, session=None, limit=40, max_points=8,
                        note=False, importance=0.5):
        """上下文压缩摘要：把会话近期事件压成要点（可选写入会话节点）。

        零依赖启发式（无嵌入 / 无 LLM）：按行去重 + 角色配比 + 截断。
        返回体显式声明 heuristic=True，不冒充语义摘要（语义归纳见 consolidate）。
        """
        # issue #712（2026-10-30 验证单元复核发现）：**与 session_recall 同型的取窗 bug**——
        # 修前先截末 N 条、后按会话过滤 ⇒ 多会话并发时本会话事件被挤出窗口，
        # `session_compact(session=A, note=True)` 可能压出「共 0 条事件」并**写入会话节点**
        # （比 session_recall 更严重：那只是少看到，这会**写错**一条记忆）。
        # 修法同 session_recall：需要收窄时先取全量、再过滤、最后再截回 limit。
        _lc = max(1, int(limit or 40))
        _narrow_c = bool(session)
        try:
            evs = self.recent_events(limit=0 if _narrow_c else _lc)
        except Exception:                                  # noqa: BLE001
            evs = []
        if _narrow_c:
            evs = [r for r in evs
                   if (r.get("meta") or {}).get("session") == session][:_lc]
        roles, seen, points = {}, set(), []
        for r in evs:
            role = r.get("role") or "user"
            roles[role] = roles.get(role, 0) + 1
            for ln in (r.get("text") or "").splitlines():
                s = ln.lstrip("#-*> \t").strip()
                if len(s) < 8 or s in seen:
                    continue
                seen.add(s)
                points.append({"role": role, "text": s[:200]})
        # 优先保留 user 行（指令 / 意图），再 assistant
        points.sort(key=lambda p: 0 if p["role"] == "user" else 1)
        pts = points[:max(1, int(max_points or 8))]
        body = "\n".join(f"- [{p['role']}] {p['text']}" for p in pts)
        summary = (f"会话摘要（{session or 'current'}）：共 {len(evs)} 条事件，"
                   f"角色分布 {roles}。要点：\n{body}")
        out = {"ok": True, "session": session, "events": len(evs),
               "roles": roles, "points": len(pts), "summary": summary,
               "heuristic": True,
               "note": "启发式压缩（去重 + 角色配比 + 截断），非语义摘要；"
                       "需要语义归纳请用 consolidate/induce（P2）。"}
        if note:
            r = self.session_note(summary, session=session,
                                  tags=["session:compact"], importance=importance)
            out["written_id"] = r["id"]
        return out

    # ================= 维护面（P1：maintain / consolidate） =================
    #
    # 分工：`maintain` 管「已记住的东西怎么保持健康」（重算/快照/前馈/分离），
    #       `consolidate` 管「记住的东西怎么升格」（情境→长期）。二者都不进默认
    #       召回热路径，只在显式调用时工作。

    MAINTAIN_ACTIONS = ("stat", "history", "importance", "longterm",
                        "prefeed", "separate", "rollback", "reload",
                        "backfill", "backfill_rollback", "backfill_history",
                        "cap", "cap_rollback", "cap_history",
                        "exempt", "exempt_rollback", "exempt_history",
                        "vision_evidence", "vision_evidence_rollback",
                        "vision_evidence_history",
                        "refine", "refine_gate", "refine_history",
                        "refine_calibrate")

# 生效条件：当 content 传入时，先调用 forgetting.prefeed 得到裁决 vd；write=False（默认）返回预演 out（written/reinforced 为 None）；write=True 时按 vd["decision"] 为 "write" 则用 node_id 或 _prefeed_id(content)、importance_hint 为 None 时取 0.5 调用 add 并写 written；为 "reinforce" 且有 duplicate_with 则调用 forgetting.reinforce 写 reinforced；discard/defer 不写不并；最后返回 out；
    def prefeed(self, content, layer="contextual", role=None,
                verification_basis=None, importance_hint=None, node_id=None,
                write=False, tags=None, conditions=None, sensitivity=None):
        """海马体前馈：写入**之前**做新奇检测——重复项并入而非新增。

        write=False（默认）只做裁决预演（不写盘）；write=True 时按裁决落库：
        ACCEPT→add / MERGE→forgetting.reinforce / DROP|DEFER→不写。
        """
        vd = forgetting.prefeed(self, content, layer=layer, role=role,
                                verification_basis=verification_basis,
                                importance_hint=importance_hint, node_id=node_id)
        out = dict(vd)
        out["written"] = None
        out["reinforced"] = None
        if not write:
            out["note"] = "前馈预演（未写盘）；write=True 才按裁决落库"
            return out
        dec = vd["decision"]
        if dec == "write":
            nid = node_id or forgetting._prefeed_id(content)
            tg = list(tags or [])
            if "prefeed" not in tg:
                tg.append("prefeed")
            out["written"] = self.add(
                nid, content, layer=layer, tags=tg,
                importance=(0.5 if importance_hint is None else importance_hint),
                verification_basis=verification_basis,
                condition_space=conditions,
                # issue #313/#315：本入口此前**没有** sensitivity 槽，两条落库支
                # （add / reinforce）都拿不到密级。现补形参并逐支下传。
                sensitivity=sensitivity,
                actor=getattr(self, "actor", None))
        elif dec == "reinforce" and vd.get("duplicate_with"):
            # B3（2026-09-30）：同族未接线写点——此处与 remember_gated 的 MERGE
            # 分支同病（手上握着 content 却不往下传 → 新正文丢失）。同款传
            # content + session；落库动作仍是 forgetting.reinforce（单点）。
            # issue #348-B：读改写整段在跨进程锁内（fsutil.merge_rmw_lock 单点）。
            with merge_rmw_lock(self):
                out["reinforced"] = forgetting.reinforce(
                    self, vd["duplicate_with"],
                    actor=getattr(self, "actor", None),
                    content=content, session=_writer_session(self),
                    sensitivity=sensitivity)
        out["note"] = {"write": "已新增节点", "reinforce": "已并入既有节点（未新增）",
                       "discard": "已丢弃（不写）", "defer": "留待复核（不写不并）"}.get(dec, "")
        return out

# 生效条件：act 取 str(action or "stat") 去空白并 lower 后按分支分派（reload / importance / longterm / prefeed / separate / stat 等，reload 只触发 _maybe_reload_index 并返回 {"reloaded": bool}）；未识别 act 走 stat 兜底；只读与写层 action 库层不鉴权，apply 类批量改写由 MCP 分发层 require_admin 把守；

    def ensure_index_fresh_for_batch(self, reason=""):
        """批量判定面前的条件重建（2026-11-17，issue #980 问题 2 收尾）。

        为什么要它：批量面（scrub / maintain apply / consolidate）读索引判定，
        外部手改 .md 不会更新索引 ⇒ 判定用的是旧世界。单节点已改读盘，但 4.7 万节点
        逐条读盘不可行（实测 stats 曾从 0.01s 回到 310s）。正确做法是**先把索引修好再判**。

        三个前提（反思单元指出，实测确认）：
          ① 判据必须 ttl=0——5 分钟缓存等于没测（实测真实库扫描 1.2s，可接受）；
          ② 内存有未落盘写（pending_dirty>0）时**不得重建**：重建会用旧内存覆盖磁盘，
             紧接着 async flush 又写回内存态，等于把刚修好的索引再次弄脏（正反馈）；
          ③ 只在 apply/写盘批次入口调，预演与单节点判定不调（热路径不加 1.2s）。
        """
        from . import freshness as _fr
        try:
            _fs = self.flush_state() or {}
        except Exception:            # noqa: BLE001  诊断面不得冒泡进判定路径
            _fs = {}
        pending = int(_fs.get("pending_dirty") or 0)
        _d = _fr.data_stamp(self.root, ttl=0)
        rep = {"reason": reason, "stale": bool(_d.get("stale")),
               "pending_dirty": pending, "files": _d.get("files"),
               "elapsed_s": _d.get("elapsed_s"), "rebuilt": False}
        if rep["stale"] and pending == 0:
            try:
                self.rebuild_index()
                rep["rebuilt"] = True
            except Exception as exc:  # noqa: BLE001
                rep["error"] = "%s: %s" % (type(exc).__name__, exc)
        elif rep["stale"]:
            rep["skipped"] = "pending_dirty>0：先让写落盘，避免重建与 flush 互相覆盖"
        return rep
    def maintain(self, action="stat", layer=None, limit=None, apply=False,
                 min_delta=None, max_rows=None, force=False, keep=None,
                 mode=None, snapshot_id=None, batch=None, entry_ids=None,
                 content=None, role=None, verification_basis=None,
                 importance_hint=None, node_id=None, write=False,
                 min_jaccard=None, ids=None, pairs=None, actor=None,
                 sensitivity=None, tags_add=None, tags_remove=None,
                 condition_space_patch=None, depends_on=None, dry_run=None,
                 **extra):
        """记忆维护（P1）：importance / longterm / prefeed / separate / stat。

        只读 action（stat/history/longterm 预演）与写层 action（prefeed）不受
        管理权限约束；apply 类批量改写由 MCP 分发层 `require_admin` 把守。

        reload（P1b-2，DSH 建议 2）：显式触发 _maybe_reload_index（签名变化
        才真重载），返回 {"reloaded": bool} 供外部探活常驻进程的读面代际。

        sensitivity（issue #315/#313，2026-10-15）：仅 action=prefeed 消费——
        调用方声明的待写内容密级，转发给 `self.prefeed` 的两条落库支
        （ACCEPT→add / MERGE→forgetting.reinforce）。缺省 None = 未声明，
        与既有行为一致；其余 action 不读该键（照旧落 **extra）。
        """
        act = str(action or "stat").strip().lower()
        if act == "reload":
            # 探活/显式刷新：无副作用面（签名未变时是零开销 stat + False）。
            return {"ok": True, "op": "maintain", "action": "reload",
                    "reloaded": bool(self._maybe_reload_index())}
        if act == "flush":
            # issue #677 P2：写路径的「索引落盘」已异步化——阈值触发的那次 flush
            # 移出了 RPC 返回路径（否则客户端 60s 超时会把「已落盘但没回话」读成
            # 失败，重试即产生重复条目，见 #677 三条实证）。
            # 异步的对价是「写完那一刻索引派生物未必已在盘上」，故这里给一个
            # **显式同步逃生门**：要「确定已落盘」、或要让索引面的错误在带内暴露
            # （如分片目录重建失败 E_SHARD_DIR_UNREBUILDABLE）时，调它即可。
            # 语义边界：只落索引派生物（脏条目 append 进分片日志，再关句柄），
            # **不改内存索引**——「写完立刻可检索」由 _stage 同钩内存索引保证，
            # 与本 action 无关（异步化不降级检索可见性）。
            # 异常**不吞**：原样上抛，由 MCP 出口的 getattr(exc,"hint") 渲染成
            # 结构化 error（code / hint / path 可机读，与 #677 P2 前的写面出口同形）。
            self.flush()
            st = self.flush_state()
            st.update({"ok": True, "op": "maintain", "action": "flush"})
            return st
        if act == "retag":
            # 只改元数据（tags / condition_space / depends_on），正文与证据链原样。
            # 用于给存量节点补 domain: 标签以迁出 orphan 桶（issue #732 的配套）：
            # 同 id 覆写 add() 曾重置 created_at/session 并丢 evidence_log/edges，
            # 故这里走 MdCG.retag 的窄路（内部仍复用 add() 的写链，只是显式保证
            # 「正文逐字不变」，从而命中 BODY_SAME 的继承分支）。
            # 缺省 dry_run：沿用 maintain 的「预演优先」口径，apply=True 才落盘。
            # 双开关收敛（#742 复核）：`dry_run=False` 不得在 `apply=False` 时落盘
            # （否则「没给 apply 也写」，工具面语义反转）。落盘条件 = apply 且非 dry。
            _dry = (not apply) if dry_run is None else (bool(dry_run) or not apply)
            return self.retag(
                node_id or "", tags_add=tags_add, tags_remove=tags_remove,
                condition_space_patch=condition_space_patch,
                depends_on=depends_on, dry_run=_dry)
        if act == "profiles":
            # 【资料树档 1，2026-11-12 使用者裁定】人物/地点/事件 = 核心状态；物品/情绪 = 辅助（只进 facet）。
            # 把散落节点聚合成**可召回的一等节点**（profile-<kind>-<slug>）：外测归因证明弱项 19 题
            # 「要素不在 pack」（2/19），单点事实需要稠密容器才召得回。
            # 幂等：渲染结果逐字比对，变了才写；增量：事实按 (日期, 节点 id) 稳定排序，新节点只追加。
            # 缺省 dry_run：沿用 maintain 的「预演优先」口径，apply=True 才落盘。
            from . import profiles as _prof
            _dry_p = (not apply) if dry_run is None else (bool(dry_run) or not apply)
            _st = _prof.build(self, dry_run=_dry_p, limit=limit)
            _st.update({"ok": True, "op": "maintain", "action": "profiles"})
            return _st
        if act == "selfstmt":
            # 【自述轮次登记，2026-11-12 外测实证】存量库补登入口。
            # 写时钩子已在 add() 里自动登记；此处用于「已有图、未重写节点」的库。
            # dry_run 口径同 maintain 其余动作：apply=True 才落盘。
            from . import selfstmt as _ss
            _dry_s = (not apply) if dry_run is None else (bool(dry_run) or not apply)
            _st = _ss.rebuild(self, dry_run=_dry_s, limit=limit or 100000)
            _st.update({"ok": True, "op": "maintain", "action": "selfstmt",
                        "ids_sample": _ss.load(self)[:5]})
            return _st
        if act == "importance":
            # issue #980 问题 3：ids 传了就必须只用这些节点（此前收了不生效 ⇒ 改一个分数要全库走）
            return weights.recalc(self, layer=layer, limit=limit, apply=apply, ids=ids,
                                  min_delta=(weights.APPLY_DELTA if min_delta is None
                                             else min_delta),
                                  actor=actor or getattr(self, "actor", "maintain"))
        if act == "longterm":
            md = str(mode or "").strip().lower()
            if md in ("list", "ls"):
                return forgetting.longterm_list(self, limit=limit or 20)
            if md in ("show", "read"):
                return forgetting.longterm_show(self, snapshot_id=snapshot_id)
            return forgetting.longterm_assess(
                self, apply=apply, layer=layer, max_rows=max_rows,
                keep=(forgetting.LONGTERM_KEEP if keep is None else keep),
                force=force, actor=actor or getattr(self, "actor", "maintain"))
        if act == "prefeed":
            if content is None:
                raise ValueError("maintain.prefeed 需要 content")
            return self.prefeed(content, layer=layer or "contextual", role=role,
                                verification_basis=verification_basis,
                                importance_hint=importance_hint, node_id=node_id,
                                write=write,
                                # issue #315/#313（审阅 B1「更深语义缺口」）：prefeed
                                # 的 sensitivity 形参（本类 :4019）此前**只有直调
                                # cg.prefeed(...) 才喂得进来**——生产入口是
                                # maintain(action="prefeed")，而 maintain 没有该形参，
                                # 调用方声明的密级落进 **extra 即被丢弃 ⇒ 裁决
                                # MERGE 时 reinforce 收到 None，
                                # merge_downgrades(target, None) 恒 False ⇒ 声明
                                # private 的正文以明文聚合行并入 internal 节点。
                                # 现补形参（缺省 None = 未声明，与既有行为一致）
                                # 并在 prefeed 分支转发。
                                sensitivity=sensitivity)
        if act == "separate":
            return subgraph.separate_run(
                self, layer=layer, pairs=pairs, apply=apply, ids=ids,
                min_jaccard=(subgraph.SEP_MIN_JACCARD if min_jaccard is None
                             else min_jaccard),
                limit=limit or subgraph.SEP_MAX_PAIRS,
                actor=actor or getattr(self, "actor", "maintain"))
        if act == "rollback":
            return weights.rollback(self, batch=batch, entry_ids=entry_ids,
                                    actor=actor or getattr(self, "actor", "maintain"))
        if act in ("history", "log"):
            return {"ok": True, "action": "history",
                    "records": forgetting.maintain_history(
                        self, limit=limit or 100, action=extra.get("filter_action"))}
        if act in ("backfill", "backfill_rollback", "backfill_history",
                   "cap", "cap_rollback", "cap_history",
                   "exempt", "exempt_rollback", "exempt_history"):
            from . import backfill
            who = actor or getattr(self, "actor", "maintain")
            if act == "backfill":
                common = dict(layer=layer, limit=limit, ids=ids,
                              include_partial=bool(extra.get("include_partial")),
                              basis_text=extra.get("basis_text"))
                if apply:
                    return backfill.apply(self, batch=batch,
                                          entry_ids=entry_ids, actor=who, **common)
                return backfill.plan(self, **common)
            if act == "backfill_rollback":
                return backfill.rollback(self, batch=batch,
                                         entry_ids=entry_ids, actor=who)
            if act == "backfill_history":
                return backfill.history(self, limit=limit or 100)
            if act == "cap":
                common = dict(layer=layer, limit=limit, ids=ids,
                              min_conf=(0.5 if extra.get("min_conf") is None
                                        else float(extra.get("min_conf"))))
                if apply:
                    return backfill.cap_apply(self, batch=batch,
                                              entry_ids=entry_ids, actor=who,
                                              **common)
                return backfill.cap_plan(self, **common)
            if act == "cap_rollback":
                return backfill.cap_rollback(self, batch=batch,
                                             entry_ids=entry_ids, actor=who)
            if act == "cap_history":
                return backfill.history(self, limit=limit or 100, action="cap")
            common = dict(layer=layer, limit=limit, ids=ids,
                          require_ready=bool(extra.get("require_ready", True)))
            if act == "exempt":
                if apply:
                    return backfill.exempt_apply(self, batch=batch,
                                                 entry_ids=entry_ids, actor=who,
                                                 **common)
                common["sample"] = int(extra.get("sample") or 0)
                return backfill.exempt_plan(self, **common)
            if act == "exempt_rollback":
                return backfill.exempt_rollback(self, batch=batch,
                                                entry_ids=entry_ids, actor=who)
            return backfill.history(self, limit=limit or 100, action="exempt")
        if act in ("vision_evidence", "vision_evidence_rollback",
                   "vision_evidence_history"):
            from . import vision_evidence
            who = actor or getattr(self, "actor", "maintain")
            if act == "vision_evidence":
                # layer 缺省 None → 全层扫描（按 id 前缀识别视觉节点），
                # 不静默漏掉仍留在原层的密文视觉节点（fail-closed 计数）。
                common = dict(layer=layer, limit=limit, ids=ids,
                              prefixes=extra.get("prefixes"),
                              aeis_root_=extra.get("aeis_root"))
                if apply:
                    return vision_evidence.apply(self, batch=batch,
                                                 entry_ids=entry_ids,
                                                 actor=who, **common)
                return vision_evidence.plan(self, **common)
            if act == "vision_evidence_rollback":
                return vision_evidence.rollback(self, batch=batch,
                                                entry_ids=entry_ids, actor=who)
            return vision_evidence.history(self, limit=limit or 100, batch=batch)
        if act in ("refine", "refine_gate", "refine_history",
                   "refine_calibrate"):
            # G6 提炼抽检：plan 出工单（只读）；apply 只落抽检留痕（**不改节点**）；
            # gate 复算通过率决定是否允许扩批。绝不盲跑全量。
            from . import refine
            who = actor or getattr(self, "actor", "maintain")
            common = dict(ids=ids, n=extra.get("sample_n"),
                          seed=extra.get("seed"),
                          prefix=extra.get("prefix") or
                          (extra.get("prefixes") or [None])[0],
                          min_jaccard=min_jaccard,
                          min_cluster=extra.get("min_cluster"))
            if act == "refine":
                if apply:
                    return refine.apply(self, batch=batch, actor=who,
                                        verdicts=extra.get("verdicts"),
                                        note=extra.get("reason"), **common)
                return refine.plan(self, **common)
            if act == "refine_gate":
                return refine.gate(self, batch=batch)
            if act == "refine_calibrate":
                return refine.calibrate(self, seed=extra.get("seed"),
                                        prefix=common["prefix"],
                                        min_jaccard=min_jaccard,
                                        min_cluster=common["min_cluster"])
            return refine.history(self, limit=limit or 100, batch=batch)
        if act in ("comment_gate", "comment_gate_gate", "comment_gate_verdict"):
            # 环二：代码符号「条件化注释」抽样闸门（复用 refine 范式，对象换成 code_ 节点）。
            # plan 出工单（只读）；apply 只落抽检留痕（**不改节点**）但决定扩批放行；
            # gate 复算通过率。绝不盲跑全量。权威实现见 md_cg/comment_gate.py。
            from . import comment_gate as _cg_gate
            who = actor or getattr(self, "actor", "maintain")
            canon = ("comment_gate" if act == "comment_gate"
                     else "comment_gate_verdict")
            return _cg_gate.run(
                self, canon, ids=ids,
                n=(extra.get("sample_n") or extra.get("n")), seed=extra.get("seed"),
                apply=apply, verdicts=extra.get("verdicts"), actor=who,
                note=extra.get("reason"), batch=batch)
        if act == "stat":
            nodes = self.index.get("nodes") or {}
            by_layer, imp_sum, protected, missing_basis = {}, 0.0, 0, 0
            for e in list(nodes.values()):
                lay = e.get("layer") or "?"
                by_layer[lay] = by_layer.get(lay, 0) + 1
                imp_sum += float(e.get("importance", 0.0) or 0.0)
                if e.get("protected"):
                    protected += 1
                if not e.get("verification_basis"):
                    missing_basis += 1
            n = max(1, len(nodes))
            cur = None
            try:
                with open(forgetting.current_path(self), encoding="utf-8") as f:
                    cur = json.load(f)
            except (OSError, ValueError):
                cur = None
            return {"ok": True, "action": "stat", "op": "maintain",
                    "actions": list(self.MAINTAIN_ACTIONS),
                    "nodes": len(nodes), "by_layer": by_layer,
                    "importance": {"avg": round(imp_sum / n, 4),
                                   "protected": protected,
                                   "missing_basis": missing_basis},
                    "maintain_log": len(forgetting.maintain_history(self, limit=10 ** 9)),
                    "longterm": {"current": cur},
                    "note": "只读盘点；apply 类动作需管理权限（require_admin）。"}
        raise ValueError(f"maintain 未知 action：{act}（可选 {list(self.MAINTAIN_ACTIONS)}）")

# 生效条件：action 为假值时回落 "promote"，随后按 str(action or "promote").strip().lower() 分派到 promote、promote_rollback|rollback、promote_history、induce、contextualize、contextualize_rollback|relayer_rollback、contextualize_history 各路实现，全部不匹配时抛 ValueError。
    def consolidate_run(self, action="promote", **kw):
        """离线固化面（P1：promote；P2：induce/run）。"""
        from . import consolidate
        act = str(action or "promote").strip().lower()
        if act == "promote":
            return consolidate.promote_memories(
                self.root, source_layer=kw.get("source_layer") or "contextual",
                target_layer=kw.get("target_layer") or "knowledge",
                min_merge=(2 if kw.get("min_merge") is None else kw.get("min_merge")),
                min_importance=(0.6 if kw.get("min_importance") is None
                                else kw.get("min_importance")),
                require_conditions=(True if kw.get("require_conditions") is None
                                    else bool(kw.get("require_conditions"))),
                limit=kw.get("limit"), apply=bool(kw.get("apply")),
                actor=kw.get("actor") or getattr(self, "actor", "maintain"))
        if act in ("promote_rollback", "rollback"):
            return consolidate.rollback_promotion(
                self.root, node_ids=kw.get("node_ids") or kw.get("ids"),
                batch=kw.get("batch"), actor=kw.get("actor") or "maintain")
        if act == "promote_history":
            return {"ok": True, "records": [r for r in consolidate._read_maintain(self.root)
                                            if r.get("action") == "promote"][-(kw.get("limit") or 50):]}
        if act == "induce":
            i_kw = dict(kw)
            # 与 promote 同构：MCP 未传时回落到既定默认层，避免 None 变成「扫描全层」
            i_kw["source_layer"] = kw.get("source_layer") or "contextual"
            i_kw["target_layer"] = kw.get("target_layer") or "knowledge"
            return consolidate.induce_memories(self, **i_kw)
        if act == "contextualize":
            return consolidate.contextualize_prefixes(
                self.root, prefixes=kw.get("prefixes"),
                node_ids=kw.get("node_ids") or kw.get("ids"),
                source_layer=kw.get("source_layer") or "knowledge",
                target_layer=kw.get("target_layer") or "contextual",
                reason=kw.get("reason") or "", limit=kw.get("limit"),
                apply=bool(kw.get("apply")),
                actor=kw.get("actor") or getattr(self, "actor", "maintain"))
        if act in ("contextualize_rollback", "relayer_rollback"):
            return consolidate.rollback_contextualize(
                self.root, node_ids=kw.get("node_ids") or kw.get("ids"),
                batch=kw.get("batch"), actor=kw.get("actor") or "maintain")
        if act == "contextualize_history":
            return consolidate.contextualize_history(
                self.root, limit=kw.get("limit") or 50)
        raise ValueError(f"consolidate 未知 action：{act}"
                         "（可选 promote|promote_rollback|promote_history|induce|"
                         "contextualize|contextualize_rollback|contextualize_history）")

    # ================= 洞察（P2：insight） =================
    #
    # 与 maintain/consolidate 的分工：
    #   maintain    —— 已有记忆的维护（重算/快照/前馈/分离）；
    #   consolidate —— 已有情境记忆的升格与归纳；
    #   insight     —— **条件层记账 + 情景重构 + 盲区学习 + 结构洞察**。
    # 三者都不进默认召回热路径，只在显式调用时工作。

    INSIGHT_ACTIONS = ("window", "record", "verify", "list", "report",
                       "reconstruct", "learn", "outlook", "catalog",
                       "fork", "branch_rewrite", "branch_search",
                       "branch_merge", "branch_discard", "branches",
                       "tickets")

# 生效条件：act 取 str(action or "outlook") 去空白并 lower；只读分支 window/list/report/reconstruct/outlook/catalog，记账分支 record/verify（写 contextual 层），落库分支 learn(apply)/reconstruct(apply) 与六分支 act（fork/branch_rewrite/branch_search/branch_merge/branch_discard/branches）；落库与分支类由 _insight_call 的 require_admin 把守；
    def insight(self, action="outlook", **kw):
        """洞察条件层 + 情景重构 + 盲区学习 + 结构洞察（P2）。

        只读：window / list / report / reconstruct / outlook / catalog
        记账：record / verify（条件层事件，写 contextual）
        落库：learn(apply) 写 gap_hint；reconstruct(apply) 写 scene 节点
        apply 类批量落库由 MCP 分发层 `require_admin` 把守（见 `_insight_call`）。
        """
        from . import insight as ins
        from . import predict, subgraph
        act = str(action or "outlook").strip().lower()
        actor = kw.get("actor") or getattr(self, "actor", "insight")
        conditions = kw.get("conditions")

        if act == "window":
            return {"ok": True, "action": "window", "op": "insight",
                    **ins.window(conditions)}
        if act == "record":
            rkw = {k: kw.get(k) for k in ("statement", "category", "source",
                                          "tags", "node_id")}
            rkw["conditions"] = conditions if isinstance(conditions, dict) else None
            rkw["importance"] = 0.5 if kw.get("importance") is None else kw.get("importance")
            rkw["actor"] = actor
            return ins.record(self, **rkw)
        if act == "verify":
            return ins.verify(self, node_id=kw.get("node_id"),
                              evidence=kw.get("evidence"),
                              v_types=kw.get("v_types"),
                              verdict=kw.get("verdict"), actor=actor,
                              note=kw.get("note") or "")
        if act in ("list", "events"):
            events = ins.list_events(self, state=kw.get("state"),
                                     limit=kw.get("limit") or 0)
            return {"ok": True, "action": "list", "op": "insight",
                    "state": kw.get("state"), "count": len(events),
                    "events": events}
        if act == "report":
            return ins.report(self, window_days=kw.get("window_days"))
        if act == "reconstruct":
            return subgraph.reconstruct_scene(
                self, clues=kw.get("clues"), ids=kw.get("ids"),
                conditions=(list(conditions)
                            if isinstance(conditions, (list, tuple)) else None),
                layer=kw.get("layer"), apply=bool(kw.get("apply")), actor=actor,
                limit=(kw.get("limit") or subgraph.RECON_MAX_ANCHORS),
                max_nodes=(kw.get("max_nodes") or subgraph.RECON_MAX_NODES),
                neighbors=(True if kw.get("neighbors") is None
                           else bool(kw.get("neighbors"))))
        if act in ("fork", "branch_rewrite", "branch_search", "branch_merge",
                   "branch_discard", "branches"):
            # 记忆演化分支（Pi 移植④）：fork / 分支改写（唯一正路，归属强制
            # 继承）/ 分支内检索 / 溯源合并 / 教训归档冷收 / 盘点。
            # discard 属写操作（MCP 分发层 require_admin）。
            from . import branches as _br
            if act == "fork":
                return _br.fork(self, kw.get("node_ids") or kw.get("ids"),
                                branch_id=kw.get("branch_id"),
                                note=kw.get("note"))
            if act == "branch_rewrite":
                return _br.rewrite(self,
                                   kw.get("node_id") or kw.get("pid") or "",
                                   kw.get("content") or "",
                                   tags=kw.get("tags"),
                                   importance=kw.get("importance"))
            if act == "branch_search":
                return _br.search(self,
                                  kw.get("content") or kw.get("query") or "",
                                  kw.get("branch_id") or "")
            if act == "branch_merge":
                return _br.merge(self, kw.get("branch_id"),
                                 reason=kw.get("reason"))
            if act == "branch_discard":
                return _br.discard(self, kw.get("branch_id"),
                                   summary=kw.get("content")
                                   or kw.get("summary") or "")
            return _br.list_branches(self)
        if act == "explore":
            # 信息差驱动自主探索（opt-in）：提案 → 五态验证 → 回写 gap_hint。
            # `bypass_gain`（v1.2 组1 好奇线接线，§2.9.3.1）：透传显式豁免请求，
            # 由 autonomy.budget_gate 裁决（**缺省关**——未声明
            # MDCG_EXPLORE_BUDGET_MAX 或窗口耗尽即回落任务定价，非硬拒绝）。
            from . import autonomy
            return autonomy.explore(self, apply=bool(kw.get("apply")),
                                    limit=(kw.get("limit") or 3),
                                    window=(kw.get("window") or 200),
                                    actor=actor,
                                    bypass_gain=bool(kw.get("bypass_gain")))
        if act == "tickets":
            # 盲区消解票据（阶段三 §5.4，opt-in）：盲区 → 四类任务卡
            # （research/prototype/grilling/task）经 tasks.upsert 落库挂图。
            # apply=True 属批量落库（MCP 分发层 require_admin 把守）。
            from . import blindspot_tickets as _bt
            types = kw.get("types")
            return _bt.make_tickets(
                self,
                types=(list(types) if isinstance(types, (list, tuple)) else None),
                limit=(kw.get("limit") or 10),
                min_blindspot=(kw.get("min_blindspot") or 0),
                apply=bool(kw.get("apply")), actor=actor)
        if act == "learn":
            lkw = {k: kw[k] for k in ("blindspot_id", "limit", "horizon",
                                      "max_branches") if kw.get(k) is not None}
            lkw["apply"] = bool(kw.get("apply"))
            lkw["actor"] = actor
            return predict.learn_blindspots(self, **lkw)
        if act == "outlook":
            return ins.outlook(self, window_days=kw.get("window_days"),
                               sample_limit=(kw.get("sample_limit") or 8),
                               recent_days=(kw.get("recent_days") or 7))
        if act in ("catalog", "stat"):
            nodes = self.index.get("nodes") or {}
            events = ins.list_events(self)
            by_state = {}
            for e in events:
                by_state[e["state"]] = by_state.get(e["state"], 0) + 1
            return {"ok": True, "action": "catalog", "op": "insight",
                    "actions": list(self.INSIGHT_ACTIONS),
                    "conditions": list(ins.CONDITION_KEYS),
                    "v_types": list(ins.V_TYPES), "v_labels": dict(ins.V_LABELS),
                    "window_min": ins.C1_WINDOW_MIN,
                    "sample_min": ins.CER_MIN_SAMPLES,
                    # #433 拆名随动：`insight.IMPORTANCE_FLOOR` 已拆为
                    # `VERIFY_IMPORTANCE_FLOOR`（verified 后的重要度保底）。此处是**自描述回执**
                    # 的取数点，漏改即 catalog 动作 AttributeError 整条崩（p31 实测）。
                    "importance_floor": ins.VERIFY_IMPORTANCE_FLOOR,
                    "events": {"total": len(events), "by_state": by_state},
                    "nodes": len(nodes),
                    "note": "洞察层自描述：条件快照字段 + 证据类型 + 判定门槛"}
        raise ValueError(f"insight 未知 action：{act}"
                         f"（可选 {list(self.INSIGHT_ACTIONS)}）")

    # ================= 健康度（并入 OS 指标） =================

    AUDIT_COUNT_MAX_BYTES = 64 << 20      # 超过此规模不再全量精确计数（O(1) 体检纪律）
    # ---- 审计日志分片轮转（治本面，2026-09-16）----
    # 元数据读数（_log_scale）只让「指标与代价错配」不再显形，**有界性的来源是轮转**：
    # 单文件 ≤ AUDIT_ROTATE_BYTES、分片数 ≤ AUDIT_KEEP_SHARDS ⇒ 单片读取代价与总量
    # 都有上界，体检/getsize 不再随运行时长线性劣化。
    AUDIT_ROTATE_BYTES = 64 << 20     # 活动日志轮转阈值（≤0 关闭轮转，退回无上界）
    AUDIT_KEEP_SHARDS = 8             # 归档分片保留数（≤0 不淘汰；淘汰必留审计痕）
    AUDIT_ARCHIVE = "_audit_archive"  # 分片归档目录（不在 LAYERS 内，不参与节点索引）
    AUDIT_INDEX = "_index.json"       # 归档索引：分片 bytes/events 缓存（稳态 O(1)）
    AUDIT_PROBE_EVERY = 32            # 每 N 次写入探测一次大小（把写入税摊到 1/N）

# 生效条件：当 path 传入时，先 os.stat；OSError 返回 {'bytes':0,'mtime':None,'events':0,'exact':True}；size <= AUDIT_COUNT_MAX_BYTES 时返回 count_jsonl(path) 精确条数 exact True；否则读取末尾 est_sample 字节估算 events、exact False 并附 note；
    def _log_scale(self, path, est_sample=256 << 10):
        """日志量级读数（O(1)）：以元数据为主，条数只在与规模相称时才精确。

        为什么不去全量数条数（2026-09-16 使用者裁定「python 审查 4GB 数据是个
        不明智的选择」+ 第 4 条现场取证）：

          信息需求 = 量级（这条日志多大、多久没动）→ O(1) 元数据即可满足；
          实际代价 = 全量解析/扫描 → O(n) 磁盘 IO（本机 4.0 GB 实测数十秒）；
          且日志**无上界增长**（实测 ~2 条/s 持续写入、累计 ~21.5 M 条 / 4.0 GB）。
          指标与代价错配，而「无上界」使任何「每次体检全量扫」的实现随运行时长
          线性劣化——4 GB 只是让错配显形，不是错配本身。

        故：有界规模内给精确行数（count_jsonl 流式、内存恒定）；超阈值只读元数据
        + 尾部采样估算，**显式标注 exact=False 不假装精确**。要精确值走离线
        count_jsonl 或审计日志分片轮转（属方向性决策，待定夺）。
        """
        try:
            st = os.stat(path)
        except OSError:
            return {"bytes": 0, "mtime": None, "events": 0, "exact": True}
        size = st.st_size
        out = {"bytes": size, "mtime": st.st_mtime}
        if size <= self.AUDIT_COUNT_MAX_BYTES:
            out.update({"events": count_jsonl(path), "exact": True})
            return out
        est = None
        try:
            with open(path, "rb") as f:
                f.seek(max(0, size - est_sample))
                tail = f.read()
            lines = [ln for ln in tail.split(b"\n") if ln.strip()]
            if lines:
                est = int(size / (len(tail) / float(len(lines))))
        except OSError:
            pass
        out.update({
            "events": est, "exact": False,
            "note": ("超过 %.0f MB 不给全量精确计数（O(n) 磁盘 IO 与量级体检不匹配）；"
                     "events 为尾部 %d KB 采样的估算值"
                     % (self.AUDIT_COUNT_MAX_BYTES / 1048576.0, est_sample >> 10))})
        return out

# 生效条件：在已用 root 构造的实例上以 self.health() 为基底，附加 os 面读数（_role_counts、review_list/review_records 长度、_log_scale(deletions_log)["events"]、audit_scale 的 events/exact/bytes/shards/total_bytes/total_events/total_exact/oversized、last_d_records 长度、goals 的 total 与 active_goals(limit=0)、recent_events(limit=0)、protect_stats 去掉 ids/immutable_ids、forgetting/identity/consistency/metacognition/self_state/evolution 的 summary）后返回 h。
    def health_os(self):
        h = self.health()
        audit = self.audit_scale()
        h["os"] = {
            "roles": self._role_counts(),
            # N201：位审计数走可见性计数面（_review_list_visible），不走
            # review_list——后者带 op 闸（取正文面），体检面（op=read 即可达）
            # 若走它会因缺 review op 直接 AccessDenied。
            "review_pending": len(self._review_list_visible()),
            "review_records": len(self.review_records()),
            # 审计/墓碑面走 _log_scale（O(1) 量级读数）而非 list(read_jsonl(...))
            # 也不再全量流式数行：物化读让只读体检把整条通道拖死（实测 4.0 GB
            # 日志 → RSS 5 GB+、数十分钟不返回），而全量流式扫仍要 O(n) 磁盘 IO
            # 且日志无上界增长（~2 条/s）→ 随运行时长线性劣化。见 _log_scale。
            "tombstones": self._log_scale(self.deletions_log)["events"],
            "audit_events": audit["events"],            # 超阈值时为估算值
            "audit_events_exact": audit["exact"],       # False = 上面是估算，非精确
            "audit_bytes": audit["bytes"],              # 量级看这个（O(1) 精确）
            "audit_events_note": audit.get("note"),
            # 轮转面（有界性证据）：活动文件 ≤rotate_bytes、分片 ≤keep_shards
            "audit_shards": audit["shards"],            # 归档分片数
            "audit_total_bytes": audit["total_bytes"],  # 活动 + 全部分片
            "audit_total_events": audit["total_events"],  # 全量条数（分片走索引缓存）
            "audit_total_exact": audit["total_exact"],  # False = 含超大分片的估算
            "audit_oversized": audit["oversized"],      # 超大历史分片数（待离线切分）
            "reflections": len(self.last_d_records()),
            # 七件套覆盖度（第 5 篇）：目标槽 + 近期事件窗口
            "goals": {"total": len(self.list_goals()),
                      "active": len(self.active_goals(limit=0))},
            "recent_events": len(self.recent_events(limit=0)),
            # 写保护 + 主动遗忘面（可审计；ids 列表不塞进健康度，避免膨胀）
            "protection": {k: v for k, v in self.protect_stats().items()
                           if k not in ("ids", "immutable_ids")},
            "forgetting": forgetting.summary(self),
            # 身份特征识别（智能论 v3.4 位置效应 + 扮演论三接口）
            "identity": identity.summary(self),
            # 节点间自动冲突检测（三级决策：情绪 → 反思 → 递归反思）
            "consistency": consistency.summary(self),
            # 独立元认知（观察自身认知的二阶单元，不参与裁决）
            "metacognition": metacognition.summary(self),
            # 自我状态层（薄自我 + 富索引：九项自我信息的一致性载体）
            "self_state": self_state.summary(self),
            # 演化账本（md 载体：每一次修改 = 补一条缺失条件，记录规律与状态）
            "evolution": evolution.summary(self),
            # issue #677 P2：索引落盘的**异步可读面**（脏条数 / 后台线程是否活着 /
            # 最近一次后台失败）。后台失败冒不到任何调用方，体检面是它的唯一出口
            # ——「容忍 ≠ 静默」（N225）在异步化后的落点。
            "index_flush": self.flush_state(),
        }
        return h

# 生效条件：无前置；遍历 self.index["nodes"] 按 e.get("role") 或 "(none)" 计数，返回 role → 计数 dict（不过滤、不排序）；
    def _role_counts(self):
        c = {}
        for e in list(self.index["nodes"].values()):
            r = e.get("role") or "(none)"
            c[r] = c.get(r, 0) + 1
        return c


# ==========================================================================
# 记忆 OS #2 · 权限模型（公开知识 / 私有记忆隔离）
# ==========================================================================

    # ============ 8. 嵌套子图 + 关系链（结构要素的可递归化 / 因果链＝条件链）============

# 生效条件：当 node_id 传入时，以 max_depth（默认 None）原样调用 subgraph.expand 并返回其结果；本函数不改变参数；
    def subgraph_expand(self, node_id, max_depth=None):
        """递归展开嵌套子图：`max_depth=None` 数据驱动（展开到自然耗尽）。"""
        return subgraph.expand(self, node_id, max_depth=max_depth)

# 生效条件：当 node_id 传入时，以 max_depth（默认 None）原样调用 subgraph.flatten 并返回其结果；本函数不改变参数；
    def subgraph_flatten(self, node_id, max_depth=None):
        """摊平为「节点 + 对称父子边」（part_of / parent_of）。"""
        return subgraph.flatten(self, node_id, max_depth=max_depth)

# 生效条件：当 limit 传入时，以 limit（默认 50）调用 subgraph.validate 并返回其结果；本函数不改变参数；
    def subgraph_validate(self, limit=50):
        """树一致性：多父 / 环 / 悬空 / 自环（不一致 → 该层判定应退回 DEFER）。"""
        return subgraph.validate(self, limit=limit)

# 生效条件：无输入形参；调用 subgraph.roots(self) 并返回其结果；
    def subgraph_roots(self):
        return subgraph.roots(self)

    # ---- 主动遗忘（写入侧三问闸门）+ 写保护盘点 ----

# 生效条件：以 autonomy_modes.decide(B_MERGE) 判定——ALLOW 返回 None（调用方照旧执行合并原语，merge 裁决本身一字不改）；FORBID 返回 verdict="FORBID"/moved_to="autonomy_forbidden" 的终态；CONFIRM 经 autonomy_modes.propose_mutation 出变更单（目标 tgt、后像 content、复现参数 override/session 入载荷 meta）并返回 verdict="CONFIRM"/moved_to="review_queue" 的终态（**不调用任何合并原语、不落盘**）；
    def _autonomy_gate_merge(self, node_id, tgt, content, kw, primitive,
                             reason="", gate=None, sensitivity=None):
        """三档自治档位在 **B 合并**出口的判定单点（设计 §三：变更确认档需确认）。

        为什么是单点：合并的**两个落点**（`writelimit.check` 的 CONVERGE →
        `converge_into`、`forgetting.assess` 的 MERGE → `reinforce`）都必须
        过同一判据——两处各写一份必然漂移；且判定必须晚于**各自的裁决**
        （限流闸 / 遗忘三问），档位不参与裁决（纯加严）。

        变更单载荷：动作类 B · 目标 tgt · 后像 = 本次新内容 · 理由 · 复现参数
        （override/session——merge 原语的两个非默认槽，裁决 accept 时按此重放）。
        提议者/会话由 propose 的库端快照自动归属（`actor`/`session` 字段）。

        issue #424：出单密级必须是**源写入的有效密级**（`sensitivity` 形参，由调用方
        传入已解析的 `_sens_eff`＝声明值 ∨ 继承源节点密级），**不得**回落声明值
        `kw.get("sensitivity")`——同 id 改写不重传 sensitivity 是本仓常态（None），
        那会让 `MdCGSecure.propose` 按**合并目标** id 继承目标密级，把 private/
        restricted 单记成 internal；accept 重放时降密级闸按同档放行，高密级正文
        以聚合行明文并入目标节点（无令牌访客可读）。
        """
        from . import autonomy_modes as _am
        # 资格在先（纯加严）：合并落盘时 reinforce/converge_into 内部的
        # guard_overwrite 若会拒（受保护/越权），必须在**出单之前**照样拒——
        # 否则一次本该报错的合并会变成「静默入队」。
        self.write_qualify(tgt, override=bool(kw.get("override")),
                           actor=self.actor)
        dec = _am.decide(_am.B_MERGE)
        if dec["decision"] == _am.ALLOW:
            return None
        aut = {"mode": dec["mode"], "action": dec["action"],
               "action_name": dec["action_name"], "decision": dec["decision"]}
        if dec["decision"] == _am.FORBID:
            # 形态对齐原 MERGE 出口（gate / merged_into 两键照带）：调用方按
            # 「gate.reason」取值读判断依据的既有读法不因本闸断裂。
            # 协议 gate_gated：WRITE_TRIO + (gate, verdict)。此前只有 verdict/gate
            # 而无三键 ⇒ 按 committed 判落盘的调用方读不到键（同族缺口，本批补齐）。
            return {"ok": False, "id": node_id, "committed": False,
                    "verdict": "FORBID", "node_id": node_id, "gate": gate,
                    "merged_into": tgt, "moved_to": "autonomy_forbidden",
                    "autonomy": aut, "hint": dec["hint"]}
        # 队列的层闸（MdCGSecure.propose）按**目标节点的真层**校验：合并落点
        # 本来就是目标层，用调用方声明的层会让闸与落点错位（issue50 前车：
        # 校验层与落盘层错位会造死提案）。
        tlayer = ((self.index.get("nodes") or {}).get(tgt) or {}).get("layer") \
            or ((self.get(tgt) or {}).get("frontmatter") or {}).get("layer") \
            or "contextual"
        pay = _am.mutation_payload(
            _am.B_MERGE, tgt, after=content,
            reason=reason or ("档位确认（变更确认档）：新写入内容并入既有节点 %s"
                              "（原语 %s）" % (tgt, primitive)),
            primitive=primitive,
            meta={"override": bool(kw.get("override")),
                  "session": _writer_session(self, kw)})
        # issue #424：声明值（kw.get）只是**入口**；这里必须用源写入的有效密级。
        sens_eff = (sensitivity if sensitivity is not None
                    else kw.get("sensitivity"))
        pr = _am.propose_mutation(self, _am.B_MERGE, tgt, payload=pay,
                                  layer=tlayer,
                                  sensitivity=sens_eff, info=True)
        # 协议 gate_gated：同上补三键（ok=True=已受理待审，与写链面口径一致）
        # issue #426-A：入队回执透出 dedup 归因。
        return _am.apply_dedup(
            {"ok": True, "id": node_id, "committed": False,
             "verdict": "CONFIRM", "node_id": node_id, "gate": gate,
             "merged_into": tgt, "moved_to": "review_queue",
             "pid": pr["pid"], "mutation": pay, "autonomy": aut,
             "hint": "%s 本次未合并：变更单已入审核队列（pid=%s，目标 %s，"
                     "新内容随单）。" % (dec["hint"], pr["pid"], tgt)}, pr)

# 生效条件：以 forgetting.prior_node 判「同 id 已存在」（存在=C 改写、不存在=A 新增）后交 autonomy_modes.decide 判定——ALLOW 返回 None（调用方照旧 add 落盘，逐位不变）；FORBID 返回 ok=False/verdict="FORBID"/moved_to="autonomy_forbidden" 的终态（fail-closed，不落盘、不出单）；CONFIRM 先经 self.write_qualify 跑既有资格探针（受保护/越权覆写照旧当场抛出、不静默入队）再经 autonomy_modes.propose_mutation 出变更单并返回 ok=True/verdict="CONFIRM"/committed=False/moved_to="review_queue" 的终态（**不落盘**）；既有节点（C 改写）confirm/plan 两档出单、full 档放行；新节点（A 新增）confirm/full 两档放行、plan 档 FORBID（计划外零变更）；
    def _autonomy_gate_rewrite(self, node_id, content, layer, kw,
                               override=False, reason="", gate=None):
        """三档自治档位在 **gated 面「C 改写 / A 新增」**出口的判定单点。

        为什么要它（补强批次 2026-10-02，复核发现 1/2）：`gated=true` 的写入
        在上游 `writepipe._gate_gated` 是**替代执行路径**（`remember_gated`
        自行落盘后直接返回终态，链尾 `_gate_autonomy` 根本不执行）——而
        `remember_gated` 的 ACCEPT 分支此前**无任何档位判据**、直调 `self.add`：
        缺省（confirm）档对**既有 node_id 的覆写**直接落盘（不出变更单）、
        计划档对**新 node_id** 也照样写入。二者都与设计 §三（C=需确认、
        计划外零变更）相抵。本方法是该面**唯一**的档位判定点（与写链
        `writepipe._gate_autonomy`、合并面 `_autonomy_gate_merge` 同口径）。

        位置（纯加严，设计 §三 硬约束②）：遗忘闸四态裁决（`forgetting.assess`）
        之后、`self.add` 落盘之前；档位**不参与**裁决、也不放宽任何既有判据。

        动作类判定：`forgetting.prior_node(self, node_id)` 同 id 存在 ⇒
        **C 改写**；不存在 ⇒ **A 新增**——判据复用同一单点，不另写一份存在性判据。

        资格在先：既有节点出单**之前**先 `self.write_qualify`（与 add 内部同一批
        protect 单点，只判不写）——受保护/越权覆写照旧当场 `ProtectionError`/
        `AccessDenied`，不会变成「静默入队」（放宽既有判据）。

        载荷 meta（复现原动作）：取**写链同一份白名单** `writepipe.
        _AUTONOMY_META_KEYS`（延迟导入，单一真源），并补 gated 面独有的 fm 扩展键
        `role`——直写路径 `self.add(..., **kw)` 会把 role 经 add 的 `**extra`
        落 fm，重放不带就会「出单→确认→写」与直写两条路径 fm 不等价。
        边界（如实）：`kw` 里的 `session` 不在本白名单内、且执行桥会把它
        收进 B 原语的 session 槽（C 面不复现）——当前两个 gated 调用点
        （`writepipe._gate_gated` / `mcp_server.mdcg_remember`）都不传 session。

        返回形态：出单 = `ok=True/committed=False/moved_to="review_queue"`
        且带 pid（口径同写链 `_gate_autonomy`）；FORBID = `ok=False/
        moved_to="autonomy_forbidden"`（口径同写链 A 面）；ALLOW = `None`
        （调用方原路落盘，行为逐位不变）。
        """
        from . import autonomy_modes as _am
        # 载荷 meta 白名单的单一真源在写链（写面唯一定义处）；延迟导入防循环。
        from . import writepipe as _wp
        prior = forgetting.prior_node(self, node_id)
        action = _am.C_REWRITE if prior is not None else _am.A_ADD
        if prior is not None:
            # 资格在先（纯加严）：同 `_autonomy_gate_merge` / `writepipe.
            # _gate_autonomy`——覆写的层闸/写保护闸住在 `self.add` 内部，档位
            # 先出单会把一次本该报错的覆写变成「静默入队」（放宽既有判据）。
            self.write_qualify(node_id, target_layer=layer,
                               override=bool(override), actor=self.actor)
        dec = _am.decide(action)
        if dec["decision"] == _am.ALLOW:
            return None
        aut = {"mode": dec["mode"], "action": dec["action"],
               "action_name": dec["action_name"], "decision": dec["decision"]}
        if dec["decision"] == _am.FORBID:
            # 协议 gate_gated 需三键中的 id（此处此前只给 node_id）
            return {"ok": False, "id": node_id, "verdict": "FORBID", "node_id": node_id,
                    "committed": False, "gate": gate,
                    "moved_to": "autonomy_forbidden", "error": "autonomy_forbid",
                    "autonomy": aut, "hint": dec["hint"]}
        meta = {k: kw[k] for k in _wp._AUTONOMY_META_KEYS
                if kw.get(k) is not None}
        if kw.get("role") is not None:
            meta["role"] = kw["role"]
        if override:
            meta["override"] = True
        pay = _am.mutation_payload(
            action, node_id, after=content,
            reason=reason or ("gated 面覆写（gated=true / remember_gated 对既有"
                              "节点 %s 的 %s）" % (node_id, _am.ACTION_NAMES[action])),
            primitive="add", meta=meta)
        pr = _am.propose_mutation(self, action, node_id, payload=pay,
                                  layer=layer,
                                  sensitivity=kw.get("sensitivity"), info=True)
        # 协议 gate_gated 需三键中的 id（同上）
        # issue #426-A：入队回执透出 dedup 归因。
        return _am.apply_dedup(
            {"ok": True, "id": node_id, "verdict": "CONFIRM", "node_id": node_id,
             "committed": False, "gate": gate, "moved_to": "review_queue",
             "pid": pr["pid"], "mutation": pay, "autonomy": aut,
             "hint": "%s 本次未落盘：变更单已入审核队列（pid=%s，目标 %s）。"
                     % (dec["hint"], pr["pid"], node_id)}, pr)

# 生效条件：node_id 不在索引中（新节点）时返回 None（新写入面没有「既有资格闸」，其层闸由落盘面把守）；在索引中时以 override=False 跑 protect.guard_overwrite（既有节点覆写前的统一双闸：principal 层闸按**既有节点真层** + 引擎级写保护闸）与（target_layer 非空且与真层不同时）protect.guard_move（受保护节点移出保护层的降级闸），任一拒绝抛出的 AccessDenied 一律照抛、ProtectionError 仅在 override 为假时照抛（override 为真时放行——真实写入那一次会带授权并写快照，本探针**不写快照**）；全部通过返回 None；本函数不落盘、不改索引、不写任何快照；
    def write_qualify(self, node_id, target_layer=None, override=False,
                      actor=None):
        """既有节点写面的**资格探针**（三档自治：档位判定必须晚于既有资格闸）。

        为什么要它（纯加严，设计 §三 硬约束②）：写面落盘时的两道资格闸
        ——`protect.guard_overwrite`（层闸 + 写保护闸）与 `protect.guard_move`
        （降级闸）——住在 `MdCG.add` **内部**。若档位闸在 add 之前就判「出变更
        单」，一次本该被拒的越权/受保护覆写就从 `AccessDenied`/`ProtectionError`
        变成「静默入队」——那是**放宽既有判据**（未授权者凭空获得一个排单出口）。
        故档位判定前先用**同一批单点**跑一遍资格：判据只有一份（protect 的那些
        单点），这里只负责按 add 的次序与范围调用它们。

        无副作用边界（如实）：override=False 时 guard_write/guard_move 只判不写；
        override=True 的情形**不由本探针**产生快照——快照归真实写入那一次
        （`_allow` → `_protected_history`）。故本探针不得被当作「授权检查」以外的
        用途（它不建目录、不落文件、不动索引）。
        """
        e = (self.index.get("nodes") or {}).get(node_id)
        if not e:
            return None
        if target_layer and str(e.get("layer") or "") \
                and str(e.get("layer")) != str(target_layer):
            try:
                protect.guard_move(self, node_id, target_layer, override=False,
                                   actor=actor)
            except protect.ProtectionError:
                if not override:
                    raise
        try:
            # 层闸按**既有节点真层**解析（layer=None ⇒ protect._resolve_target
            # 取索引/ fm 的真层）——与 add 的 N221 跨层覆写同口径（源层在先）。
            protect.guard_overwrite(self, node_id, override=False, actor=actor)
        except protect.ProtectionError:
            if not override:
                raise
        return None

# 生效条件：kw 中 gated 为假值时旁路直接 ACCEPT 写入并返回 bypass；否则 writelimit.check 非 None 时按 CONVERGE→MERGE 并经 converge_into（带 session 归属）并入 target、DROP/DEFER 只记 forgetting 日志，无限流拦截时按 forgetting.assess 的四态处理（ACCEPT **先过档位闸 `_autonomy_gate_rewrite`**——既有 node_id ⇒ C 改写（confirm/plan 出单且不落盘、full 放行）、不存在 ⇒ A 新增（confirm/full 放行、plan fail-closed `autonomy_forbidden`），放行才走 add——issue50-d：落盘 importance 恒等于裁决 imp["score"]（hint 或启发式）并落 importance_source（"hint"|"heuristic"），add 的自动保护位只认显式声明；MERGE 走 reinforce（带 content 与 session，返回体带 content_sink 去向）；DROP 经 forgetting.record_drop 落去向留痕并带 dropped 去向单；DEFER 不落盘、经既有入队单点 self.propose 把**正文 + 声明 meta（**kw）+「为何待定」**送进审核队列（返回体带 proposed=pid；node_id 非字符串时兜底成内容派生 id 并写 proposed_id_fallback），并照旧只记 forgetting 留痕）。
    def remember_gated(self, node_id, content, layer="contextual", **kw):
        """写入情景层记忆前的**主动遗忘闸门**：三问 → 四态。

        理论：J 判断引擎 9-10 档「独立元认知 + 主动遗忘」；
        prefeed（新奇检测）/ pattern_separation（相似分离）/ nightly_cleanup
        三者的**写入侧前置版**——不等夜间整理，写之前就裁决。

        ACCEPT 写入 / MERGE 并入既有（不新增，强化既有节点）/
        DROP 丢弃（低熵噪音）/ DEFER 待定（不写）。
        四种结果都写进 `_forgetting.jsonl`，可审计。

        issue50-b（2026-10-01）：DEFER 此前**只留一行痕**——不落盘、无收件箱。
        issue50-a 把半重复判 DEFER 后，这条出口的语义（「待定**复核**」）与
        实际（静默不记）分叉：噪声缺陷会换成「不落盘且无收件箱」缺陷。故
        DEFER 出口接线**既有入队单点** `self.propose`（与审计/策略闸
        `writepipe._gate_audit`、一致性闸 `_gate_consistency` 同一条链、同一
        payload_hash 幂等对账）：正文随提案进审核队列，裁决 accept 即落盘；
        「为何待定」写进提案记录的 `extra.defer_reason`（propose 的既有任意槽，
        不新增队列字段/队列类型）。

        issue50-c F1（2026-10-01，扩面修）：入队**只带 content/layer/sensitivity**，
        调用方声明的其余 meta 全丢——accept 只能从队列记录取值，故「同一声明」下
        DEFER→accept 落盘的节点比直接 ACCEPT 少 tags/condition_space/
        verification_basis/non_applicable_conditions/derived_from/relation/role
        （实测 tags=[] 而对面有值、derived_from 缺失、bucket_zh 因 tags 空而不生成）。
        处置：入队时把本闸收到的 meta 一并落进队列记录（`**kw` → `self.propose`，
        口径与直接 ACCEPT 的 `add(**kw)` 同源），accept 分支既有的
        `tags=/condition_space=/**extra` 映射即把它写回节点 fm——**两条路径元数据
        等价**，且 review_decide 无需改动。

        issue50-c F2（2026-10-01）：`node_id=None` 时 propose 造 pid 的
        `node_id + str(…)` 抛 TypeError；按仓内既有形态（`forgetting._prefeed_id`）
        兜底成内容派生 id，不崩且非静默（返回体 `proposed_id_fallback`）。

        接线只覆盖**本闸自己**的 DEFER——
        writelimit 限流 DEFER 在上方已 return（其语义是「先别写」，原文在
        recent 时间线，不是内容待定），gated=False 旁路与 ACCEPT 后因
        on_conflict=defer 降级的 DEFER（`out["conflict"]`）都不在此列。

        B3（2026-09-30）：MERGE 分支此前**不把 content 往下传**（`reinforce`
        也没有该槽）——近重复的第二次写入，其新正文 100% 丢弃，只有既有节点
        被强化；现传 content + session，新正文按目标缺的行追加为聚合行落盘，
        返回体带 `content_sink`（写进哪个节点/哪一行）；DROP 分支（内部确定性
        来源，`assess` :214 先于 MERGE）把新正文全文与去向记进 `_forgetting.jsonl`
        并返回 `dropped` 去向单（trace_id/sha1/检索入口）。两条分支都有处置。
        H3：合并时把写入方会话归属并列落目标 fm（`fm.merge_sources`）。

        issue50-d（2026-10-02）：ACCEPT 分支**落盘=裁决值**——此前「hint 非
        None 才透传」的口径把启发式裁决值（0.84/0.71 量级，隔离沙箱实证）
        全部丢在闸门上，落盘一律默认 0.5；现无条件落 `imp["score"]` 并按
        `imp["from"]` 落 `importance_source`（"hint"|"heuristic"，进 fm 与
        索引条目）。`add` 的自动保护位只认显式声明：heuristic 过线只落分、
        不打保护位——由此审计面文案（assess 保护分支按 from 分叉）、落盘分、
        保护位三者首次同源一致。外部基准（hive-memory-bench v1.0）测得 L3
        使用端损耗 3-4/19：本批让重要度轴带电（排序次级键从此拿到真分）。

        补强批次（2026-10-02，复核发现 1/2 的收口）：ACCEPT 分支此前**无任何
        档位判据**、直调 `self.add`——`gated=true`（插件自动记忆主写入通道）
        在缺省 confirm 档对既有 node_id 直接覆写（不出变更单）、在计划档对新
        node_id 也照样写入。现该分支落盘前先经 `_autonomy_gate_rewrite`
        （gated 面档位判定单点，与写链 `writepipe._gate_autonomy` 同口径、
        同一存在性单点 `forgetting.prior_node`）：C 改写 confirm/plan 出单、
        full 放行；A 新增 confirm/full 放行（行为逐位不变）、plan fail-closed。
        出单前先跑 `write_qualify` 资格探针——受保护/越权覆写照旧当场拒，
        不因「改为入队」而放宽既有判据（纯加严）。出单/拒绝都写一行
        `_forgetting.jsonl`（verdict=CONFIRM/FORBID + hint），可审计。
        """
        role = kw.get("role")
        vb = kw.get("verification_basis")
        hint = kw.pop("importance_hint", kw.get("importance"))
        gated = kw.pop("gated", True)
        override = kw.pop("override", False)
        do_consistency = kw.pop("consistency", False)
        on_conflict = kw.pop("on_conflict", "defer")
        # ⑤ 空值语义哨兵（2026-09-30）：入参里的 `non_applicable_conditions`
        # 若只含哨兵（`["无"]` / `["（无）"]`…），按未声明处理——它会被
        # `mdcg.add` 原样并进新节点的负条件，单字词「无」命中既有「约束：无」
        # 即得覆盖率 1.0 → 无条件 condition_clash。判据复用单点
        # `_is_null_condition`，不另写一份。
        if "non_applicable_conditions" in kw:
            kw["non_applicable_conditions"] = [
                x for x in (kw.get("non_applicable_conditions") or [])
                if not _is_null_condition(x)]
        if not gated:
            return {"verdict": "ACCEPT", "bypass": True, "gate": None,
                    "node_id": node_id,
                    "written": self.add(node_id, content, layer=layer,
                                        override=override, **kw)}
        # 流水污染治理（写入侧前置限流，工程策略独立于三问裁决）：
        # 同源频率限制 → DEFER；同构聚合 → 并入既有节点（不新增）。
        # 只拦 contextual（自动写入落层），knowledge 手动纪律写入不受限；
        # DEFER 的原始事件仍在 recent log 时间线，可追溯不丢失。
        # issue #345（2026-10-15 DSH 端）：限流闸要的是**有效**密级，不是声明值。
        # 同 id 改写既有节点而不重传 sensitivity（LLM 代理更新记忆通常不带）时，
        # 有效密级要等到更下游的 `MdCG.add` 里才由 `_write_sensitivity` 继承得出——
        # 限流闸若只拿声明值，会对「实际是加密级」的这次写入照常记账，把该内容的
        # 去数字明文骨架落进 `_writelimit.json`（sens=null），而节点正文本身是密文。
        # 此处复用 #297 的同一单点**提前**解析：声明值原样返回；未声明且有既有
        # 节点则继承其密级（索引快照，免读盘免解密）；无 node_id 维持原状（None，
        # 与修前逐位一致）。既有节点密级判不了时 fail-closed 抛 AccessDenied——
        # 与 add 内同口径，只是提前到**记账之前**：先算清这次写入是什么密级再落账。
        _dec = kw.get("sensitivity")
        if _dec:
            _sens_eff = _dec
        elif node_id and hasattr(self, "_write_sensitivity"):
            # 单点在 MdCGSecure（加密发生的地方）。MdCGOS / MdCG 基类无加密，
            # 也就没有「继承既有密级」这一列——保持修前行为（声明值），
            # 否则基类实例直接 AttributeError（全量 14 项红的现场教训）。
            _sens_eff = self._write_sensitivity(node_id, None)
        else:
            _sens_eff = None
        lim = writelimit.check(self, content, layer=layer, role=role,
                               node_id=node_id, importance_hint=hint,
                               # issue #313：声明密级随签名记账。缺这一行的后果：
                               # 台账 sens 恒 null，且加密级的**明文骨架**照落
                               # （后者由 writelimit._is_encrypted_level 收口）。
                               sensitivity=_sens_eff)
        if lim is not None:
            if lim["verdict"] == "CONVERGE":
                tgt = lim["target"]
                # 三档自治批次②：档位判定在**限流闸裁决之后、合并原语之前**。
                _ag = self._autonomy_gate_merge(node_id, tgt, content, kw,
                                               primitive="converge_into",
                                               gate=lim,
                                               # issue #424：出单密级＝源写入有效密级，
                                               # 不取声明值（同 id 改写常态为 None）。
                                               sensitivity=_sens_eff)
                if _ag is not None:
                    forgetting.log(self, {"t": time.time(), "node_id": node_id,
                                          "layer": layer,
                                          "verdict": _ag["verdict"],
                                          "reason": _ag["hint"],
                                          "limiter": lim.get("limiter"),
                                          "actor": self.actor})
                    return _ag
                # issue #348-B：CONVERGE 的读改写整段在跨进程锁内。
                with merge_rmw_lock(self):
                    _conv = writelimit.converge_into(
                        self, tgt, content, override=override,
                        actor=self.actor, session=_writer_session(self, kw),
                        # #148（2026-10-12）：add-路径 CONVERGE 同款接线——
                        # 缺此行则该路径拿不到 incoming 密级、降密级 fail-closed 失效。
                        # issue #397：**形参接上了还不够，取的对象也得对**——必须传
                        # **有效密级** `_sens_eff`（声明值 ∨ 继承既有节点密级），
                        # 而不是声明值：「同 id 改写 + 不重传 sensitivity」是本仓常态，
                        # 那种情形下 `kw.get("sensitivity")` 为 None ⇒
                        # `merge_downgrades(target, None)` 按 DEFAULT 处理 ⇒ 恒 False
                        # ⇒ restricted 明文并入 internal（本处即报告的第 3 落点，P1）。
                        sensitivity=_sens_eff)
                out = {"verdict": "MERGE", "node_id": node_id,
                       "merged_into": tgt, "gate": lim,
                       "converged": _conv}
                fv = "MERGE"
            elif lim["verdict"] == "DROP":
                # 精确重复（与既有节点正文一致）：零新信息，交回旧闸门
                # DROP 语义——不落库、不追加、不强化既有
                out = {"verdict": "DROP", "node_id": node_id, "gate": lim}
                fv = "DROP"
            else:                                    # DEFER
                out = {"verdict": "DEFER", "node_id": node_id,
                       "gate": lim}
                fv = "DEFER"
            forgetting.log(self, {"t": time.time(), "node_id": node_id,
                                  "layer": layer, "verdict": fv,
                                  "reason": lim.get("reason", ""),
                                  "limiter": lim.get("limiter"),
                                  "actor": self.actor})
            return out
        verdict = forgetting.assess(self, content, layer=layer, role=role,
                                    verification_basis=vb, importance_hint=hint,
                                    node_id=node_id)
        v = verdict["verdict"]
        out = {"verdict": v, "node_id": node_id, "gate": verdict}
        # issue143-FIX(item1)：落盘=裁决值收口到四态分派之前——DEFER 经审查队列
        # 往返后仍须带裁决真分与来源，不得回落 add 缺省 0.5 / importance_source=None。
        kw["importance"] = verdict["importance"]["score"]
        kw["importance_source"] = verdict["importance"]["from"]
        if v == "ACCEPT":
            # issue50-d（2026-10-02）：**落盘=裁决值**。此前「hint 非 None 才
            # 透传」的口径把启发式裁决值全部丢在闸门上——隔离沙箱实证：
            # u_heur_new 裁决 0.837/落盘 0.5、t_heur 裁决 0.711/落盘 0.5，落盘
            # 重要度不携带任何区分信息（启发式全 0.5、插件 hint 通道全 0.6），
            # 排序/使用端拿不到真分。现无条件落 `imp["score"]`（hint 或启发式，
            # 均为 assess 实际使用的裁决值，含 0~1 裁剪），并按裁决来源落
            # `importance_source`（"hint"|"heuristic"）进 fm 与索引条目——
            # add 的自动保护位据此只认显式声明（heuristic 过线只落分、不打
            # 保护位，与裁决②一致；writelimit 的保护豁免仍读原始 hint，不受
            # 本批影响）。
            kw["importance"] = verdict["importance"]["score"]
            kw["importance_source"] = verdict["importance"]["from"]
            kw["importance"] = verdict["importance"]["score"]
            # 三档自治批次②补强（2026-10-02）：**gated 面的 C 改写 / A 新增档位
            # 判定**。此前本分支直调 `self.add`——`gated=true` 的覆写在确认档
            # 不落任何档位判定就覆写既有节点（复核发现 1：插件自动记忆的主写入
            # 通道可旁路确认档），计划档的新增也不被拦（发现 2）。判定与写链
            # `writepipe._gate_autonomy` **同口径**、同一存在性单点
            # （`forgetting.prior_node`）：既有 node_id ⇒ C 改写（confirm/plan
            # 出单、full 放行）、不存在 ⇒ A 新增（confirm/full 放行、plan
            # fail-closed）；出单前先跑 write_qualify 资格探针（受保护/越权覆写
            # 照旧当场拒，不静默入队）。位置在 importance 落盘值写入之后，故
            # 变更单载荷带的是**裁决值**（issue50-d 同源口径）。
            _ag = self._autonomy_gate_rewrite(node_id, content, layer, kw,
                                              override=override, gate=verdict)
            if _ag is not None:
                forgetting.log(self, {"t": time.time(), "node_id": node_id,
                                      "layer": layer,
                                      "verdict": _ag["verdict"],
                                      "reason": _ag["hint"],
                                      "importance": verdict["importance"],
                                      "entropy": verdict["entropy"],
                                      "actor": self.actor})
                return _ag
            # issue #361（2026-10-17 DSH 端）：闸门判定的**去向必须可观测**。
            # 报告病灶：BLINDSPOT（consistency.check 的 comparable==0，检测前提不
            # 存在）经 add 的 on_conflict="defer" 出口返回 None，本处就地改写
            # verdict="DEFER" 后**既不落盘也不入队**，返回体只剩
            # verdict/node_id/gate/written=None——无 moved_to、无 pid、无 reason，
            # 调用方无法重试也无法追溯（实测《民法典》批量 200/200 静默丢失，且
            # 空库自我维持：comparable 恒 0，下一条照样丢）。处置分两层：
            #   ① **判定层不动**（BLINDSPOT 仍是 BLINDSPOT，四态诚实，只读 check
            #      面一字不改）；
            #   ② **路由层对齐写链** `writepipe._gate_consistency`（issue #26 口径）：
            #      BLINDSPOT 恒放行落盘（判据同源，已由 MdCG.add 收口），REJECT
            #      仍按 on_conflict 处置。
            # `consistency_out` 是 #361 新开的**只读回填槽**（由 MdCG.add 写入、
            # 本处读出）：两条出口都能把本次判定带回调用方，不让「无法比对」变成
            # 「无声消失」。
            _cgate = {}
            try:
                out["written"] = self.add(node_id, content, layer=layer,
                                          override=override,
                                          consistency=do_consistency,
                                          consistency_out=_cgate,
                                          on_conflict=on_conflict, **kw)
            except consistency.ConsistencyError as e:
                v = out["verdict"] = "DEFER"
                out["conflict"] = {"verdict": e.verdict, "reason": e.reason,
                                   "conflicts": e.conflicts}
                # 去向词复用写链既有 token（writepipe._gate_consistency 的
                # conflict_rejected），不新造词表。
                out["moved_to"] = "conflict_rejected"
                out["reason"] = e.reason
            else:
                # 口径：**闸门有读数才随体带回**——verdict=ACCEPT（无冲突）时不新增
                # 键，让「无冲突写入」的报文与改动前**逐位一致**（不动面对拍
                # `md_cg/test_mode_parity.py` 的 Q 组即以此为判据：对 HEAD 导出树
                # 逐项对拍，白名单外的任何新键都会转红）；REJECT/DEFER/BLINDSPOT
                # 三个非平凡态一律可见。键名与 `writepipe._executor` 的
                # `out["consistency"]` 同义——同一语义在两个落盘面用同一个键。
                _cvd = _cgate.get("consistency")
                if _cvd is not None and _cvd.get("verdict") != "ACCEPT":
                    out["consistency"] = _cvd
                if out.get("written") is None:  # on_conflict=defer 且 REJECT
                    v = out["verdict"] = "DEFER"
                    # 去向词同 mcp_server 的 conflict_deferred（2026-10-12 设计者
                    # 裁定）——「被冲突闸挡下、未进任何队列」。此前本出口无去向键，
                    # 判 committed 的调用方读不出「未提交」（#109 的同一面）。
                    out["moved_to"] = "conflict_deferred"
                    out["reason"] = ((_cgate.get("consistency") or {}).get("reason")
                                     or "节点间冲突检测未通过（on_conflict=defer）")
                else:
                    # 落盘成功 → 签名→节点映射兜底回填（同构聚合的锚点）
                    # issue #313：密级一并记账（加密级由原语内部跳过签名）
                    writelimit.record_accepted(self, node_id, content,
                                               # issue #345：与上方 check 同一
                                               # **有效**密级（单点已解析）——声明值在
                                               # 「同 id 改写 + 未声明」路径上不是有效密级。
                                               sensitivity=_sens_eff)
        elif v == "MERGE":
            tgt = verdict["redundancy"]["with"]
            # 三档自治批次②：档位判定在**遗忘闸四态裁决之后、合并原语之前**
            # （纯加严——裁决仍归 forgetting.assess，档位只决定「立即合并」还是
            # 「出变更单」）。合并对象为空（tgt 假值）时不上报变更单：原路径
            # 的 reinforce 也只在 tgt 为真时执行，档位不得把「无事发生」变成
            # 「一张凭空指向空目标的单」。
            if tgt:
                _ag = self._autonomy_gate_merge(node_id, tgt, content, kw,
                                                primitive="reinforce",
                                                gate=verdict,
                                                # issue #424：同 CONVERGE 支。
                                                sensitivity=_sens_eff)
                if _ag is not None:
                    forgetting.log(self, {"t": time.time(), "node_id": node_id,
                                          "layer": layer,
                                          "verdict": _ag["verdict"],
                                          "reason": _ag["hint"],
                                          "importance": verdict["importance"],
                                          "entropy": verdict["entropy"],
                                          "actor": self.actor})
                    return _ag
            out["merged_into"] = tgt
            # B3 ②（2026-09-30）：把**新正文**与写入方归属一并传下去。此前只传
            # tgt——调用方手上正握着 content 与 node_id 却不往下传，reinforce 写回
            # 既有正文，新值 100% 丢弃（探针实测：近重复第二次写入的关键值全库
            # 0 命中、目标正文逐字节未变）。返回体带 content_sink（新正文去向：
            # 写进哪个节点/哪一行）+ source（归属），调用方不必猜。
            # issue #348-B：MERGE 读改写整段在跨进程锁内（fsutil.merge_rmw_lock
            # 单点）。tgt 为空时沿用旧行为（不调用原语、reinforced 为 None）。
            if tgt:
                with merge_rmw_lock(self):
                    out["reinforced"] = forgetting.reinforce(
                        self, tgt, override=override, actor=self.actor,
                        content=content, session=_writer_session(self, kw),
                        # issue #315：#148 的降密级 fail-closed 判据在 forgetting.reinforce
                # 内（security.merge_downgrades 单点），但它**依赖这个形参**——不传
                # 则取缺省 None，merge_downgrades(target, None) 恒 False ⇒ 判据放行，
                # 声明 private 的正文以聚合行并入 internal 节点、按 internal 明文存续。
                # 同函数 CONVERGE 支（:4865）已接线，本支此前漏接。
                # issue #397：**接了、但取错了对象**——必须传有效密级 `_sens_eff`。
                # #315 修的是「形参根本没传」，本条修的是「传的是声明值」；两者叠加
                # 才是完整接线：不重传 sensitivity 的同 id 改写（常态）声明值为 None
                # ⇒ 判据恒 False ⇒ private 明文以聚合行并入 internal，internal 档读者
                # 可读回全文（本处即报告的第 2 落点，P0）。
                sensitivity=_sens_eff,
                # #417（2026-10-16）：**来源节点 id**（本函数形参 node_id＝本次写入的
                # 节点，全程未被重绑定——已用 AST 核过绑定序）——reinforce 据此把它记进
                # 目标 fm.merge_source_ids，供两段式恢复期在**盘面**反查「内容已并入谁」。
                # 本处才是 #417 的真实落点：`_gate_gated` 在 verdict=MERGE 时先建意图、
                # 合并落盘、再 commit；崩溃落在「已落盘、未 commit」窗口时才需要这条痕迹。
                        src_id=node_id)
            else:
                out["reinforced"] = None
        elif v == "DROP":
            # B3 ④（2026-09-30）：内部确定性来源的近重复（`assess` 的 :214
            # 分支：kind==internal_deterministic 且 dup≥DUP_DROP=0.60）在
            # if/elif 链中**先于** MERGE 命中，连既有节点都不强化——新正文
            # 原先零去向（只在日志留一句「低熵噪音，不编码」）。处置：**不**
            # 追加进目标正文（保持该分支「例行输出不污染既有记忆」的既有
            # 语义），改为把新正文全文与去向目标落进 `_forgetting.jsonl`，
            # 并在返回体给可检索句柄（单点：forgetting.record_drop）。
            tgt = verdict["redundancy"]["with"]
            out["dropped"] = forgetting.record_drop(
                self, content, node_id=node_id, target=tgt, verdict=verdict,
                layer=layer,
                # issue #397：同前两处——必须传有效密级 `_sens_eff`。`record_drop` 自述
                # 「密级为加密级时不落明文」，取声明值（None）时该自述失效：private 正文
                # **全文**明文落 `_forgetting.jsonl`（content_redacted=false，本处即报告的
                # 第 1 落点，P0）。
                sensitivity=_sens_eff,
                session=_writer_session(self, kw), actor=self.actor)
        elif v == "DEFER":
            # issue50-b（2026-10-01）：遗忘闸门的 DEFER 此前只写一行
            # `_forgetting.jsonl` 留痕——**不落盘且无收件箱**（对比 DROP 分支
            # 有 `forgetting.record_drop` 留全文 + trace_id）。第①条（issue50-a）
            # 把半重复从「落成近似重复节点」改成 DEFER 之后，这条出口就会把
            # 噪声缺陷换成「静默不记」缺陷。处置：接线**既有入队单点**
            # `self.propose`——与审计/策略闸（`writepipe._gate_audit`）、一致性闸
            # （`_gate_consistency`）**同一条入队链**（不新增第二套入队实现），
            # 复用其 payload_hash 幂等对账（同内容重复写入不长第二条）。
            # 只覆盖**本闸自己的** DEFER——writelimit 限流 DEFER 在上方已 return
            # （语义是「先别写」，原文在 recent 时间线，不是内容待定）；
            # gated=False 旁路与 ACCEPT 后 on_conflict=defer 的降级 DEFER 都不走
            # 本分支（后者发生在 `if v == "ACCEPT"` 内，v 就地改写）。
            # 「为何待定」写进提案的既有任意槽 extra（不新增队列字段/队列类型，
            # 见 propose 的 `**kw → extra`）；密级随 sensitivity 一并透传，避免
            # 声明 private 在此静默降级 internal（B2 同一漏传族）。
            #
            # issue50-c F1（2026-10-01，扩面修）：此前入队只带 content/layer/
            # sensitivity，**调用方声明的其余 meta 全丢**（tags/condition_space/
            # verification_basis/non_applicable_conditions/derived_from/relation/
            # role…）。accept 只能从队列记录取值，于是「同一声明」下
            # DEFER→accept 落盘的节点比「直接 ACCEPT」少掉这些键（实测 tags=[]
            # 而对面有值、derived_from 缺失、role 缺失、bucket_zh 因 tags 空而
            # 不生成）——同一份声明的两条落地路径元数据不等价。处置：把本闸收到
            # 的那组 meta **随入队一并落进队列记录**（`**kw` 交给 `self.propose`：
            # 其形参 `tags`/`condition_space`/`sensitivity`/`verify` 落 rec 专属槽，
            # 其余键落 `extra`——与直接 ACCEPT 走 `add(**kw)` 的口径同源，不新增
            # 队列字段/队列类型）；accept 分支早已把 `rec.tags`/`rec.condition_space`
            # /`**extra` 映射回 `add`（mdcos.py:2573），故无需改 review_decide。
            #
            # issue50-c F2（2026-10-01）：`node_id=None` 时上文 `**kw` 透传依旧，
            # 但 propose 造 pid 用 `node_id + str(time.time()) + …`——None + str
            # 抛 TypeError。本闸的 ACCEPT/MERGE/DROP 三个出口都会经 `add` 对
            # 非字符串 node_id 抛 ValueError（fail-closed 既有行为），唯独 DEFER
            # 出口的入队单点会以 TypeError 崩出。处置：按仓内既有形态兜底成
            # **内容派生 id**（`forgetting._prefeed_id` 同款——forgetting.py:879
            # 对「无 id 候选」即用 `pre_<sha1[:12]>`，同一语义的单点复用），
            # 使「DEFER 有收件箱」在缺 id 时同样成立、不崩；兜底事实写进返回体
            # `proposed_id_fallback`（非静默——调用方可判、可检索），**不进
            # forgetting 留痕行**（该行形状由 issue50-b 冻结）。
            _why = "遗忘闸门：" + str(verdict.get("reason") or "待定复核")
            _dup_with = (verdict.get("redundancy") or {}).get("with")
            if _dup_with:
                _why += "（重复对象 %s）" % _dup_with
            _nid = node_id if isinstance(node_id, str) and node_id else \
                forgetting._prefeed_id(content)
            out["proposed"] = self.propose(
                _nid, content, layer=layer, **kw, defer_reason=_why)
            if _nid != node_id:
                out["proposed_id_fallback"] = _nid
        # DROP 的去向留痕已由 record_drop 单点落盘（含全文/trace_id），此处只补
        # ACCEPT/MERGE/DEFER 的裁决留痕，避免同一次裁决出现两行。
        if v != "DROP":
            forgetting.log(self, {"t": time.time(), "node_id": node_id,
                                  "layer": layer, "verdict": v,
                                  "reason": verdict["reason"],
                                  "importance": verdict["importance"],
                                  "entropy": verdict["entropy"],
                                  "actor": self.actor})
        return out

# 生效条件：当 limit 传入时，以 limit（默认 100）调用 forgetting.history 并返回其结果；本函数不改变参数；
    def forgetting_history(self, limit=100):
        """遗忘裁决留痕：为什么没记住，与为什么记住同样可查。"""
        return forgetting.history(self, limit=limit)

# 生效条件：无输入形参；调用 protect.stats(self) 并返回其结果；
    def protect_stats(self):
        """写保护面盘点：受保护节点数、分层分布、自动保护命中数。"""
        return protect.stats(self)

    # ---- 身份特征识别（智能论 v3.4 位置效应 + 扮演论三接口）----

# 生效条件：当 subject_id 与 text 传入时，以 subject_id、text 及 **kw 调用 identity.observe 并返回其结果；
    def identity_observe(self, subject_id, text, **kw):
        """memory 接口：记录主体行为证据（供位置效应推断）。"""
        return identity.observe(self, subject_id, text, **kw)

# 生效条件：当 subject_id 与 text 传入时，以 subject_id、text 及 **kw 调用 identity.set_anchor 并返回其结果；
    def identity_anchor(self, subject_id, text, **kw):
        """anchor 接口：写身份锚点（不可遗忘；role/user 不得进 self 层）。"""
        return identity.set_anchor(self, subject_id, text, **kw)

# 生效条件：当 subject_id 与 trait 传入时，以 subject_id、trait 及 **kw 调用 identity.add_trait 并返回其结果；
    def identity_trait(self, subject_id, trait, **kw):
        """values 接口：写条件触发的特征 / 特化价值观（落结构层）。"""
        return identity.add_trait(self, subject_id, trait, **kw)

# 生效条件：当 subject_id 传入时，调用 identity.profile(self, subject_id) 并返回其结果；
    def identity_profile(self, subject_id):
        """主体画像：身份锚点 + 位置效应 + 条件特征（不止「用户画像」）。"""
        return identity.profile(self, subject_id)

# 生效条件：当 limit 传入时，以 limit（默认 0）调用 identity.positions 并返回其结果；本函数不改变 limit；
    def identity_positions(self, limit=0):
        """所有主体的位置效应分布（谁在记录/反思/验证/输出/维生）。"""
        return identity.positions(self, limit=limit)

# 生效条件：当 limit 传入时，以 limit（默认 100）调用 identity.history 并返回其结果；本函数不改变 limit；
    def identity_history(self, limit=100):
        """身份操作留痕。"""
        return identity.history(self, limit=limit)

# 生效条件：无输入形参；调用 identity.catalog() 并返回其结果；
    def identity_catalog(self):
        """自描述：位置效应表 + 扮演论三接口。"""
        return identity.catalog()

# 生效条件：当 contract_id 传入时，以 contract_id 及 **kw 调用 identity.set_contract 并返回其结果；
    def identity_contract(self, contract_id, **kw):
        """存在契约记录（§1.6.5/§3.2.1）：结构化引用载体，落 anchor 层不可篡改。"""
        return identity.set_contract(self, contract_id, **kw)

# 生效条件：当 contract_id 传入时，调用 identity.contract(self, contract_id) 并返回其结果；
    def identity_contract_record(self, contract_id):
        """按 contract_id 取单条契约记录（含 status_hash 自校验读数）。"""
        return identity.contract(self, contract_id)

# 生效条件：当 subject 传入时，调用 identity.contracts(self, subject=subject) 并返回其结果；
    def identity_contracts(self, subject=None):
        """契约记录反查（只读）：全部，或按接收方 subject 过滤。"""
        return identity.contracts(self, subject=subject)

    # ---- 节点间自动冲突检测（三级决策：情绪 → 反思 → 递归反思）----

# 生效条件：当 content 传入时，先对 non_applicable_conditions 逐项过 _is_null_condition（空值语义哨兵剔除，⑤），再以 layer/condition_space/剔除后的列表/tags/exclude/limit/depth/auto_flywheel 的传入值或默认值（limit=consistency.MAX_SCAN、depth=consistency.MAX_DEPTH、auto_flywheel=False）调用 consistency.check 并返回其结果；
    def check_consistency(self, content, layer=None, condition_space=None,
                          non_applicable_conditions=None, tags=None,
                          exclude=None, limit=consistency.MAX_SCAN,
                          depth=consistency.MAX_DEPTH, auto_flywheel=False,
                          log_write=True, write_scope=False, sensitivity=None):
        """不落盘地预检一条待写内容是否与既有节点/纪律冲突（三级决策）。

        log_write（路线 C，2026-10-05，透传 consistency.check 同名参数）：
        缺省 True＝原行为（落 `_consistency.jsonl` 台账）；**只读消费面**
        （auditview 证据审计）传 False——判定照常返回、台账不写（「不落盘
        预检」承诺的补全：既有 log 是无条件写，只读面消费会变成隐式写）。

        对齐《智能的公理化基石》§十一（情绪=信息差二阶变化，独立不参与信任）、
        条件论「反题」（预测与事实冲突）、:273（递归受深度/节点/循环/增益门槛约束）。

        ⑤（2026-09-30）：入参里的空值语义哨兵（`["无"]` / `["（无）"]` / `[""]`…）
        在此剔除——`consistency._new_terms` 把该列表原样并进新节点的负条件
        （consistency.py:204），单字词「无」命中既有「…；约束：无」即得
        `_weighted_coverage` 1.0 → 无条件 condition_clash（连逐字相同也判 DEFER）。
        修点在**来源**（谁把哨兵当条件送出），不动 consistency 侧的比对判据与
        阈值；`_new_terms` 所在的 consistency.py 不在本席改动面内，靠上游收口
        + `_ccg_field`（正文行一侧）的委托收口共同生效。
        """
        return consistency.check(
            self, content, layer=layer, condition_space=condition_space,
            non_applicable_conditions=[x for x in (non_applicable_conditions or [])
                                       if not _is_null_condition(x)],
            tags=tags,
            exclude=exclude, limit=limit, depth=depth,
            auto_flywheel=auto_flywheel, log_write=log_write,
            # issue #193：写入面透传（只读 check 面缺省 False，逐位不变）。
            write_scope=write_scope,
            # issue #294：密级必须一路透传到飞轮——它决定工单的落盘密级与
            # 身份（id）算法，缺了这条，private 正文会以 internal 明文建单。
            sensitivity=sensitivity)

# 生效条件：当 limit 传入时，以 limit（默认 100）调用 consistency.history 并返回其结果；本函数不改变 limit；
    def consistency_history(self, limit=100):
        """冲突判定留痕：为什么冲突 / 为什么放行。"""
        return consistency.history(self, limit=limit)

# 生效条件：无输入形参；调用 consistency.summary(self) 并返回其结果；
    def consistency_stats(self):
        """冲突面汇总（供 health / 运维审计）。"""
        return consistency.summary(self)

# 生效条件：无输入形参；调用 consistency.catalog() 并返回其结果；
    def consistency_catalog(self):
        """自描述：三级决策 + 四态 + 递归约束（供协议对照验证）。"""
        return consistency.catalog()

    # ============ 独立元认知（观察自身认知的二阶单元，不参与裁决）============

# 生效条件：在已用 root 构造的实例上以 window（缺省 50）转调 metacognition.report(self, window=window) 并返回其结果。
    def metacognition_report(self, window=50):
        """元认知报告：轨迹 / 校准 / 盲区 / 信任 + 确定性建议。

        智能论出处：情绪=d²D/dt²（§十一）、五大单元外部观察者（§十三）、
        推论三「局部不可知」（盲区即知识）、P_trust/P_gap（§十）。
        独立性：只读留痕，不写 confidence / 资格 / 召回打分。
        """
        return metacognition.report(self, window=window)

# 生效条件：在已用 root 构造的实例上以 window（缺省 50）转调 metacognition.trace(self, window=window) 并返回其结果。
    def metacognition_trace(self, window=50):
        """信息差轨迹 D(t) → dD/dt（方向）→ d²D/dt²（情绪）。"""
        return metacognition.trace(self, window=window)

# 生效条件：在已用 root 构造的实例上以 max_scan（缺省 2000）转调 metacognition.calibration(self, max_scan=max_scan) 并返回其结果。
    def metacognition_calibration(self, max_scan=2000):
        """自信校准：期望正确率 vs 实际验证通过率（过度自信 / 过度保守）。"""
        return metacognition.calibration(self, max_scan=max_scan)

# 生效条件：在已用 root 构造的实例上以 limit（缺省 20）、window（缺省 200）转调 metacognition.blindspots(self, limit=limit, window=window) 并返回其结果。
    def metacognition_blindspots(self, limit=20, window=200):
        """盲区地图：反复 BLINDSPOT 的查询邻域 + 未解问题清单。"""
        return metacognition.blindspots(self, limit=limit, window=window)

# 生效条件：在已用 root 构造的实例上以 window（缺省 100）转调 metacognition.trust(self, window=window) 并返回其结果。
    def metacognition_trust(self, window=100):
        """P_gap（信息差置信）+ P_trust（验证稳定置信）+ d²T/dt²（情感）。"""
        return metacognition.trust(self, window=window)

# 生效条件：传入 query，并以 k（缺省 5）、min_sim（缺省 0.25）转调 metacognition.self_check(self, query, k=k, min_sim=min_sim) 并返回其结果。
    def self_check(self, query, k=5, min_sim=0.25):
        """元认知闸门：回答前先自问「我对这件事的认知状态如何」。"""
        return metacognition.self_check(self, query, k=k, min_sim=min_sim)

# 生效条件：在已用 root 构造的实例上以 limit（缺省 100）转调 metacognition.history(self, limit=limit) 并返回其结果。
    def metacognition_history(self, limit=100):
        """元认知留痕（倒序）。"""
        return metacognition.history(self, limit=limit)

# 生效条件：在已用 root 构造的实例上转调 metacognition.summary(self) 并返回其结果。
    def metacognition_summary(self):
        """一句话元认知状态（供 health / 面板）。"""
        return metacognition.summary(self)

# 生效条件：不带 self 转调 metacognition.catalog() 并返回其结果。
    def metacognition_catalog(self):
        """自描述：观测面 + 理论出处 + 独立性约束。"""
        return metacognition.catalog()

# 生效条件：在已用 root 构造的实例上以 window（缺省 200）转调 metacognition.d_meta_face(self, window=window) 并返回其结果。
    def metacognition_d_meta(self, window=200):
        """D_meta 观测面：边界压力向量（三代理各自 [0,1]，不合成单值）。"""
        return metacognition.d_meta_face(self, window=window)

    # ============ 自我状态层（薄自我 + 富索引）============
    # self 层只放状态卡（单例）+ 关系节点；九项自我信息只登记当前值与指针，
    # 具体任务/人物/会话/时间/信任的细节由认知图按五维索引连接（不搬运内容）。

# 生效条件：在已用 root 构造的实例上以 subject（缺省为模块级常量 self_state.DEFAULT_SUBJECT）转调 self_state.snapshot(self, subject) 并返回其结果。
    def self_state_snapshot(self, subject=self_state.DEFAULT_SUBJECT):
        """读自我状态卡（薄）：信息差/信任/情绪/情感/短期记忆/重要性/身份/关系。"""
        return self_state.snapshot(self, subject)

# 生效条件：subject 缺省为 self_state.DEFAULT_SUBJECT，且当 kw 中 session 为假值（缺键/None/""）时置为 getattr(self, "session", None)，随后以 (**kw) 转调 self_state.refresh(self, subject, **kw) 并返回其结果。
    def self_state_refresh(self, subject=self_state.DEFAULT_SUBJECT, **kw):
        """刷新状态卡：聚合九项自我信息 → 写卡 + 版本链留痕（幂等）。

        会话归因缺省取本进程会话（嵌套身份 (harness, session)），可显式覆盖。
        """
        if not kw.get("session"):
            kw["session"] = getattr(self, "session", None)
        return self_state.refresh(self, subject, **kw)

# 生效条件：subject 缺省为模块级常量 self_state.DEFAULT_SUBJECT，以 (**kw) 转调 self_state.bootstrap(self, subject, **kw) 并返回其结果。
    def self_state_bootstrap(self, subject=self_state.DEFAULT_SUBJECT, **kw):
        """会话启动加载：状态卡 + 关系 + 最近留痕 + 五维索引（跨会话自我续接）。"""
        return self_state.bootstrap(self, subject, **kw)

# 生效条件：传入 frm 与 to，以 (**kw) 转调 self_state.relate(self, frm, to, **kw) 并返回其结果。
    def self_state_relate(self, frm, to, **kw):
        """写一条有向关系（自我 ↔ 其他智能），reciprocal=True 时双向。"""
        return self_state.relate(self, frm, to, **kw)

# 生效条件：以 subject（缺省 None）与 direction（缺省 "both"）转调 self_state.relations(self, subject=subject, direction=direction) 并返回其结果。
    def self_state_relations(self, subject=None, direction="both"):
        """列出关系节点（按 subject 过滤出/入）。"""
        return self_state.relations(self, subject=subject, direction=direction)

# 生效条件：传入 dim 与 value，以 (**kw) 转调 self_state.index(self, dim, value, **kw) 并返回其结果。
    def self_state_index(self, dim, value, **kw):
        """按五维索引（task/person/session/time/trust）反查具体详情节点。"""
        return self_state.index(self, dim, value, **kw)

# 生效条件：以 subject（缺省为模块级常量 self_state.DEFAULT_SUBJECT）转调 self_state.dimensions(self, subject) 并返回其结果。
    def self_state_dimensions(self, subject=self_state.DEFAULT_SUBJECT):
        """状态卡登记的五维索引标签。"""
        return self_state.dimensions(self, subject)

# 生效条件：以 subject（缺省为模块级常量 self_state.DEFAULT_SUBJECT）与 (**kw) 转调 self_state.audit(self, subject, **kw) 并返回其结果。
    def self_state_audit(self, subject=self_state.DEFAULT_SUBJECT, **kw):
        """自我信息一致性审计：单例/版本链/时序/派生自洽/跨面一致/身份/关系/保护/索引。"""
        return self_state.audit(self, subject, **kw)

# 生效条件：以 limit（缺省 100）、subject（缺省 None）转调 self_state.history(self, limit=limit, subject=subject) 并返回其结果。
    def self_state_history(self, limit=100, subject=None):
        """自我状态留痕（倒序，含版本链 hash）。"""
        return self_state.history(self, limit=limit, subject=subject)

# 生效条件：subject 缺省为模块级常量 self_state.DEFAULT_SUBJECT，session 为假值（None/""）时回落 getattr(self, "session", None)，随后转调 self_state.summary(self, subject, session=session or getattr(self, "session", None)) 并返回其结果。
    def self_state_summary(self, subject=self_state.DEFAULT_SUBJECT,
                           session=None):
        """一句话自我状态（供 health / 面板；session= 会话归因切片）。"""
        return self_state.summary(self, subject,
                                  session=session or getattr(self, "session", None))

# 生效条件：不带 self 转调 self_state.catalog() 并返回其结果。
    def self_state_catalog(self):
        """自描述：九项自我信息 + 五维索引 + 审计规则。"""
        return self_state.catalog()

# 生效条件：传入 node_id，relation_types 为假值（None/""等）时回落模块级常量 chain.CAUSAL_TYPES，连同 max_depth（缺省 chain.MAX_DEPTH_DEFAULT）、direction（缺省 "out"）、max_chains（缺省 50）、sort（缺省 "strength"）转调 chain.walk 并返回其结果。
    def causal_chain(self, node_id, relation_types=None,
                     max_depth=chain.MAX_DEPTH_DEFAULT, direction="out",
                     max_chains=50, sort="strength"):
        """沿关系链展开：`causal` = 条件依赖因果，链 = 条件序列。

        返回链列表，每条含 nodes / hops（带条件与权重）/ conditions / weight。
        """
        return chain.walk(self, node_id,
                          relation_types=relation_types or chain.CAUSAL_TYPES,
                          max_depth=max_depth, direction=direction,
                          max_chains=max_chains, sort=sort)

# 生效条件：传入 node_id，以 (**kw) 转调 chain.explain(self, node_id, **kw) 并返回其结果。
    def explain_chain(self, node_id, **kw):
        """人类可读链式解释：「什么条件下 → 发生什么」。"""
        return chain.explain(self, node_id, **kw)

    # ============ 生成式预测 / 因果推理 ============

# 生效条件：在已用 root 构造的实例上按原值透传 start_id/blindspot_id/horizon（缺省 predict.HORIZON_DEFAULT）/max_branches（缺省 predict.MAX_BRANCHES_DEFAULT）/sort（缺省 "composite"）/limit（缺省 0）/semantic（缺省 True）调用 predict.routes 并返回其结果。
    def predict_routes(self, start_id=None, blindspot_id=None,
                       horizon=predict.HORIZON_DEFAULT,
                       max_branches=predict.MAX_BRANCHES_DEFAULT,
                       sort="composite", limit=0, semantic=True):
        """生成候选未来路线（D-001~D-005）：**候选未来，非必然未来**。"""
        return predict.routes(self, start_id=start_id,
                              blindspot_id=blindspot_id, horizon=horizon,
                              max_branches=max_branches, sort=sort,
                              limit=limit, semantic=semantic)

# 生效条件：传入 predicted_node_id 与 actual_node_id，并以 hit（缺省 None）/note（缺省 ""）/actor（缺省 "predict"）/sync_self（缺省 True）转调 predict.feedback 并返回其结果。
    def predict_feedback(self, predicted_node_id, actual_node_id=None,
                         hit=None, note="", actor="predict", sync_self=True):
        """预测反馈（D-006）：命中 → 边置信度 +0.05；未命中 → 登记 rejected。

        `sync_self=True` 时同步刷新自我状态卡的「预测校准」面，闭合
        「预测 → 事实 → 误差 → 自我更新」。
        """
        return predict.feedback(self, predicted_node_id, actual_node_id,
                                hit=hit, note=note, actor=actor,
                                sync_self=sync_self)

# 生效条件：在已用 root 构造的实例上以 limit（缺省 20）转调 predict.stats(self, limit=limit) 并返回其结果。
    def predict_stats(self, limit=20):
        """预测统计：调用数 / 路线数 / 命中率 / 动态阈值。"""
        return predict.stats(self, limit=limit)

# 生效条件：不带 self 转调 predict.catalog() 并返回其结果。
    def predict_catalog(self):
        """自描述：D-001~D-006 决策、权重、校准参数、与 AEIS 的差异。"""
        return predict.catalog()

# 生效条件：传入 a_id 与 b_id，以 max_depth（缺省 5）转调 predict.causal_path(self, a_id, b_id, max_depth=max_depth) 并返回其结果。
    def causal_path(self, a_id, b_id, max_depth=5):
        """因果路径推理：A 能否沿因果/时序边到达 B（伪因果防护的完整语义）。"""
        return predict.causal_path(self, a_id, b_id, max_depth=max_depth)

# 生效条件：传入 a_id 与 b_id，转调 predict.causal_gate(self, a_id, b_id) 并返回其结果。
    def causal_gate(self, a_id, b_id):
        """D-002 伪因果过滤门 → (准入?, 理由)。"""
        return predict.causal_gate(self, a_id, b_id)

    # ============ 演化账本（md 载体：规律 + 状态，可回滚）============
    # 每一次修改 = 对一条缺失条件的补充；记录的是认知规律与状态，不是实现。

# 生效条件：在已用 root 构造的实例上转调 evolution.record，其中 kind 为假值（None/""）时回落模块级常量 evolution.KIND_CONDITION_GAP，**extra 为空字典时传 extra=None，node_id/pattern/missing/action/evidence/source/before/after 原值透传。
    def evolution_record(self, node_id=None, pattern="", missing="", action="",
                         evidence="", source="", kind=None, before=None,
                         after=None, **extra):
        """追加一条演化条目（pattern=规律 必填）。"""
        return evolution.record(
            self, node_id=node_id, pattern=pattern, missing=missing,
            action=action, evidence=evidence, source=source,
            kind=kind or evolution.KIND_CONDITION_GAP,
            before=before, after=after, extra=extra or None)

# 生效条件：在已用 root 构造的实例上以 limit（缺省 50）、node_id（缺省 None）、kind（缺省 None）转调 evolution.entries，返回 {"entries": ...}。
    def evolution_entries(self, limit=50, node_id=None, kind=None):
        """账本条目（倒序）。"""
        return {"entries": evolution.entries(
            self, limit=limit, node_id=node_id, kind=kind)}

# 生效条件：传入 entry_id，转调 evolution.show(self, entry_id)，返回 {"entry": ...}。
    def evolution_show(self, entry_id):
        """单条演化条目。"""
        return {"entry": evolution.show(self, entry_id)}

# 生效条件：传入 node_id，以 limit（缺省 50）转调 evolution.history(self, node_id, limit=limit) 并返回其结果。
    def evolution_history(self, node_id, limit=50):
        """某节点的演化史（倒序）。"""
        return evolution.history(self, node_id, limit=limit)

# 生效条件：在已用 root 构造的实例上以 limit（缺省 10）转调 evolution.patterns(self, limit=limit) 并返回其结果。
    def evolution_patterns(self, limit=10):
        """规律统计：哪一维条件反复缺失、由谁触发、哪些规律重复出现。"""
        return evolution.patterns(self, limit=limit)

# 生效条件：在已用 root 构造的实例上转调 evolution.summary(self) 并返回其结果。
    def evolution_summary(self):
        """一句话演化状态（供 health / 面板）。"""
        return evolution.summary(self)

# 生效条件：传入 entry_id，以 dry_run（缺省 False）、note（缺省 ""）转调 evolution.rollback 并返回其结果（含 note 为空时原样传空串）。
    def evolution_rollback(self, entry_id, dry_run=False, note=""):
        """把某条演化撤回其 before 状态；撤销本身也记一条条目。"""
        return evolution.rollback(self, entry_id, dry_run=dry_run, note=note)

# 生效条件：不带 self 转调 evolution.catalog() 并返回其结果。
    def evolution_catalog(self):
        """自描述：载体 + 原则 + 字段 + 可回滚范围。"""
        return evolution.catalog()


# 生效条件：以 root 构造并把 **kw 透传父类，principal 为假值（None）时回落新建 Principal()、否则用传入的 principal，其 actor 作为 actor 传给父类，master_key 原样交给 _init_crypto；
class MdCGSecure(MdCGOS):
    """带权限的记忆 OS：租户 + 密级（clearance）× 节点敏感度（sensitivity）。

    动机：灵枢是开源仓库，私有记忆不能混进公开根。本类保证：
      · 读隔离：clearance 之下的节点对调用方不可见（search/recall/get 一致过滤）
      · 写隔离：写入高于 clearance 的敏感度 → AccessDenied
      · 管理隔离：forget/restore/review_decide 需 can_admin
      · 审计带 tenant/actor/session（可追溯到哪个会话做了什么）
    """

# 生效条件：传入 root 时 principal 为假值（None 等）则新建 Principal()，以 self.principal.actor 作 actor 调父类 MdCGOS.__init__(root, actor=..., **kw)，再设 self.session = self.principal.session 并执行 self._init_crypto(master_key)（master_key 缺省 None）。
    def __init__(self, root: str, principal: Principal = None,
                 master_key=None, **kw):
        # issue #1011-2：**请求级身份必须是线程作用域，不能是实例属性**。
        # 病灶：`mcp_server.call_tool` 把 `cg.principal` / `cg.session` 就地改写再还原，
        # 而 `defer_s>0` 的后台检索线程在**同一个 cg 实例**上并发调 call_tool ⇒
        # 线程 A 的高权 scope 被线程 B 覆盖、finally 互相写脏（权限串台/会话泄漏）。
        # 处置：principal/session 改成属性，读优先取本线程的覆盖值（TLS），未覆盖才回落
        # 实例基值。写入 `cg.principal = X` 仍写基值（旧调用方语义不变）。
        self._scope_tls = threading.local()
        self.principal = principal or Principal()
        self.kek = None
        self.dek = None
        self._crypto_error = None
        #: #152③（2026-10-12 DSH 端）：解密产物缓存（键见 `_plain_key`）。
        #: 显式初始化（而非惰性）：lock/unlock 的清缓存路径要能无条件命中它。
        self._plain_cache = {}
        #: 缺陷二（2026-10-10 DSH 端独立复核）：跨身份读**计数恒完整**（与采样
        #: 开关无关）——原实现把自增放在「采样开启」之后 ⇒ 默认配置下该属性从不
        #: 被创建、越权探测信号完全丢失。此处显式初始化，使 `crypto_status()` 的
        #: `read_foreign_seen` 恒可读、实例上稳定存在。
        self._read_foreign_seen = 0
        super().__init__(root, actor=self.principal.actor, **kw)
        self.session = self.principal.session
        self._init_crypto(master_key)

    # ---------- 私有内容加密（密钥即访问权 + 身份一致性识别）----------


# 生效条件：master_key 非 None 时取 self._resolve_master_key(master_key)、为 None 时取 crypto.load_master_key()；kek 为假值时置 _crypto_error="no_master_key" 且 self.kek=self.dek=None 并返回；否则置 self.kek 并调 crypto.provision_dek(self.root, kek, tenant, actor, clearance=...) 得 dek；捕获 crypto.CryptoError 或 OSError 时置 _crypto_error=str(e) 且 self.kek=self.dek=None。
    def _init_crypto(self, master_key=None):
        """解析 KEK（显式 → 环境变量 → 仓库外主密钥文件），签发本身份 DEK。

        主密钥缺失时自动生成于仓库外 `~/.mdcg/master.key`（0600）；
        仍取不到才 `dek=None`，写 private/secret 时 fail-closed。
        """
        try:
            kek = (self._resolve_master_key(master_key)
                   if master_key is not None
                   else crypto.load_master_key())
            if not kek:
                self._crypto_error = "no_master_key"
                self.kek = self.dek = None
                return
            self.kek = kek
            self.dek = crypto.provision_dek(
                self.root, kek, self.principal.tenant, self.principal.actor,
                clearance=self.principal.clearance)
            self._crypto_error = None
        except (crypto.CryptoError, OSError) as e:
            self._crypto_error = str(e)
            self.kek = self.dek = None

    @staticmethod
# 生效条件：master_key 为 bytes/bytearray 时直接取字节，否则转 str 去空白后若该串是存在路径则读文件内容，len==64 走 bytes.fromhex、否则走 base64 解码，所得长度不等于 crypto.KEY_LEN 时抛 CryptoError；
    def _resolve_master_key(master_key):
        """接受 32B bytes / 64 位 hex / base64 / 密钥文件路径。"""
        if isinstance(master_key, (bytes, bytearray)):
            k = bytes(master_key)
        else:
            s = str(master_key).strip()
            if os.path.exists(s):
                with open(s, encoding="utf-8") as f:
                    s = f.read().strip()
            try:
                k = bytes.fromhex(s) if len(s) == 64 else crypto._b64d(s)
            except ValueError as e:
                raise crypto.CryptoError(
                    "主密钥须为 32 字节 / 64 位 hex / base64 / 密钥文件") from e
        if len(k) != crypto.KEY_LEN:
            raise crypto.CryptoError("主密钥须为 32 字节")
        return k

# 生效条件：调用 self._init_crypto(master_key)；master_key 为 None 时回落环境变量与主密钥文件，密钥缺失或长度非 32 字节抛 crypto.CryptoError；成功后返回 crypto_status()；
    def unlock(self, master_key=None):
        """运行时解锁（显式密钥 / 重新加载环境变量或主密钥文件）。

        #152（2026-10-12 DSH 端，缓存面并入本件以免与他组同文件互踩）：解锁是
        **密钥面突变**——读缓存（readcache）与查询热缓存（hotcache）里可能留着
        上一密钥态生成的读数 ⇒ 一并失效，避免跨密钥态串结果。
        """
        self._init_crypto(master_key)
        self._invalidate_caches_on_key_change()
        return self.crypto_status()

# 生效条件：无前置；丢弃内存中的 self.kek / self.dek 并置 _crypto_error="locked"（已落盘密文不受影响）；返回 crypto_status()；
    def lock(self):
        """锁定：丢弃内存中的密钥（已落盘密文不受影响）。

        #152（同上）：锁定同样改密钥面 ⇒ 清 readcache + 失效 hotcache。
        """
        self.kek = self.dek = None
        self._crypto_error = "locked"
        self._invalidate_caches_on_key_change()
        return self.crypto_status()

# 生效条件：无条件尝试清 readcache 并失效 hotcache；任一模块不可用/抛异常时静默跳过（缓存面清理不得阻断锁/解锁这一主路径）；
    def _invalidate_caches_on_key_change(self):
        """密钥面突变后清缓存（#152）。失败不阻断锁/解锁。"""
        # #152③：解密产物缓存**整清**——锁后内存里不留任何明文（fail-closed
        # 与 `get()` 的 lock 语义一致：`self.dek` 为假时 `_open_content` 恒
        # 返 None，缓存里若还留着明文，任何绕过 `_open_content` 的读面都成了
        # 泄漏面）。放在最前：即使下面的模块 import 失败也必须清掉明文。
        try:
            _pc = getattr(self, "_plain_cache", None)
            if _pc is not None:
                _pc.clear()
        except Exception:                                      # noqa: BLE001
            pass
        try:
            from . import readcache as _rc
            _rc.clear(self)
        except Exception:                                      # noqa: BLE001
            pass
        try:
            from . import hotcache as _hc
            _hc.invalidate(self)
        except Exception:                                      # noqa: BLE001
            pass

# 生效条件：调用 crypto_status 时，返回当前加密状态字典；unlocked 取决于 self.dek is not None，kek_fp 在 self.kek 为假值时取 None，否则取 crypto.kek_fingerprint(self.kek)；read_foreign_seen 取进程内跨身份失败解密计数（缺陷二：计数恒完整、与采样开关无关，可被体检面读到）。
    def crypto_status(self):
        """当前加密状态（不含密钥材料）。"""
        return {
            "unlocked": self.dek is not None,
            "tenant": self.principal.tenant,
            "actor": self.principal.actor,
            "id_fp": crypto.identity_fingerprint(self.principal.tenant,
                                                 self.principal.actor),
            "kek_fp": crypto.kek_fingerprint(self.kek) if self.kek else None,
            "encrypted_levels": list(crypto.ENCRYPTED_LEVELS),
            "error": self._crypto_error,
            "keys_file": crypto.keys_path(self.root),
            "envelopes": crypto.envelopes(self.root),
            # 缺陷二：跨身份读计数**恒完整**（默认采样关闭时也增长），透出到
            # 既有体检面（health_os / profile 都含 crypto_status）——越权探测
            # 信号不再因默认不落审计而彻底不可观测。
            "read_foreign_seen": getattr(self, "_read_foreign_seen", 0),
        }

# 生效条件：sens 取 sensitivity or DEFAULT_SENSITIVITY，若 sens 不在 crypto.ENCRYPTED_LEVELS 或 content 已加密则原样返回 content；否则 self.dek 为假值时写 seal_denied 审计并抛 crypto.LockedError，有 dek 时 seal_node 并写 seal 审计后返回密文。
    def _seal_content(self, node_id, content, sensitivity=None):
        """私有内容（private / secret）写入前加密；无密钥 → fail-closed。"""
        sens = sensitivity or DEFAULT_SENSITIVITY
        if not crypto.is_encrypted_level(sens) or crypto.is_encrypted(content):
            return content
        if not self.dek:
            crypto.audit(self.root, {"op": "seal_denied", "node_id": node_id,
                                     "tenant": self.principal.tenant,
                                     "actor": self.principal.actor,
                                     "reason": self._crypto_error or "no_dek"})
            raise crypto.LockedError(
                f"{sens} 内容需加密，但当前无可用密钥（{self._crypto_error}）")
        # issue #165：裁决落盘时按**提案原始写入者**封装（override 由裁决分支置入，
        # 仅对本次目标节点生效；不动读面、不新建信封、不改磁盘格式）。
        actor, dek = self.principal.actor, self.dek
        ov = getattr(self, "_seal_override", None)
        if ov and ov[0] == node_id:      # 仅目标节点（防串到旁节点）
            actor, dek = ov[1], ov[2]
        sealed = crypto.seal_node(content, dek, node_id,
                                  self.principal.tenant, actor)
        rec = {"op": "seal", "node_id": node_id, "sensitivity": sens,
               "tenant": self.principal.tenant,
               "actor": self.principal.actor}
        if actor != self.principal.actor:
            rec["sealed_as"] = actor
        crypto.audit(self.root, rec)
        return sealed

    def _proposer_seal_identity(self, owner, sensitivity=None):
        """裁决落盘时加密级正文应使用的封装身份（原写入者）；只用于封装，不用于读。

        非加密级 / 无写入者 → None（走原路径，既有 public/internal 行为逐位不变）；
        取不到写入者已登记的信封 → crypto.LockedError（由调用方 fail-closed 不落盘）。
        """
        owner = str(owner or "").strip()
        if not owner or not crypto.is_encrypted_level(sensitivity or DEFAULT_SENSITIVITY):
            return None
        return owner, crypto.unwrap_dek(self.root, self.kek,
                                        self.principal.tenant, owner)

# 生效条件：content 为 None 或非加密时原样返回 content；加密时先用**本次读取所得的 frontmatter**（sensitivity/session）复核读可见性，不可见即写 read_denied 审计并返回 None；可见但 self.dek 为假值时写 read_locked 审计并返回 None；随后**无条件**调 crypto.open_node（唯一的完整性校验处）——成功即返回明文（指纹fp 是什么都不影响解密）；仅当抛 CryptoError 时才用**密文自带**的非敏感指纹 enc_id_fp 给这次失败分类：指纹有值且 ≠ 本方指纹 ⇒ 按采样写 read_foreign 审计（预期隔离）；否则写 open_failed 审计（真异常，含旧格式无指纹）。
    def _open_content(self, node_id, fm, content):
        """密文解封；无密钥 / 身份不符 / **读不可见** → None（不可读），失败留审计。"""
        if content is None or not crypto.is_encrypted(content):
            return content
        # issue #146③-a：**密级与封装形态一致性闸**（fail-closed，不抛）。
        # 现场：`crypto._node_aad` 只绑 node_id/tenant/actor，**不绑 sensitivity**
        # （见下方 B1 注释）——故 fm.sensitivity 是**未认证明文段**，手改密级行
        # 即改读可见性判据：把 `sensitivity: private` 改成 `internal` 后，
        # `_readable` 放行、密文照解 ⇒ **他人会话读到密文正文的明文**。
        # 判据（fail-closed 不可读，而非抛异常）：密文（is_encrypted 为真）必须
        # 配**加密档**密级（crypto.ENCRYPTED_LEVELS）；声明值缺失/非法/非加密档
        # 一律判不可读并留审计。**不做**「把 sensitivity 绑进 AAD」——那需要
        # 密文格式迁移，属待裁项（本批显式不做）。
        _sens = (fm or {}).get("sensitivity")
        if not crypto.is_encrypted_level(_sens, strict=True):
            crypto.audit(self.root, {"op": "read_denied", "node_id": node_id,
                                     "tenant": self.principal.tenant,
                                     "actor": self.principal.actor,
                                     "reason": "密级与封装形态不一致：密文配非加密档"
                                               "（声明=%r）" % (_sens,)})
            return None
        # N213（2026-09-28）：绑定档（private/secret）正文只有加密后才可能落盘，
        # 故所有解密出口都汇到本函数——把「读可见性」闸设在这里 = 一次接线覆盖
        # 全部读面（get / search 的 _read_many 正文水合 / reach / recent_events）。
        # 判据用**与正文同一次读取所得的 fm**（同源 ⇒ 无 TOCTOU、无额外 IO），
        # 而不是任何内存索引条目：索引可能是上一代快照（陈旧条目说 internal、
        # 盘上已是他进程写的 private/S2），据此放行会把密文解成明文返回。
        # 与 _readable 同口径（clearance × sensitivity ∧ 会话绑定，设计者豁免）。
        try:
            _vis = self._readable({"sensitivity": (fm or {}).get("sensitivity"),
                                   "session": (fm or {}).get("session")})
        except Exception:                     # noqa: BLE001 —— 判据载体异常按不可读
            _vis = False
        if not _vis:
            crypto.audit(self.root, {"op": "read_denied", "node_id": node_id,
                                     "tenant": self.principal.tenant,
                                     "actor": self.principal.actor,
                                     "reason": "读隔离：密文不可见"})
            return None
        if not self.dek:
            crypto.audit(self.root, {"op": "read_locked", "node_id": node_id,
                                     "tenant": self.principal.tenant,
                                     "actor": self.principal.actor,
                                     "reason": self._crypto_error or "no_dek"})
            return None
        # B1（2026-10-10 设计者裁定）＋ **同日 DSH 端独立复核纠正**：
        # **完整性校验（MAC）是唯一判据**——先无条件试解密。`open_node` 是唯一做
        # 认证标签校验的地方；只有它**失败**（CryptoError）时，才用密文自带的
        # **非敏感**指纹 `enc_id_fp` 给这次失败**分类**：
        #   · 指纹有值且 ≠ 本方指纹 ⇒ 预期隔离（`read_foreign`，按采样落审计）；
        #   · 其余（含旧格式无该段）⇒ 真异常（`open_failed`）。
        #
        # 为何**不再**用指纹**短路**解密：`enc_id_fp` 是密文块内的**未认证明文段**
        # （`crypto._node_aad` 只绑 node_id/tenant/actor，不含它；`open_node` 解密前
        # 丢弃它）——让一个可被篡改的字段决定「是否执行唯一的完整性校验」，会派生
        # 两个可操纵后果：
        #   ① 假阴性：只改指纹段（密文本体完好）⇒ 真密文被**静默拒读**、审计零留痕；
        #   ② 假阳性：谎报指纹＝读方自己（或写 `fm.enc_id_fp`）⇒ 走到解密 ⇒ 失败记
        #      `open_failed`（本该是「预期隔离」）⇒ 误报口径又回来了。
        # 判据一律取**密文自带**指纹（与正文同源），不再回落可写 frontmatter
        # `fm.enc_id_fp`——那与「判据取密文自带指纹…无 TOCTOU」自述不符。
        # #152③（2026-10-12 DSH 端）：**解密产物缓存**。实测每查询逐节点
        # AEAD 解密：`_read` 命中缓存后 0.25 µs/节点，而 `_read + 解密` 为
        # 160.18 µs/节点（解密占 99.8%）——3000 节点一次查询外推 480 ms，
        # 而 `internal` 库仅 0.14 µs/节点（密文库检索的**全部**额外成本几乎
        # 都在这里）。缓存键取 `(node_id, 密文摘要, dek 指纹)`：
        #   · 明文是 `(密文, dek, node_id, tenant, actor)` 的**纯函数**——
        #     键含密文摘要 ⇒ 任何写盘（AEAD 随机 nonce 使密文逐次不同）**自动
        #     失效**，无需另接 path_gen 哨兵（#153① 的容器别名污染另由
        #     hotcache 出口拷贝收口，两者互补）；
        #   · 键含 dek 指纹 ⇒ lock/unlock 换密钥态自然失配（与 `bm25.access_key`
        #     的 `sha256(dek)` 同款范式）；**另**在 lock/unlock 整清（见
        #     `_invalidate_caches_on_key_change`），保证锁后内存里不留明文。
        # 只缓存**成功**的解密结果（失败/隔离不缓存，与 readcache 的 C-3 同向）。
        _ck = self._plain_key(node_id, content)
        _hit = self._plain_get(_ck)
        if _hit is not None:
            return _hit
        try:
            _plain = crypto.open_node(content, self.dek, node_id,
                                      self.principal.tenant, self.principal.actor)
        except crypto.CryptoError as e:
            declared = crypto.enc_id_fp(content)
            mine = crypto.identity_fingerprint(self.principal.tenant,
                                               self.principal.actor)
            if declared and declared != mine:
                if _read_foreign_sampled(self):
                    crypto.audit(self.root, {
                        "op": "read_foreign", "node_id": node_id,
                        "tenant": self.principal.tenant,
                        "actor": self.principal.actor,
                        "reason": "读隔离：密文属他身份（预期，非篡改）"})
                return None
            crypto.audit(self.root, {"op": "open_failed", "node_id": node_id,
                                     "tenant": self.principal.tenant,
                                     "actor": self.principal.actor,
                                     "reason": str(e)[:120]})
            return None
        self._plain_put(_ck, _plain)
        return _plain

# 生效条件：node_id 与密文 content 给定；返回 (node_id, sha256(content) 前 16 位, dek 指纹或 None) 三元组——明文缓存的唯一键（#152③）。
    def _plain_key(self, node_id, content):
        """解密产物缓存的键（#152③）——纯函数输入的完备刻画。"""
        _d = hashlib.sha256(content.encode("utf-8", "replace")).hexdigest()[:16]
        _dek = self.dek
        _fp = hashlib.sha256(_dek).hexdigest()[:16] if _dek else None
        return (node_id, _d, _fp)

# 生效条件：key 在 self._plain_cache 中时把该条目移到末尾并返回其明文；不在则返回 None；缓存未初始化时惰性建空。
    def _plain_get(self, key):
        c = getattr(self, "_plain_cache", None)
        if c is None:
            c = self._plain_cache = {}
            return None
        if key in c:
            v = c.pop(key)
            c[key] = v
            return v
        return None

# 生效条件：无条件把 key→plain 写入 self._plain_cache 并按上限（MDCG_PLAIN_CACHE_MAX，缺省 256）淘汰最旧条目；写入失败不影响返回。
    def _plain_put(self, key, plain):
        c = getattr(self, "_plain_cache", None)
        if c is None:
            c = self._plain_cache = {}
        c[key] = plain
        try:
            _cap = int(os.environ.get("MDCG_PLAIN_CACHE_MAX") or 256)
        except ValueError:
            _cap = 256
        while len(c) > max(1, _cap):
            c.pop(next(iter(c)), None)

    # ---------- 索引：把 role / sensitivity / 写入归属一并索引 ----------

# 生效条件：self.session 与 self.principal.session 不同（请求级/库层显式覆盖的声明值）时返回 self.session；principal 未带 session_auto 标记或该标记为 False（env/显式构造的声明来源）时返回 self.session；标记为 True 且两值相同（未获声明的进程自动随机）且 sens 经 _rank 判定达到 private 档（含 secret；非法密级回落视为未达到、不抛）时返回 self.session（授权绑定档豁免）；其余（自动随机 × 非绑定档）返回模块常量 UNATTRIBUTED_SESSION。
    def _attributed_session(self, sens=None):
        """**写归因的会话三态解析（单一真源，2026-10-07 设计者裁定）**。

        态① env：部署侧注入（MDCG_SESSION / DSH_SESSION_ID；`_apply_attribution`
        与 serve 注入时已清 session_auto）→ 原值；
        态② 请求声明：call_tool 请求级覆盖（cg.session ≠ principal.session）
        或库层显式构造 session → 原值；
        态③ 都无：Principal 构造时的**进程自动随机**（session_auto=True 且
        未被覆盖）→ `UNATTRIBUTED_SESSION`（显式、跨进程可辨认、可审计）
        ——不再把不可辨认的随机 hex 写进任何写归因面。

        例外（**授权绑定档豁免**）：sens 达到 private 档时保持进程随机——
        绑定档的落盘值参与读回判据（`_readable` 的 `nsess ==
        principal.session`），改写成 unattributed 会让写者读不回自己刚写的
        private/secret 节点（既有语义破坏）。该豁免面由
        test_session_identity_tristate 的 D 组钉死。
        """
        sess = self.session
        if not getattr(self.principal, "session_auto", False):
            return sess                  # env / 显式构造：声明来源，原值
        if sess != self.principal.session:
            return sess                  # 请求级/库层显式覆盖：声明有效
        try:
            bound = sens is not None and _rank(sens) >= _rank("private")
        except AccessDenied:
            bound = False                # 非法密级不在此抛（写侧 _rank 校验在先）
        if bound:
            return sess                  # 授权绑定档：保持随机（读回判据锚定它）
        return UNATTRIBUTED_SESSION

# 生效条件：对传入的 kw 生效——writer/session 缺键时分别落 self.principal.actor 与 _attributed_session(sens)（写归因三态：env/请求声明→原值；未声明的进程自动随机→unattributed，私有档豁免见该函数），self.principal.harness 为真值时 harness 缺键才落该值，已存在的键一律不覆盖。
    def _attribution(self, kw, sens=None):
        """写入归属注入（归因维度，不参与授权）。

        writer/session/harness 缺省取当前身份（session 经 `_attributed_session`
        三态解析，2026-10-07）；库层调用方可显式传值覆盖（如会话台账写入），
        MCP 面不透传该入参——客户端不得伪造归属。
        writer 语义=最后写入者（更新路径自然刷新），created_at 记首写。
        """
        kw.setdefault("writer", self.principal.actor)
        kw.setdefault("session", self._attributed_session(sens))
        if self.principal.harness:
            kw.setdefault("harness", self.principal.harness)
        return kw

# 生效条件：在 super()._scan_nodes() 结果上逐节点重新 _read，仅当读出的 fm 为真值时把 role、sensitivity（假值回落 DEFAULT_SENSITIVITY）、writer、session、content_kind（角色化读取视图的候选资格维度，第四阶段 6.1）写回该条目。
    def _scan_nodes(self):
        nodes = super()._scan_nodes()
        for nid, e in nodes.items():
            fm, _c = self._read(e)
            if fm:
                e["role"] = fm.get("role")
                e["sensitivity"] = fm.get("sensitivity") or DEFAULT_SENSITIVITY
                e["writer"] = fm.get("writer")
                e["session"] = fm.get("session")
                e["content_kind"] = fm.get("content_kind")
        return nodes

# 生效条件：仅当 self.index["nodes"] 中已存在 nid 时，把该条目的 sensitivity 置为 sens 并标记进 self._dirty；nid 不存在则不做任何事、无返回。
    def _index_sensitivity(self, nid, sens):
        with self._dirty_lock:
            e = self.index["nodes"].get(nid)
            if e is not None:
                e["sensitivity"] = sens
                self._dirty[nid] = e

    # ---------- 写：权限校验 ----------

# 生效条件：declared 为真值时原样返回（显式声明优先，仍由库层落盘闸判「声明↔落盘」一致性）；declared 为假值且 node_id 有既有节点时返回其密级（索引快照优先、缺条目回读节点文件）；declared 为假值且无既有节点、也未被判为坏节点隔离（self._quarantined）时返回 DEFAULT_SENSITIVITY；既有节点存在而密级判不了（损坏/非法/读不出）或被隔离时抛 AccessDenied（fail-closed，不回落缺省档）。
    def _write_sensitivity(self, node_id, declared):
        """写面密级解析单点（issue #297）：未声明则**继承既有节点密级**。

        病象：`add`/`propose` 此前一律 `sensitivity or DEFAULT_SENSITIVITY`。
        而 `MdCG.add` 是**全量重建 fm**——层位（N221）、生命周期状态、检验强度、
        验证态、依赖、双时间轴都逐列显式继承了，密级却是唯一没接继承的那一列。
        于是同 id 改写既有 private 节点、调用方不重传 sensitivity（LLM 代理更新
        记忆时通常不带）时，节点被重建为 `internal` **明文**落盘，无令牌访客
        `cg(op=read)` 即可读到新正文；缺省 `MDCG_AUTONOMY=confirm` 档下变更单
        记录与 accept 回执里的 sensitivity 也已是 internal，**全程无降密级提示**。

        口径（与仓内既有继承语义同向，「显式传入优先；否则取旧值」）：
          · 显式声明 → 原样返回。主动改密级是合法动作，仍走
            `_check_sensitivity_landing` 的「声明↔落盘」一致性闸；
          · 未声明 + **无既有节点** → `DEFAULT_SENSITIVITY`（新写入面零变化）；
          · 未声明 + **有既有节点** → 继承其密级；
          · 未声明 + 有既有节点而密级**判不了**（值非法 / 读不出）→ fail-closed
            抛 `AccessDenied`，不静默回落明文档（与 #164「判不了不生成」同口径）。

        取既有密级优先**索引快照**（元数据明文，免读盘/免解密），索引无条目才回读
        节点文件——与 `MdCG.add` 取 prev_entry/prev_state 的同一顺序（索引陈旧
        时靠回读兜底，不把「本进程没这条」当成「库里没这条」）。

        判据面只读密级、**不改**任何状态：本方法不落盘、不动索引、不建目录。
        """
        if declared:
            return declared
        # issue #322（复核补）：**继承读必须看到他进程已落盘的密级**。
        # 病象：`subgraph.node_sensitivity` 优先取**本进程内存索引**的
        # `sensitivity` 键（subgraph.py:352-356），而跨进程代际感知
        # （`_maybe_reload_index`）此前只在读面/部分写面接线——同 id 两进程
        # 「A 声明 internal 覆写、B 未声明继承」时，B 按**陈旧索引**（seed 的
        # public）落盘，把 A 刚写的 internal 静默降级（探针
        # `.tmp/u06/probe_secure_add.py` 实测：无锁 6/6 轮降级；只加 add 锁
        # 仍 3/6 轮，因为锁只保证互斥、不保证读到新值）。
        # 故在**锁内、读之前**做一次代际探活（本仓既有单点惯例，见
        # forgetting.py:195）：签名未变时零成本返回 False；变了才重载。
        _probe = getattr(self, "_maybe_reload_index", None)
        if callable(_probe):
            _probe()
        try:
            prev = subgraph.node_sensitivity(self, node_id)
        except AccessDenied:
            raise
        except Exception as exc:                       # noqa: BLE001
            raise AccessDenied(
                "写入 %r 未声明 sensitivity，而既有节点密级读不出来（%s）——"
                "fail-closed 拒绝，不回落缺省档（issue #297）"
                % (node_id, exc)) from exc
        if prev:
            return prev
        # prev 为假有三种成因、后果相反，必须区分（不区分就是本件的病象）：
        #   ① 真无此节点 → 新写，回落缺省档（新写入面零变化）；
        #   ② 有节点但密级非法/读不出 → fail-closed；
        #   ③ 该 id 已被判为**坏节点隔离**（#146）→ 盘面有文件、索引与读面都没有
        #      → 密级判不了 → fail-closed（隔离它的理由正是「密级坏掉的节点若被
        #      当默认档消费，等于静默降级为明文」，写面按缺省档写就是同一件事）。
        try:
            exists = bool(self.get(node_id))
        except Exception:                              # noqa: BLE001
            exists = True                              # 读不出来＝判不了 ⇒ fail-closed
        if not exists:
            _q = (getattr(self, "_quarantined", None) or {}).get(node_id)
            if not _q:
                # issue #694（使用者裁定）：**默认公开**，会话可选私有。
                # 新写入且未显式声明密级时，若当前会话在会话账本里被标为 private，
                # 则落 private（会话绑定档：仅本会话可见，见 _readable）；否则维持缺省档。
                # 只作用于**新节点**——既有节点走上面的继承分支，历史密级不被静默改写。
                try:
                    from .sustain import SessionLedger as _SL
                    _sess = getattr(self, "session", None)
                    if _sess and _SL(self.root).is_private(_sess):
                        return "private"
                except Exception:      # noqa: BLE001 —— 账本不可读时按缺省档（不阻断写入）
                    pass
                return DEFAULT_SENSITIVITY
            raise AccessDenied(
                "写入 %r 未声明 sensitivity，而该 id 已被判为坏节点隔离"
                "（%s：%s）——密级判不了，fail-closed 拒绝；若确认要按某档"
                "写入，请显式声明 sensitivity（issue #297）"
                % (node_id, _q.get("path"), _q.get("reason")))
        raise AccessDenied(
            "写入 %r 未声明 sensitivity，而既有节点密级判不了（缺/非法）——"
            "fail-closed 拒绝，不回落缺省档（issue #297）" % (node_id,))

# 生效条件：将 reviewed_by 声明统一收口为 require_layer_write 可消费的已核验复核单元（统一公式：proof ∪ ledger ∪ grant，皆要求 actor != writer）；None 原样返回（由 security.py 读 MDCG_REVIEWERS 兜底），tier 0 不介入，未采信声明丢弃并留痕。
    def _resolve_write_reviewers(self, node_id: str, reviewers, layer: str = "knowledge"):
        """统一复核证据过滤器（合并 _verified_reviewers 与 MCP 凭据校验，不留并行双闸）。

        统一公式（issue #1009 第 5 项）：
          accepted_units = 签名凭据(proof) ∪ 台账证据(ledger) ∪ 代码授权(grant)
        三者皆要求 actor != 写入者：
          · 签名凭据 proof —— 经 tokens.verify_token 验签的 reflect/verify 令牌，或经非
            NullSigner 的 sign_review_attestation 绑定 (pid, node_id, unit, actor) 的签章
            （含 human，由此把 Tier-3 self/anchor 从死口救回为可验证人工签章路径）；
          · 台账证据 ledger —— decisions.jsonl 里另一 actor（norm_actor 归一）窗口内带
            record_hash 且满足实做判据的记录（不授 human）；
          · 代码授权 grant —— 受信任直调 review_decide 过前置门后发的 300s 绑目标一次性
            授权（仅 reflect/verify，不授 human；MCP/令牌面裸声明在发 grant 前即剥离）。

        未采信的声明一律丢弃并留痕（audit 事件 reviewer_claims_rejected + 每进程一次 stderr），
        凭据明文绝不落审计日志或 stderr。
        """
        if reviewers is None:
            return None
        try:
            from .writegate import LAYER_TIERS
            tier = LAYER_TIERS.get(str(layer or "knowledge"), 1)
        except Exception:            # noqa: BLE001 —— 拿不到档位按最严处理
            tier = 1
        if tier < 1:
            return tuple(reviewers) if isinstance(reviewers, _VerifiedReviewers) else reviewers

        unverified_crypto = []
        if isinstance(reviewers, _VerifiedReviewers):
            if not reviewers:
                return ()
            claims_for_verify = list(reviewers)
            if (reviewers.target and node_id
                    and str(reviewers.target) != str(node_id)):
                proof_map = {}
            else:
                proof_map = dict(reviewers.proof)
        else:
            if isinstance(reviewers, (str, bytes, dict)):
                raw_entries = [reviewers]
            else:
                try:
                    raw_entries = list(reviewers)
                except TypeError:
                    raw_entries = [reviewers]
            if not raw_entries:
                return ()
            vr, rev_audit = self._verify_reviewers(
                None, raw_entries, trusted=False, node_id=node_id)
            proof_map = dict(vr.proof)
            claims_for_verify = list(vr)
            for raw in raw_entries:
                # 含 token/sig 的凭据项已由 _verify_reviewers 裁决：通过者在 vr/proof_map 中，
                # 失败者留审计不落回台账，且绝不把凭据明文传入 verify_claims。
                if isinstance(raw, dict) and (
                        str(raw.get("token") or "").strip()
                        or str(raw.get("sig") or "").strip()):
                    continue
                claims_for_verify.append(raw)
            for uv in (rev_audit.get("unverified") or ()):
                if uv.get("reason") != "unverified_self_attestation":
                    unverified_crypto.append(uv)

        # 2026-11-22 使用者裁定（原话「也只有自我层，结构层不行，这是需要外部协作确认的」）：
        # 结构层（tier 2）的 human 必须是**外部协作确认**——进程内默认 signer（hmac-local）
        # 签的 human 章在结构层一律不采信。理由：结构层是规则/契约/判据面，若这条也能自签，
        # 任何能跑代码的调用方都能重写闸门本身；自我层（tier 3）不受此限——AI 的验证单元
        # 拿到证据就能做，代价由自我层自己承担。
        if tier == 2 and proof_map.get("human"):
            try:
                from . import signer as _sg
                _local_signers = {str(_sg.DEFAULT_SIGNER), "null", "unknown"}
            except Exception:            # noqa: BLE001 —— 拿不到签名器清单按最严处理
                _local_signers = {"hmac-local", "null", "unknown"}
            _h_proof = proof_map.get("human") or {}
            if str(_h_proof.get("signer") or "unknown") in _local_signers:
                proof_map.pop("human", None)
                claims_for_verify = [c for c in claims_for_verify
                                     if not (isinstance(c, str)
                                             and _norm_review_unit(c) == "human")]
                unverified_crypto.append({
                    "unit": "human",
                    "reason": ("structural_needs_external_signer（结构层需外部协作确认："
                               "human 章须由部署侧工程 signer 产出，进程内 hmac-local 不算）"),
                })

        from . import review_evidence as _re
        auth_actor = self._authenticated_actor()
        try:
            res = _re.verify_claims(
                claims_for_verify,
                ledger_path=self.decisions_log,
                actor=auth_actor,
                node_id=node_id,
                grant=getattr(self, "_review_grant", None),
                proof=proof_map or None,
            )
        except Exception as exc:     # noqa: BLE001 —— 证据判定失败即 fail-closed
            try:
                self._audit("reviewer_evidence_error", node_id or "",
                            error=type(exc).__name__)
            except Exception:
                pass
            res = {"accepted": [], "rejected": [
                {"unit": str(_sanitize_review_claim(c)), "why": "证据判定异常（fail-closed）"}
                for c in claims_for_verify], "grant_used": False}
        if res.get("grant_used"):
            self._review_grant = None          # 一次性授权，用完即作废
        rejected_all = list(res.get("rejected") or ())
        for uv in unverified_crypto:
            uv_claim = uv.get("claim")
            uv_unit = (uv.get("unit")
                       or (uv_claim.get("unit") if isinstance(uv_claim, dict) else None)
                       or "credential")
            rejected_all.append({
                "unit": str(uv_unit),
                "why": str(uv.get("reason") or "credential_invalid"),
            })
        if rejected_all:
            try:
                self._audit("reviewer_claims_rejected", node_id or "",
                            units=[str(r.get("unit")) for r in rejected_all],
                            why=[str(r.get("why"))[:120] for r in rejected_all])
            except Exception:        # noqa: BLE001 —— 留痕失败不改变判决
                pass
            import sys as _sys
            _k = tuple(sorted(str(r.get("unit")) for r in rejected_all))
            _seen = globals().setdefault("_RV_WARNED", set())
            if _k not in _seen:
                _seen.add(_k)
                _sys.stderr.write("[writegate] 复核声明未采信：%s（%s）\n"
                                  % ("/".join(_k), str(rejected_all[0].get("why"))[:120]))
        return tuple(res.get("accepted") or ())
# 生效条件：调用方未声明 sensitivity 时先经 _write_sensitivity 解析出 sens（issue #297：既有节点**继承旧密级**、新节点回落 DEFAULT_SENSITIVITY、既有节点密级判不了则 fail-closed 抛 AccessDenied），再 _rank(sens) 并 principal.require_layer_write(layer, sens)，再 _attribution(kw, sens)（会话归因走三态解析）后转 super().add（并把**原始声明** sensitivity 以 declared_sensitivity 键并传，供库层落盘闸判「声明↔落盘」一致性；未声明时为 None），最后按下发的 nid 调 _index_sensitivity 并返回 nid。
    def add(self, node_id: str, content: str, layer: str = "knowledge",
            sensitivity: str = None, **kw) -> str:
        # issue #322（复核补）：本层在 super().add 之前就要**读既有节点**做密级继承
        # （_write_sensitivity 内部 get() + subgraph.node_sensitivity），是典型的
        # 「读旧值 → 据此落盘」；锁若只在 MdCGOS.add 里，这段读改写仍在锁外
        # （并发下按陈旧密级落盘）。故本层整段持同一把 node 锁——同线程重入由
        # fsutil._ReentrantFileLock 按深度计数，super().add 再取不会自锁。
        with node_write_lock(self, node_id):
            sens = self._write_sensitivity(node_id, sensitivity)
            _rank(sens)
            # issue #708/#709（2026-10-28）：把调用方已经取得的复核单元透传给闸。
            # 此前这里只传 (layer, sens)，`reviewed_by` 虽在 **kw 里却从未被消费 ⇒
            # 审计节点与 accept 落盘都被同一个闸挡住。
            #
            # **必须 pop 而不是 kw.get**：`reviewed_by` 是**写入闸的输入参数**，不是记忆
            # 的元数据。若留在 kw 里，它会经 super().add(**kw) 落进 frontmatter
            # （实测：`test_i50c` 的 B1 逐键对拍报出 `reviewed_by: null` 的白名单外差异）。
            raw_reviewers = kw.pop("reviewed_by", None)
            # issue #1009 第 5 项：统一证据过滤器（proof ∪ ledger ∪ grant），
            # 直调面与 MCP 面均不得以未签名字符串自证过闸。
            # 覆写要校验新旧两层。单次写入内按层核验一次，一次性复核授权也适用于同层覆写。
            reviewers_for_layer = None
            _reviewers = None
            if raw_reviewers is not None:
                @lru_cache(maxsize=2)
                def reviewers_for_layer(target_layer):
                    return self._resolve_write_reviewers(node_id, raw_reviewers, target_layer)

                _reviewers = reviewers_for_layer(layer)
            # Knowledge is a protected destination: the generic off switch must not
            # bypass its review policy, whether this is a promotion or a new write.
            # Issue #1121：强制复核守**knowledge 晋升**（既有节点由别层升入 knowledge）。
            # 普通 knowledge 新写仍按 MDCG_WRITE_GATE 档位；晋升不可被全局 off 关闭，
            # 因为「升层」是把候选变成长期知识的那一步，等于闸门本身。
            _force_review_gate = False
            if str(layer or '').lower() == 'knowledge':
                _prev = self.get(node_id)
                _prev_layer = str(((_prev or {}).get('frontmatter') or {}).get('layer') or '')
                _force_review_gate = bool(_prev_layer and _prev_layer != 'knowledge')
            self.principal.require_layer_write(layer, sens, reviewers=_reviewers, force_enforce=_force_review_gate)
            self._attribution(kw, sens)
            # B2（2026-09-30）：`sens` 是归一后的落盘值，`sensitivity` 才是调用方
            # 的**原始声明**（None=未声明）。两者必须分别下传——库层 `_write_node`
            # 的密级闸据此判「声明 private 而落 internal」这类静默降级；把归一值
            # 当声明传会让闸永远看不出差异（它比的就是同一个值）。
            nid = super().add(node_id, content, layer=layer, sensitivity=sens,
                              declared_sensitivity=sensitivity,
                              _reviewers_for_layer=reviewers_for_layer, **kw)
            self._index_sensitivity(nid, sens)
            # 【自述轮次登记】写时判一次（与查询无关），供 recall 读时注入。
            # 失败一律吞掉：登记只是加速索引，不能影响写入成败。
            try:
                from . import selfstmt as _ss
                if _ss.matches(content):
                    _ss.record(self.root, nid)
            except Exception:
                pass
            return nid

# 生效条件：sens 经 _write_sensitivity（id 走基类单点 _rejected_nid）解析——#439：未声明且有既有节点 ⇒ 继承其密级、显式声明原样优先、既有密级判不了则 fail-closed 抛 AccessDenied；先 principal.require_layer_write("rejected", sens) 与 _attribution(kw, sens)（会话归因走三态解析）后转 super().add_rejected，最后按下发的 nid 调 _index_sensitivity 并返回 nid。
    def add_rejected(self, hypothesis: str, reason: str, sensitivity: str = None, **kw) -> str:
        # issue #439（2026-10-17 U05b）：`sensitivity or DEFAULT_SENSITIVITY` 在**继承
        # 判定之前**把「未声明 + 有既有节点」钉死成 internal ⇒ `_write_sensitivity`
        # 的继承分支永不触发（#297 单点此前只接了 add/propose 两个入口）。id 口径走
        # 基类单点 `_rejected_nid`，不在本层复制 sha1 写法。
        nid = self._rejected_nid(hypothesis)
        sens = self._write_sensitivity(nid, sensitivity)
        self.principal.require_layer_write("rejected", sens)
        self._attribution(kw, sens)
        # 幂等语义（Lead 裁定）：基类命中既有 id 时**不重写**（直接 return），
        # 重入路径上不该产生任何副作用 ⇒ 只在**实际落盘**分支写索引。
        _wrote = not self._node_exists(nid)
        out = super().add_rejected(hypothesis, reason, sensitivity=sens, **kw)
        if _wrote:
            self._index_sensitivity(out, sens)
        return out

# 生效条件：sens 经 _write_sensitivity（id 走基类单点 _unresolved_nid）解析——#439：未声明且有既有工单 ⇒ 继承其密级、显式声明原样优先、判不了 fail-closed；先 principal.require_layer_write("unresolved", sens) 与 _attribution(kw, sens)（会话归因走三态解析）后转 super().add_unresolved(question, known_clues, goal)，最后调 _index_sensitivity 并返回 nid。
    def add_unresolved(self, question: str, known_clues: str = "", goal: str = "",
                       sensitivity: str = None, **kw) -> str:
        # issue #439：同 add_rejected —— id 口径走基类单点 _unresolved_nid（身份文本
        # topic 优先、缺省 question，与基类幂等键逐字一致），密级走 _write_sensitivity。
        nid = self._unresolved_nid(question, kw.get("topic"))
        sens = self._write_sensitivity(nid, sensitivity)
        self.principal.require_layer_write("unresolved", sens)
        self._attribution(kw, sens)
        # 既有 id ⇒ 基类走 _refresh_unresolved（只重渲染正文、fm/密级不动）⇒ 非
        # 实际落盘分支，不写索引（幂等收窄，同 add_rejected）。
        _wrote = not self._node_exists(nid)
        out = super().add_unresolved(question, known_clues, goal, sensitivity=sens, **kw)
        if _wrote:
            self._index_sensitivity(out, sens)
        return out

# 生效条件：调用方未声明 sensitivity 时先经 _write_sensitivity 解析出 sens（issue #297：既有节点**继承旧密级**——缺省 confirm 档下提案记录若在入队时就已降成 internal，accept 只会照抄该值，故继承必须发生在这里、不能只补落盘面），再 principal.require_layer_write(kw.get("layer", "knowledge"), sens)（缺省与基类 MdCGOS.propose 的 layer="knowledge" 一致——此前误用 or "contextual" 导致校验层与落盘层错位：knowledge-only 身份被误拒 / contextual-only 身份入队成死提案，2026-09-25 缺陷 #5），再按**既有节点真层真密级**调 protect.require_layer（#346：提案者自己落不了盘的覆写不入队），最后转 super().propose(node_id, content, sensitivity=sens) 并返回其结果。
    def propose(self, node_id: str, content: str, sensitivity: str = None, **kw):
        # 先验证输入形态，再按编号读取原密级。基类还要保护独立直调。
        if not valid_node_id(node_id):
            raise ValueError("invalid_node_id")
        sens = self._write_sensitivity(node_id, sensitivity)
        # issue #709 连带发现（2026-10-28）：propose **不落记忆盘**（只把候选写进 inbox），
        # 却按目标层要求复核单元 ⇒ enforce 下死锁：要写 knowledge 需 reflect、要 reflect
        # 需裁决、要裁决需有提案、提案又要 reflect。故此处跳过 write_gate。
        # 注意：层白名单与密级检查照常；accept 落盘时仍走 add() 的同一道闸，复核不被削弱。
        self.principal.require_layer_write(kw.get("layer", "knowledge"), sens,
                                         skip_gate=True)
        # issue #346（2026-10-17 U05a）：入队面此前只比**声明值**（上面那行是拿
        # `sens`——显式声明时原样返回——去比写入者自己的 clearance），不比对既有
        # 节点的真层真密级 ⇒ 低权身份能把「自己落不了盘的覆写」塞进审核队列，再由
        # 自己/属主 accept 落盘（缺陷形态：orchestr 入队 + orchestr 自批）。
        # 与直写面 `write_qualify`、merge 支 N131、`MdCG.add` 的新闸同口径：
        # 判据单点 `protect.require_layer`（取既有节点真层真密级），提案者落不了
        # 盘的覆写**不入队**。覆盖 cg(op=write) 审核闸 / 一致性闸 / mdcg_propose /
        # gated DEFER 几个入队点（它们都经本函数）。
        if isinstance(node_id, str) and node_id:
            self._maybe_reload_index()
            _ex = (self.index.get("nodes") or {}).get(node_id)
            if _ex is not None:
                # issue #1006（2026-11-22 复核）：第二支路漏传 skip_gate ⇒ enforce 下
                # 「新节点能入队、既有节点入不了队」（同一函数、同一身份，只因目标
                # 节点是否已存在而一过一拒）。入队不落记忆盘，故与上一行同口径跳过
                # write_gate 一档；层白名单与密级判定**照常**（由 require_layer 执行）。
                protect.require_layer(self, node_id,
                                      layer=_ex.get("layer") or None,
                                      sensitivity=_ex.get("sensitivity") or None,
                                      skip_gate=True)
        return super().propose(node_id, content, sensitivity=sens, **kw)

# 生效条件：sens 经 _write_sensitivity（id 走基类单点 _goal_nid）解析——#439：未声明且有既有目标 ⇒ 继承其密级、显式声明原样优先、判不了 fail-closed；先 _rank(sens) 并 principal.require_layer_write("goals", sens)，再转 super().add_goal，最后按 gid 调 _index_sensitivity 并返回 gid。
    def add_goal(self, goal: str, sensitivity: str = None, **kw) -> str:
        # issue #439：目标同 id 覆盖（基类 add_goal 恒走 add、无幂等短路）⇒ 密级
        # 也必须继承——id 口径走基类单点 _goal_nid，密级走 _write_sensitivity。
        # #426-H 的另一半（分派层转发 sensitivity）随本批同修。
        gid = self._goal_nid(goal)
        sens = self._write_sensitivity(gid, sensitivity)
        _rank(sens)
        self.principal.require_layer_write("goals", sens)
        gid = super().add_goal(goal, sensitivity=sens, **kw)
        self._index_sensitivity(gid, sens)
        return gid

# 生效条件：先 principal.require_layer_write("goals", DEFAULT_SENSITIVITY)，再转 super().set_goal_status(node_id, status)。
    def set_goal_status(self, node_id: str, status: str):
        self.principal.require_layer_write("goals", DEFAULT_SENSITIVITY)
        return super().set_goal_status(node_id, status)

# 生效条件：verdict（转 str 去空白 lower）属于 {"confirmed","weakened","falsified"} 三态**任一**时**先做索引代际探活重载**（N196：索引缺条目 ≡ 本进程陈旧，不得据以跳过层写闸），随后自索引条目（含 _dirty 未刷条目，口径同 MdCG.get）取该条目 layer 与 sensitivity（缺省回落 DEFAULT_SENSITIVITY）调 protect.require_layer→principal.require_layer_write（N209：三态全覆盖——confirmed/weakened 同样重写被验证节点本体 frontmatter，verify 角色 layers_allow 本就只含 rejected/contextual，tokens.py verify spec forbidden 显式列明「不得改被验证内容」），与 add/add_rejected 同一闸口；随后把 override 原样转 super().verify（受保护节点的 guard_forget 快照留痕在基类 falsified 分支内）。verdict 非法（如空串）时不加闸直接把原值转 super().verify（ValueError 语义由基类维持）；目标节点在重载后索引中仍无条目时同样不加闸（not_found 语义由基类维持，且基类 get 取不到即不写盘）。
    def verify(self, node_id: str, evidence: str, verdict: str,
               override: bool = False, superseded_by: str = None):
        v = str(verdict or "").strip().lower()
        # superseded 同属「对被验证内容的写」（改 fm + 推进 lifecycle），与三态
        # 共用同一道层写闸；漏进来就会重演 N209 的「零闸分支」形态。
        if v in ("confirmed", "weakened", "falsified", "superseded"):
            # N196（2026-09-28）：此前直读本进程内存索引且「缺条目 = 放行」——
            # 他进程刚写入并 compact 的节点在本进程索引中不存在时，N130 的
            # 层写闸被整段跳过：verifier（layers_allow=rejected/contextual）
            # 可 falsified 删掉 knowledge 层节点（实测：陈旧索引下删除成功且
            # 盘上原文消失；先重载则 AccessDenied、原文保留）。先探活重载，
            # 「真不存在」与「本进程陈旧」两态才可区分。
            #
            # N209（2026-09-28，同族次生缺口）：闸此前只落在 falsified 一态，
            # confirmed/weakened 分支**零闸**——同一 verifier 令牌可借
            # `mdcg.verify` 的 confirmed/weakened 分支直写被验证节点本体
            # （confidence/evidence_count/positive|negative_evidence/evidence_log）、
            # 连续 weakened 再把 knowledge 节点降级迁出到 contextual，且经
            # mark_dependents 把任意层依赖者置 doubted。三态同为「对被验证
            # 内容的写」，同一闸口一起接上。
            self._maybe_reload_index()
            e = (self.index.get("nodes") or {}).get(node_id)
            if e is None:
                with self._dirty_lock:
                    e = (getattr(self, "_dirty", None) or {}).get(node_id)
            if e:
                protect.require_layer(
                    self, node_id, layer=e.get("layer"),
                    sensitivity=e.get("sensitivity"))
        return super().verify(node_id, evidence, verdict, override=override,
                              superseded_by=superseded_by)

# 生效条件：sens 取 sensitivity or DEFAULT_SENSITIVITY，经 _rank(sens) 与 principal.require_write(sens) 后把 m 基于 meta 复制并 setdefault tenant 与 _attributed_session(sens)（写归因三态：env/请求声明→原值；未声明的进程自动随机→unattributed，私有档豁免见该函数）、harness 与 unit 为真值时补入，再强制 m["sensitivity"]=sens，text 经 _seal_content("_recent", text, sens) 后连 tags=tags 一起转 super().remember_event（window 为 None 时不传该参，否则带上 window）。
    def remember_event(self, role: str, text: str, tags=None, meta=None,
                       window=None, sensitivity: str = None):
        sens = sensitivity or DEFAULT_SENSITIVITY
        _rank(sens)
        self.principal.require_write(sens)
        if window is not None:
            # issue #166③：收窄滚动窗口 = 变相绕过 clear 的管理闸（window<=0
            # 清空、window=1 只留一条）——与 clear_recent 的 require_admin 同构。
            from .mdcg import DEFAULT_RECENT_WINDOW as _DRW
            try:
                _w = int(window)
            except (TypeError, ValueError):
                _w = None
            if _w is not None and _w < _DRW:
                self.principal.require_admin("shrink_recent_window")
        m = dict(meta or {})
        m.setdefault("tenant", self.principal.tenant)
        # 写归因三态（2026-10-07）：此前恒取 principal.session（自动随机时事件
        # 归因不可辨认；且请求声明对事件面静默失效）；现与节点/入队同一单点
        # 解析——事件面与写面同口径（显式 meta["session"] 仍不可覆盖）。
        m.setdefault("session", self._attributed_session(sens))
        # issue #712（2026-10-30 验证单元复核发现）：**身份归属此前漏落**——
        # 同函数里 tenant/session/harness/unit/sensitivity 都从 principal 落值，
        # 唯独 `actor`（「谁说的」）没落 ⇒ 注入面拿到的 actor 恒为 None，
        # 「哪些是自己做的、哪些是别人做的」这一要素在库层是空的。
        # 用 setdefault：调用方显式传 meta["actor"] 时不被覆盖（与上面同款口径）。
        m.setdefault("actor", self.principal.actor)
        # 2026-10-30 理论《身份与人格》七要素落地：仅补**归因必需**的三维，
        # 不给事件加权限快照（clearance/layers_allow/ops_allow 一律不写——权限是
        # 当前态不是历史事实，固化进事件会造出「假的当时有权」；权限由
        # sensitivity（数据属性）+ 读取时判据承担）。
        #   · token_id      = **编号**（同名不同人可区分）
        #   · identity_role = **职业身份**（干什么；与 role 参数的 user/assistant 不同层，
        #                     故用不同键名，避免与消息角色混淆）
        #   · parent        = **汇报线**（有上级时才落）
        m.setdefault("token_id", getattr(self.principal, "token_id", None))
        m.setdefault("identity_role", getattr(self.principal, "role", None))
        if getattr(self.principal, "parent", None):
            m.setdefault("parent", self.principal.parent)
        if getattr(self.principal, "harness", None):
            m.setdefault("harness", self.principal.harness)
        if getattr(self.principal, "unit", None):
            m.setdefault("unit", self.principal.unit)
        m["sensitivity"] = sens
        text = self._seal_content("_recent", text, sens)
        if window is None:
            return super().remember_event(role, text, tags=tags, meta=m)
        return super().remember_event(role, text, tags=tags, meta=m, window=window)

    # ---------- 读：密级过滤 ----------

# 生效条件：以 limit（默认 100）取 consistency.history 的留痕后按调用方身份过滤——principal.can_admin 原样返回；否则逐条按记录自带的 sensitivity（缺键＝升级前旧记录，密级不可判）判定，为 public/internal 且 principal.allows 命中时原样保留，其余一律 consistency.scrub_record 去原文后返回；条数与顺序不变。
    def consistency_history(self, limit=100):
        """冲突判定留痕：为什么冲突 / 为什么放行（**按密级过滤**）。

        issue #298（2026-10-14 DSH 端）：`_consistency.jsonl` 只要求 write 权限
        即可读（`mcp_server.py` 的 `"mdcg_consistency": "write"`），而各写角色
        （record/reflect/sustain/verify/orchestr）都有 write——此前本方法直接转调
        `consistency.history`，**没有任何可见性过滤**，于是 internal 级令牌能读到
        private/restricted 写入的条件原文，而同一令牌 `get` 那个节点判 not_found。
        对照：`status`、`audit` 两个读面都按可见性过滤。

        两态：
          · can_admin（设计者，需整体判断）——原样返回，与 `_readable` 的
            绑定档豁免同款；
          · 其他身份——记录自带 `sensitivity` 为 public/internal 且 clearance
            覆盖时原样保留；其余（含加密档、以及**升级前写下、没有 sensitivity
            键**的旧记录）一律去原文。旧记录密级不可判 ⇒ fail-closed 去原文
            （与 `_readable` 的「密级未知按 secret」同向：宁可少读，不可越权）。

        诚实边界：本过滤是**读面**收口，不改写历史文件——升级前已明文落盘的
        条件原文仍在 `_consistency.jsonl` 里，需轮转/清理由维护者裁定。
        """
        recs = consistency.history(self, limit=limit)
        if self.principal.can_admin:
            return recs
        out = []
        for r in recs:
            lvl = str((r or {}).get("sensitivity") or "").strip().lower()
            if lvl in ("public", "internal") and self.principal.allows(lvl):
                out.append(r)
            else:
                out.append(consistency.scrub_record(r))
        return out

    # ---------- 读：密级过滤 ----------

# 生效条件：e 的 sensitivity 为假值时先 _read 回填为 fm 的 sensitivity or DEFAULT_SENSITIVITY，再以 self.principal.allows(sens) 的布尔结果为准。
    def _readable(self, e, session=None) -> bool:
        """读可见性单点判定：clearance × sensitivity（密级）∧ 会话绑定（归属）。

        会话绑定（issue #35 设计定稿 2026-09-23，使用者拍板）：
          · public / internal = 跨会话共享档——任何通过 clearance 的会话可见；
          · private / secret  = 会话绑定档——仅归属会话（frontmatter.session）
            可见；can_admin（设计者，需整体判断）豁免。
          · 绑定档无归属（存量节点）：fail-closed，仅设计者可见（宁可少读，
            不可越权——与下方 sensitivity 回填同款纪律）。
          · 查询侧 session 参数（含 "*"）不参与绑定档判定——身份不可自报；
            共享档本就跨会话可见，故该参数在 Secure 层不再改变任何可见性。
        """
        sens = e.get("sensitivity")
        if not sens:
            # 索引可能被「无密级上下文」的实例重建而丢掉该字段：按盘上真相回填。
            # V21-2（批次 34，外部报告）：`_read` 失败（返回 None 头）时**不得**
            # 回落宽松默认——那会把受保护节点判成 internal 对平级可见
            # （fail-open）。密级未知 = 按最高档 secret 处理（fail-closed：
            # 宁可误禁，不可越权）。
            fm, _c = self._read(e)
            if fm is None:
                sens = "secret"
            else:
                sens = fm.get("sensitivity") or DEFAULT_SENSITIVITY
            e["sensitivity"] = sens
        # issue #146③-b：**非法密级值按隔离处理**（fail-closed 不可读，**不抛**）。
        # 修前：`sensitivity` 被手改坏（如 `sensitivity: internl` 或漏 `}` 后
        # 变成字符串片段）时，下面 `self.principal.allows(sens)` 里的 `_rank(sens)`
        # 抛 `AccessDenied` 从 `_readable` **逃出**，炸穿 `_candidates` → 整个
        # 检索入口 500（一个坏文件炸全员检索）。此处收口为「不可见」——与
        # 「密级未知按 secret」同向的 fail-closed，且不再有异常逃逸面。
        if sens not in SENSITIVITY_ORDER:
            return False
        # restricted = 错误处置标记（批次 28 分型，使用者裁定）：不走纯密级
        # rank——密级底线 internal ∧ 错误处置链路角色（designer/orchestr/
        # verify，或 can_admin）。平级（record/worker）与下游（output/guest）
        # 限读，处置链路必读——故意的冲突设计在此消解。
        if sens == "restricted":
            from .security import can_read_restricted
            return (self.principal.allows("internal")
                    and can_read_restricted(self.principal))
        if not self.principal.allows(sens):
            return False
        if _rank(sens) >= _rank("private"):
            if self.principal.can_admin:
                return True
            # 绑定档判定**恒用 principal.session（服务端身份，不可伪造）**——
            # 查询侧 session 参数（含 "*"）不构成豁免：调用方自报的会话不能
            # 越过身份看别人的 private（与 _attribution「env 固定会话时请求
            # 声明一律忽略」同款纪律）。
            nsess = e.get("session")
            return bool(nsess) and nsess == self.principal.session
        return True

# 生效条件：nid 在 index["nodes"] 中有条目且 _readable(e) 为真时返回 True，否则（无条目/不可见）返回 False；作为 chain.adjacency 的读隔离谓词（cg._chain_visible）被消费——关系链面（causal_chain/explain_chain/causal_path/检索 chain 路 provenance 经 expand_from_seeds）由此单点隔离，不可见节点的出边、边条件文本与下游拓扑不再进入链展开；实例身份稳定（_readable 绑定档恒用 principal.session），与 adjacency 缓存无串台。
    def _chain_visible(self, nid) -> bool:
        """关系链可见性谓词（chain.adjacency 读隔离闸，2026-09-25）。"""
        e = (self.index.get("nodes") or {}).get(nid)
        return bool(e) and self._readable(e)

# 生效条件：先以 limit=None 取 super().list_goals(status=status) 的全量，再只保留 index 中 _readable(e) 为真的目标，limit 为真值时返回 keep[:limit]、否则返回全部 keep。
    def list_goals(self, status=None, limit=None):
        """读隔离：只返回当前 clearance 可见的目标（active_goals/goal_text 同源过滤）。"""
        out = super().list_goals(status=status, limit=None)
        keep = []
        for g in out:
            e = self.index["nodes"].get(g["id"])
            if e is not None and self._readable(e):
                keep.append(g)
        return keep[:limit] if limit else keep

# 生效条件：返回 m 的 sensitivity；缺键（升级前旧记录 / 非 Secure 直写）按最保守档 "secret" 兜底。
    # issue #447：与 consistency_history 的「密级不可判 ⇒ fail-closed 去原文」同向——近期事件面
    # 原按 DEFAULT_SENSITIVITY(internal) 放行，缺键旧记录的明文对 internal 读方可读、会话绑定检查
    # 也被连带跳过；本单点把缺键兜到上限档（designer/admin 仍可读，非 admin 按 secret 判）。
    def _recent_effective_sens(self, m):
        return (m or {}).get("sensitivity") or "secret"

# 生效条件：先以 limit=0 取全量，逐条跳过 meta.tenant 与 self.principal.tenant 不一致的、以及 principal.allows(self._recent_effective_sens(meta)) 为假的（缺 sensitivity 键按最保守档 "secret" fail-closed，issue #447），文本加密时解封失败（None）也跳过，最后 limit 为真值返回 keep[:limit]、否则返回全部 keep。
    def recent_events(self, limit=20, roles=None, since=None, newest_first=True):
        """读隔离：只返回本 tenant 且当前 clearance 可见的近期事件。"""
        out = super().recent_events(limit=0, roles=roles, since=since,
                                    newest_first=newest_first)
        keep = []
        for r in out:
            m = r.get("meta") or {}
            if m.get("tenant", self.principal.tenant) != self.principal.tenant:
                continue
            # issue #447：缺 sensitivity 键按最保守档 fail-closed（与 consistency_history 对齐）。
            msens = self._recent_effective_sens(m)
            if not self.principal.allows(msens):
                continue
            # 会话绑定档（private/secret）：近期事件同口径——仅归属会话，
            # 设计者豁免（issue #35 设计定稿，与 _readable 一致）。
            if (_rank(msens) >= _rank("private")
                    and not self.principal.can_admin
                    and m.get("session") != self.principal.session):
                continue
            if crypto.is_encrypted(r.get("text")):
                t = self._open_content("_recent", m, r["text"])
                if t is None:
                    continue
                r = dict(r)
                r["text"] = t
            keep.append(r)
        return keep[:limit] if limit else keep

# 生效条件：先 principal.require_admin("clear_recent")，再转 super().clear_recent()。
    def clear_recent(self):
        self.principal.require_admin("clear_recent")
        return super().clear_recent()

# 生效条件：在 super()._candidates(layer=layer, roles=roles, include_work=include_work, session=None（会话判定上收本层：基类硬等值过滤会误剔共享档的他人节点）, branch=branch, ...) 的结果上，只保留 self._readable(e, session=session) 为真的条目（clearance × sensitivity ∧ 会话绑定，见 _readable；时间算子在父类候选层单点已过滤，此处只叠加读可见性）。
    def _candidates(self, layer=None, roles=None, include_work=False,
                    session=None, branch=None, validity=None,
                    start_time=None, end_time=None, start_operator=None,
                    end_operator=None, time_axis=None, view=None, tags_any=None):
        out = super()._candidates(layer=layer, roles=roles, include_work=include_work,
                                  session=None, branch=branch, validity=validity,
                                  start_time=start_time, end_time=end_time,
                                  start_operator=start_operator,
                                  end_operator=end_operator, time_axis=time_axis,
                                  view=view)
        return [e for e in out if self._readable(e, session=session)]

# 生效条件：在 super()._neg_coverage(terms) 的结果上，只保留 self._readable(e) 为真的条目。
    def _neg_coverage(self, terms):
        return [e for e in super()._neg_coverage(terms) if self._readable(e)]

# 生效条件：probe 为真（缺省，行为与改动前逐位一致）时，索引缺该条目才做代际探活重载（N196）且 super().get 照旧探活；probe=False 时两处探活一并跳过（N276：调用方已在本批读之前探过一次，批量循环内的逐节点读不再各自重探）；其余判据与 probe 无关：node_id 在 self.index["nodes"] 中存在且 self._readable(e) 为假时返回 None，否则转 super().get(node_id, probe=probe)；索引缺该条目时**先做代际探活重载再判可见性**（N196：索引缺条目 ≡ 本进程陈旧，不得据以跳过读隔离），重载后仍无条目才回落 super().get 的 not_found 语义；super().get 返回真值节点后用**同一次读取所得的 frontmatter**（sensitivity/session）再判一次可见性，为假即返回 None（N213：命中陈旧条目的路径不得以旧快照当判据、以新盘面当正文）；
    def get(self, node_id: str, probe: bool = True):
        e = self.index["nodes"].get(node_id)
        if e is None:
            # N196（2026-09-28）：索引缺条目**不**等于「节点不存在」——本进程
            # 可能只是代际陈旧（他进程刚写入并 compact）。直接跳过 _readable
            # 会让读隔离整段失效：跨会话 private / 超密级节点在首次 get 被
            # 放行（实测：同 actor 异 session 的 private 节点在第一读被解出，
            # 第二次读才归 None，因为那时条目已随重载进入索引）。先探活重载
            # 再判可见性；真不存在时 e 仍为 None，super().get 照旧返回 None。
            # 成本只在**未命中**路径（一次 stat），命中路径零变化。
            # N276：probe=False（批内单探针）时本探活同跳——语义窗口见
            # forgetting.redundancy 同注（本批读期间他进程写入不探知）。
            if probe:
                self._maybe_reload_index()
            e = self.index["nodes"].get(node_id)
        if e is not None and not self._readable(e):
            return None                     # 读隔离：不可见即不存在
        node = super().get(node_id, probe=probe)
        if node is None:
            return None
        # N213（2026-09-28）：命中陈旧条目的路径此前**零探活**——可见性判据取自
        # 本进程索引条目（sensitivity/session 是上一代快照），正文却解密自**当前
        # 盘上文件**：判据说 internal 且属本会话、盘面已是他进程写的 private/S2
        # 时，密文照常以明文返回（AEAD 的 AAD 只绑 node_id/tenant/actor，session
        # 是唯一隔离维度）。故返回前用**与正文同源的那次读取**所得的 frontmatter
        # 复核一次：判据与正文同时同源，既杜绝错配也无 TOCTOU 窗口。
        # 成本只在**放行**路径（一次 dict 取键 + 一次判定，无额外 IO）。
        fm = node.get("frontmatter") or {}
        _judge = {"path": node.get("path"),
                  "sensitivity": fm.get("sensitivity"),
                  "session": fm.get("session")}
        try:
            _vis = self._readable(_judge)
        except Exception:                     # noqa: BLE001 —— 判据载体异常按不可见
            _vis = False
        if not _vis:
            return None                     # 陈旧判据放行、盘上真值拒绝：以盘面为准
        return node

# 生效条件：把 *a/**kw 原样转给 super().search_rrf 后，仅保留其结果中每条以 self.index["nodes"].get(结果节点 id) 为索引（索引缺该 id 时用结果节点自身）经 self._readable 判为可见的条目，且 kw["validity"] 为真时该条目经 trust.is_expired 判为未过期者，kw["view"] 为真值时该条目经 roleviews.matches 判为满足视图资格（非法 view ValueError），再返回。
    def search_rrf(self, *a, **kw):
        """RRF 路径里的图扩展会绕过 _candidates，这里显式再过滤一次。

        时效过滤（validity）同属候选资格：图扩展会把过期节点重新带回结果，
        故必须在此与读可见性一并二次过滤，否则过期节点经扩散路径绕过 _candidates。
        角色化读取视图（第四阶段 6.1）同理：view 声明的候选资格对图扩展
        扩散路径同样生效，在此一并兜底。非法 view 由 roleviews.matches 的
        fail-closed 直接抛出（与候选层同口径，不会静默放行）。
        时间算子（阶段二 4.1）同理由此二次过滤——判据复用 `trust.filter_by_time`
        的同一实现口径（`window_matches_node`），**不另写一套轴/算子判断**。
        门控（S1/S1b/S2/S4）：**不是本层的职责**——父类 `MdCGOS.search_rrf` 与
        `search` 共用同一 `apply_retrieval_gates`（C-8），候选面在四路候选生成
        之前即收敛，`meta["gates"]` 原样透传（本层不复制、不改写）。本层只做
        「不可见 / 过期 / 视图不合」的终态剔除，与门控正交（门控=候选面收敛，
        本层=资格兜底），**不得被当作门控的替代**。
        边界：本层计数不并入 `meta["time_filter"]`（该块以父类候选层为准），
        二次过滤只做「不放进结果」的兜底，差额如实不记账。
        """
        res, meta = super().search_rrf(*a, **kw)
        validity = kw.get("validity")
        view = kw.get("view")
        session = kw.get("session")
        now = time.time() if validity else None
        _en_t, _ax_t, _why_t = trust.check_time_args(
            kw.get("start_time"), kw.get("end_time"), kw.get("start_operator"),
            kw.get("end_operator"), kw.get("time_axis"))
        keep = []
        dropped_ids = set()
        for r in res:
            nid = r[0]["id"]
            e = self.index["nodes"].get(nid, r[0])
            if not self._readable(e, session=session):
                dropped_ids.add(nid)
                continue
            # 会话归属兜底已并入 _readable（session 传参）：共享档跨会话可见、
            # 绑定档（private/secret）按归属会话判定（图扩展绕过 _candidates
            # 的串台路径由它一并挡住，与 validity/view 同层兜底）。
            if view is not None and not roleviews.matches(e, view):
                dropped_ids.add(nid)
                continue
            if validity and trust.is_expired(e, now=now):
                dropped_ids.add(nid)
                continue
            if _en_t:
                _m, _miss = trust.window_matches_node(
                    e, _ax_t, trust.parse_time(kw.get("start_time")),
                    trust.parse_time(kw.get("end_time")),
                    kw.get("start_operator"), kw.get("end_operator"))
                if _miss:
                    if _ax_t == "observed":
                        dropped_ids.add(nid)
                        continue          # 观察轴 fail-closed（与候选层同策略）
                elif not _m:
                    dropped_ids.add(nid)
                    continue
            keep.append(r)
        if isinstance(meta, dict) and isinstance(meta.get("provenance"), dict):
            _nodes_idx = self.index.get("nodes") or {}
            _prov = meta["provenance"]

            def _prov_id_ok(_pid):
                if _pid in dropped_ids:
                    return False
                _pe = _nodes_idx.get(_pid)
                if _pe is not None and not self._readable(_pe, session=session):
                    return False
                return True

            _pruned = False
            _clean_prov = {}
            for _pid, _plist in _prov.items():
                if not _prov_id_ok(_pid):
                    _pruned = True
                    continue
                if isinstance(_plist, list):
                    _kept_entries = []
                    for _pitem in _plist:
                        if isinstance(_pitem, dict) and isinstance(_pitem.get("chain"), list):
                            if any(not _prov_id_ok(_hop) for _hop in _pitem["chain"]):
                                _pruned = True
                                continue
                        _kept_entries.append(_pitem)
                    if _kept_entries or not _plist:
                        _clean_prov[_pid] = _kept_entries
                else:
                    _clean_prov[_pid] = _plist
            if _pruned:
                meta = dict(meta)
                meta["provenance"] = _clean_prov
                _pfp = meta.get("path_fingerprint")
                if isinstance(_pfp, dict) and isinstance(_pfp.get("paths"), dict):
                    _pfp2 = dict(_pfp)
                    _ppaths2 = dict(_pfp["paths"])
                    if "provenance" in _ppaths2:
                        _ppaths2["provenance"] = _clean_prov
                        _pfp2["paths"] = _ppaths2
                        meta["path_fingerprint"] = _pfp2
        return keep, meta

    # ---------- 管理：需 can_admin ----------

# 生效条件：principal 在位时调用 principal.require_admin("forget")（越权抛 AccessDenied），返回 None；
    def _forget_admin(self):
        """删除面的**管理权限闸单点**（三档自治批次②：两个入口共用一份口径）。

        为什么抽出来：`forget`（既有）与 `forget_gated`（档位路径）都必须先过
        这道闸——`MdCGSecure` 的 can_admin 要求原先只写在 `forget` 里，档位路径
        若直调 `_forget_apply` 就把它整个跳过了（实测：`MDCG_CAN_ADMIN=0` 的身份
        经 `mdcg_forget` 能把节点删掉）。判据只此一份，两个入口都走它。
        """
        self.principal.require_admin("forget")

# 生效条件：先 _forget_admin()，再转 super().forget(node_id, reason, override=override)；
    def forget(self, node_id: str, reason: str = "", override: bool = False):
        self._forget_admin()
        return super().forget(node_id, reason, override=override)

# 生效条件：先 _forget_admin()（与 forget 同序同错型——管理闸在资格闸与档位判定**之前**），再转 super().forget_gated(node_id, reason, override=override)；三档自治批次② 的 D 删除工具面路径由此把 can_admin 要求带进档位路径；
    def forget_gated(self, node_id: str, reason: str = "", override: bool = False):
        self._forget_admin()
        return super().forget_gated(node_id, reason, override=override)

# 生效条件：先 principal.require_admin("restore")，再转 super().restore(node_id, force=force, overwrite_live=overwrite_live)（#426-E：覆写在位节点需显式确认，默认 False）。
    def restore(self, node_id: str, force: bool = False,
                overwrite_live: bool = False):
        self.principal.require_admin("restore")
        return super().restore(node_id, force=force, overwrite_live=overwrite_live)

# 生效条件：先 principal.require_op("review")（与 review_decide 同款：审核队列是裁决面，不是普通读面），再转 _review_list_visible()。
    def review_list(self):
        """待审候选 + **读可见性过滤**（N201：提案面与节点正文面同口径）。

        修复前：`MdCGOS.review_list` 全函数体零可见性闸，而细粒度工具
        `mdcg_review_list` 只要求 op=read（`guest` 的 ops_allow 就含 read）⇒
        任一无令牌访客读走 designer 以 `sensitivity='private'` 提交的候选正文
        **明文**与 actor/session 归属；同库规范出口 `cg(op=review, action=list)`
        却要 `require_op("review")` —— 两条出口口径矛盾（N201）。

        本覆写把两件事收归单点：op 闸（库层自证，与 `review_decide` 同款——
        分发层映射再收窄一次，两层都不依赖对方）+ 可见性判定（`_readable`，
        与 `get`/`_candidates`/`search_rrf` 同一实现，不另写一套密级/会话口径）。
        密级未知 = 索引未记录该档 ⇒ 按最高档 fail-closed（与 `_readable` 的
        V21-2 纪律同款：宁可误禁，不可越权）；设计者（can_admin）豁免不变。

        内部计数面（health_os）不走本方法，走 `_review_list_visible`——否则
        只读身份（op=read）的体检面会被本闸打成 AccessDenied（见该方法注释）。
        """
        self.principal.require_op("review")
        return self._review_list_visible()

# 生效条件：逐条取 rec 顶层 sensitivity（N201 起写入侧落键）、缺键回退 rec.extra.sensitivity（存量提案）、仍缺按 "secret" fail-closed；以 _readable 判定（clearance × sensitivity ∧ 会话绑定，can_admin 豁免），判定抛异常按不可见；仅可见条目入结果（正文与 actor/session 归属同时不出）。
    def _review_list_visible(self):
        out = []
        for rec in super().review_list():
            sens = (rec.get("sensitivity")
                    or (rec.get("extra") or {}).get("sensitivity")
                    or "secret")            # 未知密级 fail-closed（最高档）
            try:
                vis = self._readable({"sensitivity": sens,
                                      "session": rec.get("session")})
            except Exception:               # noqa: BLE001 —— 判据不可判即不可见
                vis = False
            if vis:
                out.append(rec)
        return out

# 生效条件：先 principal.require_op("review")（语义修正 2026-09-22：裁决权从
#   require_admin 拆出——编排者/仲裁位持 review op 即可裁决，存在级管理权
#   （forget/protect/anchor 写）仍由 require_admin 把守、designer 专属；
#   designer ops=["*"] 天然兼容），再把 *a/**kw 原样转给 super().review_decide；
#   accept/edit 落节点时的层写仍由下游 require_layer_write 按裁决者可写层拦截。
    def review_decide(self, *a, **kw):
        self.principal.require_op("review")
        return super().review_decide(*a, **kw)

# 生效条件：先 principal.require_admin("evolution_rollback")，再转 super().evolution_rollback(entry_id, dry_run=dry_run, note=note)。
    def evolution_rollback(self, entry_id, dry_run=False, note=""):
        """回滚是管理操作：撤回结构变更 → 需 can_admin。"""
        self.principal.require_admin("evolution_rollback")
        return super().evolution_rollback(entry_id, dry_run=dry_run, note=note)

    # ---------- 身份/审计 ----------

# 生效条件：无入参，返回 principal.as_dict、root、按 SENSITIVITY_ORDER 中 p.allows 为真筛出的 readable_sensitivities、index 中 _readable 为真的 nodes_visible 与 nodes_total、encryption（crypto_status）；tokens.role_spec 可用时另补 role_label/duty/forbidden，导入或取值异常则跳过。
    def whoami(self):
        p = self.principal
        out = {"principal": p.as_dict(), "root": self.root,
               "readable_sensitivities": [s for s in SENSITIVITY_ORDER
                                          if p.allows(s)],
               "nodes_visible": sum(1 for e in list(self.index["nodes"].values())
                                    if self._readable(e)),
               "nodes_total": len(self.index["nodes"]),
               "encryption": self.crypto_status()}
        try:                                  # 角色职责自描述（未知角色不阻塞）
            from . import tokens as _tk
            spec = _tk.role_spec(p.role)
            out["role_label"] = spec["label"]
            out["duty"] = spec["duty"]
            out["forbidden"] = spec["forbidden"]
        except Exception:                     # noqa: BLE001
            pass
        return out

# 生效条件：对 meta 先 setdefault tenant/session/clearance（session 经写归因三态单点 self._attributed_session(sens) 取用，与写面同口径；env/请求声明→原值，未声明的进程自动随机→unattributed，sens 达 private 档豁免保持随机），并在 principal.harness、principal.unit 为真值时补入同名键，再转 super()._audit(op, node_id, **meta)；sens 是命名参数、不进 meta（审计记录形状不变）。
    def _audit(self, op, node_id, sens=None, **meta):
        meta.setdefault("tenant", self.principal.tenant)
        # 写归因三态（2026-10-07 设计者裁定）：审计面与写面**同一 sens** 过单点
        # ——此前恒取原始 principal.session，未声明档下审计记随机值而同次写入的
        # 节点是 'unattributed'（审计与写面字面分叉）；sens 达 private 档的绑定
        # 写入两处同为进程随机（豁免在该函数内，非此处硬编码），故不可简化为恒
        # unattributed（那会在绑定档引入**新**分叉）。
        meta.setdefault("session", self._attributed_session(sens))
        meta.setdefault("clearance", self.principal.clearance)
        # 嵌套身份归因：harness（承载端）/ unit（单元分工）只入审计，不参与授权。
        if getattr(self.principal, "harness", None):
            meta.setdefault("harness", self.principal.harness)
        if getattr(self.principal, "unit", None):
            meta.setdefault("unit", self.principal.unit)
        super()._audit(op, node_id, **meta)

# 生效条件：在 super().health_os() 结果上写入 os.sustain（sustain.summary(self)）与 security（principal 的 tenant/clearance、_sensitivity_counts、crypto_status）后返回。
    def health_os(self):
        h = super().health_os()
        # 持续性自维持（常驻 / 心跳 / 会话续接）：只读摘要，不做巡检
        h["os"]["sustain"] = sustain.summary(self)
        h["security"] = {
            "tenant": self.principal.tenant,
            "clearance": self.principal.clearance,
            "sensitivity_counts": self._sensitivity_counts(),
            "encryption": self.crypto_status(),
        }
        return h

# 生效条件：对 self.index["nodes"] 遍历生效——按每条 e 的 sensitivity（假值回落 DEFAULT_SENSITIVITY）累计计数并返回该字典。
    def _sensitivity_counts(self):
        c = {}
        for e in list(self.index["nodes"].values()):
            s = e.get("sensitivity") or DEFAULT_SENSITIVITY
            c[s] = c.get(s, 0) + 1
        return c

# ---- issue #472：审计追加段哈希链（本件载体；校验面单独抽出以便腿可独立调用）---------
# 复用 md_cg/signer.py（签名面/完整性），**不复用** crypto.py（AEAD/加密面）——
# 「先找轮子」的精化：不是「有就用」，而是「对象要对」。0 新增密钥面。
AUDIT_CHAIN_GENESIS = 'hmac1.genesis'
AUDIT_CHAIN_MARK = 'chain'                      #: 该字段=已知退化（链外，系统可预期）
AUDIT_CHAIN_BROKEN = 'AUDIT_CHAIN_BROKEN'       # 1 链内被改行（敌对，硬失败）
AUDIT_KNOWN_DEGRADED = 'AUDIT_KNOWN_DEGRADED'   # 2 已知退化链外行（可预期，软信号）
AUDIT_UNKNOWN_FOREIGN = 'AUDIT_UNKNOWN_FOREIGN' # 3 未知链外插入（可疑/敌对，硬失败）


# 生效条件：rec 为 dict 即成立；返回剔除 sig 后按 sort_keys 的 json 文本（签名与验签共用同一规范化，避免表示歧义）。
def _audit_sign_body(rec):
    body = {k: v for k, v in rec.items() if k != 'sig'}
    return json.dumps(body, ensure_ascii=False, sort_keys=True)


# 生效条件：path 不存在/无有效末行/解析失败时返回 AUDIT_CHAIN_GENESIS；否则返回末行记录的 sig（缺则 GENESIS）。
def _audit_last_sig(path):
    last = ''
    try:
        with io.open(path, encoding='utf-8') as f:
            for ln in f:
                if ln.strip():
                    last = ln
    except OSError:
        return AUDIT_CHAIN_GENESIS
    try:
        return json.loads(last).get('sig') or AUDIT_CHAIN_GENESIS
    except Exception:
        return AUDIT_CHAIN_GENESIS


# 生效条件：log_path 与 rec 传入即成立；正常时补 prev（上一行 sig）与 sig 并返回 rec；
# **签名器不可用时标记 AUDIT_CHAIN_MARK=已知退化并写 stderr（不静默）**，同样返回 rec。
def _audit_chain_link(log_path, rec):
    try:
        from . import signer as _sg
        s = _sg.get_signer()
    except Exception as e:
        rec[AUDIT_CHAIN_MARK] = AUDIT_KNOWN_DEGRADED
        sys.stderr.write('[audit] 签名不可用，本次审计行标记为链外(已知退化)：%s: %s'
                         % (type(e).__name__, e) + chr(10))
        return rec
    rec['prev'] = _audit_last_sig(log_path)
    rec['sig'] = s.sign(_sg.canonical(_audit_sign_body(rec)))
    return rec


# 生效条件：path 可读即成立；返回 (verdict, reason, detail)，verdict ∈ {ok, tampered, known_degraded, unknown_foreign}。
# ★可判性边界（如实，不许改弱）：本函数**不能判**「哈希链的信任根是否被持有者换过」——若被审计方
#   同时握有链密钥与写权限，它可以**重算整条链**使校验通过；那已越出「可判」，进入「权限模型」。
# ★三档信号**互不相同**（不同原因不得产出同一信号）：链内被改行=硬失败；已知退化链外行=**软信号**
#   （降级，运维要知道）；未知链外插入=硬失败（安全要报）。
def _audit_chain_verify(path, signer=None):
    try:
        from . import signer as _sg
        s = signer or _sg.get_signer()
    except Exception:
        s = None
    prev = AUDIT_CHAIN_GENESIS
    detail = {'lines': 0}
    try:
        fh = io.open(path, encoding='utf-8')
    except OSError:
        return 'ok', None, {'lines': 0, 'note': '文件不存在'}
    with fh:
        for i, ln in enumerate(fh, 1):
            if not ln.strip():
                continue
            detail['lines'] = i
            try:
                rec = json.loads(ln)
            except Exception:
                return 'tampered', AUDIT_CHAIN_BROKEN, {'line': i, 'why': '非 JSON'}
            if rec.get(AUDIT_CHAIN_MARK) == AUDIT_KNOWN_DEGRADED and not rec.get('sig'):
                detail.setdefault('degraded', []).append(i)
                continue
            if not rec.get('sig'):
                return 'unknown_foreign', AUDIT_UNKNOWN_FOREIGN, {'line': i, 'why': '无 sig 且无退化标记'}
            if s is None:
                return 'tampered', AUDIT_CHAIN_BROKEN, {'line': i, 'why': '无签名器'}
            if rec.get('prev') != prev:
                return 'tampered', AUDIT_CHAIN_BROKEN, {'line': i, 'why': 'prev 断链'}
            if not s.verify(_sg.canonical(_audit_sign_body(rec)), rec['sig']):
                return 'tampered', AUDIT_CHAIN_BROKEN, {'line': i, 'why': 'sig 不符'}
            prev = rec['sig']
    if detail.get('degraded'):
        return 'known_degraded', AUDIT_KNOWN_DEGRADED, detail
    return 'ok', None, detail
