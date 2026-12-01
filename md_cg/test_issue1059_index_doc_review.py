"""End-to-end regression for reviewed document indexing under the default write gate."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from . import docindex, mcp_server, refindex, tokens
from .mdcos import MdCGOS, MdCGSecure, sign_review_attestation


class IndexDocReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        env = {key: value for key, value in os.environ.items()
               if not key.startswith("MDCG_")}
        env.update(MDCG_ROOT=str(root / "brain"), MDCG_DATA_ROOT=str(root / "data"),
                   MDCG_AUX_ROOT=str(root / "sidecar"), MDCG_STATE_ROOT=str(root / "state"),
                   MDCG_TOKEN_FILE=str(root / "tokens.json"), MDCG_REVIEW_CHANNELS="subagent",
                   MDCG_INGEST_ROOT=str(root / "docs"),
                   MDCG_SUSTAIN="0", MDCG_SLEEP="0")
        env_patch = patch.dict(os.environ, env, clear=True)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        writer = tokens.issue("designer", actor="document-indexer")["token"]
        self.graph = MdCGSecure(env["MDCG_ROOT"], principal=tokens.verify_token(writer))
        self.addCleanup(self.graph.close)
        self.docs = root / "docs"
        self.docs.mkdir()
        guide = "# Guide\nFirst section.\n\n## Setup\n" + "Follow the setup steps. " * 12
        (self.docs / "guide.md").write_text(guide, encoding="utf-8")

    def index(self, **options):
        args = {"op": "index_doc", "path": str(self.docs), "incremental": True, **options}
        msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "cg", "arguments": args}}
        output = io.StringIO()
        with redirect_stdout(output):
            mcp_server._serve_line(self.graph, msg)
        result = json.loads(output.getvalue())["result"]
        return result["isError"], json.loads(result["content"][0]["text"])

    def test_reviewed_retry_and_unchanged_file(self):
        for options in ({}, {"reviewed_by": ["reflect"]}):
            is_error, result = self.index(**options)
            self.assertTrue(is_error)
            self.assertIn("AccessDenied", result["error"])
            self.assertFalse(refindex.Ledger(self.graph.root).load()["files"])

        token = tokens.issue("reflect", actor="document-reviewer")["token"]
        is_error, result = self.index(reviewed_by=[{"token": token}])
        self.assertFalse(is_error, result)
        self.assertTrue(result["ok"])
        self.assertEqual(result["indexed"], 2)
        self.assertEqual(result["skipped_unchanged"], 0)
        for node_id in result["ids"]:
            node = self.graph.get(node_id)
            self.assertEqual(node["frontmatter"]["layer"], "knowledge")
            self.assertNotIn("reviewed_by", node["frontmatter"])
            self.assertNotIn(token, json.dumps(node))

        is_error, result = self.index()
        self.assertFalse(is_error, result)
        self.assertTrue(result["ok"])
        self.assertEqual((result["indexed"], result["skipped_unchanged"]), (0, 1))

        path = self.docs / "guide.md"
        with path.open("a", encoding="utf-8") as source:
            source.write("\nUpdated setup instructions.\n")
        is_error, result = self.index(layer="contextual", reviewed_by=[])
        self.assertTrue(is_error)
        self.assertIn("knowledge", result["error"])
        self.assertFalse(refindex.Ledger(self.graph.root).is_fresh(path.name, str(path)))
        is_error, result = self.index(reviewed_by=[{"token": token}])
        self.assertFalse(is_error, result)
        self.assertEqual(result["indexed"], 2)

    def test_partial_review_keeps_file_retryable(self):
        path = self.docs / "guide.md"
        sections = docindex.extract(path.read_text(encoding="utf-8"), path=path.name)
        first, second = [docindex.node_id(item) for item in sections]
        reviews = [sign_review_attestation("", "reflect", "document-reviewer", node_id=node_id)
                   for node_id in (first, second)]
        is_error, result = self.index(reviewed_by=reviews[:1])
        self.assertTrue(is_error)
        self.assertIn("AccessDenied", result["error"])
        self.assertIsNotNone(self.graph.get(first))
        self.assertIsNone(self.graph.get(second))
        self.assertFalse(refindex.Ledger(self.graph.root).load()["files"])
        is_error, result = self.index(reviewed_by=reviews)
        self.assertFalse(is_error, result)
        self.assertEqual(result["ids"], [first, second])

    def test_plain_graph_rejects_review_metadata(self):
        graph = MdCGOS(str(self.docs.parent / "plain"))
        self.addCleanup(graph.close)
        path = self.docs / "guide.md"
        sections = docindex.extract(path.read_text(encoding="utf-8"), path=path.name)
        with self.assertRaisesRegex(ValueError, "MdCGSecure"):
            refindex.add_items(graph, sections, kind="doc_ref", root=str(self.docs),
                               reviewed_by=["reflect"])
        self.assertIsNone(graph.get(docindex.node_id(sections[0])))


if __name__ == "__main__":
    unittest.main()
