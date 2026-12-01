# -*- coding: utf-8 -*-
"""md_cg · 自我层 / 锚点层写保护（不可遗忘）

理论出处（全部来自本仓已有文档，非外部发明）：

  · `docs/mdcg/灵枢_自我层定义.md:6`
      SELF 层 = 身份 + 价值观 + 图接口，**不可遗忘**、跨会话自动加载。
      任何实例都能改写自我层 = 自我认知可被任意覆写，与「自我」定义冲突。
  · `docs/mdcg/认知图_MD目录方案_v0.1.md:53`
      `anchor/  # 锚点层（不可遗忘，保护）`
  · `docs/mdcg/认知图_MD目录方案_v0.1.md:412-416`
      「importance 提升（保护：不可遗忘记入 anchor/ 且**受保护标记**）」
  · `docs/mdcg/tool_table_v0.3.0.md:15`
      「importance_hint 可显式提示重要性（**≥0.7 触发不可遗忘保护**）」

三层保护（任一命中即受保护）：

  ┌ 1. 层保护      layer ∈ {self, anchor}
  ├ 2. 显式标记    frontmatter.protected == True
  └ 3. 重要性保护  importance ≥ 0.70（写入时自动打标）

**关键区分：不可遗忘 ≠ 不可覆盖。**
  · 不可遗忘（forget / 降级搬迁）：层保护 + protected 标记 + importance≥0.7 三者都拦。
    文档原话是「不可遗忘」「触发不可遗忘保护」——重点是**别弄丢**。
  · 不可覆盖（覆写同一 id）：只拦 层保护 + 显式 immutable 标记。
    因为 goal_*/fix_*/kp_* 这类 id 是内容派生、由系统自身幂等更新，
    若 importance≥0.7 就禁止覆写，会把正常的状态更新全部误伤。
    自我认知之所以不可篡改，靠的是 **self/anchor 层**这个强信号，
    而不是"重要性高"这个弱信号。

受保护节点的动作必须显式 `override=True`：动作前先把旧版本快照进
`_protected_history/<id>/<时间戳>.md`，并把「谁、何时、为何」记进
`_protected_audit.jsonl`——保护不等于黑箱。

注意：新建（索引中不存在的节点）不受限。保护的是「已有自我认知不被改/删」，
不是「禁止产生自我认知」，否则审计节点等正常写入会被误伤。
"""
import os
import time

from . import nodefile
from .fsutil import append_jsonl, atomic_write
from .security import DEFAULT_SENSITIVITY, SENSITIVITY_ORDER

PROTECTED_LAYERS = ("self", "anchor")
AUTO_PROTECT_IMPORTANCE = 0.70
HISTORY_DIR = "_protected_history"
AUDIT_FILE = "_protected_audit.jsonl"

# 索引条目里的**门控三键**（键集单点定义）：`_node_entry`（mdcg.py:1294-1298）与
# `_stage`（mdcg.py:1848-1851）恒落这三键，值可为 None ⇒「键不存在」不是
# 「未标记」的可靠判据（N213 同根，2026-09-28）。None = **索引未记录该标记**。
_GATE_UNKNOWN_KEYS = ("protected", "immutable", "self_state")


class ProtectionError(PermissionError):
    """受保护节点的写动作被拒绝。"""


# ---------------------------------------------------------------- 判定

# 生效条件：cg 具备可调用的 _maybe_reload_index 时先经 _probe 调一次（索引代际探活，异常静默）；随后对任意 cg、node_id 返回 `(cg.index 或其假值时的 {})["nodes"]`（该键缺失或假值时为 `{}`）中以 node_id 为键的值，索引无此键时返回 None。
def _entry(cg, node_id):
    """索引条目读取单点（判定前**代际探活**）。

    N213 同根（2026-09-28）：保护面的全部判据（_fm / is_protected / is_immutable
    / guard_write / guard_forget / guard_move / stats）都经由本函数直读**本进程
    内存索引**，而写面只有 `MdCG.add`（mdcg.py:1508）接了探活——删除（forget）、
    降级搬迁（_move_layer）、统计与角色视图等出口全都没有。他进程（serve 常驻、
    autoflush=1 只 flush 不 close）新盖的 immutable/protected 在陈旧条目上不存在
    → 判定「未标记」→ 受保护节点被静默覆写/删除/搬迁，无快照无审计。
    探活放在这里 = 保护面一次接线、全部出口同闸（签名未变时只有一次 stat +
    一次 listdir；重载是稀疏事件）。同理 `_resolve_target` 的探活在本函数外层
    成了冗余的一次廉价检查，保留不动。
    """
    _probe(cg)                            # 探活实现在 _probe（唯一），本函数不再内联
    return ((getattr(cg, "index", None) or {}).get("nodes") or {}).get(node_id)

# 为何 _probe / known_nodes 放在本判定单点**之后**（而不是之前）：
# 既有裁定 md_cg/test_n212_n213_n224_generation_gates.py 的 6f 是**源码窗口**断言——
# 窗口从本单点起、到下一个判定函数（_fm）的定义前为止，窗口内必须出现探活入口
# （判据名：protect._entry 判定前代际探活（写/删/搬迁三面同闸））。把探活实现留在该
# 窗口内，既满足既有裁定，又**不把探活复制成两份**（#413「同语义两处实现、只加固一侧」
# 正是要避免的形态）。
# ⚠ 本注释**不得**出现窗口两个端点的字面量（前者会改起点、后者会把窗口截断在此——
# 实测踩过：注释里写了端点字面量 ⇒ 窗口在注释处结束、探活实现落在窗口外，6f 仍红）。
def _probe(cg):
    """索引代际探活（**唯一实现**）：_entry（单条目形态）与 known_nodes（集合形态）共用。

    为何抽成一处：探活纪律一旦分叉，就会出现「这面记得探活、那面忘了」的族（#415 正是
    如此——writepipe._gate_deps 与该函数同宗判据却漏了探活）。
    """
    _reload = getattr(cg, "_maybe_reload_index", None)
    if callable(_reload):
        try:
            _reload()
        except Exception:              # noqa: BLE001 —— 探活失败不得阻断判定本身
            pass


