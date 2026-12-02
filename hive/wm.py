# -*- coding: utf-8 -*-
"""蜂巢工作记忆 · 任务产物版本化 v0.1（git 载体）

设计定稿与共同记忆面：docs/hive/蜂巢工作记忆_项目计划.md（三决策点、对接边界、运行手册）。

三级闸（写入 → 提交 → 合并，回退免费）：
  snapshot  commit 凭证 = result.json 终态 ok:true（第 5 条「未验证不写入」的任务级落码）
            ＋矛盾态闸（R02 批次58）：status.state=error 终态与 ok=true 并存即拒
            （late_result_after_error——serve 中断误标后孤儿执行器补写产物，
            人工裁决前不入库）
  merge     主代理显式执行（两阶段审查机械化）；冲突诚实报错不自动解决
  revert    任意提交点免费回退（生成反向提交，历史不丢）

位置约束（设计裁决）：git 操作面只在主代理侧（本文件）；worker/执行器/rust
零 git 依赖——执行器保持「读 spec.json 写 result.json」无状态契约，rust 保持纯 std（D-005）。
snapshot/merge 是主代理串行操作面（非 worker 并发面）：合并权归主代理，
worker 的写权限被结构性限制在自己的 job 目录内（位置效应落码）。

用法（输出统一单行 JSON，对齐 hive CLI 风格）：
    python hive/wm.py init     [--wm DIR]
    python hive/wm.py snapshot --job JOB_DIR --wm DIR [--artifacts A1,A2] [--branch B]
    python hive/wm.py progress [--job JOB_DIR] [--wm DIR --job-id ID] [--limit N]
    python hive/wm.py merge    --branch B --wm DIR
    python hive/wm.py log      --wm DIR [--branch B] [--limit N]
    python hive/wm.py revert   --commit SHA --wm DIR
    python hive/wm.py status   --wm DIR

分支命名：task/<job_id>（默认取 result.json 的 job_id 字段，缺失用目录名）。
提交物白名单：spec.json + result.json（必须）+ progress.jsonl + log.txt（可选）
              + --artifacts（可选）。
内容推送 GitHub 前须过第 14 条双清单；默认只存本地 / 推私有仓。

进展面（v0.4 §5.3 满上下文换人续跑，2026-09-16）：
  worker（exec.py）在自己 job 目录追加 progress.jsonl（start/tool/final/handoff/
  error 五类条目）——worker 零 git 依赖，进展只写自家目录。主代理两处消费：
  ① snapshot 时按白名单纳入（本条），② progress 子命令读回以组装续跑提示词。
  达预算交回（result.need_continue=true）时，progress 子命令聚合透出 handoff 卡；
  是否续跑由主代理裁决，wm 不自动续跑（与 exec.py 同契约）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager

if not __package__:  # python hive/wm.py
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from md_cg.fsutil import FileLock

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2

#: 进展卡文件名（与 hive/exec.py PROGRESS_FILE 同源契约，改一处须同步另一处）
PROGRESS_FILE = "progress.jsonl"

WM_DEFAULT = os.environ.get("HIVE_WM_DIR")
if not WM_DEFAULT:
    WM_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wm-repo")


class WmError(Exception):
    """git 操作失败（带 stderr 摘要）。"""


@contextmanager
def _repository_lock(wm, *, initialize=False):
    gitdir = os.path.join(os.path.realpath(wm), ".git")
    if os.path.isfile(gitdir):
        gitdir = _git_ok(wm, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    if not initialize and not os.path.isdir(gitdir):
        raise WmError("工作记忆仓尚未初始化")
    lock = FileLock(os.path.join(gitdir, "hive-wm"), timeout=60, strict=True)
    try:
        with lock:
            yield
    except TimeoutError as exc:
        raise WmError("等待工作记忆仓写锁超时") from exc


# 生效条件：wm 与 args 传入时以 ["git", "-C", wm, *args] 调用 subprocess.run（capture_output=True、text=True、encoding="utf-8"、errors="replace"、shell=False、env=dict(os.environ, PYTHONUTF8="1")）并返回该 CompletedProcess，non-zero 与 stderr 不在本符号判定。
def _git(wm: str, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONUTF8="1")
    return subprocess.run(
        ["git", "-C", wm, *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, shell=False,
    )


# 生效条件：wm 与 args 传入时转交 _git(wm, *args)，其 returncode != 0 时抛 WmError（消息取 r.stderr 为真值、为空串则回落 r.stdout，strip 后截 300 字符），returncode == 0 时返回 r.stdout。
def _git_ok(wm: str, *args: str) -> str:
    r = _git(wm, *args)
    if r.returncode != 0:
        raise WmError(f"git {' '.join(args[:2])} 失败: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout


# 生效条件：path 能按 encoding="utf-8" 打开时返回 json.load(f) 的结果；path 打不开或内容非合法 JSON 时由 open/json.load 抛出，本符号不捕获、不校验。
def _read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


_RESERVED_WIN_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
_JOB_ID_BAD_CHARS = set('/\\:*?"<>|~^@{}[]')
_GIT_REF_BAD_CHARS = set('\\:*?"<>|~^@{}[]')
_GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{4,64}$")
_GIT_HEAD_EXPR_RE = re.compile(r"^HEAD(?:(?:~[0-9]*|\^[0-9]*))*$")


def _is_reserved_win_name(seg: str) -> bool:
    base = seg.split(".", 1)[0].upper()
    return base in _RESERVED_WIN_NAMES


def _has_invisible_or_control(s: str) -> bool:
    for c in s:
        u = ord(c)
        if u <= 0x1F or 0x7F <= u <= 0x9F:
            return True
        if 0x200B <= u <= 0x200F or 0x202A <= u <= 0x202E or 0x2066 <= u <= 0x2069 or u == 0xFEFF:
            return True
    return False


# 生效条件：job_id 为非空字符串、无首尾/内部空白、不以 `-` 开头、不以 `.` 结尾、不为 `.`/`..`、不含 `..` 且按 `_` 分段无 `.`/`..`、不含路径/驱动器/控制/不可见/通配符（含 `:` `/` `\`）、不命中 Windows 保留设备名时返回 None；否则返回以「非法 job_id」开头的错误文案。
def _validate_job_id(job_id) -> str | None:
    if not isinstance(job_id, str) or not job_id:
        return f"非法 job_id {job_id!r}：须为非空单一路径段"
    if len(job_id) > 200:
        return f"非法 job_id {job_id!r}：长度超限（>200）"
    if job_id.strip() != job_id or any(c.isspace() for c in job_id):
        return f"非法 job_id {job_id!r}：不得含空白字符"
    if job_id.startswith("-"):
        return f"非法 job_id {job_id!r}：不得以 `-` 开头（防 git 选项注入）"
    if job_id in (".", "..") or job_id.startswith(".") or job_id.endswith(".") or ".." in job_id:
        return (f"非法 job_id {job_id!r}：须为单一路径段（含 . / .. 或首尾点即拒，"
                f"防穿越删库/越权读）")
    if any(seg in (".", "..") for seg in job_id.split("_")):
        return f"非法 job_id {job_id!r}：不得含相对路径段（`.` / `..`）"
    if _has_invisible_or_control(job_id) or any(c in _JOB_ID_BAD_CHARS for c in job_id):
        return (f"非法 job_id {job_id!r}：须为单一路径段（含 / \\ : 控制或保留字符即拒，"
                f"防驱动器相对路径穿越与选项注入）")
    if os.path.splitdrive(job_id)[0]:
        return f"非法 job_id {job_id!r}：不得含驱动器前缀（防 Windows 盘符相对路径穿越）"
    if _is_reserved_win_name(job_id) or any(_is_reserved_win_name(seg) for seg in job_id.split("_")):
        return f"非法 job_id {job_id!r}：命中 Windows 保留设备名"
    return None


# 生效条件：先过 _validate_job_id(job_id)，再解析 realpath(wm/jobs/<job_id>) 并经 os.path.commonpath 断言其严格留在 realpath(wm/jobs) 之下；通过返回 (dest, None)，否则返回 (None, err)。
def _resolve_under_jobs(wm: str, job_id: str) -> tuple[str | None, str | None]:
    err = _validate_job_id(job_id)
    if err is not None:
        return None, err
    jobs_root = os.path.join(os.path.realpath(wm), "jobs")
    direct = os.path.join(jobs_root, job_id)
    dest = os.path.realpath(direct)
    if os.path.normcase(dest) != os.path.normcase(direct):
        return None, '非法 job_id：任务目录不能通过链接指向另一目录'
    try:
        inside = (dest != jobs_root
                  and os.path.commonpath([os.path.normcase(dest),
                                          os.path.normcase(jobs_root)])
                  == os.path.normcase(jobs_root))
    except ValueError:
        inside = False
    if not inside:
        return None, (f"非法 job_id {job_id!r}：解析路径越出 wm/jobs 根目录"
                      f"（防穿越删库/越权读）")
    return dest, None


# 生效条件：ref 为非空合法 git 分支/引用名（不以 `-` 开头、无空白/控制字符、不含 `..` / `@{` / `//` / 反斜杠与 git 元字符、段级不以 `.` 起止且不以 `.lock` 结尾）时返回 None，否则返回错误文案。
def _validate_git_ref(ref, label: str = "branch") -> str | None:
    if not isinstance(ref, str) or not ref:
        return f"非法 {label} {ref!r}：须为非空 git 引用名"
    if len(ref) > 256:
        return f"非法 {label} {ref!r}：长度超限"
    if ref.startswith("-"):
        return f"非法 {label} {ref!r}：不得以 `-` 开头（防 git 选项注入）"
    if any(c.isspace() for c in ref) or _has_invisible_or_control(ref):
        return f"非法 {label} {ref!r}：不得含空白或控制字符"
    if ".." in ref or "@{" in ref or "//" in ref or ref.startswith("/") or ref.endswith("/"):
        return f"非法 {label} {ref!r}：含非法 git 引用语法"
    if any(c in _GIT_REF_BAD_CHARS for c in ref):
        return f"非法 {label} {ref!r}：含非法 git 元字符"
    for seg in ref.split("/"):
        if not seg or seg in (".", "..") or seg.startswith(".") or seg.endswith(".") or seg.endswith(".lock"):
            return f"非法 {label} {ref!r}：引用路径段非法"
    return None


# 生效条件：sha 为合法十六进制提交哈希（4-64 位）、HEAD[~N][^N] 或通过 _validate_git_ref 的引用名（均拒 `-` 开头与 `..` 范围）时返回 None，否则返回错误文案。
def _validate_git_commit(sha) -> str | None:
    if not isinstance(sha, str) or not sha:
        return f"非法 commit {sha!r}：须为非空提交哈希或引用"
    if sha.startswith("-"):
        return f"非法 commit {sha!r}：不得以 `-` 开头（防 git 选项注入）"
    if _GIT_SHA_RE.fullmatch(sha) or _GIT_HEAD_EXPR_RE.fullmatch(sha):
        return None
    return _validate_git_ref(sha, label="commit")


# ---------------------------------------------------------------- 三级闸命令

# 生效条件：wm 下 .git 为目录时直接返回 {"ok": True, "wm": wm, "note": "已是 git 仓（幂等）"}；否则 os.makedirs(wm, exist_ok=True) 后依次 git init -b main、config user.name/ user.email/core.quotepath、写 README.md、add README.md、commit，返回 {"ok": True, "wm": wm, "branch": "main"}。
def cmd_init(wm: str) -> dict:
    """建工作记忆仓（幂等）；本地配置不依赖全局 git 身份。"""
    with _repository_lock(wm, initialize=True):
        return _init_locked(wm)


def _init_locked(wm):
    if _git(wm, "rev-parse", "--verify", "HEAD").returncode == 0 and (
            os.path.isfile(os.path.join(wm, ".git", "HEAD")) or os.path.isfile(os.path.join(wm, ".git"))):
        return {"ok": True, "wm": wm, "note": "已是 git 仓（幂等）"}
    _git_ok(wm, "init", "-b", "main")
    _git_ok(wm, "config", "user.name", "hive-wm")
    _git_ok(wm, "config", "user.email", "wm@hive.local")
    _git_ok(wm, "config", "core.quotepath", "false")  # 中文文件名可读
    with open(os.path.join(wm, "README.md"), "w", encoding="utf-8") as f:
        f.write(
            "# 蜂巢工作记忆\n\n"
            "任务产物版本化仓（三级闸：snapshot→merge→revert）。\n"
            "内容推送 GitHub 前须过第 14 条双清单；默认只存本地/推私有仓。\n"
            "设计定稿：docs/hive/蜂巢工作记忆_项目计划.md\n"
        )
    _git_ok(wm, "add", "README.md")
    _git_ok(wm, "commit", "-m", "init 工作记忆仓")
    return {"ok": True, "wm": wm, "branch": "main"}


# 生效条件：job 下 result.json 非 os.path.isfile 时先返回凭证不足错误，result.json 可读但 result.get("ok") is not True 时返回带 verdict（str(result.get("error",""))[:200]）的错误，job 下 status.json 存在但解析失败时返回 conflict=status_unreadable 的记账面不可读错误（fail-closed，事故信号不静默）、其 state=error 时返回 conflict=late_result_after_error 的矛盾态拒绝（R02：error 终态与 ok=true 并存，人工裁决前不放行），status.json 缺失按旧口径仅凭 ok 门放行（旧格式/手工目录零回归），job 下 spec.json 非 os.path.isfile 时返回规格缺失错误；通过后 job_id 取 str(result.get("job_id") or os.path.basename(job))（result.job_id 为 None/空串时回落 basename(job)），job_id 含 / \ 或为 . .. 时返回非法 job_id 错误（路径段校验，防穿越删库），branch 为真值时用 branch、假值时回落 f"task/{job_id}"，artifacts 为真值时先按逗号切分（strip 后非空段）、相对名拼 job 做存在性预检，任一源非 os.path.isfile 即在任何 staging 写入前返回 artifacts 缺失错误（v10 N83：不拷半份）；随后 rmtree/makedirs(wm/jobs/<job_id>) 并拷 spec.json、result.json、log.txt 与 PROGRESS_FILE（两者各自 os.path.isfile 为真才拷、PROGRESS_FILE 缺失即 has_progress=False 不报错）、拷 artifacts/ 并收集 basename；然后 checkout -B branch、add jobs、commit（model 取 result.get("model") 为假值回落 "?"，duration_s 为真值才附）、rev-parse --short HEAD 四步包于内层 try/finally——finally 无条件 checkout main（v2 N10：提交链任一步抛 WmError 也不残留 HEAD 于 task 分支），checkout main 失败时若 try 内有正传播异常则抛消息合并且 from 原异常的 WmError、无则直接抛 WmError（均含 HEAD 可能残留提示）；staging 拷贝起至提交链整体包于外层 try/except——任一步异常先 rmtree 清理已拷入的 wm/jobs/<job_id>/（不留绕闸残留）再原样重抛；全部成功返回 ok True 与 job_id/branch/commit/artifacts/progress/message。

# 生效条件：status 为已解析的 status.json 字典时——state 属 (error, timeout, killed) 返回
# conflict=late_result_after_error 的矛盾态拒绝；state != "done" 返回 conflict=not_terminal_done
# 的未完成拒绝；state == "done" 返回 None（放行）。本函数不读盘，status.json **缺失**面不在
# 本判据内（缺失仍由调用点按旧口径只凭 result.ok 门放行）。
def _credential_state_gate(status):
    """issue #156②：凭证闸的记账面**终态**校验（唯一成功终态 = state="done"）。

    病象：原闸只拒 error/timeout/killed —— status.json 存在且 state 为
    pending/running/claimed（worker 未收口）或 needs_review（P11 锚不可信的
    终态失败，hive/orch.py TERMINAL_STATES 的失败分支）时一律放行，未完成 /
    未采信产物入库（实测 pending/running 提交成功）。文档自述「result.ok=true
    才许提交」缺的正是「记账面说它完成了」这一半，本函数补齐。
    不适用范围：status.json 缺失（旧格式/手工目录）仍按旧口径放行——由调用点
    保持（v10 零回归），不在本函数判据面内。
    """
    state = str(status.get("state") or "")
    if state in ("error", "timeout", "killed"):
        return {
            "ok": False,
            "conflict": "late_result_after_error",
            "error": "矛盾态拒绝: status.state=error 终态与 result.ok=true 并存"
                     "（late_result_after_error——serve 中断误标后孤儿执行器"
                     "补写产物），人工核实产物有效并改写记账终态后方可快照",
            "verdict": str(status.get("error", ""))[:200],
        }
    if state != "done":
        return {
            "ok": False,
            "conflict": "not_terminal_done",
            "error": ("任务未完成拒绝: status.state=%r —— 凭证闸只认 state=done 的"
                      "成功终态（pending/claimed/running = worker 未收口，"
                      "needs_review = 锚不可信）；记账面未说「完成了」前产物"
                      "不得入库") % (state,),
            "verdict": str(status.get("error", ""))[:200],
        }
    return None


def cmd_snapshot(job: str, wm: str, artifacts: str | None = None,
                 branch: str | None = None) -> dict:
    """凭证通过后，在仓库写锁内提交任务分支并还原 main。"""
    with _repository_lock(wm):
        return _snapshot_locked(job, wm, artifacts, branch)


def _snapshot_locked(job, wm, artifacts, branch):
    job = os.path.abspath(job)
    result_path = os.path.join(job, "result.json")
    spec_path = os.path.join(job, "spec.json")
    if not os.path.isfile(result_path):
        return {"ok": False, "error": f"凭证不足: {result_path} 不存在（任务未完成不许提交）"}
    result = _read_json(result_path)
    if result.get("ok") is not True:
        return {
            "ok": False,
            "error": f"凭证不足: result.ok={result.get('ok')!r}（第 5 条：未验证不写入）",
            "verdict": str(result.get("error", ""))[:200],
        }
    # 矛盾态闸（R02，批次58）：serve 被硬杀 → recover_orphans 按无产物标 error
    # 终态（scheduler.rs，此后 match _ => {} 永不回看）→ 孤儿执行器补写
    # ok=true 产物——记账面已判负、产物面自报成功，观测面（hive poll）以
    # conflict=late_result_after_error 置位；凭证闸消费同一事实拒放行：
    # 矛盾未人工裁决前，失败任务的产物不得借 ok 皮入库（第 5 条同源）。
    status_path = os.path.join(job, "status.json")
    if os.path.isfile(status_path):
        try:
            status = _read_json(status_path)
        except (OSError, ValueError) as e:
            return {"ok": False, "conflict": "status_unreadable",
                    "error": f"记账面不可读: status.json 解析失败（{e}）——"
                             f"事故信号不静默，须人工裁决后方可快照"}
        # issue #156⑤：**失败类终态闸**——error / timeout / killed 任一终态与
        # result.ok=true 并存即矛盾（serve 中断/被杀后孤儿执行器补写产物），人工
        # 裁决前不放行。done 是正常成功终态，**不**入闸（否则正常快照全被拒）。
        # issue #156②：记账面**终态闸**——判据抽入 _credential_state_gate（守卫可
        # 定点变异：替换该函数即回退到「只拒 error/timeout/killed」的旧形态）。
        _gate = _credential_state_gate(status)
        if _gate is not None:
            return _gate
    if not os.path.isfile(spec_path):
        return {"ok": False, "error": f"{spec_path} 不存在（任务规格缺失，不可复现）"}

    job_id = os.path.basename(os.path.normpath(job))
    reported_id = result.get('job_id')
    if reported_id is not None:
        invalid = _validate_job_id(reported_id)
        if invalid is not None:
            return {'ok': False, 'error': invalid}
        if reported_id != job_id:
            return {'ok': False, 'error': '非法 job_id：结果任务标识与输入任务目录不符'}
    dest, jid_err = _resolve_under_jobs(wm, job_id)
    if jid_err is not None:
        return {"ok": False, "error": jid_err}
    branch = branch or f"task/{job_id}"
    if isinstance(branch, str) and branch.casefold() == "main":
        return {"ok": False, "error": "任务快照须使用独立分支"}
    br_err = _validate_git_ref(branch, label="branch")
    if br_err is not None:
        return {"ok": False, "error": br_err}

    # artifacts 存在性预检（v10 N83 止血，2026-09-25）：校验先于任何 staging
    # 写入。旧序（拷 spec/result/log 后才校验）在 artifacts 缺失早退时把
    # jobs/<job_id>/ 残留留在工作区——后续任一正常快照的 `git add jobs`
    # 全量扫入残留并随其 merge 进 main：失败任务产物绕过自己的凭证闸/
    # 专属分支/三级闸合并审查直达 main（确定性触发，无需攻击者）。
    art_srcs: list[str] = []
    if artifacts:
        for a in [x.strip() for x in artifacts.split(",") if x.strip()]:
            src = a if os.path.isabs(a) else os.path.join(job, a)
            if not os.path.isfile(src):
                return {"ok": False, "error": f"artifacts 缺失: {src}"}
            art_srcs.append(src)

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        os.mkdir(dest)
    except FileExistsError:
        if _git(wm, "cat-file", "-e", f"HEAD:jobs/{job_id}").returncode == 0:
            raise WmError(f"任务 {job_id} 的快照已经提交：nothing to commit")
        return {'ok': False, 'error': '目标任务目录已存在，本次未改动'}
    created = os.lstat(dest)
    try:
        shutil.copy2(spec_path, os.path.join(dest, "spec.json"))
        shutil.copy2(result_path, os.path.join(dest, "result.json"))
        log_path = os.path.join(job, "log.txt")
        if os.path.isfile(log_path):
            shutil.copy2(log_path, os.path.join(dest, "log.txt"))
        # 进展卡（v0.4 §5.3）：worker 写的交接面随快照入库，续跑/复盘才有据可依。
        # 可选件——短任务（无工具轮次）不产生 progress，缺省不报错。
        prog_path = os.path.join(job, PROGRESS_FILE)
        has_progress = os.path.isfile(prog_path)
        if has_progress:
            shutil.copy2(prog_path, os.path.join(dest, PROGRESS_FILE))
        art_names: list[str] = []
        if art_srcs:
            os.makedirs(os.path.join(dest, "artifacts"), exist_ok=True)
            for src in art_srcs:
                name = os.path.basename(src)
                shutil.copy2(src, os.path.join(dest, "artifacts", name))
                art_names.append(name)

        # 提交链（v2 N10，2026-09-25）：任一步失败（典型：重复快照已合并任务 →
        # nothing to commit 退出码 1 → _git_ok 抛 WmError）也必须在 finally 里把
        # HEAD 还原到 main——否则 HEAD 永久残留在 task/<job_id>，后续 snapshot 的
        # checkout -B 会以残留分支为祖先，合并新任务即把旧任务产物静默带进 main
        # （绕过旧任务分支自己的三级闸合并审查）。还原失败同样不吞：合并留痕
        # 抛 WmError（正传播中的原异常经 from 链保留、消息并入）。
        head = ""
        base = _git_ok(wm, "rev-parse", "--verify", "refs/heads/main").strip()
        _git_ok(wm, "branch", branch, base)
        try:
            _git_ok(wm, "checkout", branch, "--")
            _git_ok(wm, "add", "--", f"jobs/{job_id}")
            model = result.get("model") or "?"
            dur = result.get("duration_s")
            msg = f"task {job_id} verdict=ok model={model}" + (f" duration_s={dur}" if dur else "")
            if _git_ok(wm, "symbolic-ref", "HEAD").strip() != f"refs/heads/{branch}":
                raise WmError("提交前当前分支已改变")
            _git_ok(wm, "commit", "--only", "-m", msg, "--", f"jobs/{job_id}")
            head = _git_ok(wm, "rev-parse", "--short", "HEAD").strip()
        finally:
            r = _git(wm, "checkout", "main")
            if r.returncode != 0:
                detail = (r.stderr or r.stdout).strip()[:200]
                prev = sys.exc_info()[1]
                if prev is not None:
                    raise WmError(f"{prev}；且快照后还原 main 失败（HEAD 可能残留于"
                                  f" {branch}）: {detail}") from prev
                raise WmError(f"快照后还原 main 失败（HEAD 可能残留于 {branch}）: {detail}")
            if not head:
                # 只删除本次新建且仍指向起点的分支，允许失败后安全重试。
                _git_ok(wm, "update-ref", "-d", f"refs/heads/{branch}", base)
    except Exception:
        # 失败清理（v10 N83）：本次快照未走完（拷贝 OSError / 提交链 WmError），
        # 已拷入的 staging 撤销——不留任何绕闸残留（后续 `git add jobs`
        # 扫不到），分支历史与 main 均不受本次失败影响。
        try:
            if os.path.samestat(created, os.lstat(dest)) and not os.path.islink(dest):
                shutil.rmtree(dest, ignore_errors=True)
        except OSError:
            pass
        raise
    return {"ok": True, "job_id": job_id, "branch": branch, "commit": head,
            "artifacts": art_names, "progress": has_progress, "message": msg}


# ---------------------------------------------------------------- 进展面读取

# 生效条件：lines 逐行 strip，空行跳过且不计 total，非空行 total+1 并尝试 json.loads，抛 json.JSONDecodeError 的行不入 entries，**合法 JSON 但非映射（list/str/null/数字）的行同样不入 entries**（issue #399：坏行口径同款，防消费点 .get 抛穿）；返回 entries 在 limit > 0 时取 entries[-limit:]，limit <= 0（含 0）时返回全部 entries，并附非空行总数 total。
def _parse_progress(lines, limit: int) -> tuple[list[dict], int]:
    """解析进展卡行流：返回 (尾部 limit 条, 总行数)。坏行跳过不炸（诚实降级）。"""
    entries: list[dict] = []
    total = 0
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        total += 1
        try:
            v = json.loads(ln)
        except json.JSONDecodeError:
            continue
        # issue #399：坏行口径与「非法 JSON」**同款**——合法 JSON 但顶层非映射
        # （`[1,2]`/`null`/`"str"`）同样跳过。修前它们进 entries，消费点 `e.get("kind")`
        # 立刻 AttributeError 把 `wm progress` 打崩（与本函数自述的「坏行跳过不炸」相悖）。
        if not isinstance(v, dict):
            continue
        entries.append(v)
    return (entries[-limit:] if limit > 0 else entries), total


# 生效条件：path 按 encoding="utf-8"、errors="replace" 打开成文件对象并连同 limit 交给 _parse_progress，故 limit > 0 返回尾部 limit 条、limit <= 0 返回全部，附非空行总数；path 打不开由 open 抛出。
def _read_progress(path: str, limit: int) -> tuple[list[dict], int]:
    """读工作区进展卡文件（委托 _parse_progress）。"""
    with open(path, encoding="utf-8", errors="replace") as f:
        return _parse_progress(f, limit)


# 生效条件：job 为真值且（wm 或 job_id 为真值）时返回 "二选一" 错误；仅 job 为真值（wm/job_id 均假值）时读 os.path.abspath(job)/PROGRESS_FILE，非 os.path.isfile 则返回 source="job" 的进展卡缺失错误；wm 与 job_id 均为真值（job 假值）时先校验 job_id 为单一路径段（in (".","..") 或含 / \\ 即返回非法 job_id 错误，防穿越越权读——与 cmd_snapshot 同款），通过后先试 wm/jobs/<job_id>/PROGRESS_FILE（os.path.isfile 为真即读，source="wm"），否则 git show task/<job_id>:jobs/<job_id>/PROGRESS_FILE，其 returncode != 0 返回 source="wm" 的缺失错误，成功则按 r.stdout.splitlines() 解析（source="wm_branch"）；job 假值且 wm/job_id 中任一为假值（含仅传 wm、仅传 job_id、全不传）走 else 返回 "需 --job JOB_DIR 或 --wm DIR --job-id ID"；limit 默认 50，limit > 0 取尾部 limit 条、limit <= 0 取全部，返回 ok True 与 source/path/ref/count/total/kinds（str(e.get("kind") or "?") 计数）及 entries 中倒序第一个 kind=="handoff" 的条目（无则为 None）。
def cmd_progress(job: str | None = None, wm: str | None = None,
                 job_id: str | None = None, limit: int = 50) -> dict:
    """读进展卡（换人续跑的交接面）。

    两种来源（恰需其一）：
      --job JOB_DIR               运行中/未快照的 job 目录（worker 直写处）
      --wm DIR --job-id ID        已快照入库的进展

    已快照来源自动走**两级查找**（取证 2026-09-16）：cmd_snapshot 提交后把
    HEAD 还原到 main，产物只存在于 `task/<job_id>` 分支——工作区直读必然落空。
    故 ①先看工作区 `<wm>/jobs/<ID>/progress.jsonl`（分支被 merge 或手工
    checkout 后的形态），②落空则 `git show task/<ID>:jobs/<ID>/progress.jsonl`
    从分支读。两级皆空才判缺（避免「已快照」被误报成「无进展」）。

    返回 entries（尾部 limit 条）+ handoff 聚合卡 + 逐类计数 + ref（读取出
    处，诊断可见），供主代理组装续跑提示词；续跑与否仍由主代理裁决
    （auto_continue 恒 false）。
    """
    if job and (wm or job_id):
        return {"ok": False, "error": "二选一：--job 或 --wm+--job-id，不可并用"}
    if job:
        path = os.path.join(os.path.abspath(job), PROGRESS_FILE)
        if not os.path.isfile(path):
            return {"ok": False, "source": "job", "path": path,
                    "error": f"进展卡不存在: {path}",
                    "hint": "短任务（无工具轮次）不产生进展卡属正常；"
                            "若预期有进展，核对 job 目录与 --job-id"}
        entries, total = _read_progress(path, limit)
        ref, source = path, "job"
    elif wm and job_id:
        # 路径段校验（v8 N67 + 驱盘符/commonpath 纵深加固）：--job-id 拼进工作区
        # 路径与 git ref 两处，统一经 _resolve_under_jobs 严格限缩在 wm/jobs 内。
        wm = os.path.abspath(wm)
        dest, jid_err = _resolve_under_jobs(wm, job_id)
        if jid_err is not None:
            return {"ok": False, "error": jid_err}
        path = os.path.join(dest, PROGRESS_FILE)
        real_path = os.path.realpath(path)
        try:
            _prog_inside = (os.path.commonpath([os.path.normcase(real_path),
                                                os.path.normcase(dest)])
                            == os.path.normcase(dest))
        except ValueError:
            _prog_inside = False
        if not _prog_inside:
            return {"ok": False, "error": f"非法 job_id {job_id!r}：进展卡路径越出 wm/jobs 目录"}
        if os.path.isfile(real_path):
            entries, total = _read_progress(real_path, limit)
            ref, source = path, "wm"
        else:
            branch = f"task/{job_id}"
            rel = f"jobs/{job_id}/{PROGRESS_FILE}"
            r = _git(wm, "show", "--end-of-options", f"{branch}:{rel}")
            if r.returncode != 0:
                return {
                    "ok": False, "source": "wm", "path": path,
                    "error": f"进展卡不存在: 工作区与分支 {branch} 均无 {rel}",
                    "hint": "核对 --job-id 是否拼写正确、或该 job 是否已 snapshot；"
                            "短任务（无工具轮次）不产生进展卡属正常",
                }
            entries, total = _parse_progress(r.stdout.splitlines(), limit)
            ref, source = f"{branch}:{rel}", "wm_branch"
    else:
        return {"ok": False, "error": "需 --job JOB_DIR 或 --wm DIR --job-id ID"}
    kinds: dict[str, int] = {}
    for e in entries:
        k = str(e.get("kind") or "?")
        kinds[k] = kinds.get(k, 0) + 1
    handoff = next((e for e in reversed(entries) if e.get("kind") == "handoff"), None)
    return {"ok": True, "source": source, "path": path, "ref": ref,
            "count": len(entries), "total": total, "kinds": kinds,
            "handoff": handoff, "entries": entries}


# 生效条件：branch 先过 _validate_git_ref（非法即返回 ok False），wm 上 rev-parse --abbrev-ref HEAD 的结果 strip 后不等于 "main" 时返回 f"当前在 {cur}，merge 须在 main 上执行"错误；等于 "main" 时执行 git merge --no-ff -m ... --end-of-options branch，returncode != 0 时返回 conflict=("CONFLICT" in (r.stdout+r.stderr).strip())、error 为该拼接 strip 后截 500 字符，returncode == 0 时 rev-parse --short HEAD 并返回 {"ok": True, "merged": branch, "commit": head}。
def cmd_merge(branch: str, wm: str) -> dict:
    """主代理显式合并任务分支到 main；冲突诚实报错不自动解决。"""
    with _repository_lock(wm):
        return _merge_locked(branch, wm)


def _merge_locked(branch, wm):
    br_err = _validate_git_ref(branch, label="branch")
    if br_err is not None:
        return {"ok": False, "error": br_err}
    cur = _git_ok(wm, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if cur != "main":
        return {"ok": False, "error": f"当前在 {cur}，merge 须在 main 上执行（主代理操作契约）"}
    r = _git(wm, "merge", "--no-ff", "-m", f"merge {branch} into main",
             "--end-of-options", branch)
    if r.returncode != 0:
        out = (r.stdout + r.stderr).strip()
        return {
            "ok": False,
            "conflict": "CONFLICT" in out,
            "error": out[:500],
            "hint": "处理权归主代理：人工/LLM 裁决后 git add + git commit 收口，"
                    "或 git -C <wm> merge --abort 放弃本次合并",
        }
    head = _git_ok(wm, "rev-parse", "--short", "HEAD").strip()
    return {"ok": True, "merged": branch, "commit": head}


# 生效条件：sha 先过 _validate_git_commit（非法即返回 ok False），wm 上 rev-parse --abbrev-ref HEAD 的结果 strip 后不等于 "main" 时返回 f"当前在 {cur}，revert 须在 main 上执行"错误；等于 "main" 时用 rev-list --parents -n1 --end-of-options sha -- 的字段数 > 2 判断 merge 并据此在 git revert --no-edit 上附加 ("-m","1")，执行 git revert ... --end-of-options sha，returncode != 0 时返回 conflict=("CONFLICT" in (r.stdout+r.stderr).strip()) 与截 500 字符 error，成功则 rev-parse --short HEAD 并返回 {"ok": True, "reverted": sha, "commit": head}。
def cmd_revert(sha: str, wm: str) -> dict:
    with _repository_lock(wm):
        return _revert_locked(sha, wm)


def _revert_locked(sha, wm):
    """回退到任意提交点（生成反向提交，历史不丢=全记）；冲突同样诚实。

    merge commit（--no-ff 的任务合并）自动加 -m 1：保留主线侧、撤销分支引入的
    变更——即「撤销某次任务合并」的工作记忆语义。
    """
    sha_err = _validate_git_commit(sha)
    if sha_err is not None:
        return {"ok": False, "error": sha_err}
    cur = _git_ok(wm, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if cur != "main":
        return {"ok": False, "error": f"当前在 {cur}，revert 须在 main 上执行"}
    # rev-list --parents -n1 <sha> → "<sha> <p1> [p2 ...]"；>2 个字段 = merge
    parents = _git_ok(wm, "rev-list", "--parents", "-n1",
                      "--end-of-options", sha, "--").split()
    args = (("revert", "--no-edit")
            + (("-m", "1") if len(parents) > 2 else ())
            + ("--end-of-options", sha))
    r = _git(wm, *args)
    if r.returncode != 0:
        out = (r.stdout + r.stderr).strip()
        return {"ok": False, "conflict": "CONFLICT" in out,
                "error": out[:500], "hint": "git -C <wm> revert --abort 可放弃"}
    head = _git_ok(wm, "rev-parse", "--short", "HEAD").strip()
    return {"ok": True, "reverted": sha, "commit": head}


# 生效条件：ref 取 branch 为真值时的 branch、branch 为假值（None/空串）时回落 "main"，先过 _validate_git_ref（防 `--output=` 等 git 选项注入）与非负整数 limit 校验；通过后 wm 上执行 git log --oneline f"-n{limit}" --end-of-options ref --，返回 {"ok": True, "ref": ref, "log": out.splitlines() 中的非空行}。
def cmd_log(wm: str, branch: str | None = None, limit: int = 20) -> dict:
    ref = branch or "main"
    ref_err = _validate_git_ref(ref, label="branch")
    if ref_err is not None:
        return {"ok": False, "error": ref_err}
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        return {"ok": False, "error": f"非法 limit {limit!r}：须为非负整数"}
    out = _git_ok(wm, "log", "--oneline", f"-n{limit}",
                  "--end-of-options", ref, "--")
    return {"ok": True, "ref": ref, "log": [ln for ln in out.splitlines() if ln.strip()]}


# 生效条件：wm 上依次执行 rev-parse --abbrev-ref HEAD（strip 为 branch）、status --porcelain、log --oneline -n3，返回 {"ok": True, "wm": wm, "branch": cur, "dirty_entries": dirty 中非空行数, "recent": recent 中的非空行}。
def cmd_status(wm: str) -> dict:
    # status 会刷新 Git index，多条读取也须来自同一检出状态。
    with _repository_lock(wm):
        return _status_locked(wm)


def _status_locked(wm):
    cur = _git_ok(wm, "rev-parse", "--abbrev-ref", "HEAD").strip()
    dirty = _git_ok(wm, "status", "--porcelain")
    recent = _git_ok(wm, "log", "--oneline", "-n3")
    return {
        "ok": True, "wm": wm, "branch": cur,
        "dirty_entries": len([x for x in dirty.splitlines() if x.strip()]),
        "recent": [ln for ln in recent.splitlines() if ln.strip()],
    }


# ---------------------------------------------------------------- CLI

# 生效条件：argv 为 None 时 argparse 取 sys.argv，解析出的 args.cmd 为 "init"/"snapshot"/"progress"/"merge"/"log"/"revert" 时分别调用 cmd_init(args.wm)/cmd_snapshot(args.job,args.wm,args.artifacts,args.branch)/cmd_progress(args.job,args.wm,args.job_id,args.limit)/cmd_merge(args.branch,args.wm)/cmd_log(args.wm,args.branch,args.limit)/cmd_revert(args.commit,args.wm)，其余 cmd 走 else 调 cmd_status(args.wm)（init/snapshot/merge/log/revert/status 的 --wm 未给出时用模块级 WM_DEFAULT，各子命令 required 参数缺失由 argparse 直接退出）；任一调用抛 WmError 时打印 {"ok": False, "error": str(e)} 并返回 EXIT_FAIL，否则打印 out 且 out.get("ok") 为真返回 EXIT_OK、假返回 EXIT_FAIL。
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="wm", description="蜂巢工作记忆（任务产物版本化）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init")
    p.add_argument("--wm", default=WM_DEFAULT)

    p = sub.add_parser("snapshot")
    p.add_argument("--job", required=True)
    p.add_argument("--wm", default=WM_DEFAULT)
    p.add_argument("--artifacts", default=None, help="逗号分隔的产物文件（相对 job 或绝对）")
    p.add_argument("--branch", default=None, help="默认 task/<job_id>")

    p = sub.add_parser("progress")
    p.add_argument("--job", default=None, help="job 目录（运行中/未快照）")
    p.add_argument("--wm", default=None, help="已快照来源：工作记忆仓")
    p.add_argument("--job-id", default=None, dest="job_id",
                   help="已快照来源：job id（配 --wm）")
    p.add_argument("--limit", type=int, default=50, help="取尾部 N 条，0=全量")

    p = sub.add_parser("merge")
    p.add_argument("--branch", required=True)
    p.add_argument("--wm", default=WM_DEFAULT)

    p = sub.add_parser("log")
    p.add_argument("--wm", default=WM_DEFAULT)
    p.add_argument("--branch", default=None)
    p.add_argument("--limit", type=int, default=20)

    p = sub.add_parser("revert")
    p.add_argument("--commit", required=True)
    p.add_argument("--wm", default=WM_DEFAULT)

    p = sub.add_parser("status")
    p.add_argument("--wm", default=WM_DEFAULT)

    args = ap.parse_args(argv)
    try:
        if args.cmd == "init":
            out = cmd_init(args.wm)
        elif args.cmd == "snapshot":
            out = cmd_snapshot(args.job, args.wm, args.artifacts, args.branch)
        elif args.cmd == "progress":
            out = cmd_progress(args.job, args.wm, args.job_id, args.limit)
        elif args.cmd == "merge":
            out = cmd_merge(args.branch, args.wm)
        elif args.cmd == "log":
            out = cmd_log(args.wm, args.branch, args.limit)
        elif args.cmd == "revert":
            out = cmd_revert(args.commit, args.wm)
        else:
            out = cmd_status(args.wm)
    except WmError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return EXIT_FAIL
    print(json.dumps(out, ensure_ascii=False))
    return EXIT_OK if out.get("ok") else EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
