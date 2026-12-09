# -*- coding: utf-8 -*-
"""指纹前刷盘屏障：延迟真实后台写入；删屏障必须红，不能靠线程调度碰运气。"""
import contextlib
import inspect
import io
import shutil
import threading
from unittest.mock import patch

from . import test_mode_parity as t


def check(with_barrier):
    entered, release, done = (threading.Event() for _ in range(3))
    owner = threading.current_thread()
    first = [True]
    original_batch = t.MdCGOS._flush_batch
    original_flush = t.MdCGOS.flush
    original_fingerprint = t._fingerprint

    def delayed(self, *args, **kwargs):
        if first[0]:
            first[0] = False
            entered.set()
            if not release.wait(10):
                raise AssertionError("没有在同步屏障释放后台写入")
            try:
                return original_batch(self, *args, **kwargs)
            finally:
                done.set()
        return original_batch(self, *args, **kwargs)

    def flush(self):
        if threading.current_thread() is owner and entered.is_set():
            release.set()
        return original_flush(self)

    def fingerprint(root):
        assert entered.wait(5), "真实后台索引写入未启动"
        assert done.is_set(), "指纹读取发生在前一次提交仍未落盘时"
        return original_fingerprint(root)

    fn = t.g_p
    if not with_barrier:
        # 变异只删除观测前的屏障，保持生产异步写入与指纹比较本体。
        source = inspect.getsource(fn)
        source = source.replace("            cg.flush()\n", "")
        source = source.replace("        cg.flush()  # 回滚/重算的在途索引先完成，再观察纯切档。\n", "")
        namespace = dict(vars(t))
        exec(compile(source, t.__file__, "exec"), namespace)
        fn = namespace["g_p"]
    t._RUN[0] += 1
    t._PASS.clear()
    t._FAIL.clear()
    with patch.object(t.MdCGOS, "_flush_batch", delayed), \
            patch.object(t.MdCGOS, "flush", flush), \
            patch.object(t, "_fingerprint", fingerprint), contextlib.redirect_stdout(io.StringIO()):
        # 变异函数使用复制的全局字典，也必须替换取样入口。
        if not with_barrier:
            namespace["_fingerprint"] = fingerprint
        try:
            fn()
            assert not t._FAIL, t._FAIL
        finally:
            release.set()
            if entered.is_set():
                assert done.wait(5), "测试后台线程未结束"


def main():
    try:
        try:
            check(False)
        except AssertionError as exc:
            assert "仍未落盘" in str(exc), exc
            print("PASS 删除屏障时，受控延迟写入在指纹采样前被抓到")
        else:
            raise AssertionError("删除屏障的坏样本未转红")
        check(True)
        print("PASS 保留屏障时，真实异步写入完成后才取指纹，全部切档判据通过")
    finally:
        shutil.rmtree(t._SANDBOX, ignore_errors=True)


if __name__ == "__main__":
    main()