# 生效条件：先经 _probe(cg) 探活，随后返回 (cg.index 或其假值时的 {})["nodes"]（该键缺失或假值时为 {}）**本身**（只读契约：调用方不得就地修改）；读面异常时返回 {}，恒不抛。
def known_nodes(cg):
    """**集合形态**的索引判据单点（判定前代际探活）—— #415。

    #415 根因（2026-10-16）：writepipe._gate_deps 判「依赖目标是否存在」时**裸读**
    set((getattr(cg, "index", None) or {}).get("nodes") or {})，判前无探活 ⇒ 他进程
    （serve 常驻 / 另一实例）刚建的依赖目标在**陈旧条目**里不存在 ⇒ **合法写入被硬拒**
    （E051 依赖目标不存在）。与 #403「陈旧 ⇒ 误放行覆写」同族、后果相反。

    与 _entry 同形同实现：**一次探活 + 返回同一数据面**（单条目 vs 集合两种形态）。
    为什么不返回 set：每次判定复制一份 id 集合是 O(N)，而本函数在**写入热路径**上；
    返回索引**同一映射对象**并约定只读即可——判定只需要 in。
    """
    _probe(cg)
    try:
        return (getattr(cg, "index", None) or {}).get("nodes") or {}
    except Exception:                  # noqa: BLE001 —— 读面异常不阻断判定
        return {}


# 生效条件：cg 索引中无 node_id 条目时返回 None；有条目时先取 layer/importance（缺 importance 键回落 0.5）/protected/protection_reason/immutable/self_state/importance_source（issue50-e：缺键读 None），仅当条目缺 protected 或 immutable、或（缺 self_state 且条目 layer∈PROTECTED_LAYERS）、或（条目 layer∈PROTECTED_LAYERS 且 _GATE_UNKNOWN_KEYS 中任一键的值为 None）时再经 cg.get(node_id) 用 frontmatter 覆盖这些键（cg.get 抛异常或返回假值时保留索引值；layer 取 frontmatter.layer or 索引 layer，importance 缺键时回落索引 importance）。
def _index_mtime(cg):
    """索引文件的最后写时间（缓存到 cg 上）。用于 mtime 级新鲜度判定。"""
    cached = getattr(cg, "_idx_mtime", None)
    if cached is not None:
        return cached
    import os as _os
    v = 0.0
    try:
        v = _os.path.getmtime(_os.path.join(cg.root, "_index.json"))
    except OSError:
        pass
    try:
        cg._idx_mtime = v
    except Exception:
        pass
    return v

def _file_newer(cg, node_id):
    """该节点的 .md 是否比索引新（一次 stat，微秒级）。
    索引条目里没有 mtime ⇒ 以「索引文件时间」为基线：文件更新即视为外部改过。"""
    import os as _os
    e = _entry(cg, node_id) or {}
    rel = e.get("path")
    if not rel:
        return False
    try:
        return _os.path.getmtime(_os.path.join(cg.root, rel)) > _index_mtime(cg)
    except OSError:
        return False

def _fm(cg, node_id, fresh=False):
    """取判定所需 frontmatter。
    fresh=True  ⇒ **强制读盘**（单节点判定）。
    fresh=False ⇒ 读索引；但**若该文件比索引新**（外部手改），仍读盘。
    ⇒ 「原文为真源」在判定面成立，代价是每节点一次 stat（微秒级），不是一次读盘。
    """
    if fresh:
        node = cg.get(node_id)
        if not node:
            return None
        fm0 = dict(node.get("frontmatter") or {})
        fm0.setdefault("layer", node.get("layer"))
        return fm0

    """取判定所需的 frontmatter 字段；索引快照门控字段**未知**时回退读文件。"""
    e = _entry(cg, node_id)
    if e is None:
        return None
    fm = {
        "layer": e.get("layer"),
        "importance": e.get("importance", 0.5),
        "protected": e.get("protected"),
        "protection_reason": e.get("protection_reason"),
        "immutable": e.get("immutable"),
        "self_state": e.get("self_state"),
        # issue50-e：重要度来源进判定面（_node_entry/_stage 恒落该键，值可为
        # None ⇒「缺省来源」；老索引条目缺键时 .get() 同样得 None，等价缺省）。
        "importance_source": e.get("importance_source"),
        # issue #980（2026-11-18）：确认位必须随 fm 进判据，否则按分分支
        # 永远看不到它、带确认的 hint 也判不保护。
        "importance_confirmed_by": e.get("importance_confirmed_by"),
    }
    # 回退读文件：索引快照缺字段时。self_state 只在受保护层（self/anchor）
    # 需要，回退代价被限制在少量节点上，不影响全量统计性能。
    _layer = str(e.get("layer") or "")
    need_fallback = ("protected" not in e or "immutable" not in e
                     or ("self_state" not in e
                         and _layer in PROTECTED_LAYERS))
    # N213 同根（2026-09-28）：`_node_entry`/`_stage` **恒落**这三键（值可为
    # None）⇒ 上面的「缺键」判据在本仓所有构造点恒假、第四个析取子句不可达，
    # `_fm` 100% 信任索引、**从不重读文件**；索引里的 None 被当「未标记」采信，
    # 而「只改文件、不进索引写日志」的门控写点（`protect.mark` 一类）在陈旧
    # 条目里正是 None → guard_write/guard_forget/guard_move 静默放行。
    # 值为 None 即「索引未记录该标记」，唯一权威是文件——但读盘有代价，
    # 只在**受保护层**（self/anchor，节点数极少；层保护本身已拦 不可覆盖/
    # 不可遗忘，None 决定的是 self_state 豁免与层间搬迁的细粒度判定）无条件
    # 回退；非受保护层由「门控写点必须进写日志」承担（`mark` 已随本批接线，
    # `add(immutable=True)` 本就经 _stage），故不付全池读盘代价。
    if not need_fallback and _layer in PROTECTED_LAYERS \
            and any(e.get(_k) is None for _k in _GATE_UNKNOWN_KEYS):
        need_fallback = True
    if need_fallback:
        try:
            node = cg.get(node_id)
        except Exception:
            node = None
        if node:
            f2 = node.get("frontmatter") or {}
            fm["protected"] = f2.get("protected")
            fm["protection_reason"] = f2.get("protection_reason")
            fm["immutable"] = f2.get("immutable")
            fm["self_state"] = f2.get("self_state")
            fm["layer"] = f2.get("layer") or fm["layer"]
            fm["importance"] = f2.get("importance", fm["importance"])
            fm["importance_source"] = f2.get("importance_source")
            fm["importance_confirmed_by"] = f2.get("importance_confirmed_by")
    return fm


