# Single-persona preview for Windows

**Use this guide if your home page shows 连接 DSH and 连接 Codex.** Public 1.0.9 downloads still use their original instructions. Use synthetic examples with this unsigned preview. Anyone who can read the local folder or a shared or synced copy can read the plain-text records.

## First use

1. Extract the whole folder. Open **灵枢.exe** and click **开始使用** (Get started). The workbench opens automatically.
2. Click **连接 DSH** or **连接 Codex** on the home page. When you see **已设置** (Set up), open that assistant. If it was running, quit and reopen it once. No form, clipboard, terminal or Python installation is needed.
3. Ask the assistant to remember that the reading group meets in the lobby on rainy days. Open **待我批准** (Pending approval), check the text and scope, then approve, edit before approval or reject.
4. In a new chat, ask the assistant to look up where the reading group meets when it rains. It should find the lobby after approval.

![Preview home page with two green buttons for DSH and Codex, and Human approval selected below.](images/preview-assistants.png)

## What the assistant can do

- Select only the assistants you want to use. Both buttons connect to the current persona and share its memory and permissions. Connected assistants can read memory. An online model may receive data from your computer.
- **人类批准** (Human approval) is the default. Pending and rejected changes stay out of recall. Approval allows storage without verifying the claim. Choose **完全访问** (Full access) to allow direct future changes. Switch back at any time. Pending items still require a decision.
- Each chat has its own work identity. Other work needs an explicit cross-work lookup. Notes restricted to a chat stay there. To use a separate persona, stop the workbench with **结束服务**, choose **另一个人格**, then create the instance in an empty folder. Select the intended assistant on the new home page. Confirm the switch if prompted. The previous memory stays in place.

<a id="dsh-quick-start"></a>
## Connections and troubleshooting

- **已设置** means the settings were written and checked. The assistant loads them at startup. Use the same computer account for both applications. If you move the program, click the update button on the new home page and reopen the assistant.
- To remove a connection, open **连接 AI** and click **断开** for that assistant. Confirm and restart the assistant. The workbench removes its own entry and keeps your memories. Closing the workbench alone may leave the assistant’s service running.
- If the settings are busy, quit the assistant and click **重新检查**. The workbench preserves unrecognized files and conflicting entries. Keep settings files, paths and records private when reporting a problem.
- If a record is missing, refresh **待我批准** and check work and scope under **工作身份**. Corrections affect future records. An assistant that loses its chat credentials cannot recover chat-only notes using just a name.
- Other clients can use the formats under **连接 AI** → **其他助手与高级选项**. DSH and Codex need only the home page. Historical imports and [automatic diaries](INSTALL.md#history) stay separate. Connecting does not import old chats.

The default instance lives under `Lingshu/default` in local application data. The V4 logical journal limit is 64 MiB. The old default is 32 MiB. Keep the originals, index and backups together. Extract updates into a new folder. Keep `_internal` and `lingshu-mcp.exe` with the program. If files are missing or incompatible, extract again or reopen the previous program.

To check a personal workspace from 1.0.9, stop all writers and use a separate, backed-up test copy. Choose **打开已有记忆** and select the folder containing `journal.json`. When prompted, you can cancel or open the original studio without converting the copy. The original studio can still write to it.

## Optional upgrade and rollback rehearsal

1. Stop all writers. Use only a backed-up synthetic copy. Keep the previous program, data and permissions. Choose **旧版升级与回退**, then **是** and select the stopped copy. Review ownership and counts. Personal records become shared across that persona’s work. Handle each owner separately. Restricted history remains archived and unavailable to ordinary AI recall. Resolve ambiguous ownership and pending reviews in the previous version.
2. Choose a location outside the copy and confirm the backup. Check `灵枢升级/original` before switching. Use **打开已有记忆** to open `灵枢升级/instance`. Check the records and the default approval mode, then select the assistant on the home page. Migration itself leaves assistant settings unchanged.
3. To roll back, disconnect the preview in **连接 AI**, then stop all writers again. Choose **旧版升级与回退**, then **否**. Select the same old copy and the existing `灵枢升级` folder. Confirm the freeze. Use **否** to resume after an interruption.
4. Verify both outputs before selecting one to continue. Keep `return/complete` for the full V4 history, private notes and pending decisions. Only a consecutive sequence of changes that preserve visibility can return to `return/previous`. Managed data still requires the original permissions. Never write to both copies.

[Public installation guide](INSTALL.md) · [Upgrade guide](UPGRADE.md) · [中文试用指南](V4_TRIAL.md)
