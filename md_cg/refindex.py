# -*- coding: utf-8 -*-
"""md_cg · 统一 ref 协议 + 索引水位（增量）+ 漂移/悬空巡检

对照 `docs/mdcg/认知图_索引与工程规范化_计划_v0.1.md` 的 R3（修 D + 修 F）：

**D 漂移 / 悬空检测（本模块 `check_refs`）**
  扫描带 `code_ref` / `doc_ref` 的节点，回两类问题：
    · `stale`    —— 源文件被改（区间哈希不再匹配）
    · `dangling` —— 源文件被删（索引指向不存在的文件）
  巡检**只读**、**不抛**、**不改源文件**；修复动作是「重跑 index_code / index_doc」，
  因为索引是派生物（对齐 sustain.heal 的既有边界）。

**F 全量重扫 + 静默截断（本模块 `Ledger` + `index_dir`）**
  `<root>/_refindex.json` 是 ref 索引水位（抄 `sources.Ingestor` 的 `_sources.json` 范式），
  以**源文件绝对路径**为键，记每个源文件的 (size, mtime) 与节点区间 + 它所属的**源大域
  root**；`incremental=True` 时未变文件**不再读盘重切**，直接跳过（`skipped_unchanged`）
  ——这就是「不全量重扫」。
  键用绝对路径、且逐文件记 root，是因为一份认知图可以索引多个大域：只按 rel 记会在同名
  文件上互相覆盖，巡检时若拿认知图根去拼路径则会把一切都误判成 dangling。
  截断（`max_files` / `max_items`）由 codeindex / docindex 显式上报，本模块把
  「最近一次索引被截断」写进水位，交给 `sustain.diagnose` 巡检看见（不再静默）。

**为什么回读要收进本模块**
  `op=ref` 的回读与 `check_refs` 的判定**必须共用同一实现**，否则会出现
  「回读说没漂、巡检说有漂」。与 `region_hash` 的教训同源：区间哈希只允许一份实现，
  这里连「怎么判定 ok / stale / dangling」也只允许一份。

**分工：节点判漂移，水位只判跳过**
  漂移 / 悬空**只由节点自身 frontmatter ref 判**（`probe_ref` / `read_ref` 的唯一实现）；
  水位（`_refindex.json`）**不进 probe**——它只判「这个节点能不能跳过、不读源」。
  跳过的充分条件是三条同时成立：①节点 ref 与水位条目
  `(hash, lineno, end, path, root)` **五项全等**；②源文件 size/mtime/sha256 三者全等未变；
  ③该 node_id 本轮尚未判过（跨大域撞 id 时同一 id 会被多条水位条目列出，只判一次）。
  五项里含 `path` / `root` 是必要的：不含时跨域撞 id 在稳态不可见（节点 ref 指向另一域
  而水位条目取自本域），且不一致会重复报红（同一 node_id 两条 stale）。
  不一致本身**不改判定**（不进 `ok`、不产生新红行），只记 `ledger_mismatch` 归因行，
  用两侧 root 分辨两类成因：roots 相同＝`watermark_behind`（写序断裂 / 旧水位）、
  roots 不同＝`collision_multi_root`（id 不含 root 的跨域撞 id 归属）。

零第三方依赖。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import time

from .fsutil import atomic_write
import re

SCHEMA = 2                # v2：水位以「源文件绝对路径」为键（v1 按 rel 会跨大域撞名）
# #157（2026-10-12）：水位条目**加法式**新增 sha256 列（补 is_fresh 的「等长改写 +
# mtime 还原」漏判）。刻意**不 bump 到 3**：加列是兼容扩展（旧读者忽略多余键），
# 且 is_fresh 对「无 sha256 列的旧条目」一律判不新鲜 ⇒ 下一轮索引就地重切补列，
# 属优雅迁移；bump 则连 nodes 区间一并丢弃、强制全量重建。若日后要显式版本闸，
# 把本行改成 3 并在 load() 保持 schema 严格相等即可（口径即此处）。
LEDGER_FILE = "_refindex.json"
REF_KEYS = ("code_ref", "doc_ref")
MAX_CHECK = 2000          # 巡检节点上限（超出报 truncated，不静默截断）
STATUSES = ("ok", "stale", "dangling", "unresolved", "error")


# 生效条件：给定 fp 时返回 os.path.abspath(fp or '')（fp 为空/None 则返回当前目录的绝对路径），作为水位键以绝对路径保证不同 root 下同名文件不互相覆盖。
def _src_key(fp: str) -> str:
    """水位的键 = 源文件绝对路径。

    不能用 rel：一份认知图可以索引多个大域（不同 root），只按 rel 记会在
    `alpha.py` 这种同名文件上互相覆盖——水位被静默丢掉，巡检就漏报。
    """
    return os.path.abspath(fp or "")


# 生效条件：fp 为可读文件路径时返回其**整文件字节**的 sha256 十六进制摘要（64 字符）；open/read 抛 OSError 时返回 None（读不到 ⇒ is_fresh 判不新鲜，宁可重切不漏判）；不缓存、不解析。
def _sha256_file(fp: str):
    """源文件整字节身份指纹（#157；口径与 mdcg._file_digest 同源——身份由字节定）。

    为什么必须补：is_fresh 原只用 (size, mtime) —— 等长改写且 mtime 被还原
    （cp -p / rsync -t / tar x / 备份还原 / 粗粒度 FS）时旧水位继续被判 fresh，
    增量索引**静默跳过已改源**。同仓 mdcg._note_witness 已就同一类问题补过整文件
    哈希，本处是对称补齐（同类实现不能一半有尺、一半没有）。

    代价（如实标注）：恒读一遍文件。相对它避免的**重切/重解析**仍是净收益，但
    「stat-only 的免费快路径」不复存在 —— 这是把正确性置于省 IO 之上的取舍。
    """
    try:
        with io.open(fp, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


# 生效条件：无 required 形参，任何调用都返回 round(time.time(), 1)，把时间戳压到 1 位小数以稳定 `_refindex.json` 字节数。
def _now() -> float:
    """时间戳压到 1 位小数：让 `_refindex.json` 字节数稳定（重跑不涨），
    同时保留足够的「多久以前」信息（float 的最短 repr 保证小数位固定为 1）。"""
    return round(time.time(), 1)


# --------------------------------------------------------------------------
# 提取器注册表（统一调度：调用方只说 kind，不说「用哪个模块」）
# --------------------------------------------------------------------------

# 生效条件：kind == 'code_ref' 返回 codeindex、kind == 'doc_ref' 返回 docindex，其他 kind 抛 ValueError（提示支持 REF_KEYS）。
def _mod(kind: str):
    from . import codeindex, docindex
    if kind == "code_ref":
        return codeindex
    if kind == "doc_ref":
        return docindex
    raise ValueError(f"未知 ref kind：{kind!r}（支持 {REF_KEYS}）")


# 生效条件：无 required 形参，调用即返回 {'code_ref': {'suffixes': tuple(codeindex.SUFFIX)}, 'doc_ref': {'suffixes': tuple(docindex.SUFFIX)}}。
def registry() -> dict:
    """后缀 → kind 的注册表（code / doc 各一份提取器）。"""
    from . import codeindex, docindex
    return {
        "code_ref": {"suffixes": tuple(codeindex.SUFFIX)},
        "doc_ref": {"suffixes": tuple(docindex.SUFFIX)},
    }


# 生效条件：path 的小写后缀在 codeindex.EXTRACTORS 中返回 'code_ref'，在 docindex.SUFFIX 中返回 'doc_ref'，无后缀或均不匹配返回 ''。
def kind_of_path(path: str) -> str:
    """按后缀判 kind；无提取器返回 ''（由调用方决定是报错还是跳过）。"""
    from . import codeindex, docindex
    ext = os.path.splitext(path or "")[1].lower()
    if not ext:
        return ""
    if ext in codeindex.EXTRACTORS:
        return "code_ref"
    if ext in docindex.SUFFIX:
        return "doc_ref"
    return ""


# 生效条件：source 为待提取文本，kind 非空或 path 后缀能推出 kind 时返回 _mod(k).extract(source, path)，推不出 kind 时抛 ValueError。
def extract(source: str, path: str = "", kind: str = ""):
    """统一提取入口：按 kind（或从 path 推断）分发到对应 extractor。"""
    k = kind or kind_of_path(path)
    if not k:
        ext = os.path.splitext(path or "")[1] or "<none>"
        raise ValueError(f"无索引提取器（suffix={ext}）")
    return _mod(k).extract(source, path)


# 生效条件：kind 为 'code_ref'/'doc_ref' 时返回 _mod(kind).node_id(item)，其他 kind 由 _mod 抛 ValueError。
def node_id_of(item: dict, kind: str) -> str:
    return _mod(kind).node_id(item)


# 生效条件：kind 为 'code_ref'/'doc_ref' 时返回 _mod(kind).render(item)，其他 kind 由 _mod 抛 ValueError。
def render_of(item: dict, kind: str) -> str:
    return _mod(kind).render(item)


# 生效条件：node 的 frontmatter 中 REF_KEYS 命中且值为非空 dict 时返回 {'ref': ref, 'ref_kind': kind}，否则返回 {'ref': None, 'ref_kind': ''}。
def ref_fields(node) -> dict:
    """节点 → 检索结果要带的两字段（读侧只加字段，不改召回逻辑）。"""
    kind, ref = ref_of(node)
    return {"ref": ref, "ref_kind": kind} if ref else {"ref": None, "ref_kind": ""}


# 生效条件：node 的 frontmatter 按 REF_KEYS 顺序取到第一个非空 dict 时返回 (k, r)，否则返回 ('', None)。
def ref_of(node) -> tuple:
    """从节点 frontmatter 取 ref：返回 (kind, ref) 或 ('', None)。"""
    fm = (node or {}).get("frontmatter") or {}
    for k in REF_KEYS:
        r = fm.get(k)
        if isinstance(r, dict) and r:
            return k, r
    return "", None


# --------------------------------------------------------------------------
# 索引水位（_refindex.json）：增量 + 截断留痕
# --------------------------------------------------------------------------

# 生效条件：以 root 为必填实参构造，实例化即置 self.root=root、self.path=os.path.join(root, LEDGER_FILE)、self._d=None；
class Ledger:
    """`<root>/_refindex.json`：每个源文件的 (size, mtime, sha256) 水位 + 节点区间。

    sha256 列（#157）是 is_fresh 的**第二判据**：size/mtime 双等后再比整文件哈希，
    堵住「等长改写 + mtime 被还原」沿用旧水位静默跳过已改源的漏判。
    """

# 生效条件：当传入 root 时，self.root 取该 root，self.path 为 os.path.join(root, LEDGER_FILE)，self._d 置为 None；
    def __init__(self, root: str):
        self.root = root
        self.path = os.path.join(root, LEDGER_FILE)
        self._d = None

# 生效条件：当 self._d is not None 时直接返回 self._d；否则读取 self.path 的 JSON，仅当 obj 是 dict 且 obj.get("schema") == SCHEMA 且 obj.get("files") 是 dict 时用 obj，否则（含 OSError/ValueError、结构不符）回落为 {"schema": SCHEMA, "updated_at": 0.0, "files": {}} 并缓存返回；
    def load(self) -> dict:
        if self._d is not None:
            return self._d
        d = None
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                obj = json.load(f)
            if isinstance(obj, dict) and obj.get("schema") == SCHEMA \
                    and isinstance(obj.get("files"), dict):
                d = obj
        except (OSError, ValueError):
            d = None
        self._d = d or {"schema": SCHEMA, "updated_at": 0.0, "files": {}}
        return self._d

# 生效条件：传入 rel、fp 时，若 self.load()["files"].get(_src_key(fp)) 缺失或为假值、或 os.stat(fp) 抛 OSError、或条目 e.get("size") != st.st_size、或 abs(float(e.get("mtime") or 0.0) - st.st_mtime) >= 1e-6、或条目无 sha256 列（旧版水位）、或 _sha256_file(fp) 与条目 sha256 不等（含读不到即 None），则返回 False；三者全等才返回 True（可跳过不重切）。
    def is_fresh(self, rel: str, fp: str) -> bool:
        """源文件自上次索引后未变 → 可跳过不重切。

        #157：判据是 (size, mtime, sha256) **三者全等**。size/mtime 双等在
        「等长改写 + mtime 被还原」（cp -p / rsync -t / tar x / 备份还原 /
        粗粒度 FS）下会漏判——旧水位据此继续判 fresh，增量索引**静默跳过已改源**。
        故与 mdcg._note_witness 同款，以**字节**收口身份。

        旧条目（无 sha256 列）一律 False ⇒ 下一轮索引就地重切补列（优雅迁移；
        刻意不 bump SCHEMA，口径见模块常量处注释）。
        """
        e = self.load()["files"].get(_src_key(fp))
        if not e:
            return False
        try:
            st = os.stat(fp)
        except OSError:
            return False
        if e.get("size") != st.st_size:
            return False
        if abs(float(e.get("mtime") or 0.0) - st.st_mtime) >= 1e-6:
            return False
        want = e.get("sha256")
        if not want:
            return False                # 旧版水位无哈希列 ⇒ 判不新鲜、重切补列
        return _sha256_file(fp) == want

# 生效条件：当 rel、fp、kind、nodes 传入且 os.stat(fp) 成功时，向 self.load()["files"][_src_key(fp)] 写条目，其中 root 为 root if root else os.path.dirname(key)、path 为 rel、kind 为 kind、size/mtime 取 st、sha256 取 _sha256_file(fp)（读不到记 None）、nodes 为每项 n.get("id")/n.get("lineno")/n.get("end")/n.get("hash")；os.stat(fp) 抛 OSError 时不写入；
    def record(self, rel: str, fp: str, kind: str, nodes,
               root: str = None) -> None:
        """记一个源文件的水位（节点区间用于判 stale）。

        `root` 是**源**大域的根（≠ 认知图根）：巡检要拿它拼 `root/rel` 才能
        找到源文件，缺了它就会把「源在别处」误判成 dangling。
        """
        key = _src_key(fp)
        try:
            st = os.stat(fp)
        except OSError:
            return
        self.load()["files"][key] = {
            "root": root if root else os.path.dirname(key),
            "path": rel,
            "size": st.st_size,
            "mtime": st.st_mtime,
            "sha256": _sha256_file(fp),     # #157：is_fresh 的第二判据（读不到记 None）
            "kind": kind,
            "nodes": [
                {"id": n.get("id"), "lineno": n.get("lineno"),
                 "end": n.get("end"), "hash": n.get("hash")}
                for n in nodes
            ],
        }

# 生效条件：当传入 fp 时，self.load()["files"].pop(_src_key(fp), None)，即删除对应键（不存在也静默）；
    def drop(self, fp: str) -> None:
        self.load()["files"].pop(_src_key(fp), None)

# 生效条件：当传入 root、kind、seen 时，对 self.load()["files"] 中满足 os.path.abspath(e.get("root") or "") == os.path.abspath(root) 且 e.get("kind") == kind 且键 k 不在 seen 的条目删除，返回删除数量；
    def reconcile(self, root: str, kind: str, seen) -> int:
        """一次**完整**索引后对账：本 (root, kind) 下没被扫到的旧条目剪掉。

        否则「源文件被删 → 索引悬空 → heal 重建」之后条目还在，巡检就永远报
        dangling，heal 是治不好的。`seen` 是本次真正走过（提取成功或判定未变）
        的源文件键集合。**截断的索引不能对账**——没扫完不等于剩下的都消失了。
        """
        r = os.path.abspath(root)
        files = self.load()["files"]
        dead = [k for k, e in files.items()
                if os.path.abspath(e.get("root") or "") == r
                and e.get("kind") == kind and k not in seen]
        for k in dead:
            files.pop(k, None)
        return len(dead)

# 生效条件：对 load()["files"] 中「条目 root（为假值时用 os.path.dirname(键) 兜底）不是目录」的条目逐一 pop 并返回删除条数，无匹配时返回 0。
    def prune(self) -> int:
        """剪掉「源大域已不存在」的条目（整个目录被搬走/删除）。

        这类条目已不可能再被任何大域索引到，留着只会在巡检里报永不消失的
        dangling；而节点自带的 ref 仍会兜底探测，所以剪掉不会漏报真实悬空。
        """
        files = self.load()["files"]
        dead = [k for k, e in files.items()
                if not os.path.isdir(e.get("root") or os.path.dirname(k))]
        for k in dead:
            files.pop(k, None)
        return len(dead)

# 生效条件：当 kind、root、files、indexed、truncated 传入时，self.load()["last_index"] 被设为含 ts=_now()、kind、root、files、indexed、truncated=bool(truncated)、truncated_reason=reason or ""、empty_scan=bool(empty_scan) 的字典；reason 为假值（默认 ""/None）时 truncated_reason 回落 ""；
    def note_index(self, *, kind: str, root: str, files: int, indexed: int,
                   truncated: bool, reason: str = "",
                   empty_scan: bool = False) -> None:
        """记「最近一次索引」结果——截断与空扫都在这里留痕，供 diagnose 看见。

        `empty_scan=True` ⇒ 这一次**一个文件都没走过**（目录空/全被排除/全读不回）：
        `files` 如实记 0，且这一次不做对账（见 `index_dir`），两个面因此对齐——
        水位条目不被剪空，而 `last_index.files=0` 也不假装扫过。
        """
        self.load()["last_index"] = {
            "ts": _now(), "kind": kind, "root": root, "files": files,
            "indexed": indexed, "truncated": bool(truncated),
            "truncated_reason": reason or "",
            "empty_scan": bool(empty_scan),
        }

# 生效条件：无参数调用即生效，取 self.load() 结果把 updated_at 置为 _now()，再以 atomic_write 把 json.dumps(..., ensure_ascii=False, indent=1, sort_keys=True) 写入 self.path，无返回值。
    def save(self) -> None:
        d = self.load()
        d["updated_at"] = _now()
        atomic_write(self.path, json.dumps(d, ensure_ascii=False,
                                           indent=1, sort_keys=True))

# 生效条件：无参数调用即生效，返回含 path、schema、load()["files"] 条目数、nodes 总数（各条目 nodes 列表长度之和）、updated_at、exists=os.path.isfile(self.path) 的 out；age_s 在 updated_at 为假值（0.0）时为 None，否则为 max(0.0, time.time()-up)；仅当 load() 的 last_index 为 dict 时才并入 out["last_index"]。
    def summary(self) -> dict:
        d = self.load()
        files = d.get("files") or {}
        nodes = sum(len(e.get("nodes") or []) for e in files.values())
        up = float(d.get("updated_at") or 0.0)
        out = {
            "path": self.path,
            "schema": d.get("schema"),
            "files": len(files),
            "nodes": nodes,
            "updated_at": up,
            "age_s": None if not up else max(0.0, time.time() - up),
            "exists": os.path.isfile(self.path),
        }
        if isinstance(d.get("last_index"), dict):
            out["last_index"] = d["last_index"]
        return out


# --------------------------------------------------------------------------
# 统一 index_dir：调度 + 水位 + 落盘（供 op=index_code / op=index_doc / heal 共用）
# --------------------------------------------------------------------------

# 生效条件：root 为源大域根、kind 为 'code_ref'/'doc_ref' 时经 _mod(kind) 调度底层 index_dir 并返回 (items, errors, stats)；ledger 非空时逐文件 record，incremental 为真时跳过 ledger.is_fresh 为真的文件，stats 未截断且 seen 非空时执行 reconcile，commit 为假时不 save（由调用方在节点写成功后 save）。
def index_dir(root: str, *, kind: str, patterns=None, max_files: int = 500,
              max_items: int = 2000, incremental: bool = False,
              ledger: "Ledger" = None, skip_dirs=None, commit: bool = True):
    """按 kind 调度 codeindex / docindex 的全量（或增量）索引。

    incremental=True 且给了 ledger 时：未变文件跳过（`skipped_unchanged`）。
    返回 (items, errors, stats)，与底层 index_dir 的返回一致（多一个
    `skipped_unchanged`；给了 ledger 时另加 `empty_scan`）。

    **零信息纪律（对账）**：`seen` 为空＝这次一个文件都没走过（目录空 / 全被排除 /
    全读不回），此时「没见到」不等于「源已消失」——**不对账**。否则一次空扫就能把
    该域的水位整片剪空（实测：目录仍在而零文件，prune 删 0、reconcile 删 2）。
    `prune` 照旧执行：它的判据是「root 是否还是目录」，与本次扫到几个文件无关
    （实测「目录仍在零文件」时 prune 删 0）。

    **写序（`commit`）**：`commit=False` 时照做 prune / reconcile / note_index，
    但不落盘——由调用方在**节点写成功之后**再 `ledger.save()`。这样进程在两步之间
    被杀，残留方向是「节点新 + 水位旧」（下次增量重切该文件），而不是「水位新 +
    节点旧」（节点被判成已索引、漂移静默）。

    `skip_dirs` 透传给底层：**追加**排除、只增不减（内置 `.git`/`.venv`/
    `node_modules` 等不可被关闭），见 `codeindex.skip_matcher`。实际排掉了哪些目录
    由 `stats["skipped_dirs"]` 回报，仍不静默。
    """
    mod = _mod(kind)
    fresh = None
    on_file = None
    seen = set()                       # 本次真正走过的源文件（用于对账）
    if ledger is not None:
        if incremental:
# 生效条件：当 rel、fp 传入时，ok = ledger.is_fresh(rel, fp)；若 ok 为真则将 _src_key(fp) 加入 seen 并返回 ok，若 ok 为假则直接返回 False；
            def fresh(rel, fp):                         # noqa: E306
                ok = ledger.is_fresh(rel, fp)
                if ok:
                    seen.add(_src_key(fp))
                return ok

# 生效条件：当 rel、fp、got 传入时，将 _src_key(fp) 加入 seen，并以 root=root 调用 ledger.record(rel, fp, kind, [{"id": node_id_of(it, kind), "lineno": it.get("lineno"), "end": it.get("end"), "hash": it.get("hash")} for it in got])；
        def on_file(rel, fp, got):                      # noqa: E306
            seen.add(_src_key(fp))
            ledger.record(rel, fp, kind,
                          [{"id": node_id_of(it, kind), "lineno": it.get("lineno"),
                            "end": it.get("end"), "hash": it.get("hash")} for it in got],
                          root=root)

    items, errors, stats = mod.index_dir(
        root, patterns=patterns, max_files=max_files, max_items=max_items,
        fresh=fresh, on_file=on_file, skip_dirs=skip_dirs,
    )
    if ledger is not None:
        # 空扫透出（stats 与 last_index 两面同值）：这不是「源全没了」，而是
        # 「这一轮什么都没走到」——两个面都如实记，别互相打架。
        stats["empty_scan"] = not seen
        ledger.prune()
        if seen and not stats.get("truncated"):
            # 对账的两个前提：①**这次真的走过文件**（空扫 ⇒ 「没见到」不代表
            # 「源已消失」，否则一次空扫就把水位剪空）；②没被截断（没扫完 ≠
            # 剩下的都消失了）。
            ledger.reconcile(root, kind, seen)
        ledger.note_index(kind=kind, root=root, files=stats.get("files", 0),
                          indexed=len(items), truncated=bool(stats.get("truncated")),
                          reason=stats.get("truncated_reason") or "",
                          empty_scan=stats["empty_scan"])
        if commit:
            ledger.save()
    return items, errors, stats


# 生效条件：raw 为条目相对路径；返回**中间粒度**域键（剥扩展名 / 日期收月 / UUID 原样）
def _collapse_domain(raw: str) -> str:
    """路径 → 域键的**中间粒度**（issue #867）。

    病象：doc 摄取时把**整条相对路径**当域键（2026-10-21 的修复一，用于救「少数顶层 +
    大量子树」形态的巨桶）。但扁平文件名 + 每日新增文件的形态下，同一设计把 97.2% 的
    巨桶换成了 68.8% 的单例桶——`bucket_health` 判它碎片化，与路由设计自相矛盾。

    本函数只做三件**确定性**收拢，不改变原「整路径」粒度对真实知识树的效果：
      ① 剥文件扩展名（.md/.markdown/.txt/.json/.jsonl）——扩展名不是域；
      ② 形如 `<stem>_YYYY-MM-DD[_<hash8>]` 的机器命名 ⇒ 收成 `<stem>_YYYY-MM`（按月）。
         只认**末尾**的日期+短哈希，路径中间出现的日期不动；
      ③ 纯 UUID 文件名原样保留（它天然是单例域，收拢只会造巨桶）。
    """
    s = str(raw or "").strip()
    if not s:
        return ""
    s = re.sub(r"\.(?:md|markdown|txt|jsonl|json)$", "", s, flags=re.I)
    base = s.rsplit("/", 1)[-1]
    if _UUID_ONLY.match(base):
        return s
    m = _DATED_TAIL.match(s)
    if m:
        return "%s_%s-%s" % (m.group(1), m.group(2), m.group(3))
    return s


_UUID_ONLY = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
#: 末尾 `<stem>_YYYY-MM-DD[_<hash8>]`；group1=stem 含目录前缀，group2=年-月
_DATED_TAIL = re.compile(r"^(.*)_(\d{4})-(\d{2})-\d{2}(?:_[0-9a-f]{6,12})?$", re.I)


# 生效条件：path 非空时返回其首段 path.split('/')[0] 作为 domain 键（历史口径，仅供对照）
def _domain_head(path: str) -> str:
    return (str(path or "").split("/")[0] or "orphan")


# 生效条件：it 提供 path；返回 `_collapse_domain` 收拢后的域键（空则 orphan）
def _domain_of(it: dict) -> str:
    """条目 → 路由域键（供 `tags` 的 `domain:` 显式声明）。

    与 `observation_position` **分开**：position 是给人读的条件文本（「本地
    源码仓（大域=md_cg）」），domain 是给 `routing.route_key` 直取的短键。
    两者混成一个字段就会重演普查里的退化：实例名嵌进条件字段 → 3037 桶 /
    3048 节点（99.9% 单例桶），路由等于失效。

    取**整条相对路径**（2026-10-21 采纳外部用户 miyu 的修复一）。

    为什么不再取首段：真实知识树常见形态是「少数顶层目录 + 其下大量子树」，
    例如 default-kb/{shorinwiki,kb}。取首段时只有 2 个桶、99 篇文档全压在一个
    桶里 ⇒ 巨桶占比 97.2%、期望扫描 94.6%，路由等于失效（外部实测：改整路径后
    桶数 2→60、最大桶 97.2%→5.8%、期望扫描 94.6%→2.7%）。

    安全性：docindex.node_id 只哈希 path#heading_path，**不含本域键**，
    故改域只换桶、节点 id 完全不变，不产生重复节点。
    """
    path = it.get("path") or ""
    return _collapse_domain(path) or "orphan"



# 生效条件：cg.get(nid) 不可读或节点不存在时先走不过滤内部读面（索引条目 + cg._read）——节点存在且其 frontmatter[kind]['root'] 非空、与入参 root 不是同一个源根（_same_root）、旧根目录仍在盘上时返回冲突读数 dict（id/kind/existing_root/root/invisible=True，issue #426-B fail-closed），否则返回 None；可见节点路径与既有逐位一致（frontmatter[kind]['root'] 非空且异根才返回 id/kind/existing_root/root）；只读，不写盘；
def root_clash(cg, nid, kind, root):
    """同 id 节点是否已归属**另一个源根**（#352-E 冲突闸）。

    codeindex.node_id / docindex.node_id 只哈希**相对源根**的路径（path::name /
    path#heading），于是同一记忆库先后索引两个源目录时，同名相对路径会得到同一个
    id：B 仓的节点**静默覆写** A 仓的（正文与 code_ref.root 一起换成 B），回执照报
    indexed。而水位按**绝对路径**记，A 此后增量重索引判定「未变」跳过，被覆写的
    节点再也补不回来（检索与 op=ref 会把 B 的代码当作 A 的上下文）。

    同根判据**复用本模块既有单点** `_same_root`（normcase + abspath，`prune_orphans`
    / `check_refs` 同源）——**不新造第二份「同一大域」口径**：两处判据一旦分叉，会出现
    「冲突闸认为异根不写、而 prune_orphans 认为同根可清退」的自相矛盾。

    改 id 键（把源根并进哈希）会动存量 id 的稳定性与幂等，属**单独立项**
    （仓内 docs/mdcg/缺口单_P0收口_v0.1.md §6.3 同族），故本轮取**止血**：写入前
    比对既有节点的 ref.root，不同根即**不覆写**、把该条记进返回体的 conflicts，并由
    调用方把该源文件的**水位一并丢掉**（否则下次增量会把这个文件判成「未变」而跳过，
    冲突从此不可见）。多仓同名节点暂时只保留先索引的一侧——两仓共存要等 id 键改造。
    """
    try:
        prev = cg.get(nid)
    except Exception:                                  # noqa: BLE001
        prev = None
    if not prev:
        # issue #426-B：cg.get 按调用者 clearance 过滤——低权令牌（record/internal）
        # 看不见 designer 以 restricted/private 索引的既有节点，原实现据此判「无冲突」
        # 并整条覆写（密级一起降为 internal，原主之后重索引还会被闸挡回）。冲突判定
        # 必须基于**库内客观事实**，故改走不过滤内部读面（索引条目 + 基类 _read）；
        # 「存在但不可读」按 fail-closed 视为冲突（不覆写），invisible 供回执归因。
        e = ((getattr(cg, "index", None) or {}).get("nodes") or {}).get(nid)
        if e is None:
            return None                              # 真不存在：无冲突
        try:
            fm, _c = cg._read(e)
        except Exception:                            # noqa: BLE001
            fm = None
        if not fm:
            return None                              # 读不出（损坏/瞬时失败）：维持既有 None 语义
        _pr = (fm.get(kind) or {})
        _prev_root = _pr.get("root") if isinstance(_pr, dict) else None
        if not _prev_root or not root or _same_root(_prev_root, root):
            return None                              # 同根/无 ref：覆写语义不变
        if not os.path.isdir(_prev_root):
            return None                              # 陈化豁免与可见路径同口径
        return {"id": nid, "kind": kind, "existing_root": _prev_root,
                "root": root, "invisible": True}
    pr = ((prev.get("frontmatter") or {}).get(kind) or {})
    prev_root = pr.get("root") if isinstance(pr, dict) else None
    if not prev_root or not root or _same_root(prev_root, root):
        return None
    if not os.path.isdir(prev_root):
        # **陈化豁免**（与 live 判据成对，2026-10-15 实测校准）：旧源根已不在盘上
        # （临时目录被清、克隆被删、盘符离线）时，那份源码无从核对——节点是孤儿，
        # 此时**允许**覆写。否则源目录一被移走，该 id 就永远写不进去（实测：
        # test_p26/p27/p28 的语料根固定而源目录每轮新建，旧根是本机历史临时目录、
        # 早已不在，加闸后 11/11 条全被判冲突、indexed 归零）。
        # 判据取「旧根**目录**是否仍在」，不逐条 stat 旧文件：跨仓场景里旧仓目录一定
        # 在（报告 #352-E 的复现前提），陈化场景里它一定不在。
        return None
    return {"id": nid, "kind": kind,
            "existing_root": prev_root, "root": root}


# 生效条件：kind == 'code_ref' 时按 codeindex.node_id/render 写入 cg（tags 含 'code'、code_ref=_code_ref(it, root)），kind == 'doc_ref' 时按 docindex 写入（tags 含 'doc'、doc_ref=_doc_ref(it, root, src_of(it))、密级取自 docindex.sensitivity_for(it['path'], sensitivity)），其他 kind 抛 ValueError；写入前逐条过 root_clash（#352-E）：同 id 已被**另一个源根**占用时不覆写，把该条并入 conflicts（conflicts 为真值时）并**跳过**（该条 id 不进 ids）；返回 (ids, sens)。
def add_items(cg, items, *, kind: str, root: str, layer=None, sensitivity=None,
              reviewed_by=None, layer_of=None, src_of=None, extra_of=None, conflicts=None):
    """把索引条目写进认知图（code / doc 的落盘细节收在这里，唯一实现）。

    - `layer=None` → 默认 `knowledge`（与代码节点同层，保证进默认召回）。
    - `layer_of(nid)` 可逐节点覆盖 layer（heal 重建时保留原层）。
    - `src_of(it)` 为真时把返回值写进 `doc_ref["src"]`（真源身份层，见
      `_doc_ref`）——不传时产物**逐字节不变**。
    - `extra_of(it)` 返回 `{"tags": [...], "attrs": {...}}`：追加标签与
      frontmatter 键（日志索引的 `dsh-log/logsrc/regenerable/ws:` 与
      `session/workspace/dsh_session_uuid` 走这里，免得在 `logref` 里
      复制一遍 doc 分支而与本函数漂移）。与既有 `layer_of` 同款逐条钩子。
    - doc 节点：密级走 `docindex.sensitivity_for`（只可能更严）；返回密级分布。
    - `reviewed_by` 原样交给受控写入口，由其按节点核验复核依据。
    - `condition_space` 走 `codeindex/docindex.condition_space`，与正文的
      `# 生效条件：` 行**同源**——改造前此处只写 `observation_position` 单槽，
      而单槽不是生效条件，于是 frontmatter 的条件空间形同未声明。
    返回 (ids, sens_counts)。
    """
    from . import codeindex, docindex
    review_args = {}
    if reviewed_by is not None:
        # 普通图会把额外参数存入节点，复核凭据只能交给消费它的写入闸。
        from .mdcos import MdCGSecure
        if not isinstance(cg, MdCGSecure):
            raise ValueError("reviewed_by 需要使用 MdCGSecure 写入")
        review_args["reviewed_by"] = reviewed_by
    ids, sens = [], {}
    for it in items:
        if kind == "code_ref":
            nid = codeindex.node_id(it)
        elif kind == "doc_ref":
            nid = docindex.node_id(it)
        else:
            raise ValueError(f"未知 ref kind：{kind!r}")
        # ---- #352-E 冲突闸：同 id 已被另一个源根占用 ⇒ 不覆写、不静默 ----
        _clash = root_clash(cg, nid, kind, root)
        if _clash is not None:
            if conflicts is not None:
                conflicts.append(dict(_clash, path=it.get("path"),
                                      src=os.path.join(root,
                                                       it.get("path") or "")))
            continue
        if kind == "code_ref":
            cg.add(
                nid, codeindex.render(it),
                layer=(layer_of(nid) if layer_of else None) or layer or "knowledge",
                tags=["code", "code:" + it.get("kind", ""),
                      "domain:" + _domain_of(it)],
                condition_space=codeindex.condition_space(it),
                verification_basis=it.get("basis") or "compiler",
                code_ref=_code_ref(it, root),
                **review_args,
            )
        else:                                      # doc_ref
            level = it.get("level")
            # issue #452（2026-10-16 实测）：`it["path"]` 是**相对被摄取根**的路径，
            # 而私有提示可能正落在**被摄取根自身**的名字上——`cg(op=ingest,
            # action=dir, path=<…>/private)` 时 item path 只剩 `hr_archive.md`，
            # `private` 这一段被抹掉 ⇒ 提示永不命中 ⇒ 敏感文档以 internal 落库，
            # 低权身份可读回其正文；同一份文档改传父目录即正确判 private 并
            # fail-closed（同一文件、同一写者，只有 path 参数不同）。
            # 故密级判据面改用「**摄取根 + 相对路径**」的合成路径：与
            # `docindex.sensitivity_for` 已支持的绝对路径写法**同口径**，而该函数
            # 只按段找提示、命中只会收紧为 private ⇒ 仍满足其 docstring 的
            # 「只可能更严、不可能更松」。`root` 为空时合成结果即原 path，
            # 行为与修前逐字一致（非摄取通路的调用点不受影响）。
            _hint = os.path.join(root or "", it.get("path") or "").replace("\\", "/")
            s, _basis = docindex.sensitivity_for(_hint, sensitivity)
            sens[s] = sens.get(s, 0) + 1
            extra = (extra_of(it) or {}) if extra_of else {}
            cg.add(
                nid, docindex.render(it),
                layer=(layer_of(nid) if layer_of else None) or layer or "knowledge",
                tags=["doc", "doc:md", f"level:{level}",
                      "domain:" + _domain_of(it)] + list(extra.get("tags") or []),
                condition_space=docindex.condition_space(it),
                verification_basis="data",
                sensitivity=s,
                doc_ref=_doc_ref(it, root, src_of(it) if src_of else None),
                **review_args,
                **(extra.get("attrs") or {}),
            )
        ids.append(nid)
    return ids, sens


# 生效条件：把入参 root 原样写入返回 dict 的 'root'，path/name/kind/lineno/end/lang/hash 按 it.get 取值（缺省 None），precise 取 bool(it.get('precise', True))，render_version 取传入值（传入 None 时延迟 import codeindex 取 codeindex.RENDER_VERSION，保证与 render 契约**同源**、无第二处硬编码）。
def _code_ref(it: dict, root: str, render_version=None) -> dict:
    if render_version is None:            # 直接调用点的兜底：与 render 产物同源
        from . import codeindex
        render_version = codeindex.RENDER_VERSION
    return {
        "path": it.get("path"), "name": it.get("name"),
        "kind": it.get("kind"), "lineno": it.get("lineno"), "end": it.get("end"),
        "lang": it.get("lang"), "precise": bool(it.get("precise", True)),
        "hash": it.get("hash"), "root": root,
        "render_version": render_version,
    }


# 生效条件：把入参 root 原样写入返回 dict 的 'root'，path/heading/heading_path/level/lineno/end/anchor/hash/lang 按 it.get 取值（缺省 None），precise 取 bool(it.get('precise', True))；src 为真值时并入 'src' 键，假值（含 None/{}/""）时该键**不出现**（默认路径产物逐字不变——read_ref/probe_ref/check_refs/Ledger 都不认这个键）。
def _doc_ref(it: dict, root: str, src: dict = None) -> dict:
    ref = {
        "path": it.get("path"), "heading": it.get("heading"),
        "heading_path": it.get("heading_path"), "level": it.get("level"),
        "lineno": it.get("lineno"), "end": it.get("end"),
        "anchor": it.get("anchor"), "hash": it.get("hash"), "lang": it.get("lang"),
        "precise": bool(it.get("precise", True)), "root": root,
    }
    if src:
        # 真源身份层（日志一路）：区间落在转写上，身份落在 zstd 日志上。
        # 只增不删：既有 11 键语义不动，回读侧（refindex.read_ref）对它无感。
        ref["src"] = src
    return ref


# --------------------------------------------------------------------------
# 回读（唯一实现：op=ref 与 check_refs 共用）
# --------------------------------------------------------------------------

# 生效条件：传入 ref 为假值（如 None/{}）时按 {} 处理，rel 取 ref.get("path") or ""；root 与 ref.get("root") 均为假值时返回含 ref/path/status:"unresolved"/ok:False/error:"ref 未记录 root..." 的 out；否则用 root or ref.get("root") 与 rel 拼 fp，os.path.isfile(fp) 为假时返回 status:"dangling"、stale:True，读取抛 OSError/UnicodeDecodeError 时返回 status:"error"；读取成功时 lineno 取 int(ref.get("lineno") or 1)（假值回落 1）、end 取 int(ref.get("end") or lineno)（假值回落 lineno），ref.get("hash") 为 None 时 match=None、ok=True、status:"ok"，ref.get("hash") 为真值且等于 region_hash 时 ok=True/status:"ok"、不等时 ok=False/status:"stale"，ref.get("hash") 为假值但非 None（如 ""/0/False）时 ok=False/status:"stale"；with_text 为真时 out["text"] 取 lines[max(0,lineno-1):max(max(0,lineno-1),end)] 的 join；
def probe_ref(ref: dict, *, root: str = None, with_text: bool = False) -> dict:
    """只读探测单个 ref 的状态（不回读整篇，除非 with_text）。"""
    from . import codeindex
    ref = ref or {}
    rel = ref.get("path") or ""
    r = root or ref.get("root") or ""
    base = {"ref": ref, "path": rel, "status": "unresolved", "ok": False}
    if not r:
        return {**base, "error": "ref 未记录 root，请显式传 root 参数"
                                "（索引里存的是相对 root 的 path）"}
    fp = os.path.join(r, rel)
    base["root"] = r
    if not os.path.isfile(fp):
        return {**base, "status": "dangling", "abspath": fp, "stale": True,
                "error": f"源文件不存在（索引已悬空）：{fp}"}
    try:
        with open(fp, "r", encoding="utf-8") as f:
            lines = f.read().split("\n")
    except (OSError, UnicodeDecodeError) as exc:
        return {**base, "status": "error", "abspath": fp,
                "error": f"读取失败：{exc}"}
    total = len(lines)
    lineno = int(ref.get("lineno") or 1)
    end = int(ref.get("end") or lineno)
    got = codeindex.region_hash(lines, lineno, end)
    expect = ref.get("hash")
    match = (got == expect) if expect else None
    out = {
        **base, "abspath": fp, "total_lines": total,
        "hash": got, "hash_expected": expect, "hash_match": match,
        "stale": bool(expect) and not match,
        "ok": expect is None or bool(match),
        "status": "ok" if (expect is None or match) else "stale",
    }
    if with_text:
        lo = max(0, lineno - 1)
        out["text"] = "\n".join(lines[lo:max(lo, end)])
    return out


# 生效条件：ref 经 probe_ref(root=root, with_text=True) 后 status 为 'ok'/'stale' 时返回 ok=True 及 text/total_lines/hash/hash_match/stale/precise，status 为 'unresolved'/'error'/'dangling' 时返回 ok=False 与 error。
def read_ref(ref: dict, *, root: str = None, ref_kind: str = "ref") -> dict:
    """按 ref 回读源区间——`op=ref` 与 `check_refs` 的唯一实现。"""
    p = probe_ref(ref, root=root, with_text=True)
    base = {"ref": ref, "ref_kind": ref_kind}
    if p["status"] in ("unresolved", "error", "dangling"):
        out = {**base, "ok": False, "error": p["error"]}
        if p["status"] == "dangling":
            out["stale"] = True
        return out
    return {
        **base, "ok": True, "text": p["text"], "total_lines": p["total_lines"],
        "hash": p["hash"], "hash_expected": p["hash_expected"],
        "hash_match": p["hash_match"], "stale": p["stale"],
        "precise": bool((ref or {}).get("precise", True)),
        "note": "按 ref 区间回读；hash_match=False 说明源已改动，"
                "重跑 index_code / index_doc 重建",
    }


# 生效条件：n 为水位条目内的节点记录（id/lineno/end/hash）、e 为文件条目、rel/src_root 为源相对路径与源大域、unchanged 为源 (size, mtime, sha256) 三者全等未变时，按 cg.get(nid) 的 frontmatter ref 判该 node_id 的快路径结论并返回 {'node_id','kind','covered','probe','mismatch'}——取不回节点或节点无 ref 时 covered=False/probe=None（落回退路径、不记 mismatch）；五项全等且 unchanged 时 probe=None（跳过不读源）；否则 probe 为待探测 ref；不一致时 mismatch 带两侧 root/hash 与 kind_of_gap。
def _fast_path_verdict(cg, n: dict, e: dict, rel: str, src_root: str,
                       unchanged: bool) -> dict:
    """单条水位记录 → 该 node_id 的快路径结论（**唯一实现**，也是定点变异锚点）。

    探测数据**只**取节点自身 frontmatter ref（`ref_of(cg.get(nid))`）——水位条目
    一律不进 probe，它只判「能不能跳过」。跳过的充分条件＝五项全等 + 源 size/mtime
    未变 + 本轮未被判过（去重由调用方在 `covered` 上做，见 `check_refs`）。

    `cg.get` 抛错 / 取空 / 节点无 ref 时**不认领也不记 mismatch**：那类节点落回
    回退路径（同一份 `cg.get` + `ref_of` 口径），不新增行类。代价如实记：它们仍算
    未覆盖、留在 todo 里，而 `truncated` 只看 todo 长度——大量读不回的节点可能把
    `truncated` 推成 True，那是覆盖缺口被说出来了，不是被判成漂移。
    """
    nid = n.get("id")
    out = {"node_id": nid, "kind": "", "covered": False, "probe": None,
           "mismatch": None}
    try:
        node = cg.get(nid)
    except Exception:                    # 读不回 ≠ 漂移：交回退路径同口径处理
        return out
    kind, ref = ref_of(node)
    if not ref:
        return out
    out["kind"] = kind
    out["covered"] = True
    agree = (_norm_rel(ref.get("path")) == _norm_rel(rel)
             and ref.get("lineno") == n.get("lineno")
             and ref.get("end") == n.get("end")
             and ref.get("hash") == n.get("hash")
             and _same_root(ref.get("root"), src_root))
    if not agree:
        out["mismatch"] = {
            "node_id": nid, "path": rel, "kind": kind,
            "watermark_root": e.get("root") or src_root,
            "node_root": ref.get("root"),
            "watermark_hash": n.get("hash"), "node_hash": ref.get("hash"),
            "kind_of_gap": ("watermark_behind"
                            if _same_root(ref.get("root"), src_root)
                            else "collision_multi_root"),
        }
    if agree and unchanged:
        return out                       # 跳过：不读源
    out["probe"] = {**ref, "path": ref.get("path") or rel,
                    "root": ref.get("root") or src_root}
    return out


# 生效条件：cg 的 index['nodes'] 非空时汇总 stale/dangling/unresolved/errors/ledger_mismatch 并返回 ok =（无 stale 且无 dangling）；only_tagged 为真时只探测 tags 含 'code'/'doc' 的节点，ledger 非空时先经 _fast_path_verdict 走 (size, mtime, sha256) 快路径。
def check_refs(cg, *, ledger: "Ledger" = None, max_nodes: int = MAX_CHECK,
               only_tagged: bool = True) -> dict:
    """漂移 / 悬空巡检（只读、不抛）。

    **分工：节点判漂移，水位只判跳过。** 探测数据只取**节点自身 frontmatter ref**
    （`ref_of(cg.get(nid))`）——ledger 条目一律不进 probe；它只用来判「这个节点能不能
    跳过、不读源」。跳过的充分条件（三条同时成立）：①节点 ref 与水位条目
    `(hash, lineno, end, path, root)` **五项全等**；②源文件 size/mtime/sha256 三者全等未变；
    ③该 node_id 本轮尚未判过（去重）。五项含 `path` / `root` 是必要的：不含时跨域
    撞 id 在稳态不可见，且 node/水位不一致会重复报红。
    不一致本身不改判定（不进 `ok`、不产生新红行），只记 `ledger_mismatch` 归因行
    （带两侧 root：roots 相同＝写序断裂 / 旧水位，不同＝跨域撞 id）。
    水位覆盖不到的节点（早期索引 / 未开增量 / `cg.get` 读不回）再回退逐节点探测。

    `only_tagged=True`（默认）只探测带 `code` / `doc` 标签的节点——ref 只由
    `index_code` / `index_doc` 产生，两者都会打这两个标签；这样巡检不必为每条
    记忆节点都读一次盘。需要穷举（含手写 ref）时传 False。
    """
    nodes = (getattr(cg, "index", {}) or {}).get("nodes") or {}
    stale, dangling, unresolved, errors = [], [], [], []
    mismatch = []
    covered = set()

# 生效条件：当 nid、ref、kind、rel 传入时，p = probe_ref(ref) 后按 p["status"] 分派：为 "dangling" 时把含 node_id/ref_kind/path/lineno/end/error 的 row 加入 dangling，为 "stale" 时补 hash_expected/hash 加入 stale，为 "unresolved" 时加入 unresolved，为 "error" 时加入 errors；其他状态不加入；
    def _probe_one(nid, ref, kind, rel):
        p = probe_ref(ref)
        row = {"node_id": nid, "ref_kind": kind, "path": rel,
               "lineno": ref.get("lineno"), "end": ref.get("end"),
               "error": p.get("error", "")}
        if p["status"] == "dangling":
            dangling.append(row)
        elif p["status"] == "stale":
            row["hash_expected"] = p.get("hash_expected")
            row["hash"] = p.get("hash")
            stale.append(row)
        elif p["status"] == "unresolved":
            unresolved.append(row)
        elif p["status"] == "error":
            errors.append(row)

    # 快路径：ledger 记录的文件（键 = 源文件绝对路径，天然跨大域不撞名）。
    # 判据与探测数据收在 `_fast_path_verdict`（唯一实现，也是红基线的定点变异锚点）。
    if ledger is not None:
        for key, e in sorted((ledger.load().get("files") or {}).items()):
            rec_nodes = [n for n in (e.get("nodes") or [])
                         if n.get("id") in nodes]
            if not rec_nodes:
                continue
            rel = e.get("path") or ""
            # 必须用**每个源文件自己的 root**（索引时的源大域），不能用 ledger.root：
            # 后者是认知图根，拿它拼路径会指向不存在的位置、把一切都误判成 dangling。
            src_root = e.get("root") or os.path.dirname(key)
            try:
                st = os.stat(key)
                unchanged = (e.get("size") == st.st_size
                             and ledger.is_fresh(rel, key)
                             and abs(float(e.get("mtime") or 0.0) - st.st_mtime) < 1e-6)
            except OSError:
                unchanged = False
            for n in rec_nodes:
                nid = n.get("id")
                if nid in covered:
                    # ①同一 node_id 只判一次：跨大域撞 id 时两条水位条目列同一 id，
                    # 不去重就会把同一处漂移按「水位条目数」重复报（实测两域源都改：
                    # 不去重 4 行 / dup=2，去重后 2 行 / dup=0——夹具每文件 2 节点）。
                    continue
                v = _fast_path_verdict(cg, n, e, rel, src_root, unchanged)
                if v["mismatch"]:
                    mismatch.append(v["mismatch"])
                if not v["covered"]:
                    # ②读不回节点 / 节点无 ref：不认领、不记 mismatch，落回退路径
                    continue
                covered.add(nid)
                if v["probe"] is not None:
                    _probe_one(nid, v["probe"],
                               v["kind"] or e.get("kind") or kind_of_path(rel), rel)

    # 回退：ledger 未覆盖的索引节点
# 生效条件：当 nid 传入时，若 only_tagged 为假值立即返回 True；否则取 (nodes.get(nid) or {}).get("tags") or []，仅当其中存在 "code" 或 "doc" 返回 True，否则返回 False；
    def _candidate(nid):
        if not only_tagged:
            return True
        tags = (nodes.get(nid) or {}).get("tags") or []
        return any(t in ("code", "doc") for t in tags)

    todo = [nid for nid in list(nodes) if nid not in covered and _candidate(nid)]
    truncated = len(todo) > max_nodes
    checked = 0
    for nid in todo[:max_nodes]:
        try:
            node = cg.get(nid)
        except Exception:
            continue
        if not node:
            continue
        kind, ref = ref_of(node)
        if not ref:
            continue
        checked += 1
        try:
            _probe_one(nid, ref, kind, ref.get("path") or "")
        except Exception as exc:                      # 巡检不抛
            errors.append({"node_id": nid, "ref_kind": kind, "error": str(exc)})

    return {
        "ok": not (stale or dangling),
        "status": "ok" if not (stale or dangling) else ("dangling" if dangling else "stale"),
        "checked": checked + len(covered),
        "ledger_files": len((ledger.load().get("files") or {})) if ledger else 0,
        "stale": stale, "dangling": dangling,
        "unresolved": unresolved, "errors": errors,
        # 水位与节点不一致的**归因行**（带两侧 root）：不进 ok、不产生新红行，
        # 但也不是静默——写序断裂 / 跨域撞 id 在这里可见（只增键，语义不动）。
        "ledger_mismatch": mismatch[:20],
        "ledger_mismatch_count": len(mismatch),
        "truncated": truncated, "max_nodes": max_nodes,
    }


# --------------------------------------------------------------------------
# 节点级对账：孤儿清退 + 悬空清退
#
# 水位层的 `Ledger.reconcile` 只剪**水位条目**、`prune` 只剪「源大域已消失」
# 的条目，两者都不碰**节点**。于是节点层的两类残留无人处置：
#   · 孤儿（同一文档的过期代）——标题路径一变 id 全量重算，旧代与新代并存；
#   · 悬空（源文件已删）——回读必然失败，巡检永远报 dangling。
# 本节的唯一实现同时供 `op=index_code / index_doc`（孤儿）与
# `op=ref action=prune`（悬空）使用，避免两处各写一套口径。
# --------------------------------------------------------------------------

# 生效条件：返回 os.path.normcase(os.path.abspath(str(p or '')))，即 p 为 None/空串时返回当前目录的归一绝对路径。
def _norm_root(p) -> str:
    """root 归一：同一目录的大小写/分隔符差异不得影响「同一大域」判定。"""
    return os.path.normcase(os.path.abspath(str(p or "")))


# 生效条件：a 与 b 都非空且 _norm_root(a) == _norm_root(b) 时返回 True，否则（含 TypeError/ValueError）返回 False。
def _same_root(a, b) -> bool:
    try:
        return bool(a) and bool(b) and _norm_root(a) == _norm_root(b)
    except (TypeError, ValueError):
        return False


# 生效条件：返回 str(p or '').replace('\\', '/').lstrip('./')，即 p 为 None/空串时返回 ''。
def _norm_rel(p) -> str:
    return str(p or "").replace("\\", "/").lstrip("./")


# 生效条件：cg 具备可调用的 forget 方法时对 plan 中每个 nid 调 cg.forget(nid, why)，返回 (成功 id 列表, 被拦下/失败的 {node_id, error} 列表)；cg 无 forget 时返回 ([], plan 中每 nid 一条错误)。
def _forget_many(cg, plan, why: str) -> tuple:
    """逐条软删（进 trash/、写删除清单、可 restore）；受保护节点拦下不删。

    `forget` 属 **MdCGOS 层**能力（保护裁决 + 回收站 + 删除清单），基础层
    `MdCG` 没有任何删除原语。缺能力时**明确报错、不静默跳过**——否则
    「清退了 N 条」看着成功、实际一条没删（P27 §10 实测过这个坑）。
    """
    fn = getattr(cg, "forget", None)
    if not callable(fn):
        err = (f"{type(cg).__name__} 无 forget 能力（对账须能删除节点）；"
               f"生产路径是 MdCGOS，测试请用 MdCGOS")
        return [], [{"node_id": nid, "error": err} for nid in sorted(plan)]
    done, blocked = [], []
    for nid in sorted(plan):
        try:
            res = fn(nid, why) or {}
        except Exception as exc:            # ProtectionError 等 → 拦下，不越权
            blocked.append({"node_id": nid, "error": str(exc)[:120]})
            continue
        if res.get("ok"):
            done.append(nid)
        else:
            blocked.append({"node_id": nid, "error": str(res.get("error"))[:120]})
    return done, blocked


#: 上一次 `_drop_ghosts` 因**受保护**而跳过的幽灵 id（#463：供调用方并入 skipped_protected）。
_LAST_SKIPPED = []


# 生效条件：cg 具备可调用的 _unstage 时对 ghosts 逐个调用并收集成功 id（受保护者经 guard_forget 拒绝后跳过，记入 _LAST_SKIPPED）（单条异常跳过），cg 无该能力时返回 []（不假装成功）。
def _drop_ghosts(cg, ghosts) -> list:
    """摘除幽灵条目的索引记录（节点文件已不存在，没有可软删的实体）。

    走 `MdCG._unstage`：它顺带落删除记录，保证幽灵不会再次从分片日志里复活。
    基础层没有该能力时如实返回空列表（不假装成功）。
    """
    from . import protect as _prot          # #463：幽灵摘除不得绕过保护面
    drop = getattr(cg, "_unstage", None)
    if not callable(drop):
        return []
    out = []
    _LAST_SKIPPED.clear()
    for nid in ghosts:
        # #463（SEC·P0）：闸放在**这里**而不是 `_unstage` 里——`_unstage` 是无闸原语，
        # `forget` 路径上游已过 `guard_forget`；闸下沉进原语 = 双重闸 + 悄悄改写原语语义
        # （「闸的层级错配」：外层漏、内层重复，正确层 = 所有必经路径都过且只过一处）。
        try:
            _prot.guard_forget(cg, nid)
        except _prot.ProtectionError:
            _LAST_SKIPPED.append(nid)     # 受保护 ⇒ 跳过并计入 skipped_protected
            continue
        try:
            drop(nid)
            out.append(nid)
        except Exception:                 # 单条失败不拖垮整批
            continue
    return out


# 生效条件：items 中同 kind 的节点若其 ref['path'] 命中本次 items 的文件、id 不在本次产出内且 ref['root'] 与入参 root 同一（_same_root），则列入清退计划；dry_run 为真只返回计划，否则经 _forget_many 软删；items 为空时返回 count 0。
def prune_orphans(cg, *, kind: str, root: str, items, dry_run: bool = False,
                  reason: str = "") -> dict:
    """清退「同 root + 同 path，但已不在本次产出里」的**过期代**节点。

    为什么必须有：`node_id = sha1(相对path + "#" + heading_path)`，而
    `add_items` 只做**同 id 幂等 upsert**——文档标题结构一变，整篇 id 全量
    重算，旧代节点无人清退，与新代并存（同一文档召回两份，且旧代引用的区间
    已失效）。截断的索引由调用方负责不调用本函数（没扫完 ≠ 剩下的都过期）。

    范围**只限本次真正重切过的文件**（`items` 的 path）：增量索引跳过的未变
    文件不在 items 里，其节点不进判定——否则会把完好的节点整片误删。
    """
    nodes = (getattr(cg, "index", {}) or {}).get("nodes") or {}
    touched: dict = {}
    for it in items or []:
        rel = _norm_rel(it.get("path"))
        if rel:
            touched.setdefault(rel, set()).add(node_id_of(it, kind))
    base = {"scanned": len(nodes), "touched_files": len(touched),
            "dry_run": bool(dry_run)}
    if not touched:
        return {**base, "ok": True, "count": 0, "pruned": [],
                "skipped_protected": []}

    # ⚠ ref 只存在于**节点 frontmatter**里；`cg.index['nodes']` 是元数据快照
    # （path/layer/tags/…，见 mdcg._scan_nodes），**不含 ref**。因此必须
    # `cg.get(nid)` 取回节点再 ref_of —— 否则 ref_of 恒返回 ('', None)、
    # 整个对账静默失效（P27 §10 实测过这个坑）。标签预筛与 check_refs 同口径，
    # 免得为全库每条记忆都读一次盘。
    tag = "doc" if kind == "doc_ref" else "code"
    plan = []
    for nid, e in list(nodes.items()):
        if tag not in ((e or {}).get("tags") or []):
            continue
        try:
            node = cg.get(nid)
        except Exception:
            continue
        if not node:
            continue
        k, ref = ref_of(node)
        if k != kind or not isinstance(ref, dict):
            continue
        keep = touched.get(_norm_rel(ref.get("path")))
        if keep is None or nid in keep or not _same_root(ref.get("root"), root):
            continue
        plan.append(nid)

    why = reason or ("索引重建：本节点已不在同文档新代产出中（标题路径变更致 "
                     "node_id 重算），清退过期代以消除重复召回")
    if dry_run:
        return {**base, "ok": True, "count": len(plan), "pruned": sorted(plan)[:50],
                "skipped_protected": [], "reason": why}
    done, blocked = _forget_many(cg, plan, why)
    return {**base, "ok": True, "count": len(done), "pruned": done[:50],
            "skipped_protected": blocked[:20], "reason": why}


# 生效条件：cg 中带 'code'/'doc' 标签且 ref 带 root 的节点经 probe_ref 判为 'dangling' 时列入清退计划；only_roots 为空时另收集 cg.root 下取不到对应节点 .md 的幽灵条目经 _drop_ghosts 摘除；dry_run 为真只返回计划。
def prune_dangling(cg, *, only_roots=None, dry_run: bool = False,
                   max_nodes: int = MAX_CHECK, reason: str = "") -> dict:
    """清退**悬空**节点：ref 指向的源文件已删除，回读必然失败。

    `check_refs` 只报告不处置（其原话是「悬空需人工处置」），本函数就是那个
    出口——已删脚本、被搬走的文档留下的残留节点一次清掉，而不是逐条手工
    `forget`。判定与巡检共用 `probe_ref` 的唯一实现，口径不会打架。

    **可再生节点不列入**（计数 `regenerable_skipped` 透出）：判据两条取并——
    标签含 `regenerable`，**或** ref 带真源身份层（`doc_ref.src.file_hash`）。
    日志索引的转写落在系统临时目录、被清理后回读必然 dangling，而这类节点
    **可再生**（真源仍在，重跑落库即恢复）——把它们软删会让再生无从下手。
    第二条判据是必要的：标签会随 heal/rebuild 的重放面缺席（只重放 layer 与
    src）而消失，只认标签等于让这条保护在重建后静默失效。

    另清**幽灵条目**（ghosts）：索引有条目、节点文件却不存在。它们是历史
    「删除只摘内存索引、不落盘」的遗留——`cg.get` 取不回 → 悬空清退够不着它，
    而 `check_refs` 走 ledger 会一直报 → dangling 永不归零。判据只用唯一真源
    （节点 .md 不存在即脏索引），与「索引是派生物」的宣言一致；`only_roots`
    非空时跳过（幽灵条目无 ref，无法归因到某个源大域）。
    """
    nodes = (getattr(cg, "index", {}) or {}).get("nodes") or {}
    ghosts = []
    if not only_roots:
        for nid, e in list(nodes.items()):
            tags = (e or {}).get("tags") or []
            if not any(t in ("code", "doc") for t in tags):
                continue
            path = (e or {}).get("path") or ""
            if path and not os.path.exists(os.path.join(cg.root, path)):
                ghosts.append(nid)
    # 同 prune_orphans：ref 只在节点 frontmatter 里，索引条目里没有，
    # 必须 cg.get 取回节点再 ref_of（否则恒空、静默不删）。
    todo = []
    regenerable_skipped = []
    for nid, e in list(nodes.items()):
        tags = (e or {}).get("tags") or []
        if not any(t in ("code", "doc") for t in tags):
            continue
        if "regenerable" in tags:
            # 可再生节点（转写落 %TEMP%、被系统清理后回读必然 dangling）**不进清退
            # 计划**：软删它们与「可再生」的前提直接冲突——P2 的再生路径正是靠
            # 这些节点找回真源。计数透出，不静默。
            regenerable_skipped.append(nid)
            continue
        try:
            node = cg.get(nid)
        except Exception:
            continue
        if not node:
            continue
        _k, ref = ref_of(node)
        if not ref or not ref.get("root"):
            continue
        if isinstance(ref.get("src"), dict) and ref["src"].get("file_hash"):
            # 第二判据（**不依赖标签存活**）：ref 带真源身份层（`doc_ref.src`）即
            # 「真源仍在 + 有文件哈希」⇒ 转写可再生。标签可能被 heal/rebuild 的
            # 重放面丢掉（它只重放 layer 与 src，见 rebuild docstring），只认标签
            # 会让「可再生」这个安全属性在重建后静默消失。
            regenerable_skipped.append(nid)
            continue
        if only_roots and not any(_same_root(ref.get("root"), r) for r in only_roots):
            continue
        todo.append((nid, ref))
    truncated = len(todo) > max_nodes or len(ghosts) > max_nodes
    plan = []
    for nid, ref in todo[:max_nodes]:
        try:
            if probe_ref(ref).get("status") == "dangling":
                plan.append(nid)
        except Exception:                   # 探测失败不算悬空（宁可不删）
            continue

    why = reason or ("源文件已删除，索引节点悬空（回读必然失败），"
                     "清退以消除永不消失的 dangling")
    ghost_plan = sorted(ghosts)[:max_nodes]
    base = {"scanned": len(nodes), "candidates": len(plan),
            "ghosts": len(ghost_plan),
            "dry_run": bool(dry_run), "truncated": truncated,
            "max_nodes": max_nodes,
            # 被排除的可再生节点数（原本会因转写被清理而列入 dangling）——不静默
            "regenerable_skipped": len(regenerable_skipped)}
    if dry_run:
        return {**base, "ok": True, "count": len(plan), "pruned": sorted(plan)[:50],
                "ghost_pruned": ghost_plan[:50],
                "skipped_protected": [], "reason": why}
    done, blocked = _forget_many(cg, plan, why)
    dropped = _drop_ghosts(cg, ghost_plan)
    # #463：受保护而跳过摘除的幽灵并入**同一** skipped_protected 口径（不新增返回形状）。
    blocked = list(blocked) + [x for x in _LAST_SKIPPED if x not in blocked]
    return {**base, "ok": True, "count": len(done), "pruned": done[:50],
            "ghost_pruned": dropped[:50],
            "skipped_protected": blocked[:20],
            "regenerable_skipped_ids": sorted(regenerable_skipped)[:20],
            "reason": why}




# ============ issue #770：存量嵌套根重复（检测 + 清退） ============


def _is_under(child: str, parent: str) -> bool:
    """child 是否在 parent 之下（路径感知，不是字符串前缀）。"""
    # 使用目录实际身份：Windows 上同一卷也可按目录启用大小写敏感。
    ancestor = os.path.dirname(child)
    while ancestor != child:
        try:
            if os.path.samefile(ancestor, parent):
                return True
        except OSError:
            return False
        child, ancestor = ancestor, os.path.dirname(ancestor)
    return False


# 生效条件：cg 传入；只读遍历 code/doc 节点的 ref，按 (kind, realpath(join(root, path))) 分组找「内层 root ⊂ 外层 root」的双写
def _nested_dup_scan(cg, max_nodes: int = MAX_CHECK):
    """扫描存量嵌套根重复。返回 (plan, stats)。

    issue #770：`#769` 只防**新增**（入口按 realpath 拒绝互相嵌套），存量已双写的
    `doc_*` / `code_*` 仍在库里 —— 检索会重复返回同一份内容。

    判据（三条同时成立才进 plan）：
      ① 同 kind（code_ref 与 doc_ref 后缀面不相交，是两种域，不能互判）；
      ② 两个节点的 ref 指向**同一 realpath 文件**（相对 path 必须相对各自 `ref["root"]`
         解析，绝不相对进程 CWD——否则不同目录同名文件如 `README.md` 与 `docs/README.md`
         会碰撞误删，而真嵌套重复 `docs/guide.md` 与 `guide.md` 反而漏判）；
      ③ 两节点的 root 互相嵌套（一内一外）⇒ 判**内层那套**为重复（外层已覆盖同一物理文件）。

    不改变 node_id 键（#352-E：改键会动存量 id 稳定性）；不碰多源根合法多域。
    """
    nodes = (getattr(cg, "index", {}) or {}).get("nodes") or {}
    scanned = 0
    truncated = False
    by_kind = {}
    for nid in list(nodes):
        e = nodes.get(nid) or {}
        tags = e.get("tags") or []
        if not any(t in ("code", "doc") for t in tags):
            continue
        if scanned >= max_nodes:
            truncated = True
            break
        scanned += 1
        try:
            node = cg.get(nid)
        except Exception:
            continue
        if not node:
            continue
        kind, ref = ref_of(node)
        if not ref or not ref.get("root") or not ref.get("path"):
            continue
        raw_root = ref["root"]
        raw_path = ref["path"]
        if not isinstance(raw_root, str) or not isinstance(raw_path, str):
            continue
        is_abs = os.path.isabs(raw_path)
        if not is_abs and (os.path.splitdrive(raw_path)[0]
                           or raw_path.startswith(("/", "\\"))):
            continue
        try:
            root_rp = os.path.realpath(raw_root)
            joined = raw_path if is_abs else os.path.join(root_rp, raw_path)
            rp = os.path.realpath(joined)
        except Exception:
            continue
        if not _is_under(rp, root_rp):
            continue
        try:
            parent_stat = os.stat(os.path.dirname(rp))
            file_stat = os.stat(rp)
            root_stat = os.stat(root_rp)
        except OSError:
            continue
        # realpath 保留目录项语义；不同目录中的硬链接也可以各自拥有引用。
        rp_key = (parent_stat.st_dev, parent_stat.st_ino, os.path.basename(rp),
                  file_stat.st_dev, file_stat.st_ino)
        root_key = (root_stat.st_dev, root_stat.st_ino)
        if not file_stat.st_ino or not root_stat.st_ino:
            continue
        by_kind.setdefault(kind or "", {}).setdefault(rp_key, []).append(
            {"node_id": nid, "root": root_rp, "root_key": root_key, "path": rp})
    plan = []
    groups = 0
    for kind, per_file in by_kind.items():
        for _rp_key, entries in per_file.items():
            roots = {e["root_key"] for e in entries}
            if len(roots) < 2:
                continue
            inner = []
            for e in entries:
                outer_has = any(
                    o["root_key"] != e["root_key"] and _is_under(e["root"], o["root"])
                    for o in entries)
                if outer_has:
                    inner.append(e)
            if inner:
                groups += 1
                for e in inner:
                    plan.append({"node_id": e["node_id"], "kind": kind,
                                 "root": e["root"], "path": e["path"],
                                 "reason": "内层根与外层根指向同一物理文件（#770）"})
    return plan, {"scanned": scanned, "truncated": truncated, "groups": groups,
                  "files": len(by_kind.get("code_ref", {})) + len(by_kind.get("doc_ref", {}))}


# 生效条件：cg 传入；dry_run=true 只列清单，apply 才删；只删内层根那套且外层已有同 realpath 节点
def prune_nested(cg, *, dry_run: bool = True, max_nodes: int = MAX_CHECK,
                 display: int = 50, reason: str = "") -> dict:
    """清退存量嵌套根重复（issue #770）。

    **同一次遍历出清单**：dry-run 与 apply 的 plan 由同一次 `_nested_dup_scan` 产出，
    所以两者清单逐字节一致（判据要求）。

    安全：只删**内层 root** 那套，且外层 root 已有同 realpath 文件的节点（删完不丢内容）；
    删除走既有 `_forget_many`（软删 + 审计 + 保护闸；importance≥0.7 需 override）。
    """
    plan, stats = _nested_dup_scan(cg, max_nodes=max_nodes)
    plan = sorted(plan, key=lambda r: r["node_id"])[:max_nodes]
    why = reason or ("存量嵌套根重复：内层根与外层根索引了同一物理文件（#770），"
                     "外层已有同文件节点，清退内层这套以消除检索重复")
    base = {"ok": True, "found": len(plan), "dry_run": bool(dry_run),
            "scanned": stats["scanned"], "truncated": stats["truncated"],
            "groups": stats["groups"], "max_nodes": max_nodes}
    if dry_run:
        return {**base, "deleted": 0, "skipped_protected": [],
                "plan": plan[:display], "reason": why}
    done, blocked = _forget_many(cg, [r["node_id"] for r in plan], why)
    return {**base, "deleted": len(done), "skipped_protected": blocked[:20],
            "plan": plan[:display], "deleted_ids": sorted(done)[:display],
            "reason": why}

# 生效条件：cg 节点按 ref['root'] 与 kind 分组后逐组以 index_dir(incremental=False, ledger=ledger) 重切、再以 add_items(layer_of=原 layer) 重建，返回 {'ok','roots','groups','indexed','errors','truncated','roots_missing','rebuilt'}；root 已不是目录的组不调 index_dir（记 roots_missing 并置 ok=False）；本次 0 文件（stats.empty_scan）或 files 为 0 的组同样置 ok=False 并记错误；only_roots 非 None 时只处理其中列出的 root。
def rebuild(cg, *, ledger: "Ledger" = None, only_roots=None, max_files: int = 500,
            max_items: int = 2000) -> dict:
    """按 ref 记录的 root 重建索引（sustain.heal 的修复动作）。

    只重跑出了问题的 root（`only_roots`），逐节点**保留原 layer**；
    doc 密级用默认策略重算（默认只可能更严，不会放松）。
    `src_of` 逐条从**既有节点的 doc_ref** 取回 `src`（与 `layer_of` 同构）：
    否则重切转写 root 时 `doc_ref.src` 会静默消失＝真源身份层丢失。

    **悬空 root 不重建（H1b）**：root 已不是目录的组**不调 `index_dir`**——重切只会
    扫到 0 个文件，而 `index_dir` 的 prune / reconcile 会把该域水位剪空（实测：
    见 `index_dir` 的零信息纪律；这是「水位被写成空」的唯一入口，op 面在
    `mcp_server` 侧已先按 isdir 拒）。该组记入 `roots_missing` 并置 `ok=False`
    ——没修好就说没修好，悬空仍需人工处置（`op=ref action=prune`）。

    **逐组如实回报（H2）**：`rebuilt` 逐组记 (root/kind/files/indexed/empty_scan/
    truncated)；空扫组（`stats.empty_scan` 或 0 文件）置 `ok=False` 并 append 一条
    errors。截断仍逐组传播到 `out["truncated"]`，异常路径仍置 `ok=False`。

    **如实边界**：本函数只重放 `layer` 与 `src`，**不重放 `extra_of` 派生面**
    （附加 tags / 附加 frontmatter 键）。日志索引节点（`dsh-log/logsrc/
    regenerable` + `session/workspace/dsh_session_uuid`）因此不能靠 heal 重建，
    要走专用入口 `scripts/_mdcg_reindex_dshlogs.py --repair 1`——该边界写在
    返回值的 `note` 里，不静默。
    """
    nodes = (getattr(cg, "index", {}) or {}).get("nodes") or {}
    groups = {}
    for nid in list(nodes):
        try:
            node = cg.get(nid)
        except Exception:
            continue
        kind, ref = ref_of(node)
        if not ref or not ref.get("root"):
            continue
        r = ref["root"]
        if only_roots is not None and r not in only_roots:
            continue
        groups.setdefault((r, kind), 0)
        groups[(r, kind)] += 1

    out = {"ok": True, "roots": sorted({r for r, _ in groups}),
           "groups": len(groups), "indexed": 0, "errors": [], "truncated": False,
           "roots_missing": [], "rebuilt": []}
    for (root, kind) in sorted(groups):
        if not os.path.isdir(root):
            # H1b：悬空域（源大域已搬走/删除）**不进 index_dir**——它对不上任何文件，
            # 而 index_dir 会把该域水位剪空（[C2] 实测）。这里如实记、置 ok=False。
            out["roots_missing"].append(root)
            out["ok"] = False
            out["errors"].append(
                f"{root} [{kind}]：root 已不是目录，未重建（悬空需人工处置）")
            continue
        try:
            items, errors, stats = index_dir(
                root, kind=kind, max_files=max_files, max_items=max_items,
                incremental=False, ledger=ledger)
            empty = stats.get("empty_scan")
            if empty is None:                         # 无 ledger 时退一步：0 文件即空扫
                empty = not stats.get("files")
            out["rebuilt"].append({
                "root": root, "kind": kind, "files": stats.get("files"),
                "indexed": len(items), "empty_scan": bool(empty),
                "truncated": bool(stats.get("truncated"))})
            if empty:
                # H2：这一组什么都没扫到 ⇒ 没修好，不许报成修好。
                out["ok"] = False
                out["errors"].append(
                    f"{root} [{kind}]：本次 0 个文件被扫到（empty_scan），"
                    f"该域水位未对账、索引未重建")
            kept_src = []                             # 本次真的取回 src 的节点

            def _src_of(it, _cg=cg, _kind=kind, _hit=kept_src):   # noqa: E306
                nid = node_id_of(it, _kind)
                try:
                    node = _cg.get(nid)
                except Exception:
                    return None
                if not node:
                    return None
                _k, ref = ref_of(node)
                s = (ref or {}).get("src") or None
                if s:
                    _hit.append(nid)
                return s

            ids, _sens = add_items(
                cg, items, kind=kind, root=root,
                layer_of=lambda nid: (nodes.get(nid) or {}).get("layer"),
                src_of=_src_of)
            out["indexed"] += len(ids)
            if kept_src:
                # extra_of 派生面不重放（见 docstring）：命中 src 承载节点即如实提示
                out["note"] = ("只重放 layer 与 doc_ref.src（%d 个）——extra_of "
                               "派生面（附加 tags/frontmatter 键）不由 heal 重建；"
                               "日志索引节点请走 scripts/_mdcg_reindex_dshlogs.py"
                               " --repair 1" % len(kept_src))
            out["errors"].extend(errors)
            out["truncated"] = out["truncated"] or bool(stats.get("truncated"))
        except Exception as exc:                      # 自愈不抛
            out["ok"] = False
            out["errors"].append(f"{root} [{kind}]：{exc}")
    if ledger is not None:
        ledger.save()
    return out