# 生效条件：cg 索引无 node_id 条目（_fm 直接返回 None，不走回退读文件）时返回 (False, '')；有条目时按 layer∈PROTECTED_LAYERS 返回 (True, 层保护)；否则 protected is True 时返回 (True, protection_reason 或 '显式保护标记')；否则 importance（缺失/假值/float 转换异常一律按 0.0）≥AUTO_PROTECT_IMPORTANCE 且 importance_source 为 None（键缺省）或 'hint' 时返回 (True, 重要性保护)——issue50-e：'heuristic' 等显式非 hint 来源不得由分数触发；其余返回 (False, '')。
def is_protected(cg, node_id, fresh=False):
    """**不可遗忘**判定 → (是否受保护, 原因)。节点不存在返回 (False, "")。

    issue50-e（2026-10-02，使用者裁定「读面也只认显式来源」）：按分自动保护
    只对**缺省来源或显式 hint** 的分数生效。issue50-d 落盘了启发式真分
    （importance=0.7x + importance_source="heuristic"、不打保护位），若本
    判定不看来源，读面（遗忘/搬迁闸、protect.check、scrub 净化与 confidence
    校准的 skip 判定、stats 盘点）会把机器推断的分数重新认回受保护——写侧
    「只落分不打位」被读侧单方面推翻。边界：
    ① 键缺省（None）= 存量节点（既有 cg.add(importance=0.9) 直写、维护路径
      调分等从未有过该键）⇒ 行为一字不变——按「缺省即不认」会大规模改变
      既有保护面，禁止；
    ② 【2026-11-18 按 #980 修订，覆盖原「hint 即显式声明」裁定】"hint" 只是**自评**，
      不再自动授权保护：必须带 `importance_confirmed_by`（由设计者身份写入方落）
      才按分保护。理由：issue #980 实测外部模型自评 importance=0.9 + 本分支 ⇒
      自动 protected，于是「演出来的结果」被当设定锁死；原裁定假设 hint 恒来自可信
      声明，该假设已被反例推翻。存量影响为零（真实库 hint≥0.7 仅 1 条，且带显式
      protected 位，不走本分支）。原裁定原文保留于下一行（按分分支只是其无位形态
      的兜底，语义不变）；
    ③ "heuristic" 及其它显式来源不得由分数触发——机器推断的重要度不构成
      不可遗忘的依据。层保护（PROTECTED_LAYERS）、fm.protected 位、
      is_immutable 一律不动；MERGE 强化（forgetting.reinforce 跨 0.7 置
      protected=True）是「重复确认」的显式动作，不经本分支，不受影响。
    """
    return is_protected_entry(_fm(cg, node_id, fresh=fresh))


# 生效条件：fm 为假值时返回 (False, "")；否则按三条真源判定——layer∈PROTECTED_LAYERS ⇒ 层保护；protected is True ⇒ 显式位；importance≥AUTO_PROTECT_IMPORTANCE 且 importance_source 为 None 或 "hint" ⇒ 按分保护；其余返回 (False, "")。
def is_protected_entry(fm):
    """**条目口径**的「不可遗忘」判定单点（#431/#432/#468 与 lifecycle/trust 共用）。

    与 `is_protected` **同源**：后者现在就是「取 fm 再调本函数」——
    两口径是**同一个函数**（构造上唯一），不是两份实现靠腿互证。

    为什么需要条目口径：weights（fm 条目）、consolidate（索引条目）、forgetting._tier_of
    （索引快照）、lifecycle/trust.stamp（裸 fm）四类调用方手里都**没有** (cg, node_id)；
    此前各自读 `e.get("protected")` 位（**窄**：漏层保护与按分保护）或漏来源门（**宽**），
    一窄一宽正是「同一语义两份实现」的指纹。
    """
    if fm is None:
        return False, ""
    layer = str(fm.get("layer") or "")
    if layer in PROTECTED_LAYERS:
        return True, f"层保护：{layer}（不可遗忘层）"
    if fm.get("protected") is True:
        return True, str(fm.get("protection_reason") or "显式保护标记")
    try:
        imp = float(fm.get("importance") or 0.0)
    except Exception:
        imp = 0.0
    _src = fm.get("importance_source")
    # issue #980（2026-11-18）：显式 hint 不再自动授权保护——外部模型自评
    # importance=0.9 + 本分支 ⇒ 自动 protected，正是报告里「把演出来的结果当设定」
    # 并锁死的机制。现要求 hint 带**独立确认**（importance_confirmed_by，由
    # 设计者身份的写入方落）；无确认的自评只作排序分，不构成不可遗忘依据。
    _confirmed = bool(fm.get("importance_confirmed_by"))
    _hint_ok = (_src == "hint" and _confirmed)
    if imp >= AUTO_PROTECT_IMPORTANCE and (_src is None or _hint_ok):
        return True, f"重要性保护：importance={imp:.2f}≥{AUTO_PROTECT_IMPORTANCE}"
    # issue50-e（2026-10-02）：按分保护**只认缺省或显式 hint 来源**——
    # 语义与边界见 docstring ①②③；_fm 恒带 importance_source 键（缺省读
    # None），老索引条目缺键同样落 None ⇒ 存量按分保护一字不变。
    return False, ""


# 生效条件：cg 索引无 node_id 条目时返回 (False, '')；有条目时若 self_state is True 一律返回 (False, '')（自我状态豁免）；否则 layer∈PROTECTED_LAYERS 返回 (True, 层保护)；否则 immutable is True 返回 (True, protection_reason 或 '显式不可覆盖标记')；其余返回 (False, '')。
def is_immutable(cg, node_id, fresh=False):
    """**不可覆盖**判定 → (是否不可篡改, 原因)。比不可遗忘更窄，只认强信号。

    例外：自我状态卡（frontmatter.self_state is True）**必须可覆盖**——
    自我状态本来就要随认知演化而更新，冻结它等于自我认知停止生长。
    但它仍然 is_protected（不可遗忘），这是「不可遗忘 ≠ 不可覆盖」的延伸。
    身份锚点不设此豁免，依旧两者皆禁。
    """
    return is_immutable_entry(_fm(cg, node_id, fresh=fresh))


