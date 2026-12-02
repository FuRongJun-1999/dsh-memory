# -*- coding: utf-8 -*-
"""Regression guards for md_cg.{subgraph,insight,predict} isolation & numeric bounds."""
from __future__ import annotations

import importlib
import json
import math
import os
import shutil
import sys
import tempfile
import unittest

_TMP_ROOT = tempfile.mkdtemp(prefix="sg_ins_pred_")
os.environ["MDCG_AUX_ROOT"] = os.path.join(_TMP_ROOT, "auxroot")
os.environ["MDCG_MASTER_KEY"] = "cd" * 32
os.environ["MDCG_TOKEN_FILE"] = os.path.join(_TMP_ROOT, "tokens.json")
os.environ["MDCG_WRITE_GATE"] = "off"
os.environ["MDCG_SUSTAIN"] = "0"
os.environ["MDCG_READ_CACHE"] = "0"
os.environ["MDCG_HOTCACHE"] = "0"
os.makedirs(os.environ["MDCG_AUX_ROOT"], exist_ok=True)
for _k in ("MDCG_SESSION", "DSH_SESSION_ID", "MDCG_TOKEN", "MDCG_TENANT",
           "MDCG_CLEARANCE", "MDCG_LEGACY_ENV_AUTH", "MDCG_LEGACY_ENV_ADMIN",
           "MDCG_CAN_ADMIN", "MDCG_CAN_WRITE"):
    os.environ.pop(_k, None)

from md_cg import insight, mdcos, predict, security, subgraph  # noqa: E402


