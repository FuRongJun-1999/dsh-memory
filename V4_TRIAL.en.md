# Single-persona preview for Windows

**This guide applies to the separate V4 trial build.** V4 identifies the redesign plan. The public 1.0.9 downloads keep their existing setup. Use synthetic examples in an isolated folder. This unsigned trial stores local data in plain text.

1. Extract the entire folder, keeping `_internal` and `lingshu-mcp.exe` beside **灵枢.exe**. Open **灵枢.exe** and choose **开始使用**. The first run creates a local instance.
2. Open **连接 AI**, choose the format your assistant accepts, then copy the MCP configuration into the assistant’s settings. Preserve existing servers. Reload the connection. Every format starts the same service. No user roles or separate approval server are required.
3. Ask the AI to remember that the reading group meets in the lobby on rainy days. Open **待我批准** and review the text and scope. Approve it, edit it before approval, or reject it. Approval permits storage without verifying the claim.
4. In a new chat, ask where the reading group meets when it rains. Work records carry over. Notes restricted to one chat stay there. Other work requires an explicit cross-work lookup. Use **工作身份** to check the match.
5. **人类批准** is the default. Choose **完全访问** to allow future AI changes directly. Switch back at any time. Pending items still require a decision. Create a separate instance with **另一个人格** for another persona and copy its own configuration.

If tools are missing, check the extracted folder, copy the configuration again and reload. Expect seven tools. If a record is missing, refresh pending items and check its work name and scope. Keep local paths private. An external assistant may transmit data to its provider.

Keep the old application and a complete offline backup. Leave old data in place. To stop the trial, disable its MCP entry, close connected assistants and the workbench, retain both folders, and restart the original setup. Trial changes do not flow back into the previous version. Migration of restricted data and rollback with new changes are still under test.

[Public installation guide](INSTALL.md) · [Upgrade guide](UPGRADE.md) · [中文试用指南](V4_TRIAL.md)
