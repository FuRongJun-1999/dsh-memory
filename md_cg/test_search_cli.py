# -*- coding: utf-8 -*-
"""
守卫 · 只读检索 CLI (md_cg/search_cli.py): MdCGOS.search 的 shell 出口必须可用且不写库。

生效条件: python -X utf8 -m md_cg.test_search_cli
被测面: md_cg/search_cli.py 的 main (参数解析、只读打开、命中与 meta 打印、--json、错误路径)
"""
from __future__ import annotations
import io
import json
import os
import shutil
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from md_cg import search_cli  # noqa: E402
from md_cg.mdcos import MdCGOS  # noqa: E402

FAILS = []


def ok(c, n, d=''):
    print(('  PASS ' if c else '  FAIL ') + n + ('' if c else '  ' + str(d)[:200]))
    if not c:
        FAILS.append(n)


_QUERY = '记忆检索架构设计'
_TAG = '用途:做设计'


def _seed(root):
    """与 test_search_tag_prefilter 同构的种子: 20 条带标签 + 20 条其它。"""
    cg = MdCGOS(root, actor='t')
    for i in range(20):
        cg.add('d%d' % i, '记忆检索架构设计的第 %d 条说明' % i, layer='knowledge', tags=[_TAG])
    for i in range(20):
        # 2026-12-13：这批不打标签，让带标签覆盖率 = 0.5 < 默认阈值 0.60，
        # C4b 的 tags_any_disabled 前提才成立（全带标签时覆盖率恒 1.0）。
        cg.add('o%d' % i, '记忆检索架构设计的第 %d 条杂项' % i, layer='knowledge', tags=[])
    cg.flush()


def _run(argv):
    out, err = io.StringIO(), io.StringIO()
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err
    try:
        rc = search_cli.main(argv)
    finally:
        sys.stdout, sys.stderr = old_out, old_err
    return rc, out.getvalue(), err.getvalue()


def _ids(text):
    return [ln[len('[id] '):] for ln in text.splitlines() if ln.startswith('[id] ')]


def main():
    root = tempfile.mkdtemp(prefix='scli_')
    try:
        _seed(root)
        # ---- C1 关键词召回: 打印命中 id 与库层 meta ----
        rc, out, err = _run([root, _QUERY, '--k', '10'])
        ids_full = _ids(out)
        ok(rc == 0 and len(ids_full) == 10, 'C1 关键词检索打印 10 条命中 id 且 exit 0',
           (rc, err[:120], ids_full[:3]))
        ok('meta:' in out, 'C1b 打印库层检索 meta', out[-200:])
        # ---- C2 --k 截断 ----
        rc2, out2, _ = _run([root, _QUERY, '--k', '2'])
        ok(rc2 == 0 and len(_ids(out2)) <= 2, 'C2 --k 2 最多打印 2 条', _ids(out2))
        # ---- C3 --tag 转发 tags_any (覆盖率门放行为 0) ----
        os.environ['MDCG_TAGS_MIN_COVERAGE'] = '0'
        try:
            rc3, out3, _ = _run([root, _QUERY, '--k', '10', '--tag', _TAG])
        finally:
            os.environ.pop('MDCG_TAGS_MIN_COVERAGE', None)
        ids_tag = _ids(out3)
        ok(rc3 == 0 and len(ids_tag) >= 1, 'C3 --tag 转发 tags_any 且仍有结果', (rc3, ids_tag[:3]))
        ok(set(ids_tag) <= set(ids_full), 'C3b 标签结果是全库结果的子集 (无凭空多出)',
           (sorted(ids_tag)[:3], sorted(ids_full)[:5]))
        ok(ids_tag and all(i.startswith('d') for i in ids_tag), 'C3c 打印的命中都带该标签', ids_tag[:5])
        ok('tags_scope' in out3 and 'tags_coverage' in out3, 'C3d 打印库层 tags meta', out3[-200:])
        # ---- C4 默认覆盖率门: 禁止过滤而非清空结果 (S1/S2 同构) ----
        rc4, out4, _ = _run([root, _QUERY, '--k', '10', '--tag', _TAG])
        ok(rc4 == 0 and len(_ids(out4)) >= 1, 'C4 默认覆盖率门下仍打印命中 (不清空)', (rc4, _ids(out4)[:3]))
        ok('tags_any_disabled' in out4, 'C4b 覆盖率不足时打印 tags_any_disabled 标注', out4[-200:])
        # ---- C5 零命中 ----
        rc5, out5, _ = _run([root, 'qqqzzzwww'])
        ok(rc5 == 0 and '命中 0 条' in out5, 'C5 零命中打印汇总且 exit 0', (rc5, out5[:120]))
        # ---- C6 --json ----
        rc6, out6, _ = _run([root, _QUERY, '--k', '3', '--json'])
        try:
            doc = json.loads(out6)
        except Exception:
            doc = None
        ok(rc6 == 0 and isinstance(doc, dict) and isinstance(doc.get('hits'), list)
           and isinstance(doc.get('meta'), dict) and len(doc['hits']) <= 3
           and all(isinstance(h, dict) for h in doc['hits']),
           'C6 --json 输出可解析且含 hits/meta', (rc6, out6[:120]))
        # ---- C7 用法错误: stderr 一行报错、非零退出、无堆栈 ----
        rc7, _, err7 = _run([root])
        ok(rc7 != 0 and err7 and 'Traceback' not in err7,
           'C7 缺参数 → stderr 报错、非零退出、无堆栈', (rc7, err7[:120]))
        rc7b, _, err7b = _run([root, _QUERY, '--bogus'])
        ok(rc7b != 0 and err7b and 'Traceback' not in err7b,
           'C7b 未知参数 → 同样走 stderr 报错路径', (rc7b, err7b[:120]))
        # ---- C8 目录不存在: 报错且不创建 ----
        missing = os.path.join(root, 'no_such_store')
        rc8, _, err8 = _run([missing, _QUERY])
        ok(rc8 != 0 and err8 and not os.path.isdir(missing),
           'C8 不存在的库目录 → 报错且不创建', (rc8, err8[:120]))
        # ---- C9 只读保证: 静态源检查 + 插桩 MdCGOS ----
        src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'search_cli.py'),
                      encoding='utf-8').read()
        ok('.flush(' not in src and 'def add(' not in src and 'makedirs' not in src,
           'C9 search_cli 源码不含写入口 (flush/add/makedirs)', '')

        class _GuardedCG(MdCGOS):
            def add(self, *a, **k):
                raise AssertionError('search_cli 不得写库: add() 被调用')

            def flush(self, *a, **k):
                raise AssertionError('search_cli 不得写库: flush() 被调用')

        orig = search_cli.MdCGOS
        search_cli.MdCGOS = _GuardedCG
        try:
            rc9, out9, err9 = _run([root, _QUERY, '--k', '5', '--tag', _TAG])
        finally:
            search_cli.MdCGOS = orig
        ok(rc9 == 0 and len(_ids(out9)) >= 1, 'C9b 插桩 add/flush 抛错时检索仍成功 (只读路径不触写)',
           (rc9, err9[:160]))
        # ---- C10 打印顺序与库层返回顺序一致 ----
        cg = MdCGOS(root, actor='t')
        lib_hits, _ = cg.search(_QUERY, k=10)
        lib_ids = [(h[0]['id'] if isinstance(h, tuple) else h['id']) for h in (lib_hits or [])]
        ok(ids_full == lib_ids, 'C10 打印顺序与 MdCGOS.search 返回顺序一致', (ids_full[:3], lib_ids[:3]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    print('全部通过' if not FAILS else '失败 %d 项' % len(FAILS))
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