class SubgraphInsightPredictGuards(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="sip_case_", dir=_TMP_ROOT)
        self.root = os.path.join(self.td, "store")
        self.admin = security.Principal(
            tenant="t1", actor="admin", clearance="secret",
            can_write=True, can_admin=True, role="designer", session="sess_admin",
        )
        self.guest = security.Principal(
            tenant="t1", actor="guest", clearance="internal",
            can_write=False, can_admin=False, role="guest", session="sess_guest",
        )
        self.cg_a = mdcos.MdCGSecure(self.root, principal=self.admin)
        self.cg_a.add(
            "pub_root",
            "# 功能名：公开根节点\n# 生效条件：公开通用环境\n公开正文内容",
            layer="knowledge", sensitivity="internal", tags=["pub"],
            subgraph={"nodes": ["sec_child", "pub_leaf"]},
            edges=[{"target": "pub_leaf", "relation_type": "causal", "condition": "公开条件"}],
        )
        self.cg_a.add(
            "pub_leaf",
            "# 功能名：公开叶节点\n# 生效条件：公开叶场景\n# 不适用条件：离线场景\n公开叶正文",
            layer="knowledge", sensitivity="internal", tags=["pub"],
        )
        self.cg_a.add(
            "sec_child",
            "# 功能名：机密子项\n# 生效条件：核心密钥部署\n机密口令ALPHA",
            layer="knowledge", sensitivity="secret", importance=0.95, tags=["sec"],
            edges=[{"target": "pub_leaf", "relation_type": "causal", "condition": "密级条件X"}],
        )
        self.cg_a.add(
            "res_node",
            "# 功能名：受限错误节点\n# 生效条件：内部排查\n受限内容BETA",
            layer="knowledge", sensitivity="restricted", importance=0.65,
        )
        self.cg_a.add(
            "priv_dom",
            "# 功能名：私密域节点\n# 生效条件：个人情绪私密\n私密域内容GAMMA",
            layer="contextual", sensitivity="internal", tags=["域:私密"],
        )
        self.cg_g = mdcos.MdCGSecure(self.root, principal=self.guest)

    def tearDown(self):
        self.cg_a.close()
        self.cg_g.close()

    # ---- subgraph guards ----

    def test_expand_max_nodes_none_and_validation(self):
        res = subgraph.expand(self.cg_a, "pub_root", max_nodes=None)
        self.assertEqual(res["root"], "pub_root")
        self.assertIn("pub_leaf", res["nodes"])
        self.assertIn("sec_child", res["nodes"])
        self.assertFalse(res["truncated"])
        with self.assertRaises(ValueError):
            subgraph.expand(self.cg_a, "pub_root", max_nodes=True)
        with self.assertRaises(ValueError):
            subgraph.expand(self.cg_a, "pub_root", max_depth=False)
        for bad in (float("nan"), float("inf"), -float("inf")):
            with self.assertRaises((ValueError, OverflowError)):
                subgraph.expand(self.cg_a, "pub_root", max_nodes=bad)

    def test_subgraph_visibility_isolation_for_guest(self):
        ch_idx = subgraph.children_index(self.cg_g)
        self.assertEqual(ch_idx.get("pub_root"), ["pub_leaf"])
        self.assertNotIn("sec_child", ch_idx.get("pub_root", []))
        self.assertNotIn("sec_child", subgraph.parents_index(self.cg_g))
        rts = subgraph.roots(self.cg_g)
        self.assertNotIn("sec_child", rts)
        self.assertNotIn("res_node", rts)
        self.assertIn("pub_root", rts)

        ex_sec = subgraph.expand(self.cg_g, "sec_child")
        self.assertEqual(ex_sec["nodes"], [])
        self.assertEqual(ex_sec["n_nodes"], 0)

        val = subgraph.validate(self.cg_g)
        for it in val["items"]:
            self.assertNotEqual(it.get("id"), "sec_child")
            self.assertNotEqual(it.get("child"), "sec_child")
            self.assertNotEqual(it.get("parent"), "sec_child")

    def test_unavailable_index_entries_are_excluded_across_graph_views(self):
        from unittest.mock import patch

        guest = self.cg_g
        old_total = insight.outlook(guest)["d1"]["total"]
        indexed_before_change = guest.index["nodes"]["pub_leaf"].copy()
        self.cg_a.add("pub_leaf", "Updated catalog entry", layer="knowledge",
                      sensitivity="secret", tags=["pub"])
        with patch.dict(guest.index["nodes"], {"pub_leaf": indexed_before_change}):
            self.assertTrue(guest._readable(guest.index["nodes"]["pub_leaf"]))
            self.assertIsNone(guest.get("pub_leaf"))
            self.assertEqual(subgraph.expand(guest, "pub_leaf")["nodes"], [])
            self.assertNotIn("pub_leaf", subgraph.expand(guest, "pub_root")["nodes"])
            self.assertNotIn("pub_leaf", subgraph.roots(guest))
            self.assertEqual(subgraph.reconstruct_scene(guest, ids=["pub_leaf"])["anchors"], [])
            self.assertEqual(insight.outlook(guest)["d1"]["total"], old_total - 1)
            self.assertEqual(predict.routes(guest, start_id="pub_leaf")["status"], "start_not_found")
            self.assertFalse(predict.causal_path(guest, "pub_leaf", "pub_leaf")["reachable"])

    def test_graph_views_agree_with_get_for_readable_legacy_nodes_without_a_sensitivity_field(self):
        root = os.path.join(self.td, "legacy")
        old_store = mdcos.MdCGOS(root, actor="catalogue")
        old_store.add("legacy_note", "Historical catalogue entry", layer="contextual")
        old_store.close()
        guest = mdcos.MdCGSecure(root, principal=self.guest)
        try:
            node = guest.get("legacy_note")
            self.assertIsNotNone(node)
            self.assertNotIn("sensitivity", node["frontmatter"])
            self.assertEqual(subgraph.roots(guest), ["legacy_note"])
            self.assertEqual(insight.outlook(guest)["d1"]["total"], 1)
            self.assertTrue(predict.causal_path(guest, "legacy_note", "legacy_note")["reachable"])
        finally:
            guest.close()

    def test_admin_can_diagnose_missing_links_without_exposing_them_to_other_readers(self):
        self.cg_a.add("link_source", "Hierarchy record", layer="contextual", sensitivity="internal",
                      subgraph={"nodes": ["absent_child"]},
                      edges=[{"target": "absent_parent", "relation_type": "part_of"}])
        issues = subgraph.validate(self.cg_a)["items"]
        self.assertIn({"id": "link_source", "issue": "dangling_child", "child": "absent_child"}, issues)
        self.assertIn({"id": "link_source", "issue": "dangling_parent", "parent": "absent_parent"}, issues)
        guest = mdcos.MdCGSecure(self.root, principal=self.guest)
        try:
            rows = [r for r in subgraph.validate(guest)["items"] if r["id"] == "link_source"]
            self.assertEqual(rows, [{"id": "link_source", "issue": "unresolved_endpoint"}])
        finally:
            guest.close()

    def test_reconstruct_scene_isolation_and_stale_index_fail_closed(self):
        # Guest probing secret/restricted node IDs must get blindspot (no oracle)
        rec = subgraph.reconstruct_scene(self.cg_g, ids=["sec_child", "res_node"])
        self.assertEqual(rec["status"], "blindspot")
        self.assertEqual(rec["anchors"], [])
        self.assertEqual(set(rec["missing"]), {"sec_child", "res_node"})

        rec_clue = subgraph.reconstruct_scene(self.cg_g, clues="sec_child 机密口令ALPHA")
        self.assertEqual(rec_clue["status"], "blindspot")

        # Even for admin, stale index missing sensitivity on secret node must NOT leak condition terms
        self.cg_a.index["nodes"]["sec_child"].pop("sensitivity", None)
        cs = subgraph._condition_space(self.cg_a, ["sec_child"])
        self.assertEqual(cs["per_anchor"].get("sec_child"), {"effective": [], "non_applicable": []})
        self.assertEqual(cs["common"], [])
        self.assertEqual(cs["individual"], [])

        # _anchor_scores must skip encrypted nodes even for admin
        scores = subgraph._anchor_scores(self.cg_a, ["sec_child"], ["机密口令ALPHA", "核心密钥部署"])
        self.assertEqual(scores, [])

        # _node_terms_and_grams fail-closed on unjudgeable frontmatter sensitivity
        bad_id = "bad_sens_node"
        self.cg_a.add(bad_id, "# 功能名：坏密级\n# 生效条件：条件A\n正文", layer="knowledge", sensitivity="internal")
        nd = self.cg_a.get(bad_id)
        fm = dict(nd["frontmatter"])
        fm["sensitivity"] = "bogus_level"
        self.cg_a._write_node(bad_id, os.path.join(self.cg_a.root, nd["path"]), fm, nd["content"])
        self.cg_a.index["nodes"][bad_id].pop("sensitivity", None)
        # MdCGSecure rejects invalid sensitivity in _readable -> None (fail-closed)
        self.assertIsNone(subgraph._node_terms_and_grams(self.cg_a, bad_id))
        # Plain MdCGOS (no _readable) hits frontmatter _sensitivity_of -> unjudgeable=True
        self.cg_a.flush()
        plain_cg = mdcos.MdCGOS(self.root)
        try:
            plain_cg.index["nodes"][bad_id].pop("sensitivity", None)
            ntg = subgraph._node_terms_and_grams(plain_cg, bad_id)
            self.assertEqual(ntg["grams"], set())
            self.assertTrue(ntg.get("unjudgeable"))
        finally:
            plain_cg.close()

        # reconstruct_scene(apply=True) from 域:私密 preserves tag & withholds maintain log terms
        rec_p = subgraph.reconstruct_scene(self.cg_a, ids=["priv_dom"], apply=True)
        self.assertEqual(rec_p["status"], "reconstructed")
        self.assertTrue(rec_p["scene_written"])
        scene_nd = self.cg_a.get(rec_p["scene_id"])
        self.assertIn("域:私密", scene_nd["frontmatter"].get("tags") or [])
        mlog = os.path.join(self.cg_a.root, subgraph.MAINTAIN_LOG)
        with open(mlog, encoding="utf-8") as fh:
            last_rec = json.loads(fh.read().strip().splitlines()[-1])
        self.assertTrue(last_rec.get("condition_terms_withheld"))
        self.assertEqual(last_rec.get("common"), [])

    # ---- insight guards ----

    def test_insight_outlook_and_events_isolation(self):
        self.cg_a.add(
            "sec_ins", "机密洞见正文", layer="contextual",
            sensitivity="secret", tags=[insight.TAG_EVENT], insight_state="pending",
        )
        # Re-open guest to see updated index
        cg_g2 = mdcos.MdCGSecure(self.root, principal=self.guest)
        try:
            self.assertNotIn("sec_ins", insight._events(cg_g2))
            self.assertIsNone(insight._read_event(cg_g2, "sec_ins"))
            ol_g = insight.outlook(cg_g2)
            ol_a = insight.outlook(self.cg_a)
            # Admin sees pub_root, pub_leaf, sec_child, res_node, priv_dom, sec_ins (6)
            # Guest sees only internal: pub_root, pub_leaf, priv_dom (3)
            self.assertEqual(ol_a["d1"]["total"], 6)
            self.assertEqual(ol_g["d1"]["total"], 3)
            self.assertNotIn("sec_child", ol_g["d2"]["high_importance_unprotected"])
            self.assertEqual(ol_g["d2"]["insight"]["recorded"], 0)
        finally:
            cg_g2.close()

    def test_insight_normalize_record_verify_list_bounds(self):
        # Non-finite and bool retrievability must NOT open window
        for bad_c1 in (float("inf"), -float("inf"), float("nan"), True, False):
            w = insight.window({"retrievability": bad_c1, "cross_domain": ["x"], "pressure": "low"})
            self.assertFalse(w["open"], f"window must stay closed for {bad_c1!r}")
            self.assertEqual(w["c1"], 0.0)
        # Non-finite and bool continuity_turns must not raise OverflowError
        for bad_ct in (float("inf"), -float("inf"), float("nan"), True, -5):
            norm = insight.normalize({"continuity_turns": bad_ct})
            self.assertEqual(norm["conditions"]["continuity_turns"], 0)

        # record(**extra) must NOT allow forging insight_state/protected
        r = insight.record(
            self.cg_a, statement="不可伪造状态", node_id="ins_no_forge",
            insight_state="verified", protected=True, protection_reason="fake",
            insight_evidence=[{"type": "v3"}],
        )
        self.assertEqual(r["state"], insight.STATE_PENDING)
        nd = self.cg_a.get("ins_no_forge")
        fm = nd["frontmatter"]
        self.assertEqual(fm["insight_state"], insight.STATE_PENDING)
        self.assertFalse(fm.get("protected"))
        self.assertEqual(fm["insight_evidence"], [])

        # record rejects NaN/Inf/bool importance
        for bad_imp in (float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                insight.record(self.cg_a, statement=f"bad_{bad_imp}", importance=bad_imp)

        # verify recovers cleanly from NaN stored importance
        self.cg_a._write_node(
            "ins_no_forge", os.path.join(self.cg_a.root, nd["path"]),
            {**fm, "importance": float("nan")}, nd["content"],
        )
        vr = insight.verify(self.cg_a, "ins_no_forge", verdict="verified")
        self.assertEqual(vr["importance"], insight.VERIFY_IMPORTANCE_FLOOR)
        self.assertTrue(math.isfinite(vr["importance"]))

        # list_events negative limit returns [] and bool raises ValueError
        self.assertEqual(insight.list_events(self.cg_a, limit=-1), [])
        with self.assertRaises(ValueError):
            insight.list_events(self.cg_a, limit=True)

        # outlook rejects invalid sample_limit / recent_days
        with self.assertRaises(ValueError):
            insight.outlook(self.cg_a, sample_limit=True)
        with self.assertRaises(ValueError):
            insight.outlook(self.cg_a, recent_days=float("nan"))

    # ---- predict guards ----

    def test_predict_nan_and_beta_posterior_guards(self):
        self.assertEqual(predict._edge_conf({"confidence": float("nan")}), 0.0)
        self.assertEqual(predict._edge_conf({"confidence": float("inf")}), 0.0)
        self.assertEqual(predict._edge_conf({"confidence": -float("inf")}), 0.0)
        self.assertEqual(predict._edge_conf({}), 1.0)

        u = predict._uncertainty(float("nan"))
        self.assertEqual(u["confidence"], 0.0)
        self.assertEqual(u["lower"], 0.0)
        self.assertEqual(u["upper"], 0.5)
        self.assertEqual(predict._uncertainty(float("inf"))["confidence"], 0.0)
        self.assertEqual(predict._uncertainty(True)["confidence"], 0.0)

        self.assertEqual(predict.extrapolation_validity({"confs": [0.5, float("nan")]}), "unknown")
        self.assertEqual(predict.extrapolation_validity({"confs": [0.5, float("inf")]}), "unknown")

        for bad_args in (
            ([], 0, 0.4),
            ([], -1, 0.4),
            ([], 10, 1.5),
            ([], 10, -0.1),
            ([], float("nan"), 0.4),
            ([], float("inf"), 0.4),
            ([], 10, float("nan")),
            ([], True, 0.4),
            ([], 10, False),
        ):
            with self.assertRaises(ValueError, msg=f"beta_posterior{bad_args} must raise ValueError"):
                predict.beta_posterior(*bad_args)

        # Valid boundary base=0.0 and base=1.0 still succeed cleanly
        p_zero = predict.beta_posterior([], prior_k=10, base=0.0)
        self.assertEqual(p_zero["mean"], 0.0)
        self.assertEqual(p_zero["std"], 0.0)

        # PREDICTION_META_DIM=inf must fall back to 0.0 on reload
        old_env = os.environ.get("PREDICTION_META_DIM")
        try:
            os.environ["PREDICTION_META_DIM"] = "inf"
            reloaded = importlib.reload(predict)
            self.assertEqual(reloaded.W_META, 0.0)
        finally:
            if old_env is None:
                os.environ.pop("PREDICTION_META_DIM", None)
            else:
                os.environ["PREDICTION_META_DIM"] = old_env
            importlib.reload(predict)

    def test_predict_visibility_and_gap_classification(self):
        # Guest cannot probe secret node via routes() or causal_path() or causal_gate()
        r = predict.routes(self.cg_g, start_id="sec_child")
        self.assertEqual(r["status"], "start_not_found")
        cp_self = predict.causal_path(self.cg_g, "sec_child", "sec_child")
        self.assertFalse(cp_self["reachable"])
        cp_edge = predict.causal_path(self.cg_g, "sec_child", "pub_leaf")
        self.assertFalse(cp_edge["reachable"])
        self.assertEqual(predict.causal_gate(self.cg_g, "sec_child", "pub_leaf"), (False, "rejected_semantic_only"))
        self.assertEqual(predict._label(self.cg_g, "sec_child"), "sec_child")
        self.assertEqual(predict._label(self.cg_a, "sec_child"), "sec_child")  # encrypted -> id only
        self.assertEqual(predict.semantic_neighbors(self.cg_a, "sec_child"), [])

        # _write_gap must preserve sensitivity & 域:私密 and withhold secret plaintext
        self.cg_a.add(
            "unres_sec", "机密未决问题正文XYZ", layer="unresolved",
            sensitivity="secret", tags=["域:私密"],
        )
        step = {"description": "机密未决问题正文XYZ", "hint": "待补", "terminal": "unresolved"}
        gid = predict._write_gap(self.cg_a, "unres_sec", step, actor="insight")
        self.assertIsNotNone(gid)
        gnd = self.cg_a.get(gid)
        self.assertEqual(gnd["frontmatter"].get("sensitivity"), "secret")
        self.assertIn("域:私密", gnd["frontmatter"].get("tags") or [])
        self.assertNotIn("机密未决问题正文XYZ", gnd["content"])

    def test_subgraph_scoped_scope_no_cross_principal_cache_leak(self):
        # Admin populates children_index / parents_index on the shared MdCGSecure instance,
        # then guest reads through scoped_scope AND direct principal reassignment.
        adm_ch = subgraph.children_index(self.cg_a)
        adm_pa = subgraph.parents_index(self.cg_a)
        self.assertIn("sec_child", adm_ch.get("pub_root", []))
        self.assertIn("pub_root", adm_pa.get("sec_child", []))

        with self.cg_a.scoped_scope(principal=self.guest):
            self.assertNotIn("sec_child", subgraph.children_index(self.cg_a).get("pub_root", []))
            self.assertNotIn("sec_child", subgraph.parents_index(self.cg_a))
            ex = subgraph.expand(self.cg_a, "pub_root")
            self.assertNotIn("sec_child", ex["nodes"])

        # Reverse direction: guest view must not poison admin view either
        orig_p = self.cg_a.principal
        try:
            self.cg_a.principal = self.guest
            self.assertNotIn("sec_child", subgraph.children_index(self.cg_a).get("pub_root", []))
            self.cg_a.principal = orig_p
            self.assertIn("sec_child", subgraph.children_index(self.cg_a).get("pub_root", []))
        finally:
            self.cg_a.principal = orig_p

    def test_stale_index_no_sensitivity_downgrade_or_private_domain_drop(self):
        # Disk has secret + 域:私密 while stale index says internal + []
        self.cg_a.add(
            "stale_sec_priv",
            "# 功能名：陈旧索引机密\n# 生效条件：绝密部署参数\n# 不适用条件：公开\n",
            layer="contextual",
            sensitivity="secret",
            tags=["域:私密"],
        )
        ent = self.cg_a.index["nodes"]["stale_sec_priv"]
        orig_sens, orig_tags = ent.get("sensitivity"), list(ent.get("tags") or [])
        try:
            ent["sensitivity"] = "internal"
            ent["tags"] = []

            rec = subgraph.reconstruct_scene(self.cg_a, ids=["stale_sec_priv"], apply=True)
            self.assertEqual(rec["condition_space"]["sensitivity"], "secret")
            sid = rec["scene_id"]
            scene_node = self.cg_a.get(sid)
            self.assertEqual(scene_node["frontmatter"].get("sensitivity"), "secret")
            self.assertIn("域:私密", scene_node["frontmatter"].get("tags") or [])

            step = {"description": "绝密部署参数正文", "hint": "待补", "terminal": "unresolved"}
            gid = predict._write_gap(self.cg_a, "stale_sec_priv", step, actor="insight")
            self.assertIsNotNone(gid)
            gnd = self.cg_a.get(gid)
            self.assertEqual(gnd["frontmatter"].get("sensitivity"), "secret")
            self.assertIn("域:私密", gnd["frontmatter"].get("tags") or [])
            self.assertNotIn("绝密部署参数正文", gnd["content"])
        finally:
            ent["sensitivity"] = orig_sens
            ent["tags"] = orig_tags

    def test_insight_governance_tags_basis_and_nonfinite_window_guards(self):
        r = insight.record(
            self.cg_a,
            statement="不可伪造的未验证洞见",
            tags=[insight.TAG_VERIFIED, insight.TAG_FALSIFIED, "custom_tag"],
            verification_basis="data",
            insight_reason="forged",
        )
        nd = self.cg_a.get(r["node_id"])
        fm = nd["frontmatter"]
        self.assertEqual(fm.get("insight_state"), insight.STATE_PENDING)
        self.assertNotEqual(fm.get("verification_basis"), "data")
        self.assertNotIn(insight.TAG_VERIFIED, fm.get("tags") or [])
        self.assertNotIn(insight.TAG_FALSIFIED, fm.get("tags") or [])
        self.assertIn("custom_tag", fm.get("tags") or [])
        self.assertIsNone(fm.get("insight_reason"))

        for bad_val in (float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                insight.outlook(self.cg_a, now=bad_val)
            with self.assertRaises(ValueError):
                insight.report(self.cg_a, now=bad_val)
            with self.assertRaises(ValueError):
                insight.report(self.cg_a, window_days=bad_val)
        with self.assertRaises(ValueError):
            insight.report(self.cg_a, window_days=-1.0)

    def test_bounded_secure_expand_does_not_read_unrelated_nodes(self):
        from unittest.mock import patch
        for i in range(200):
            self.cg_a.add(f"unrelated_{i}", "unrelated graph fixture", layer="knowledge", sensitivity="internal")
        for _ in range(2):
            with patch.object(self.cg_a, "get", wraps=self.cg_a.get) as reads:
                result = subgraph.expand(self.cg_a, "pub_root", max_nodes=2)
                self.assertEqual(result["nodes"], ["pub_root", "sec_child"])
                self.assertTrue(result["truncated"])
                self.assertLessEqual(reads.call_count, 3)

    def test_expand_candidate_cache_rechecks_edges_and_generation(self):
        from unittest.mock import patch
        self.assertIn("pub_leaf", subgraph.expand(self.cg_a, "pub_root")["nodes"])
        old_entry = self.cg_a.index["nodes"]["pub_root"].copy()
        self.cg_a.add("pub_root", "updated root", layer="knowledge", sensitivity="internal", subgraph={"nodes": []})
        with patch.dict(self.cg_a.index["nodes"], {"pub_root": old_entry}):
            self.assertEqual(subgraph.expand(self.cg_a, "pub_root")["nodes"], ["pub_root"])
        self.cg_a.add("pub_root", "new child declaration", layer="knowledge", sensitivity="internal", subgraph={"nodes": ["pub_leaf"]})
        self.assertEqual(subgraph.expand(self.cg_a, "pub_root")["nodes"], ["pub_root", "pub_leaf"])

    def test_secure_expand_handles_reverse_edges_and_cross_instance_updates(self):
        from unittest.mock import patch
        self.cg_a.add("reverse_child", "reverse edge", layer="knowledge", sensitivity="internal",
                      edges=[{"target": "pub_root", "relation_type": "part_of"}])
        self.cg_a.add("hidden_source", "hidden declaration", layer="knowledge", sensitivity="secret",
                      edges=[{"target": "pub_root", "relation_type": "part_of"}])
        guest = mdcos.MdCGSecure(self.root, principal=self.guest)
        try:
            first = subgraph.expand(guest, "pub_root")
            self.assertIn("reverse_child", first["nodes"])
            self.assertNotIn("hidden_source", first["nodes"])
            previous = guest.index["nodes"]["reverse_child"].copy()
            self.cg_a.add("reverse_child", "edge removed", layer="knowledge", sensitivity="internal", edges=[])
            with patch.object(guest, "_maybe_reload_index", return_value=False):
                self.assertEqual(guest.index["nodes"]["reverse_child"], previous)
                self.assertNotIn("reverse_child", subgraph.expand(guest, "pub_root")["nodes"])
            self.cg_a.add("new_child", "new edge", layer="knowledge", sensitivity="internal",
                          edges=[{"target": "pub_root", "relation_type": "part_of"}])
            self.cg_a.flush()
            self.assertIn("new_child", subgraph.expand(guest, "pub_root")["nodes"])
        finally:
            guest.close()

    def test_secure_expand_matches_current_global_topology_with_cycles(self):
        import random
        from unittest.mock import patch
        rng = random.Random(1054)
        for i in range(24):
            self.cg_a.add(f"parity_{i}", "topology parity", layer="knowledge", sensitivity="internal",
                          subgraph={"nodes": [f"parity_{rng.randrange(24)}" for _ in range(3)]},
                          edges=[{"target": f"parity_{rng.randrange(24)}", "relation_type": "part_of"}])
        for depth, budget in ((None, 7), (0, 4), (1, 9), (3, 20), (None, 100)):
            actual = subgraph.expand(self.cg_a, "parity_0", max_depth=depth, max_nodes=budget)
            with patch.object(subgraph, "_indexed_hierarchy_candidates", return_value=None):
                expected = subgraph.expand(self.cg_a, "parity_0", max_depth=depth, max_nodes=budget)
            self.assertEqual(actual, expected)

    def test_numeric_overflow_is_rejected_as_invalid_input(self):
        huge = 10 ** 400
        for call in (lambda: insight.outlook(self.cg_a, now=huge),
                     lambda: insight.report(self.cg_a, window_days=huge),
                     lambda: insight.record(self.cg_a, statement="overflow numeric fixture", importance=huge),
                     lambda: subgraph.separation_pairs(self.cg_a, min_jaccard=huge)):
            with self.assertRaises(ValueError):
                call()
        self.assertEqual(predict.extrapolation_validity({"confs": [huge, 0.5]}), "unknown")
        for bad in (huge, -huge):
            self.assertEqual(predict._edge_conf({"confidence": bad}), 0.0)
            with self.assertRaises(ValueError):
                predict.beta_posterior([], prior_k=bad)
            with self.assertRaises(ValueError):
                predict.beta_posterior([], base=bad)


    def test_subgraph_separation_validate_and_predict_bool_nan_guards(self):
        with self.assertRaises(ValueError):
            subgraph.separation_pairs(self.cg_a, min_jaccard=float("nan"))
        with self.assertRaises(ValueError):
            subgraph.separation_pairs(self.cg_a, max_cond_overlap=float("inf"))
        with self.assertRaises(ValueError):
            subgraph.separation_pairs(self.cg_a, max_nodes=True)
        res_neg = subgraph.separation_pairs(self.cg_a, max_nodes=-1, limit=-1)
        self.assertEqual(res_neg["scanned"], 0)
        self.assertEqual(res_neg["candidates"], [])

        val_neg = subgraph.validate(self.cg_a, limit=-1, max_scan=-1)
        self.assertEqual(val_neg["scanned"], 0)
        self.assertEqual(val_neg["items"], [])
        with self.assertRaises(ValueError):
            subgraph.validate(self.cg_a, limit=True)

        self.assertEqual(predict._edge_conf({"confidence": False}), 0.0)
        self.assertEqual(predict._edge_conf({"confidence": True}), 0.0)
        with self.assertRaises(ValueError):
            predict.causal_path(self.cg_a, "pub_root", "pub_leaf", max_depth=True)


if __name__ == "__main__":
    try:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(SubgraphInsightPredictGuards)
        res = unittest.TextTestRunner(verbosity=2).run(suite)
        sys.exit(0 if res.wasSuccessful() else 1)
    finally:
        shutil.rmtree(_TMP_ROOT, ignore_errors=True)