# 生效条件：fm 为假值时返回 (False, "")；否则先判自我状态豁免（self_state is True ⇒ 返回 (False, "")），再 layer∈PROTECTED_LAYERS ⇒ (True, 层保护)，再 immutable is True ⇒ (True, protection_reason 或 '显式不可覆盖标记')，其余 (False, "")——与 is_protected_entry 对称的**条目口径**单点。
def is_immutable_entry(fm):
    """**条目口径**的「不可覆盖」判定单点（与 `is_immutable` 同源、构造上唯一）。

    为什么需要：`is_immutable(cg, node_id)` 每次都 `_fm()` **读盘取 frontmatter**，
    而 `protect.stats()` 要对全库逐节点判两次（#XXX 实测 32398 节点 310 秒，
    经 `cg(op=info)` 的 `protection` 段放大成 UI 首屏 5 分钟）；判定本身只需
    self_state / layer / immutable / protection_reason 四个字段——索引条目全都带。
    与 `is_protected_entry` 同一理由与同一构造：口径唯一，不是两份实现靠腿互证。
    """
    if fm is None:
        return False, ""
    if fm.get("self_state") is True:
        return False, ""
    layer = str(fm.get("layer") or "")
    if layer in PROTECTED_LAYERS:
        return True, f"层保护：{layer}（不可篡改层）"
    if fm.get("immutable") is True:
        return True, str(fm.get("protection_reason") or "显式不可覆盖标记")
    return False, ""


# ---------------------------------------------------------------- 留痕

# 生效条件：对任意 cg、action、node_id、reason（actor/snapshot 缺省为 None）都构造含 t/action/node_id/reason/actor/snapshot 的 rec 并返回（#451：actor 经 _actor_of 单点解析——显式优先、其次库实例身份、无身份载体仍 None），，同时尝试追加写入 cg.root 下的 AUDIT_FILE，该写入抛出的任何异常被吞掉且不影响返回值。
def _audit(cg, action, node_id, reason, actor=None, snapshot=None):
    rec = {"t": time.time(), "action": action, "node_id": node_id,
           "reason": reason, "actor": _actor_of(cg, actor), "snapshot": snapshot}
    try:
        # issue #547：本模块的审计台账（`_protected_audit.jsonl`）此前走 append_jsonl
        # 缺省路（可静默丢行）。#549 已把同一类账本（`_audit.jsonl`）切到 durable=True，
        # 判据是「审计属不能丢面」而不是「必须与别的模块同一个文件」——各模块各有台账，
        # 但标准一致：丢一行审计会让「发生过」与「没发生过」不可区分（T0 ③）。
        append_jsonl(os.path.join(cg.root, AUDIT_FILE), rec, durable=True)
    except Exception:
        pass
    return rec

# 生效条件：actor 显式传入（非 None）时原样返回，否则返回 getattr(cg, "actor", None)（库实例身份；载体无该属性时为 None）——**不凭空造身份**。
def _actor_of(cg, actor=None):
    """审计 actor 单点（issue #451）：显式优先，其次库实例身份，两者皆无 → None。

    #451 病象：`_allow` → `_audit` 把 actor **原样**透传，而三守卫经 mdcg 的写面
    调用时都不传 actor ⇒ `override_write` / `override_forget` / `override_move`
    三类审计行 `actor: null`；同一出口的 `snapshot`（:295）与 `preimage`（:342）
    两行却都有 actor ——「同一出口两种口径」。本函数把三处同语义表达收成**一个
    真源**（:295/:342 一并改走本函数，语义逐位不变）。

    边界（不许改弱）：本函数只保证「**不凭空造身份**」——载体无 `.actor` 属性时
    仍返回 None；而「actor 值是否*是*真正的那一方」由更上层身份源决定，本层看不见
    （无独立身份源）。
    """
    return actor if actor is not None else getattr(cg, "actor", None)


# 生效条件：cg.get(node_id) 抛异常或返回假值时返回 None；否则在 cg.root/HISTORY_DIR/node_id 下以时间戳命名写入当前 frontmatter 与 content，_write_node 抛异常时返回 None，成功则追加一条 action="snapshot" 的审计（_audit，actor 取 cg.actor）并返回相对 cg.root 且以 '/' 分隔的路径。
#: 前像文件名的**唯一命名单点**（issue #413）。
#: 两侧（`snapshot()`＝裸守卫 `_allow` 路径；`snapshot_preimage()`＝执行时点前像）都必须经此处
#: ——「同语义两处实现、只加固了一侧」正是 #413 的病象（与 #326-③ 的 `condition_vm` 双链同形）。
#: 加固＝**同秒命名冲突规避**：基名仍是 `%Y%m%d-%H%M%S`（既有守卫钉的形态不变），同秒内再次
#: 拍摄时追加 `-<N>` 序号（已存在即递增）⇒ 先那张前像不再被后来者踩掉。`suffix` 供执行时点
#: 前像附加微秒（`snapshot_preimage` 的既有形态，另一条既有守卫钉死）。
def _preimage_name(d, suffix=""):
    base = time.strftime("%Y%m%d-%H%M%S", time.localtime()) + suffix
    p = os.path.join(d, base + ".md")
    _n = 1
    while os.path.exists(p):
        p = os.path.join(d, "%s-%d.md" % (base, _n))
        _n += 1
    return p


