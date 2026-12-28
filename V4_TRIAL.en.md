# Single-persona preview for Windows

**This guide applies to the separate V4 trial build.** V4 identifies the redesign plan. The public 1.0.9 downloads keep their existing setup. Use synthetic examples in an isolated folder. This unsigned trial stores local data in plain text.

1. Extract the entire folder, keeping `_internal` and `lingshu-mcp.exe` beside **灵枢.exe**. Open **灵枢.exe** and choose **开始使用**. The first run creates a local instance.
2. Open **连接 AI**, choose the format your assistant accepts, then copy the MCP configuration into the assistant’s settings. Preserve existing servers. Reload the connection. Every format starts the same service. No user roles or separate approval server are required.
3. Ask the AI to remember that the reading group meets in the lobby on rainy days. Open **待我批准** and review the text and scope. Approve it, edit it before approval, or reject it. Approval permits storage without verifying the claim.
4. In a new chat, ask where the reading group meets when it rains. Work records carry over. Notes restricted to one chat stay there. Other work requires an explicit cross-work lookup. Use **工作身份** to check the match.
5. **人类批准** is the default. Choose **完全访问** to allow future AI changes directly. Switch back at any time. Pending items still require a decision. Create a separate instance with **另一个人格** for another persona and copy its own configuration.

For assistants with separate fields, choose **按字段复制 · 本地命令**. In DSH 0.3.0-rc.5 web, open **插件**, enable **连接器** if the tab is missing, then choose **连接器** → **添加 MCP 服务器** → **本地命令**. Copy the name and program, then add one row for each of the two arguments. Leave the environment and working directory empty. Save, verify the executable path before confirming, and use **测试连接** in the server settings. No terminal commands are needed.

If tools are missing, check the extracted folder, copy the configuration again and reload. Expect seven tools. If a record is missing, refresh pending items and check its work name and scope. Keep local paths private. An external assistant may transmit data to its provider.

The Windows bundle needs no terminal or Python installation. The V4 logical journal limit is 64 MiB. The old default is 32 MiB. Keep the originals, index and backups together. Extract updates into a separate folder. If files are missing or incompatible, extract again or reopen the previous program. To stop a fresh trial, disable its MCP entry, close connected assistants and the workbench, keep both folders and restart the original setup. Separate instances do not sync.

## Optional upgrade and rollback rehearsal

1. Stop all writers. Use only a backed-up synthetic copy. Keep the previous program, data and permissions. Choose **旧版升级与回退**, then **是** and select the stopped copy. Review ownership and counts. Personal records become shared across that persona’s work. Handle each owner separately. Restricted history remains archived and unavailable to ordinary AI recall. Resolve ambiguous ownership and pending reviews in the previous version.
2. Choose a location outside the copy and confirm the backup. Check `灵枢升级/original` before switching. Use **打开已有记忆** to open `灵枢升级/instance`. Check the records and the default approval mode, then copy the new connection settings. Existing host settings stay unchanged.
3. To roll back, stop all writers again. Choose **旧版升级与回退**, then **否**. Select the same old copy and the existing `灵枢升级` folder. Confirm the freeze. Use **否** to resume after an interruption.
4. Verify both outputs before selecting one to continue. Keep `return/complete` for the full V4 history, private notes and pending decisions. Only a consecutive sequence of changes that preserve visibility can return to `return/previous`. Managed data still requires the original permissions. Never write to both copies.

[Public installation guide](INSTALL.md) · [Upgrade guide](UPGRADE.md) · [中文试用指南](V4_TRIAL.md)

<a id="dsh-quick-start"></a>
## The four fields in DSH

Use the separate **单人格试用版** preview with DSH 0.3.0-rc.5 web. The public **本机版** has a [different walkthrough](FIRST_MEMORY.md).

1. Extract the full preview, open **灵枢.exe** and click **开始使用**. Leave the launcher open. In the studio, go to **连接 AI** → **按字段复制 · 本地命令**.
2. Open **插件** → **连接器** in DSH. Enable the connector plugin if the tab is missing. Select **添加 MCP 服务器** → **本地命令**. If a server with the same name exists, check which persona it connects to before making changes.
3. Use **复制** beside each field. Click **添加参数** twice to add the two arguments on separate rows. Paste paths without adding quotes. Leave the working directory and environment variables empty.

| DSH field | Value from the studio |
| --- | --- |
| 名称 (name) | Defaults to `lingshu` |
| 启动命令 (command) | The full path to `lingshu-mcp.exe` in the extracted folder |
| 第 1 个参数 (argument 1) | `--instance` |
| 第 2 个参数 (argument 2) | The exact memory directory shown for this persona |

4. Click **保存**, check the executable path in the confirmation dialog, tick the box and click **保存并运行**. Open the server settings and select **测试连接**. Expect **7 tools**.
5. Start a new chat about the reading group. Ask the assistant to remember that it meets in the lobby on rainy days. Review the text under **待我批准** and click **批准**. In another chat, continue the same reading group work and ask for the original rainy-day arrangement.

If clipboard access is blocked, use `Ctrl+C` on the selected text. If the inbox was already open, click **待我批准** again or choose **刷新**. Check approval, work name and scope before changing permissions.

**A separate persona for another AI**　Save your edits and click **结束服务** in the launcher. Under **另一个人格**, choose **新建实例**, select an empty folder and review the plain-text storage prompt. Give the new configuration to the intended assistant. Check that the second argument points to the new folder. Names such as `reading` and `travel` can help distinguish servers. Renaming a server while keeping the same folder shares the original memories and permission setting.

**Opening a 1.0.9 personal workspace**　Use only a separate, backed-up test copy with all writers stopped. Under **打开已有记忆**, choose **打开文件夹** and select the folder containing `journal.json`. If offered the original studio, you can cancel or open it without converting the data or connecting the new MCP service. The original studio can still write to that copy.

Each persona needs one standard MCP server. The [original plugin workflow](INSTALL.md#history) still handles history import and automatic diary entries. Connecting the preview does not import previous chats.
