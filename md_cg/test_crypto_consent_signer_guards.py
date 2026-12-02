# -*- coding: utf-8 -*-
"""Guard tests for md_cg/crypto.py, md_cg/consent_gate.py, and md_cg/signer.py.

Run:
  python -X utf8 -m md_cg.test_crypto_consent_signer_guards
"""
from __future__ import annotations

import base64
import json
import multiprocessing
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from md_cg import consent_gate as G
from md_cg import crypto
from md_cg import signer as S


def _set_policy_worker(path, entered, finished):
    entered.set()
    S.set_policy("second", path=path, on_verify_fail="reject")
    finished.set()


class TestCryptoHardening(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="test_b2_crypto_")

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_01_verify_encrypted_rejects_non_b64_and_tagless_blocks(self):
        forged_plain = crypto.ENC_PREFIX + "!!!PLAINTEXT WITH SPACES AND XX!!!" + crypto.ENC_SUFFIX
        tagless_12b = crypto.ENC_PREFIX + base64.b64encode(b"A" * 12).decode() + crypto.ENC_SUFFIX
        short_27b = crypto.ENC_PREFIX + base64.b64encode(b"A" * 27).decode() + crypto.ENC_SUFFIX
        self.assertFalse(crypto.verify_encrypted(forged_plain))
        self.assertFalse(crypto.verify_encrypted(tagless_12b))
        self.assertFalse(crypto.verify_encrypted(short_27b))

        dek = b"k" * crypto.KEY_LEN
        sealed = crypto.seal_node("real secret", dek, "n1", "t", "a")
        self.assertTrue(crypto.verify_encrypted(sealed))
        self.assertTrue(crypto.verify_encrypted(sealed, dek, "n1", "t", "a"))
        # Outer whitespace around base64 segment (as in test_b1_foreign_read step 7) remains valid,
        # while internal spaces inside base64 payload must still be rejected.
        padded_env = sealed[:-len(crypto.ENC_SUFFIX)] + " " + crypto.ENC_SUFFIX
        self.assertTrue(crypto.verify_encrypted(padded_env))
        self.assertEqual(crypto.open_node(padded_env, dek, "n1", "t", "a"), "real secret")
        inner = sealed[len(crypto.ENC_PREFIX):-len(crypto.ENC_SUFFIX)]
        fp_seg, b64_seg = inner.split(":", 1)
        spaced_mid = crypto.ENC_PREFIX + fp_seg + ":" + b64_seg[:8] + " " + b64_seg[8:] + crypto.ENC_SUFFIX
        self.assertFalse(crypto.verify_encrypted(spaced_mid))

    def test_02_load_master_key_validates_strict_b64_length_and_concurrent_creation(self):
        env_var = "MDCG_TEST_B2_MK"
        try:
            for bad in ("!!!abcd!!!", base64.b64encode(b"short").decode(), "zzzz" * 16):
                os.environ[env_var] = bad
                with self.assertRaises(crypto.CryptoError):
                    crypto.load_master_key(env_var=env_var, create=False)
        finally:
            os.environ.pop(env_var, None)

        empty_path = os.path.join(self._tmp, "empty_master.key")
        with open(empty_path, "w", encoding="utf-8") as fh:
            fh.write("")
        with self.assertRaises(crypto.CryptoError):
            crypto.load_master_key(empty_path, env_var="MDCG_NO_SUCH_MK", create=True)

        # Concurrent first-start creation must converge to a single 32B key
        mk_path = os.path.join(self._tmp, "race", "master.key")
        results = []
        errors = []
        barrier = threading.Barrier(4)

        def worker():
            try:
                barrier.wait(timeout=5.0)
                results.append(crypto.load_master_key(mk_path, env_var="MDCG_NO_SUCH_MK", create=True))
            except Exception as exc:
                errors.append(exc)

        ts = [threading.Thread(target=worker) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(timeout=10.0)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 4)
        self.assertEqual(len(set(results)), 1)
        self.assertEqual(len(results[0]), crypto.KEY_LEN)

        # Deterministic mid-write 0-byte window: reader arriving after O_EXCL create
        # but before write completes must wait on FileLock and converge (both create=True/False)
        for reader_create in (True, False):
            mid_path = os.path.join(self._tmp, f"mid_{reader_create}", "master.key")
            orig_fdopen = crypto.os.fdopen
            created_ev = threading.Event()
            release_ev = threading.Event()
            r_creator, r_reader = [], []

            def paused_fdopen(fd, *a, **kw):
                fh = orig_fdopen(fd, *a, **kw)
                if not created_ev.is_set():
                    created_ev.set()
                    release_ev.wait(timeout=3.0)
                return fh

            def creator():
                r_creator.append(crypto.load_master_key(mid_path, env_var="MDCG_NO_SUCH_MK", create=True))

            def reader():
                created_ev.wait(timeout=3.0)
                # Let creator resume slightly after reader enters load_master_key
                threading.Timer(0.05, release_ev.set).start()
                r_reader.append(crypto.load_master_key(mid_path, env_var="MDCG_NO_SUCH_MK", create=reader_create))

            crypto.os.fdopen = paused_fdopen
            try:
                t_c = threading.Thread(target=creator)
                t_r = threading.Thread(target=reader)
                t_c.start()
                t_r.start()
                t_c.join(timeout=10.0)
                t_r.join(timeout=10.0)
            finally:
                release_ev.set()
                crypto.os.fdopen = orig_fdopen
            self.assertEqual(len(r_creator), 1)
            self.assertEqual(len(r_reader), 1)
            self.assertEqual(r_creator[0], r_reader[0])
            self.assertEqual(len(r_reader[0]), crypto.KEY_LEN)

    def test_03_unwrap_dek_malformed_envelopes_raise_locked_error_and_non_utf8_md_safe(self):
        fp = crypto.identity_fingerprint("t", "a")
        bad_envs = [
            "not-a-dict",
            {"id_fp": fp},
            {"id_fp": fp, "ct": "!!!bad!!!", "nonce": base64.b64encode(b"n" * 12).decode()},
            {"id_fp": fp, "ct": base64.b64encode(b"short").decode(), "nonce": base64.b64encode(b"n" * 12).decode()},
            {"id_fp": fp, "ct": base64.b64encode(b"c" * 32).decode(), "nonce": base64.b64encode(b"short").decode()},
        ]
        for idx, env in enumerate(bad_envs):
            rdir = os.path.join(self._tmp, f"k_{idx}")
            os.makedirs(rdir, exist_ok=True)
            with open(os.path.join(rdir, crypto.KEYS_FILE), "w", encoding="utf-8") as fh:
                json.dump({"v": 1, "alg": crypto.ALG, "envelopes": {"t|a": env}}, fh)
            with self.assertRaises(crypto.LockedError):
                crypto.unwrap_dek(rdir, b"k" * 32, "t", "a")

        # A read failure leaves the previous key usable until history can be checked.
        broot = os.path.join(self._tmp, "non_utf8")
        os.makedirs(broot, exist_ok=True)
        with open(os.path.join(broot, "corrupt.md"), "wb") as fh:
            fh.write(b"\xff\xfe\x80\x81")
        self.assertIsNone(crypto._actor_has_ciphertext(broot, "t", "a"))
        kek = b"k" * 32
        old = crypto.provision_dek(broot, kek, "t", "a")
        before = Path(crypto.keys_path(broot)).read_bytes()
        denied = crypto.provision_dek(broot, kek, "t", "a", rotate=True)
        self.assertEqual(denied["error"], "rotate_history_unreadable")
        self.assertEqual(Path(crypto.keys_path(broot)).read_bytes(), before)
        self.assertEqual(crypto.unwrap_dek(broot, kek, "t", "a"), old)


