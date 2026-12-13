# -*- coding: utf-8 -*-
"""test_server_version.py · SERVER_VERSION 与包版本联动守卫（issue #42）

根因：md_cg/mcp_server.py 与 hive/hive_mcp/mcp_server.py 的 SERVER_VERSION
硬编码 "0.1.0"，从未随发版联动——MCP 握手 serverInfo.version 向客户端自报
假版本（外部用户实测：包 0.5.1 握手自报 0.1.0）。
修复：SERVER_VERSION 改为 _package_version() 动态读包根 package.json。

守卫断言：
  ① md_cg.SERVER_VERSION == package.json 的 version（动态联动）
  ② hive_mcp.SERVER_VERSION == 同一 package.json version（同族同源）
  ③ 两值 != "0.1.0"（防回退硬编码——当前发布版本必非 0.1.0）
  ④ _package_version 对坏路径回落 "0.1.0" 不抛（保底契约）
"""
import json
import unittest
from pathlib import Path
from unittest import mock

from md_cg import mcp_server

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]


class ServerVersion(unittest.TestCase):
    def test_mdcg(self):
        self.assertEqual(mcp_server.SERVER_VERSION, VERSION)
        self.assertNotEqual(mcp_server.SERVER_VERSION, "0.1.0")

    def test_hive(self):
        if not (ROOT / "hive/hive_mcp").exists() and not (ROOT / ".git").exists():
            self.skipTest("发行包未携带 Hive MCP")
        from hive.hive_mcp import mcp_server as hive_server
        self.assertEqual(hive_server.SERVER_VERSION, VERSION)
        self.assertNotEqual(hive_server.SERVER_VERSION, "0.1.0")

    def test_fallback(self):
        with mock.patch("builtins.open", side_effect=OSError("deny")):
            self.assertEqual(mcp_server._package_version(), "0.1.0")


if __name__ == "__main__":
    unittest.main()
