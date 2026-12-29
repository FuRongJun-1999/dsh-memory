# Lingshu 1.0.10 for Windows

[Download the Windows x64 ZIP](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu-1.0.10-windows-x64.zip) · [Release notes](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.10) · [Verify the download](INSTALL.md#先确认包的用途)

The release uses the same pack-3 tested on Windows. The launcher still shows **灵枢 1.0.10 · 单人格试用版**. The note packaged before publication reflects the status at build time. If you have the same pack-3 archive, you can keep using it. Start with fictional examples. The program is unsigned and stores plaintext locally. Anyone with access to the folder, a shared copy or a synced backup can read those records.

If you want to bring in personal test records from the public 1.0.9 release, go straight to [Upgrade and rollback](#upgrade-and-rollback).

## First use

1. Right-click the original ZIP, choose **Extract All**, and unpack it into a new folder on your desktop. Open **灵枢.exe** and click **开始使用** (Get started). The workbench opens automatically.
2. Click **连接 DSH** or **连接 Codex** on the home page. If the button names a drive, choose the DSH you normally open, e.g. **连接 DSH（D 盘网页版）** for the web edition on drive D. Once you see **已设置** (Settings saved), quit the assistant completely and reopen it as usual. In a new chat, ask the assistant to check the Lingshu tools and current permission without reading or writing memories. On first use, expect seven tools and **人类批准** (Human approval). If they are missing, see [Connections and troubleshooting](#connections-and-troubleshooting).
3. Ask the assistant to remember that the reading group meets in the lobby on rainy days. Open **待我批准** (Pending approval), check the text and scope, then approve, edit before approval or reject.
4. In a new chat, say “Continue the reading group work. Where do we meet when it rains?” Ask the assistant to check Lingshu. It should find the lobby after approval.

The public 1.0.10 release can reuse work with the same name. Give unrelated groups distinct names, such as “School reading group” and “Community reading group”. Keep session credentials out of notes and other chats. Reject any draft that appears to contain a credential.

![Version 1.0.10 home page with two green buttons for DSH and Codex, and Human approval selected below.](images/preview-assistants.png)

**Using the public package?** Open **待我批准**. If the request is missing, click **刷新** (Refresh). Click **拒绝** (Reject) on the misplaced request, then ask the assistant to resubmit it for the right task. For a person card, open **更多功能 → 联系人关系网 → 新建人物** in the workbench. Enter the name and click **建立人物卡**. The public MCP service can write contact notes but cannot create person cards. See [unreleased changes](#under-review).

## What the assistant can do

- Select only the assistants you want to use. Both buttons connect to the current persona and share its memory and permissions. Connected assistants can read memory. An online model may receive data from your computer.
- **人类批准** (Human approval) is the default. Pending and rejected changes stay out of recall. Approval allows storage without verifying the claim. Choose **完全访问** (Full access) to allow direct future changes. Switch back at any time. Pending items still require a decision.
- Each chat has its own work identity. Other work needs an explicit cross-work lookup. Notes restricted to a chat stay there. To use a separate persona, stop the workbench with **结束服务**, click **新建实例** next to **另一个人格**, then select an empty folder. Select the intended assistant on the new home page. Confirm the switch if prompted. The previous memory stays in place.

<a id="dsh-quick-start"></a>
## Connections and troubleshooting

- **Windows 限制了当前程序写入记忆** means Windows blocked the app from writing memory. Close the app. In File Explorer, use **Extract All** on the original ZIP to create a new folder on your desktop. Open **灵枢.exe** there. An assistant’s restricted working folder may block writes. Keep your data, permissions and lock files intact. Administrator access is unnecessary. If your desktop is also restricted, stop and report the message.
- **已设置** means the settings were saved. Start a new DSH chat and ask it to check for Lingshu tools and read the current permission mode. If the tools are missing, check the edition on the button. If it matches, stop and report the button label and how you open DSH. Leave your settings as they are.
- **The permission check works but a lookup returns `arguments`.** In the same chat, say “Retry `recall` once with the `conversation` from this chat’s `identity` result and the same `query`. If you haven’t called `identity` yet, use the current task name to do so first. Keep the session value private.” Leave permissions and the connection as they are. If the session has been revoked, start a new chat.
- **修复 DSH 连接** (Repair DSH connection) appears when an earlier preview connected the system default edition. To use the web edition instead, select Repair for the right drive and confirm. Lingshu connects it first and then removes its own old connection for this persona. Your memories and other settings stay in place. To keep using the default edition, expand **我用的是系统默认版 DSH**.
- **更新连接** (Update connection) applies when moving Lingshu. Use the same computer account for both applications. If you move the program, click **更新 DSH 连接** or **更新 Codex 连接** on the new home page and reopen the assistant.
- To remove a connection, open **连接 AI** and click **断开** for that assistant. Confirm and restart the assistant. The workbench removes its own entry and keeps your memories. Closing the workbench alone may leave the assistant’s service running.
- If the settings are busy, quit the assistant and click **重新检查**. The workbench preserves unrecognized files and conflicting entries. Keep settings files, paths and records private when reporting a problem.
- If a record is missing, refresh **待我批准** and check work and scope under **工作身份**. Corrections affect future records. An assistant that loses its chat credentials cannot recover chat-only notes using just a name.
- Other clients can use the formats under **连接 AI** → **其他助手与高级选项**. DSH and Codex need only the home page. Historical imports and [automatic diaries](INSTALL.md#history) stay separate. Connecting does not import old chats.

The default instance lives under `Lingshu/default` in local application data. The V4 logical journal limit is 64 MiB. The old default is 32 MiB. Keep the originals, index and backups together. Extract updates into a new folder. Keep `_internal` and `lingshu-mcp.exe` with the program. If files are missing or incompatible, extract again or reopen the previous program.

## Keeping your data when removing the program

Disconnect each assistant you connected. Restart it and check that this connection’s seven tools have disappeared in a new chat. To remove the portable application, click **结束服务** first. Check that the memory folder, older copies and backups are outside the extracted program folder. If you are unsure, keep the entire folder. [Older, separately registered services](MCP.md#old-disconnect) have their own controls.

## Upgrade and rollback

**Using the old 0.12.1 plugin?** Upgrading does not move its pending requests. If you already see the same requests in a signed-in DSH web session, open **灵枢 → 首次使用 → 读取待审批与结果**. Check each request and its receipt. If you only have Desktop 0.4.0-rc.1, see a different list or still get 403, keep the original queue intact. [Details in Chinese](UPGRADE.md#old-approval)

### From the public 1.0.9 release

1. Close the previous app and any assistants. Keep the previous program and its data. Extract 1.0.10 into a new folder on your desktop. Open **灵枢.exe** and select **从 1.0.9 升级** (Upgrade from 1.0.9).
2. Select the folder that holds your old personal test records once. Check the count, confirm the backup, then confirm the switch. Lingshu chooses the backup location, checks the copy and opens the upgraded workspace. Personal records become available to all work under that persona. If you cancel the switch, select **继续升级** (Resume upgrade) later.
3. Click **连接 DSH** or **连接 Codex** on the home page and reopen the assistant. A change of persona needs confirmation. Next time, **开始使用** opens the upgraded records. **独立默认实例** opens the separate default workspace.

### Roll back to the 1.0.9 data format

Quit your assistants. In the launcher, select **结束服务** (Stop service), then **退回 1.0.9** and confirm. Lingshu freezes this instance, keeps a complete snapshot, tries to remove the connections it manages for this instance and opens the old workspace. Select **打开旧版记忆** to reopen it. After an interruption, follow **继续回退** (Resume rollback) or **完成断开** (Finish disconnecting).

If you moved an assistant or changed how it starts, the public release may miss an old connection. Reopen that assistant and check its tool list and connection status. If it still points to the frozen instance, stop writing, keep both copies and report the issue. Leave configuration files and other personas intact.

The 1.0.10 program stays installed. Rollback opens the old-format copy (**旧版副本**). **带回** counts consecutive compatible changes applied there. Once a change cannot be represented, later batches also stay in the complete snapshot (**新版完整副本**). Even an approved common note written by an assistant can stay only in that snapshot. To check it, click **打开已有记忆 → 打开文件夹** and choose the complete snapshot shown in the result. Look under **待我批准** for items counted as **待处理**. Rollback leaves them pending. Keep writing on just one side. To run the original 1.0.9 program, close the workbench and open the copy you kept. The public release lacks the new connection buttons.

**Before upgrading again in the public 1.0.10 release**, check both copies and keep them. The next upgrade reads the old-format copy. Changes and pending requests unique to the complete copy stay there.

### Switching between preview programs

Some early previews displayed 1.0.9. If yours already has the connection buttons, skip migration. Close the app and your assistants, open 1.0.10 from the new folder and click **开始使用**. When prompted, click **更新 DSH 连接** or **更新 Codex 连接**, confirm and restart that assistant. Follow the same steps when switching back to a previous preview with these buttons.

To end a fresh trial without imported data, open **连接 AI**, disconnect the assistant and confirm. Quit the preview and the assistant. Your original 1.0.9 data stays in place.

### Other cases

- To open an old personal test copy without converting it, keep the original, stop all writers, click **打开文件夹** beside **打开已有记忆** and select the copy. The previous workspace can still write to it.
- Managed accounts, shared records and previous migration folders use **其他升级选项**. Review each owner and their existing permissions. Restricted history stays archived and unavailable to ordinary AI recall. Stop if the app reports unresolved reviews, duplicates, changed source records or damaged backups. Keep all copies.

[Public installation guide](INSTALL.md) · [Upgrade guide](UPGRADE.md) · [中文试用指南](V4_TRIAL.md)

<a id="under-review"></a>
## Changes missing from the public download

[Engineering PR #307](https://github.com/FuRongJun-1999/dsh-lingshu-memory/pull/307) has [merged into the source tree](https://github.com/FuRongJun-1999/dsh-lingshu-memory/commit/eddae049abc06878fb08250aa8a004b490eb45c3). These changes are still missing from the 1.0.10 download. The test build also displays 1.0.10. Keep it separate.

- **An approval is in the wrong place.** In the same chat and task, ask the assistant to cancel its pending request and resubmit for the right task. Check the replacement and approve it once. Cancellation cannot remove a saved note. After changing tasks or chats, you can still reject the original in the workbench.
- **Create a person card.** Ask for a card with a name, an optional note and aliases. Check **将新建人物卡**, then approve. To approve your edits, click **保存修改并批准**. To restore the original fields, click **还原修改**. This affects only the selected request and leaves it pending. Use **查看人物卡** to open that exact card, even if another person has the same name. Ordinary contact notes remain separate.
- **Paused or missing information.** The assistant can see whether memory is paused. To resume, click **恢复记忆**. Pending items remain. A result marked `related` has no full query phrase in its title or body. Check the original before drawing conclusions.
- **Dates.** The calculator covers the next 366 days, starting tomorrow. Try 下周五 (next Friday) or 明天 (tomorrow). To use today, select the deadline directly in **约定期限**.
- **Before rollback**, review where each change will go. **旧版和新版都有** means both copies keep the change. **只在新版完整副本** means only the complete snapshot keeps it. **待批准** requests remain pending in that snapshot. If a request changes, review the updated list. After a quick rollback the old-format copy opens by default. Click **结束服务 → 打开新版完整副本** to check the snapshot. The launcher identifies the active copy. Continue writing in only one copy since later changes do not sync.
- A new chat starts separate work even if the name matches. Ask explicitly to continue. If several entries match, open **工作身份 → 选择已有工作**, choose by name and time, then click **继续这项工作**. Ask again in the current chat. Existing notes stay in place and other chats’ private notes stay private.
- The approval page refreshes automatically. Pending drafts stay hidden from assistants. Approval permits storage. When two saved notes share a title but differ in content, the assistant is asked to check both originals. Formally disputed records are withheld.
- Session credentials belong only to their original chat. Automatic checks can miss fragments across records or text in other encodings. If one may have leaked, check the name and time under **工作身份 → 会话与匹配依据**, click **停用会话** and confirm. Revocation is permanent. You can still reject pending requests from that chat. You can no longer approve them. A fresh chat receives a new credential and cannot inherit private notes from the old window.
- Startup checks the full extracted file list. The build also checks both programs and the workspace files against the same source. Simulated clicks and confirmations run in a separate developer test program. Rollback checks each managed connection. After quitting the assistant, use **完成断开** to retry. The upgrade record stores the original assistant folder locations and directory IDs locally. It excludes configuration contents and stays out of AI memory. Older upgrades may lack this history, so only discoverable locations can be checked.
- Rollback also checks DSH profiles. It leaves manual entries and other personas in place. If you see **确认原位置已删除？**, choose **是** only if you deleted the folders shown. Otherwise, choose **否**, restore the original location and retry **完成断开**. Confirming a missing folder records your decision. Lingshu still warns that some connections could not be verified.

### Additional changes being tested

- **After writing in the complete copy**, choose **再次升级** or **继续升级**. If that copy has changed, click **打开新版完整副本** to keep using it or **仅升级旧版副本** to upgrade only the old-format copy. Use **上次的完整副本** to find the retained copy afterwards. Select **暂不选择** to cancel. The copies stay separate.

- **Which chat is this?** In the original chat, ask “Show only the Lingshu chat label. Keep the credential private.” Compare **聊天标记** under **工作身份 → 会话与匹配依据**, on the pending request or in the revocation dialog, even when the names and times match.
- **If a request changes while you edit it**, check the message on its card. Unavailable sources block approval. Edits and selections stay in place when the chat is revoked. A notice tells you if someone cancels or processes the request elsewhere. Unsaved changes to removed requests are discarded. **还原修改** restores just that request. Untouched fields keep their original line breaks.
- **Did that request go through?** In the same chat and task, ask “Check the last request without resending it.” The assistant can use the original receipt to check that one request. If it is still being saved, wait and check again. If the result is unknown, check pending requests and saved records before submitting anything else.
- **Several cards share a name.** Return to **待我批准** and use the note and short code to choose **查看人物卡**. The shortcuts last for this workbench session. After a page reload, a pause or a restart, click **联系人 → 打开关系网**. The sidebar counts ordinary contact records. Even if it shows zero, you can still find your saved cards in the network.

<details>
<summary>See the chat labels, an edited request and two cards with the same name (test build only)</summary>

These screenshots come from one practice session. Click to enlarge. The last chat on the first screen has the same label as the request on the second. Check the note and short code before opening a card on the third.

| 1. Identify the chat | 2. Check the request | 3. Open the right card |
| --- | --- | --- |
| <a href="images/trial-chat-labels.png"><img src="images/trial-chat-labels.png" width="260" alt="Three chats share a name but have distinct labels"></a> | <a href="images/trial-edit-card.png"><img src="images/trial-edit-card.png" width="260" alt="A card request shows the originating chat label and an inline edit reminder"></a> | <a href="images/trial-approved-cards.png"><img src="images/trial-approved-cards.png" width="260" alt="Two approved cards named 沈青 have distinct notes and codes"></a> |

</details>