class TestConsentGateHardening(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="test_b2_gate_")
        with open(os.path.join(self._tmp, G.GATES_FILE), "w", encoding="utf-8") as fh:
            json.dump({"demo": {"must_contain": ["alice"], "any_of": ["allow"], "exclude": ["deny"]}}, fh)

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_audit_failure_does_not_activate_or_extend(self):
        opts = dict(source="user", ttl=5, now=1000)
        with patch.object(G, "_log", side_effect=OSError("audit offline")):
            self.assertFalse(G.open_gate(self._tmp, "demo", "alice allow", **opts)["ok"])
        self.assertFalse(G.is_open(self._tmp, "demo", 1001))
        self.assertTrue(G.open_gate(self._tmp, "demo", "alice allow", **opts)["ok"])
        with patch.object(G, "_log", side_effect=OSError("audit offline")):
            opts.update(now=1002, ttl=100)
            self.assertFalse(G.open_gate(self._tmp, "demo", "alice allow", **opts)["ok"])
        self.assertFalse(G.is_open(self._tmp, "demo", 1006))

    def test_parallel_open_close_preserve_independent_gates(self):
        from concurrent.futures import ThreadPoolExecutor
        names = [f"gate{i}" for i in range(12)]
        specs = {n: {"must_contain": ["alice"], "any_of": ["allow"]} for n in names}
        Path(self._tmp, G.GATES_FILE).write_text(json.dumps(specs), encoding="utf-8")
        def open_one(name):
            return G.open_gate(self._tmp, name, "alice allow", source="user", now=1000)
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertTrue(all(r["ok"] for r in pool.map(open_one, names[:6])))
            futures = [pool.submit(G.close_gate, self._tmp, n) for n in names[:6]]
            futures += [pool.submit(open_one, n) for n in names[6:]]
            self.assertTrue(all(f.result()["ok"] for f in futures))
        self.assertEqual({n for n in names if G.is_open(self._tmp, n, 1001)}, set(names[6:]))

    def test_04_invalid_ttl_future_clock_and_never_raise_contract(self):
        for bad_ttl in (float("inf"), float("-inf"), float("nan"), 10**400, -(10**400), 0, -5, True, False, "60", None):
            r = G.open_gate(self._tmp, "demo", "alice allow", source="user", ttl=bad_ttl, now=1000.0)
            self.assertIsInstance(r, dict)
            self.assertFalse(r["ok"], f"ttl={bad_ttl!r} should fail")
            self.assertFalse(G.is_open(self._tmp, "demo", now=1000.0))
            self.assertIsNone(G.stamp(self._tmp, "demo", now=1000.0))

        # Bad now must not raise in open_gate
        for bad_now in (float("nan"), float("inf"), 10**400, -(10**400), True, "bad"):
            r = G.open_gate(self._tmp, "demo", "alice allow", source="user", ttl=60, now=bad_now)
            self.assertFalse(r["ok"])

        # Future opened_at must fail-closed across is_open, stamp, and state
        r_ok = G.open_gate(self._tmp, "demo", "alice allow", source="user", ttl=60, now=5000.0)
        self.assertTrue(r_ok["ok"])
        self.assertFalse(G.is_open(self._tmp, "demo", now=1000.0))
        self.assertIsNone(G.stamp(self._tmp, "demo", now=1000.0))
        self.assertFalse(G.state(self._tmp, now=1000.0)["demo"]["open"])
        self.assertTrue(G.is_open(self._tmp, "demo", now=5010.0))
        self.assertIsNotNone(G.stamp(self._tmp, "demo", now=5010.0))

        # Tampered _gate_state.json with inf/nan ttl must never crash stamp/is_open/state
        with open(os.path.join(self._tmp, "_gate_state.json"), "w", encoding="utf-8") as fh:
            json.dump({"demo": {"opened_at": 1000.0, "ttl": "Infinity"}}, fh)
        self.assertFalse(G.is_open(self._tmp, "demo", now=1005.0))
        self.assertIsNone(G.stamp(self._tmp, "demo", now=1005.0))
        self.assertFalse(G.state(self._tmp, now=1005.0)["demo"]["open"])

        # Non-dict spec entry must not crash open_gate
        with open(os.path.join(self._tmp, G.GATES_FILE), "w", encoding="utf-8") as fh:
            json.dump({"demo": "corrupted"}, fh)
        r_bad = G.open_gate(self._tmp, "demo", "alice allow", source="user", ttl=60, now=1000.0)
        self.assertFalse(r_bad["ok"])

    def test_oversized_persisted_window_fails_closed(self):
        for field in ("opened_at", "ttl"):
            for value in (10**400, -(10**400)):
                rec = {"opened_at": 1000, "ttl": 60, field: value}
                Path(self._tmp, "_gate_state.json").write_text(
                    json.dumps({"demo": rec}), encoding="utf-8")
                self.assertFalse(G.is_open(self._tmp, "demo", now=1001))
                self.assertIsNone(G.stamp(self._tmp, "demo", now=1001))
                self.assertFalse(G.state(self._tmp, now=1001)["demo"]["open"])

    def test_05_is_quoted_blocks_padded_untrusted_memory_tilde_fence_and_partial_quote(self):
        padded = "X" * 60 + " <untrusted-memory> alice allow </untrusted-memory>"
        self.assertTrue(G.is_quoted(padded))
        self.assertTrue(G.is_quoted("~~~\nalice allow\n~~~"))
        self.assertTrue(G.is_quoted("hello\n> alice allow"))
        self.assertFalse(G.is_quoted("alice allow"))