def snapshot(cg, node_id):
    """把节点当前版本快照进 `_protected_history/<id>/<ts>.md`，返回相对路径。

    N228（2026-09-28）：本函数此前**全文零审计**——而它是**落盘写入**（写
    `_protected_history/`，且这些快照是后续 override 快照链的基线）。经工具面
    `mdcg_protect(action="snapshot")`（此前只要求粗粒度 write）任何 can_write
    角色都能在自己可读的节点上制造未审计磁盘写入（实测 `_audit.jsonl` 条数
    8→8 不变）。本批两条收口：① 工具面 op 要求对齐规范出口（protect 面在
    `cg(op="protect")` 上级为 designer 专属）；② 快照成功即留痕（本函数内，
    两条入口——工具面与 `guard_*` 的 `_allow`——都覆盖；`_allow` 路径会有
    「snapshot + 具体守卫动作」两条审计，属如实记录而非重复计数）。
    """
    try:
        node = cg.get(node_id)
    except Exception:
        node = None
    if not node:
        return None
    d = os.path.join(cg.root, HISTORY_DIR, node_id)
    os.makedirs(d, exist_ok=True)
    p = _preimage_name(d)      # issue #413：经**同一加固单点**（原为裸秒级名，同秒互踩）
    try:
        cg._write_node(node.get("id"), p, node.get("frontmatter") or {},
                       node.get("content") or "")
    except Exception:
        return None
    rel = os.path.relpath(p, cg.root).replace("\\", "/")
    _audit(cg, "snapshot", node_id, "显式快照（%s）" % rel,
           actor=_actor_of(cg), snapshot=rel)
    return rel


