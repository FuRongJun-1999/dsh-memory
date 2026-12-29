# Lingshu 1.0.10 for Windows

**Have the 1.1.0 review build?** [Use the separate walkthrough](#under-review). The downloads below are for 1.0.10.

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

**Adding a to-do in 1.0.10.** Open **计划日历 → 新建安排** in the workbench. Select **任务**, fill in the title and project, then click **创建安排**. The public assistant cannot create a plan yet. Existing notes stay where you saved them.

## What the assistant can do

- Select only the assistants you want to use. Both buttons connect to the current persona and share its memory and permissions. Connected assistants can read memory. An online model may receive data from your computer.
- **人类批准** (Human approval) is the default. Pending and rejected changes stay out of recall. Approval allows storage without verifying the claim. Choose **完全访问** (Full access) to allow direct future changes. Switch back at any time. Pending items still require a decision.
- Each chat has its own work identity. Other work needs an explicit cross-work lookup. Notes restricted to a chat stay there. To use a separate persona, stop the workbench with **结束服务**, click **新建实例** next to **另一个人格**, then select an empty folder. Select the intended assistant on the new home page. Confirm the switch if prompted. The previous memory stays in place.

<a id="dsh-quick-start"></a>
## Connections and troubleshooting

- **Windows 限制了当前程序写入记忆** means Windows blocked the app from writing memory. Close the app. In File Explorer, use **Extract All** on the original ZIP to create a new folder on your desktop. Open **灵枢.exe** there. An assistant’s restricted working folder may block writes. Keep your data, permissions and lock files intact. Administrator access is unnecessary. If your desktop is also restricted, stop and report the message.
- **已设置** means the settings were saved. Start a new DSH chat and ask it to check for Lingshu tools and read the current permission mode. If the tools are missing, check the edition on the button. If it matches, stop and report the button label and how you open DSH. Leave your settings as they are.
- **The permission check works but a lookup returns `arguments`.** In the same chat, say “Retry `recall` once with the `conversation` from this chat’s `identity` result and the same `query`. If you haven’t called `identity` yet, use the current task name to do so first. Keep the session value private.” Leave permissions and the connection as they are. If the session has been revoked, start a new chat.
- **Two work names in one chat.** Stop saving and ask the assistant to check the work name using only the original session in this chat. Keep the credential private. The public build does not warn when a second session is opened. Check the work name in **待我批准** and reject any misplaced request before asking for a replacement.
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

## 1.1.0 review build, not yet released

[Public build](#first-use) · [中文](V4_TRIAL.md#under-review) · [Engineering PR #309](https://github.com/FuRongJun-1999/dsh-lingshu-memory/pull/309) · [Upgrade and return to 1.0.10](#preview-upgrade)

**Use these steps only if you already have the 1.1.0 review build.** The public download still installs 1.0.10. Check the version in the launcher. Use a separate test environment with fictional data. This build is unsigned. Records and backups are stored as plain text. Online assistants may send context to their model provider. DSH and Codex require no separate plugin, Python installation or configuration.

### Try it in four steps

1. Choose **Extract All**, pick a new empty folder and open **灵枢.exe → 开始使用**. If you see an upgrade prompt, cancel and read [the upgrade instructions](#preview-upgrade) first.
2. Choose **连接 DSH** or **连接 Codex**. If you have several copies, choose the one you actually open. Wait for **已设置**, quit the assistant completely, reopen it and start a new chat. Say “Check only whether Lingshu is available and report my current memory permission. Do not read or write memories.” A fresh instance should say **人类批准** (human approval). Some DSH versions group all seven tools under a single entry. Ask the assistant to check inside it. If missing, [check the connection](#connections-and-troubleshooting) before proceeding.
3. Ask “For our book club, remember that if it rains we meet upstairs.” Open **待我批准**. Leave the request pending. In the original chat say “Correct the pending note. If it rains we meet in the ground-floor lobby.” The same card should refresh. Expand its history, check the latest text and scope, then click **批准**.
4. Open a new chat. Ask “Continue the book club project. Look up the earlier work and tell me where to meet if it rains.” Expect the ground-floor lobby. Under **工作身份**, the two chats should have different labels.

### One persona across chats

On the home page, select **选择人格 → 使用默认人格**. Edit the complete text or individual sections, or import text if you wish. Choose **查看并核对** to review your edits. Choose **我已核对，确认启用** only if you agree. You can use memory without adding any personal instructions. Restart the assistant and open a new chat after changing the persona. Old chats may still contain earlier instructions. Third-party clients decide whether to include MCP server instructions in the first turn.

The **人格** page shows the evidence and impact of growth proposals. You can decline a proposal or review an earlier version for restoration. Only the owner can activate, change, deactivate or restore a persona, including in full access mode. Automatic checks can reject some clear conflicts with the fixed values from *Intelligence Theory 3.4*. Review the meaning yourself.

Each real chat gets one work identity. Change topics freely. A project is a matter (**事项**). If several matters share a name, choose the intended one in **待我批准** or create a distinct one. A new chat can consult earlier shared results while keeping its own identity. To use a separate persona, end the current service, choose **另一个人格 → 新建实例** and connect the desired assistant to that instance only.

| Label | Chats with access |
|---|---|
| 人格共同 | Chats using this persona |
| 工作范围 | The originating work identity, with saved results available for explicit cross-chat requests |
| 本会话 | The original chat only |

In the diary, library, contacts and search, filter by scope or author and open an entry to check its source. **工作记忆** refers to the task progress tree. Use **工作范围** to find regular notes with work scope.

### Approval, verification and corrections

- **人类批准** requires an individual decision for ordinary changes. **完全访问** applies future ordinary changes directly. Switching modes does not approve old requests.
- Ask the original chat to check the status of a single request, revise it or cancel it. Another chat cannot inspect your drafts. An edited approval stays on screen and an outdated approval must be reviewed again. **还原修改** only reverts the selected edit.
- **已保存 · 待核实** means saved and awaiting verification. Open the record, choose **我来核对**, compare the original and evidence, then tick **我已核对这条内容和依据，确认无误** and choose **确认核对并保存新版本**. Closing without confirming keeps the current version. Independent review and task acceptance remain separate.
- Open **事项 → 纠错和整理** to correct an error, record an actual change, reclassify or split. Review affected records, relationships and tasks before moving or renaming. If dependencies are unclear, stop and review. Different notes with the same title prompt a check. Disputed material stays available for investigation.
- If a credential may have leaked, compare the chat label under **工作身份 → 会话与匹配依据** and select **停用会话** for that chat only. This cannot be undone. Its pending requests can only be rejected.

### Tasks and reminders

Ask “Remind me tomorrow at 10 to check the book club index.” Once approved, open **任务**. Select the task and choose **更新进展**. Record what happened, any blocker and the next step. Successive updates to the same pending task stay together. **排期历史** shows earlier schedules. **取消任务** stops the task and its reminders, preserving its history. A delivery may still need independent acceptance.

For Windows reminders after closing the page, choose **开启本机提醒**. A notification only prompts you to open Lingshu. It does not include private task text, launch a model or execute the task. Dates with no time default to 09:00 UTC+8. After a reboot, reminders resume when you next open the workbench or connect the service. A missed reminder can be delivered within a day. Windows settings can hide it. Use **关闭本机提醒** to disable it.

### People and experience

Ask for a person card with a name, description and any aliases. Review **将新建人物卡** and click **批准** or **保存修改并批准**. **查看人物卡** opens that specific card. **联系人 → 打开关系网** helps find it later, even if the ordinary contacts count is zero. Use **人物** to check card numbers, source records, relationships and experiences before combining, splitting or undoing a change. Matching names alone do not merge people. Persona-wide **自我六问** and individual project reviews remain separate.

<details>
<summary>See six screenshots from setup through verification</summary>

The first two screens show a regular window and the last four show a narrow window. All six use the same 1.1.0 build. Match the chat label in step 3 to the one in step 4. Select an image to enlarge it.

| 1. Home and access | 2. Review the persona |
| --- | --- |
| <a href="images/1.1-tour-home-1366.png"><img src="images/1.1-tour-home-1366.png" width="371" alt="The first launch defaults to human approval"></a> | <a href="images/1.1-tour-persona-1366.png"><img src="images/1.1-tour-persona-1366.png" width="371" alt="Read the fixed principles and the default persona before confirming"></a> |

| 3. Revise a request | 4. Compare chats |
| --- | --- |
| <a href="images/1.1-tour-draft-390.png"><img src="images/1.1-tour-draft-390.png" width="222" alt="The original chat changed the meeting point from upstairs to the lobby before approval"></a> | <a href="images/1.1-tour-chats-390.png"><img src="images/1.1-tour-chats-390.png" width="222" alt="Two separate chat labels and the author of the approved work"></a> |

| 5. Resume a task | 6. Verify a record |
| --- | --- |
| <a href="images/1.1-tour-task-390.png"><img src="images/1.1-tour-task-390.png" width="222" alt="The task is blocked on a draft and the next step is to ask tomorrow"></a> | <a href="images/1.1-tour-verify-390.png"><img src="images/1.1-tour-verify-390.png" width="222" alt="The owner reviews the original and its evidence before deciding whether to confirm"></a> |

</details>

<a id="preview-upgrade"></a>
### Using older versions

**Upgrading from the public 1.0.10 build**

Windows sometimes shows a shorter name for the same folder. Lingshu checks whether it is the original location. You can leave the folder name and files as they are. If the app says the location has changed, cancel, check the original folder and keep the backup.

1. Close the old app and your assistants. Keep the old app and its data. Extract 1.1.0 into a new, empty folder, run **灵枢.exe** and select **开始使用**. For a separate persona, use **打开已有记忆 → 打开文件夹** and choose its original folder.
2. Review the location, number of revisions, chats, pending requests and access mode. Full access stays on if you had enabled it. Cancel to leave everything in place. Confirm to keep a backup beside the original folder and work on a separate copy. The original stays frozen while the new copy is active.
3. The app switches verified connections that it previously created for this persona. Restart your assistants and check the tools and access mode in a new chat. If a connection was left unchanged, review it in **连接 AI**. Custom settings, other personas and unverified programs stay untouched.
4. Open **工作身份** and choose a chat by its code under **按原聊天查看**. A new chat cannot take over private records or pending drafts. Under **任务**, open **排期历史** to check earlier schedules. Review relationships and experiences under **人物**.

**Returning to 1.0.10**

Close your assistants. In the launcher showing the local address, select **退回 1.0.10**. Check both locations, access modes, record counts and pending items. Once you confirm, the original folder returns to its pre-upgrade state. All new records, requests, persona changes and settings stay in the complete 1.1.0 copy. The app attempts to restore verified old connections you have kept. Reopen the saved 1.0.10 app and restart your assistants.

When you next open 1.1.0, check what changed on each side. Choose **继续使用新版完整副本** to continue from the complete copy or **仅升级旧版副本** to upgrade the old data again. Both copies remain available and are never merged automatically. You can also open the retained copy separately with **单独查看新版完整副本** or cancel with **暂不选择**. The separate copy is writable. Keep daily edits in one place. After an interruption, reopen the original entry and follow the prompts. Keep all folders and drives in place.

**For public 1.0.9 personal data**, [check the earlier steps](#upgrade-and-rollback). Inspect the destination of each batch before returning to the older format. After writing to both copies, choose **打开新版完整副本**, **仅升级旧版副本** or **暂不选择**. Keep both copies.

If files are missing, mixed or left over, extract the original ZIP into a fresh folder. Use the matching update or repair button. Keep custom settings and other personas. Do not confirm deletion for a drive that is temporarily unavailable.

The [earlier source changes](https://github.com/FuRongJun-1999/dsh-lingshu-memory/pull/307) and this review build are absent from the public 1.0.10 ZIP. The two examples below show an earlier test interface for calendar entries and cards. The older message about reminders describes that build. In 1.1.0 enable local reminders under **任务**. Follow the instructions above for chat identity and pending edits.

<details>
<summary>Follow a to-do into the calendar (earlier test build)</summary>

The reading group task starts without a date. Click **查看计划** after approval. Set the date, optionally fill in the owner, then click **保存安排**. The last image shows the reopened task.

| 1. Check the task and work name | 2. Open the approved task | 3. Set a date and save |
| --- | --- | --- |
| <a href="images/trial-plan-pending.png"><img src="images/trial-plan-pending.png" width="260" alt="Pending proof check for the reading group"></a> | <a href="images/trial-plan-approved.png"><img src="images/trial-plan-approved.png" width="260" alt="The button opens this approved plan"></a> | <a href="images/trial-plan-scheduled.png"><img src="images/trial-plan-scheduled.png" width="260" alt="Saved date and owner in the workbench calendar"></a> |

</details>

<details>
<summary>See the chat labels, an edited request and two cards with the same name (earlier test build)</summary>

These screenshots come from one practice session. Click to enlarge. The last chat on the first screen has the same label as the request on the second. Check the note and short code before opening a card on the third.

| 1. Identify the chat | 2. Check the request | 3. Open the right card |
| --- | --- | --- |
| <a href="images/trial-chat-labels.png"><img src="images/trial-chat-labels.png" width="260" alt="Three chats share a name but have distinct labels"></a> | <a href="images/trial-edit-card.png"><img src="images/trial-edit-card.png" width="260" alt="A card request shows the originating chat label and an inline edit reminder"></a> | <a href="images/trial-approved-cards.png"><img src="images/trial-approved-cards.png" width="260" alt="Two approved cards named 沈青 have distinct notes and codes"></a> |

</details>