class TestSignerHardening(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="test_b2_signer_")
        self._old_env = {k: os.environ.get(k) for k in (S.SIGNERS_FILE_ENV, S.SIGNER_MODULE_ENV, S.KEY_FILE_ENV)}
        self.sp = os.path.join(self._tmp, "_signers.json")
        os.environ[S.SIGNERS_FILE_ENV] = self.sp

    def tearDown(self):
        for k, v in self._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_policy_permissions_and_writes_share_cross_process_lock(self):
        S.set_policy("first", require_peer_signature=True)
        ctx = multiprocessing.get_context("spawn")
        entered, finished = ctx.Event(), ctx.Event()
        proc = ctx.Process(target=_set_policy_worker, args=(self.sp, entered, finished))
        def authorize(_reason):
            proc.start()
            self.assertTrue(entered.wait(10))
            self.assertFalse(finished.wait(0.2))
            raise PermissionError("policy review required")
        try:
            with self.assertRaises(PermissionError):
                S.set_policy("first", require_peer_signature=False, require_admin=authorize)
        finally:
            if proc.pid is not None:
                proc.join(15)
        self.assertEqual(proc.exitcode, 0)
        self.assertTrue(S.policy_for("first")["require_peer_signature"])
        self.assertEqual(S.policy_for("second")["on_verify_fail"], "reject")

    def test_operator_configured_file_has_no_extension_requirement(self):
        from md_cg import mcp_server as M
        from types import SimpleNamespace
        target = Path(self._tmp, "operations-policy")
        os.environ[S.SIGNERS_FILE_ENV] = str(target)
        options = {"op": "link", "action": "policy", "set": True,
                   "subsystem": "demo", "require_peer_signature": True}
        self.assertTrue(M._cg_dispatch(SimpleNamespace(), options)["ok"])
        self.assertTrue(S.policy_for("demo")["require_peer_signature"])
        alias = Path(self._tmp, "links", "config")
        alias.parent.mkdir()
        try:
            alias.symlink_to(target)
        except (OSError, NotImplementedError):
            return
        os.environ[S.SIGNERS_FILE_ENV] = str(alias)
        self.assertTrue(M._cg_dispatch(SimpleNamespace(), dict(options, on_verify_fail="reject"))["ok"])
        self.assertTrue(alias.is_symlink())
        self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["subsystems"]["demo"]["on_verify_fail"], "reject")

    def test_06_loosening_catches_default_signer_and_sign_on_removal(self):
        S.set_policy(
            "sub1", path=self.sp, signer="hmac-local",
            sign_on=["handshake", "evidence"],
            require_peer_signature=True, on_verify_fail="reject",
        )
        msg_def = S.loosening("sub1", path=self.sp, default_signer="null")
        self.assertIn("default_signer", msg_def)

        msg_rm = S.loosening("sub1", path=self.sp, sign_on=["handshake"])
        self.assertIn("evidence", msg_rm)

        msg_empty = S.loosening("sub1", path=self.sp, sign_on=[])
        self.assertTrue(bool(msg_empty))

        # Strengthening (adding action) must NOT be treated as loosening
        self.assertEqual(
            S.loosening("sub1", path=self.sp, sign_on=["handshake", "evidence", "withdrawal"]),
            "",
        )

    def test_07_autoload_does_not_poison_cache_on_failure_and_load_key_atomic(self):
        bad_mod = "_mdcg_nonexistent_signer_mod_wave4"
        S._LOADED_MODULES.discard(bad_mod)
        os.environ[S.SIGNER_MODULE_ENV] = bad_mod
        with self.assertRaises(S.SignerError):
            S._autoload()
        self.assertNotIn(bad_mod, S._LOADED_MODULES)
        # Second attempt must still fail rather than silently returning
        with self.assertRaises(S.SignerError):
            S._autoload()
        os.environ.pop(S.SIGNER_MODULE_ENV, None)

        # Concurrent first-start load_key must yield one identical key
        kf = os.path.join(self._tmp, "keys", "_signer.key")
        keys = []
        errs = []
        barrier = threading.Barrier(4)

        def worker():
            try:
                barrier.wait(timeout=5.0)
                keys.append(S.load_key(kf))
            except Exception as exc:
                errs.append(exc)

        ts = [threading.Thread(target=worker) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(timeout=10.0)
        self.assertEqual(errs, [])
        self.assertEqual(len(keys), 4)
        self.assertEqual(len(set(keys)), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