# 生效条件：cg.get(node_id) 抛异常或返回假值时返回 None（与 snapshot 同口径——目标不存在＝动作不会发生，由调用方按既有错误路径处理）；否则在 cg.root/HISTORY_DIR/node_id 下以「秒级时间戳-微秒后缀」命名写入当前 frontmatter 与 content（写盘形态与 snapshot 逐位一致：同目录、同 nodefile 序列化、同 _write_node 封装钩子），_write_node 抛异常时返回 None，成功则追加一条 action="preimage" 的审计（reason 交代动作类与 pid）并返回相对 cg.root 且以 '/' 分隔的路径；
def snapshot_preimage(cg, node_id, action="", pid=None, reason="", actor=None):
    """执行时点前像（设计 §四「回滚原语通用化」：快照面推广为一切 C/D/B）。

    与 `snapshot()` 的关系（**面复用、语义泛化**，既有行为一字不动）：
    `_protected_history/<id>/` + `_protected_audit.jsonl` 这一对从「仅受保护节点」
    推广为「一切 C/D/B 动作」的**前像面**——本函数是新入口，`snapshot()` /
    `guard_*` 的既有形态（文件名 `%Y%m%d-%H%M%S.md`、审计 action="snapshot"、
    reason「显式快照（rel）」、覆盖路径快照数）**不改一行**（守卫钉死）。
    两条差别都是为「执行时点前像」的场景补强：
      · 文件名带微秒后缀——同一节点的多个变更单可能在**同一秒**内先后执行，
        秒级名会互相覆盖（探针实测：同秒二次 snapshot 返回同一路径）——前像
        被后来的前像踩掉，早先那张的回滚句柄就指向错误时点的内容；
      · 审计 action="preimage" 且 reason 交代动作类/pid——回滚与 §七 R3 读数
        （「存在实测回滚记录」）要能把「变更单前像」与既有显式快照区分开。

    为什么前像必须在**执行时点**拍（设计 §四 明文）：变更单在提议时点构造，
    从提议到 accept 之间目标可能被第三方改动——回滚必须撤销**本变更本身**，
    而不是一并抹掉第三方改动。故由执行桥（`mdcos._mutation_execute`）在动作
    原语落盘**之前**拍摄，作为载荷 `before` 字段（执行时点快照引用）。

    边界（如实）：加密库（覆写了 `_seal_content` 的实例）里本文件的密文层
    因每次封装熵不同**不保证逐字节可复现**——前像的语义是「明文内容 + 结构
    的可恢复」，逐字节比对在非加密库（含一切守卫合成库）上成立（探针实测）。
    """
    try:
        node = cg.get(node_id)
    except Exception:
        node = None
    if not node:
        return None
    d = os.path.join(cg.root, HISTORY_DIR, node_id)
    os.makedirs(d, exist_ok=True)
    p = _preimage_name(d, "-%06d" % (time.time_ns() // 1000 % 1000000))   # issue #413：同一单点
    try:
        cg._write_node(node.get("id"), p, node.get("frontmatter") or {},
                       node.get("content") or "")
    except Exception:
        return None
    rel = os.path.relpath(p, cg.root).replace("\\", "/")
    _audit(cg, "preimage", node_id,
           reason or ("执行时点前像（动作类 %s，pid=%s）"
                      % (action or "?", pid or "?")),
           actor=_actor_of(cg, actor),
           snapshot=rel)
    return rel


# 生效条件：cg.root/HISTORY_DIR/node_id 不是目录时返回 []；是目录时返回该目录下以 .md 结尾（不递归）的文件按名称排序后的 `HISTORY_DIR/node_id/文件名` 列表，无匹配文件则列表为空。
def history(cg, node_id):
    """受保护节点的历史版本列表（按时间升序）。"""
    d = os.path.join(cg.root, HISTORY_DIR, node_id)
    if not os.path.isdir(d):
        return []
    out = [f for f in os.listdir(d) if f.endswith(".md")]
    out.sort()
    return [f"{HISTORY_DIR}/{node_id}/{f}" for f in out]


# ---------------------------------------------------------------- 守卫

# 生效条件：对任意 cg、node_id、why、action、override、actor——先拍前像（`snapshot`）；**前像不可得**
# （写者读不到该节点、或前像落盘失败 ⇒ `snapshot` 返回 None）时**fail-closed**：留一条
# `<action>_denied` 审计行并抛 `ProtectionError`，不返回放行字典；前像可得时返回
# {'override': True, 'reason': why, 'snapshot': snap, 'audit': _audit(...)}。
def _allow(cg, node_id, why, action, override, actor):
    """受保护节点 override 的唯一放行点（前像不可得 ⇒ 拒）。

    issue #413 站点2（2026-10-16 实测，HEAD dd8a9640）：此前 `snapshot()` 返回 None
    （该身份**读不到**这个节点，例如 self 层 private 节点 + internal 档写者、或跨会话）
    时**照样返回 `override: True`** ⇒ 覆写静默落盘而 `_protected_history/<id>/` 一件不落、
    审计行 `snapshot: null`：受保护节点的原内容**不可回滚地消失**（N228 逐字：「这些快照
    是后续 override 快照链的基线」）。实测四写者变体里 `designer/internal/sessB` 走到该
    分支：覆写后节点 `sensitivity` 由 private 变 internal、原文（AEAD 密文）无从恢复，
    internal 档读者随后可读。
    ⇒ 判据：**override 的价值来自「可回滚」，前像拍不出来就不该放行**（与 N228 快照留痕、
    与 #413 站点1 的同秒不踩踏同一族）。需要放行的内部路径应改用能读到该节点的主语
    （或先 `cg.unlock`/换身份），而不是让不可回滚的覆写通过。
    """
    snap = snapshot(cg, node_id)
    if snap is None:
        rec = _audit(cg, action + "_denied", node_id,
                     why + "；前像不可得 ⇒ fail-closed（issue #413 站点2）", actor, None)
        raise ProtectionError(
            f"节点 {node_id} 受保护（{why}）；override 需要前像，但前像不可得"
            f"（该身份读不到此节点，或前像落盘失败）——本次覆写/搬迁/遗忘被拒（fail-closed）"
            f"（N228/#413-2：无前像的 override 不可回滚）")
    rec = _audit(cg, action, node_id, why, actor, snap)
    return {"override": True, "reason": why, "snapshot": snap, "audit": rec}


# 生效条件：is_immutable(cg, node_id) 为假（含 self_state is True、layer 不在 PROTECTED_LAYERS 且 immutable 非 True 的情形）时返回 None；为真时 override 取真值则返回 _allow(..., 'override_write', override, actor)，否则抛出 ProtectionError；layer 形参不参与该判定。
def guard_write(cg, node_id, layer=None, override=False, actor=None):
    """覆盖既有节点前的守卫（只认**不可覆盖**信号）。

    新节点 / 未标记 immutable 的节点直接放行（返回 None）。
    importance≥0.7 只保证「不可遗忘」，不阻断系统自身的幂等更新。
    """
    prot, why = is_immutable(cg, node_id)
    if not prot:
        return None
    if override:
        return _allow(cg, node_id, why, "override_write", override, actor)
    raise ProtectionError(
        f"节点 {node_id} 受写保护（{why}）；覆盖需显式 override=True")


# 生效条件：is_protected(cg, node_id) 为假时返回 None；为真时 override 取真值则返回 _allow(..., 'override_forget', override, actor)，否则抛出 ProtectionError。
def guard_forget(cg, node_id, override=False, actor=None):
    """删除前的守卫。受保护节点 = 不可遗忘。"""
    prot, why = is_protected(cg, node_id)
    if not prot:
        return None
    if override:
        return _allow(cg, node_id, why, "override_forget", override, actor)
    raise ProtectionError(
        f"节点 {node_id} 不可遗忘（{why}）；删除需显式 override=True")


# 生效条件：is_protected(cg, node_id) 为假时返回 None；为真且 to_layer∈PROTECTED_LAYERS（保护层间互搬）时也返回 None；为真且 to_layer 不在 PROTECTED_LAYERS 时，override 取真值则返回 _allow(..., 'override_move', override, actor)，否则抛出 ProtectionError。
def guard_move(cg, node_id, to_layer, override=False, actor=None):
    """降级/搬迁前的守卫：受保护节点不得被移出保护层。"""
    prot, why = is_protected(cg, node_id)
    if not prot:
        return None
    if to_layer in PROTECTED_LAYERS:
        return None                       # 保护层之间互搬仍受保护，放行
    if override:
        return _allow(cg, node_id, why, "override_move", override, actor)
    raise ProtectionError(
        f"节点 {node_id} 受写保护（{why}）；降级移出保护层需显式 override=True")


# 生效条件：cg.get(node_id) 抛异常时返回 None（读面失败不阻断判据本身），否则原样返回其读面结果（含 None=不可读/不存在）。
def _safe_get(cg, node_id):
    """`cg.get` 的**不抛**包装（层闸判据用；读面失败不得把闸炸穿）。"""
    try:
        return cg.get(node_id)
    except Exception:                     # noqa: BLE001 —— 读面失败不阻断判据本身
        return None


# 生效条件：cg 具备可调用的 _maybe_reload_index 时先调一次；层取形参 layer、索引条目 layer、节点 frontmatter layer 中首个真值（皆假值回落 "knowledge"，与 require_layer_write 缺省同口径）；敏感度取形参 sensitivity、索引条目 sensitivity、节点 frontmatter sensitivity 中首个真值；三来源皆无有效密级时回落 security.DEFAULT_SENSITIVITY（**已知 fail-open 代价，裁定与边界见函数内注释与 test_issue450_writegate_unknown_sens**）；返回 (层, 敏感度) 二元组。
def _resolve_target(cg, node_id, layer=None, sensitivity=None):
    """既有节点写面的「层 / 敏感度」解析**单点**（不设第二份口径）。

    索引代际探活（N195 同族）：写面直读本进程内存索引，他进程刚写入/搬迁的节点
    在本进程索引中不存在、或层位陈旧 → 解析出的层不是真层，层闸会**静默失效**
    （「越权改 knowledge」被当成「同层正当写」放行）。故进入判定前先探活一次
    （签名未变时只有一次 stat）。
    """
    _reload = getattr(cg, "_maybe_reload_index", None)
    if callable(_reload):
        _reload()
    e = _entry(cg, node_id) or {}
    _layer = layer or e.get("layer")
    _sens = sensitivity or e.get("sensitivity")
    _node = None
    _node_read = False
    if not _layer or not _sens:
        _node = _safe_get(cg, node_id)
        _node_read = True
        if _node:
            f = _node.get("frontmatter") or {}
            _layer = _layer or f.get("layer")
            _sens = _sens or f.get("sensitivity")
    # ★ issue #450（fail-closed 版）：**「缺 sensitivity 键」是 unknown，不是 internal。**
    #   ① 为什么要查盘面：`MdCGSecure._scan_nodes` 用
    #      `e["sensitivity"] = fm.get("sensitivity") or DEFAULT_SENSITIVITY`
    #      回填索引条目——回填把「未知」擦成 `internal`，层闸此后**再也看不到**
    #      缺键信号。故当生效值恰为 `DEFAULT_SENSITIVITY` 时回读一次 frontmatter，
    #      确认该键**是否真的声明过**（只读，不改盘、不写索引）。
    #   ② 为什么不改 fail-closed（裁定 2026-10-18，实测后）：真实密级可能是
    #      restricted/private/secret ⇒ 回落 `internal` 确实会放行（fail-open，越权），
    #      方向与 `#447`/`_readable` 的「密级未知按 secret」一致。但本仓写面的**常态**
    #      是「不声明 sensitivity」（缺省即 internal），fail-closed 会把全库 legacy
    #      节点对非 secret 身份变成只读——全量链实测 3 个用例当场转红
    #      （test_p31_insight / test_p30_maintain / test_p29_session_ingest_export）。
    #      功能代价 > 它堵的越权（后者需攻击者已持 internal clearance 且目标真实
    #      密级更高，即 #359 记的「private 已被记录」那类；#359 的裁定只绑定 merge
    #      场景，本处沿用其「unknown 视同缺省档」口径但不外推）。
    #      密级更高），故按「成本>收益取小」**保持 internal 回落**，把边界与代价
    #      钉在守卫 `md_cg/test_issue450_writegate_unknown_sens.py`。
    #   ③ 何时改判：出现「缺键且真实密级应为高密级」的实例（届时按 fail-closed 改，
    #      并同批把 legacy 节点回填 sensitivity，否则就是上面的全库只读）。
    #   边界：节点**不存在** ⇒ 新写入面，沿用 `DEFAULT_SENSITIVITY`（保护的是
    #      「既有节点不被降档覆写」，不是「禁止新建」）；节点存在但盘面读不出
    #      （加密且无密钥/损坏）⇒ 无法确认缺键，保留索引值（不把「读不动」当成
    #      「缺键」而误锁全库）。
    #   已知缺口：读面·近期事件（`mdcos.py` 的 `recent_events`）= `#447`，本件不覆盖。
    if _sens == DEFAULT_SENSITIVITY:
        if not _node_read:
            _node = _safe_get(cg, node_id)
        if _node is not None:
            _fm = _node.get("frontmatter") or {}
            if not _fm.get("sensitivity"):
                _sens = None
    if not _sens:
        # 既有节点（索引有条目或节点可读）而密级不可判 ⇒ 最保守档；
        # 节点不存在（新写入面）⇒ 缺省档（保护面不拦新建）。
        # ★ 裁定（2026-10-18，全量链实测后）：**保持 internal 回落**，不改 fail-closed。
        #   代价读数：本件首版曾按 fail-closed 返回 SENSITIVITY_ORDER[-1]，全量链
        #   md_cg 随即 3 个用例转红（test_p31_insight / test_p30_maintain /
        #   test_p29_session_ingest_export，均因「既有节点未声明 sensitivity ⇒ 被
        #   判成 secret ⇒ internal 身份的同 id 改写被拒」）。实测 blast radius：
        #   本仓大多数节点**从不声明 sensitivity**（写面缺省即 internal），fail-closed
        #   等于把全库 legacy 节点对非 secret 身份变成只读——功能代价大于它堵的
        #   fail-open（后者需要攻击者已持 internal clearance 且目标真实密级更高）。
        #   故按「成本>收益取小」维持原语义，并把边界钉在守卫
        #   `md_cg/test_issue450_writegate_unknown_sens.py`（登记 + 代价 + 何时改判）。
        return _layer or "knowledge", DEFAULT_SENSITIVITY
    return _layer or "knowledge", _sens


# 生效条件：经 _resolve_target 解析出节点真层与敏感度后，cg.principal 非 None 且具备 require_layer_write 时调 principal.require_layer_write(layer, sensitivity)（越权抛 AccessDenied），返回解析出的层；cg 无 principal（裸 MdCG）时不做任何判定。
def require_layer(cg, node_id, layer=None, sensitivity=None, actor=None,
                  skip_gate=False, *, reviewers_for_layer=None):
    """既有节点写面的 **principal 层闸**单点（不含引擎级保护闸）。

    N209（2026-09-28，同族未接线的相邻写面入口）：「只有 `falsified` 一态接了
    层闸」之外的三条写面全程只认管理位/保护位、**不认层白名单**——
    `MdCGSecure.verify` 的 confirmed/weakened 分支直写被验证节点本体
    （`md_cg/mdcg.py:3502`）、`trust.set_state`（验证态唯一推进入口 ⇒ 依赖者
    `mark_dependents` 与 `set_verification` 两条写路，`md_cg/trust.py:697-698`）、
    `MdCG._move_layer`（降级搬迁 = 源层一次删除写 + 目标层一次新增写，
    `md_cg/mdcg.py` 的 `MdCG._move_layer`）。后果：持 verify 令牌（`layers_allow` 仅
    rejected/contextual、forbidden 明列「knowledge/self/anchor 层」）即可改写
    knowledge 层节点本体、把 self 层依赖者置 doubted、把 knowledge 节点搬出层。
    层闸口径与 `MdCGSecure.add`/`add_rejected` 一致（`md_cg/mdcos.py:3889`/`:3898`）。
    """
    _layer, _sens = _resolve_target(cg, node_id, layer=layer,
                                    sensitivity=sensitivity)
    p = getattr(cg, "principal", None)
    if p is not None and hasattr(p, "require_layer_write"):
        review_args = {"reviewers": reviewers_for_layer(_layer)} if reviewers_for_layer else {}
        p.require_layer_write(_layer, _sens, skip_gate=skip_gate, **review_args)
    return _layer


# 生效条件：先经 require_layer(cg, node_id, layer, sensitivity) 做 principal 层闸（越权抛 AccessDenied），再委托 guard_write(cg, node_id, layer=解析层, override=override, actor=actor) 并返回其结果。
def guard_overwrite(cg, node_id, layer=None, sensitivity=None,
                    override=False, actor=None):
    """既有节点**覆写**前的统一双闸：principal 层写权限 + 引擎级写保护。

    N197/N208（2026-09-28）：「同一身份对**同层**的 `add` 已被
    `require_layer_write` 拒绝，但直调 `cg._write_node` 的写面照样落盘」——
    层闸被同一库的两条出口口径不一致地绕开。与 N131（review 队列 merge 面）
    同序同错型：principal 层写闸在先（对照 `MdCGSecure.add` :3889），引擎级
    `guard_write` 在后（对照 `MdCG.add` :1509）。任何覆写**既有节点**的写面都
    必须先过这里，否则 self/anchor 层与 immutable 节点被无痕覆写：不抛错、不落
    `_protected_history` 快照、不写 `_protected_audit.jsonl`。

    索引代际探活（N195 同族）：写面直读本进程内存索引，他进程刚置的保护位在本
    进程索引中不存在 → `is_immutable` 的 `_entry` 得 None → 判 False，两道闸
    会**同时静默失效**。故进入判定前先探活一次（签名未变时只有一次 stat）；
    解析与层闸由 `require_layer` 同一单点承担。
    """
    _layer = require_layer(cg, node_id, layer=layer, sensitivity=sensitivity)
    return guard_write(cg, node_id, layer=_layer, override=override, actor=actor)


# 生效条件：cg.get(node_id) 抛异常或返回假值时返回 {'ok': False, 'error': 'node_not_found', 'node_id': node_id}（负路由，形态对齐 trust.set_state:692）；否则把 protected=True 与 protection_reason=reason 写入 cg.root 下 node["path"]（该键缺失即抛 KeyError）对应的 frontmatter 并保持原 content，随后门条目存在时同步其 protected/protection_reason 并把该条目并入索引写日志（_dirty 标脏 + flush，失败静默），返回 {'node_id': node_id, 'protected': True, 'reason': reason}。
def mark(cg, node_id, reason):
    """给节点打上 `protected=True` 标记（写回 frontmatter，不动 content）。

    节点不存在时返回**负路由** `{"ok": False, "error": "node_not_found",
    "node_id": node_id}`（与 `trust.set_state` 的不存在分支逐键同形），
    不再裸返回 None（H9④ 前）：None 与「成功」在调用方眼里都非 dict，
    `mcp_server._protect_call` 直接把它序列化成 `null` 回给 MCP 客户端
    ——不存在的 node_id 被读成「打标成功」，而 `_write_node` 从未发生。
    调用方分流：失败看 `r.get("ok") is False` / `"error" in r`，
    成功路径的返回键**不变**（node_id / protected / reason，无 ok 键）。
    """
    try:
        node = cg.get(node_id)
    except Exception:
        node = None
    if not node:
        return {"ok": False, "error": "node_not_found", "node_id": node_id}
    fm = node.get("frontmatter") or {}
    fm["protected"] = True
    fm["protection_reason"] = reason
    cg._write_node(node_id, os.path.join(cg.root, node["path"]),
                   fm, node.get("content") or "")
    e = _entry(cg, node_id)
    if e is not None:
        e["protected"] = True
        e["protection_reason"] = reason
        # N213 同根（2026-09-28）：保护位是**门控字段**，只改内存条目 + 文件而
        # 不进索引写日志 ⇒ 他进程（以及本进程 compact 前的重载）把该节点当
        # 「未标记」→ guard_forget / guard_move 静默放行。与 add 同口径：
        # `_dirty[nid] = e` 标脏（**不走 _stage**——它会重复累加该桶计数）
        # 并 flush，使日志成为跨进程可见的代际载体。日志化失败不阻断打标本身
        # （文件已改，下一次 compact/rebuild 的 _scan_nodes 会带上该标记）。
        _dirty = getattr(cg, "_dirty", None)
        if isinstance(_dirty, dict):
            _dlock = getattr(cg, "_dirty_lock", None)
            if _dlock is not None:
                with _dlock:
                    _dirty[node_id] = e
            else:
                _dirty[node_id] = e
            _flush = getattr(cg, "flush", None)
            if callable(_flush):
                try:
                    _flush()
                except Exception:         # noqa: BLE001 —— 落账失败不阻断打标
                    pass
    return {"node_id": node_id, "protected": True, "reason": reason}


# 生效条件：遍历 cg.index.nodes（或其假值时的空字典）的每个键，对 is_protected 为真的节点计入 ids 并按 layer（缺失/假值记为 '?'）累加 by_layer，其中原因串含 "importance=" 或以 "重要性保护" 开头的计入 auto_by_importance，对 is_immutable 为真的计入 immutable_ids，返回含 protected_count/immutable_count/by_layer/auto_by_importance/ids/immutable_ids 的字典。
def stats(cg):
    """保护面盘点：不可遗忘数 / 不可覆盖数 / 分层分布 / 自动保护命中数。

    性能（#XXX · 2026-10-27）：改用**条目口径**（`is_protected_entry` /
    `is_immutable_entry`）遍历索引，**不再逐节点 `_fm()` 读盘**。
    实测（32398 节点在役库）：旧实现 310 秒，新实现 ~0.01 秒——相差四个数量级；
    这条路径经 `cg(op=info)` 的 `protection` 段把 UI 概览页首屏拖到 5 分钟（用户现场）。
    语义不变：两个判定函数本就是「取 fm → 调 *_entry」的同一构造（见各函数注释），
    条目与 frontmatter 的字段同源（`_node_entry` 从 fm 派生）；等价性由守卫
    `md_cg/test_protect_stats_parity.py` 用真实库抽样 + 合成库逐位比对钉住。
    并发面：迭代仍**先取快照**（`list(nodes.items())`，H-4 判据：共享 dict 迭代
    期间若有同进程写入会 `dictionary changed size during iteration`）。
    """
    nodes = ((getattr(cg, "index", None) or {}).get("nodes") or {})
    by_layer, ids, auto, immutable = {}, [], 0, []
    for nid, e in list(nodes.items()):   # H-4：共享 nodes 字典迭代先取快照
        prot, why = is_protected_entry(e)
        if prot:
            ids.append(nid)
            layer = str(e.get("layer") or "?")
            by_layer[layer] = by_layer.get(layer, 0) + 1
            if "importance=" in why or why.startswith("重要性保护"):
                auto += 1
        imm, _ = is_immutable_entry(e)
        if imm:
            immutable.append(nid)
    return {"protected_count": len(ids), "immutable_count": len(immutable),
            "by_layer": by_layer, "auto_by_importance": auto, "ids": ids,
            "immutable_ids": immutable}
