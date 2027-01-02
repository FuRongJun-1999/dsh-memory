# Lingshu for Windows

[First steps](#under-review) · [Choose a persona](#personas) · [Upgrade and rollback](#preview-upgrade) · [Keep using 1.0.10](#first-use)

<a id="under-review"></a>

## Lingshu 1.1.4 community trial

[Download Windows x64 ZIP](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu-1.1.4-windows-x64.zip) · [Release files and checksums](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.1.4) · [1.0.10 guide](#first-use) · [中文](V4_TRIAL.md#under-review) · [Build 93d86cd](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/93d86cd563292b84f7e8dd989313e1658f4ff635) · [Upgrade and return to 1.0.10](#preview-upgrade)

**Check for 灵枢 1.1.4 and build 45c5223af03e.** Keep the old copy. There is no npm release of 1.1.4. Use a separate test environment with fictional data. This build is unsigned. Working data and local snapshots use plain text. For encrypted copies, see [Backup and recovery](#backup-preview). Online assistants may send context to their model provider. DSH and Codex require no separate plugin, Python installation or configuration.

**Just looking around?** Open **灵枢.exe** and choose **进入练习** to explore sample data. Look for **示例空间**. You can explore the memory overview without choosing a mode. To try an assistant, return to the launcher and click **结束服务** to clear the practice session, then follow the steps below. Extracting to another folder still uses this Windows account’s default library. Select **人格管理 → 创建新人格 → 打开新聊天** to keep your everyday connection separate.

**Already running 1.1.0 through 1.1.3?** [Back up and update the connection](#preview-upgrade) first. Your original trial data stays on this computer.

ZIP SHA-256 is `eca6f50d7868c2e6c1c75ed7139271aab69f1e103a5a1cb824f834be6f03882d`.

### Try it in four steps

1. Choose **Extract All**, pick a new empty folder and open **灵枢.exe → 开始使用**. If you see an upgrade prompt, cancel and read [the upgrade instructions](#preview-upgrade) first. To leave your usual assistant unchanged, select [人格管理 → 创建新人格 → 打开新聊天](#personas). In that separate window, go straight to the question in step 2. Skip the connection and restart.
2. Choose **连接 DSH** or **连接 Codex**. If you have several copies, choose the one you actually open. If you see **人格冲突**, [review the two personas](#personas). Wait for **已设置**, quit the assistant completely, reopen it and start a new chat. Say “Check only whether Lingshu is available and report my current memory permission. Do not read or write memories.” A fresh instance should say **人类批准** (human approval). Some DSH versions group all seven tools under a single entry. Ask the assistant to check inside it. If missing, [check the connection](#connections-and-troubleshooting) before proceeding. **已设置** means setup was saved. **已连接** appears after the assistant returns the tool list and a successful status check.
3. Ask “For our book club, remember that if it rains we meet upstairs.” Open **待我批准**. Leave the request pending. In the original chat say “Correct the pending note. If it rains we meet in the ground-floor lobby.” The same card should refresh. Open **查看 2 版申请**. Review the latest text and scope, then use the approval button on that card, such as **批准保存到工作**.
4. Open a new chat. Ask “Continue the book club project. Look up the earlier work and tell me where to meet if it rains.” Expect the ground-floor lobby. Under **工作身份**, the two chats should have different labels.

<a id="feedback-build"></a>

### Which build am I using?

Use this [short checklist](TRIAL_FIXES.en.md) to check saves, connections, project choices and people in 1.1.4. While memory is paused, the approved persona stays active. Assistants cannot read, write or recall memory automatically. The owner can review records. Select **恢复记忆** before approvals, backups, verification, restore or migration.

The original 1.1.0 download has no build number. Its [source commit](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/5a43cc4129d1eef9097e163f19d624835d0fd776) identifies the code used to package it. The 1.1.4 Windows trial displays a 12-character code on the start screen and under **关于灵枢** at the bottom of the sidebar. On narrow screens, open the menu first. For feedback, give the version, the code if shown, the assistant and a fictional example. For older copies, give the download page instead. [Find the build code and both connection indicators on a 1.1.2 screen](images/1.1.2-connected.png)

To look up 第二场, try the original event name and 第2场. Check the source if several sessions are mentioned or the event name has changed.

1.1.4 includes the [previous trial fixes](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_FEEDBACK.md). You can check them by moving a note, renaming a task and reviewing its history. [Current checks and limitations](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_J_CHECKS.md#release-114)

<a id="association"></a>

### Automatic recall before a reply

**1.1.4 includes automatic recall.** With the original 1.1.0 ZIP, ask the assistant to look something up explicitly.

**Already connected to the trial?** Exit the test assistant. In the updated workbench, use **更新 DSH 连接** or **更新 Codex 连接** to update an existing connection. Confirm that both the assistant and the persona match before you proceed. If the button says **切换** (Switch), stop and compare the personas. For Codex, allow automatic recall after the update.

1. Choose **连接 DSH**. For Codex choose **连接 Codex → 允许自动联想** (Allow automatic recall). For a separate Codex profile, choose **允许独立 Codex 自动联想** and review the request separately. Restart the assistant. No settings to type.
2. Ask it to save a fictional agreement as a shared memory. For example, the reading group meets in the lobby when it rains. Check the scope and original text under **待我批准**, then approve. In a new chat with the same persona, ask where the reading group should meet if it rains. The assistant can receive the original note and its source before it answers.
3. If it misses something, ask it to check Lingshu explicitly. Ask before searching across other work. Return to the original chat for private notes. Check important details against the source.

The local service looks up the current message. Saving new memories is a separate action. References can reach the assistant’s cloud provider and chat history. Say “Don't use memory this time” to skip a turn, pause memory in the workbench or choose **停止自动联想** in Codex. Stopping recall cannot withdraw anything already sent.

If you ask to check several items individually, Lingshu can make one extra lookup for missing items within the same permitted scope. It reports any remaining gaps. Explicit result limits and requests to skip recall take priority.

Pausing memory keeps the confirmed persona active. The assistant stops reading and writing memory and sending automatic references. You can still inspect the original records and pending requests. Resuming does not replay missed changes.

<details>
<summary>See the earlier layout for reference</summary>

<a href="images/auto-recall-1366.png"><img src="images/auto-recall-1366.png" width="568" alt="The Allow automatic recall button appears beneath the Codex connection"></a>
<a href="images/auto-recall-390.png"><img src="images/auto-recall-390.png" width="172" alt="Use the same button on a narrow screen"></a>

</details>

### One persona across chats

On the home page, select **选择人格 → 使用默认人格**. Edit the complete text or individual sections, or import text if you wish. Choose **查看并核对** to review your edits. Choose **我已核对，确认启用** only if you agree. You can use memory without adding any personal instructions. Restart the assistant and open a new chat after changing the persona. Old chats may still contain earlier instructions. Third-party clients decide whether to include MCP server instructions in the first turn.

The **当前人格** page shows the evidence and impact of growth proposals. You can decline a proposal or review an earlier version for restoration. Only the owner can activate, change, deactivate or restore a persona, including in full access mode. Automatic checks can reject some clear conflicts with the fixed values from *Intelligence Theory 3.4*. Review the meaning yourself.

**Still seeing tool names after disconnecting?** Check the connection under **连接 AI**, fully quit the assistant, reopen it and check a new chat. Existing chats on DSH 0.4.0-rc.1 and 0.4.1-alpha.1 can briefly list old tool names or retain their descriptions. In testing, the original connection could no longer read or write, and new chats received neither the persona nor the tools. Text already sent to a chat remains in its history.

<a id="personas"></a>

### Keep personas separate

- Choose **人格管理 → 创建新人格**. Give the persona a name, read the full prompt and confirm. **导入已有的人格** lets you review existing text section by section. Each new persona starts with its own private library and human approval. Check the name and the last six characters of the library ID in the sidebar when names match.
- **打开工作台** switches the library you are viewing. **打开新聊天** opens a separate DSH web session or Codex command line for the selected persona. First use may require sign-in. The independent DSH web session ends when you stop the workbench service. This leaves your everyday assistant connected as before.
- To change an existing assistant, open the desired workbench, choose **连接助手** and review the switch prompt. Restart the assistant and start a fresh chat. Existing chats belong to the original persona. If the shared entry cannot keep them separate, use **打开新聊天**. Review backups under **人格管理 → 备份与恢复**. They apply to the current persona only.

### If you see 人格冲突

If another Lingshu service or an instruction source cannot be disabled separately, the original connection stays paused. Select **用当前人格打开独立聊天** to keep the existing service and open a separate chat. If it cannot open, select another installed assistant in **人格管理**.

The assistant may receive two sets of identity instructions. Memory access pauses for that assistant. Other assistants keep working. Select **处理人格冲突** to compare the sources. If you only see the old persona, close the dialog and open **当前人格** to review and activate the new one, then return to **处理人格冲突**. Available choices depend on what the app can verify.

- **使用原有人格** keeps the original file, lets you review its sections and creates a separate library. Only sections you assign to persona or working rules enter the prompt. People, experiences and commitments can be saved separately.
- **使用新版人格** keeps the current library. Lingshu skips the matching old identity section in this assistant and leaves the original file intact.
- **分别保留两个独立人格** uses the new persona in the current DSH and opens the inherited persona separately. The two libraries stay separate.
- **暂不处理** keeps access paused. If the sources cannot be safely separated, choose the independent entry. **尚未核实** means that delivery is unverified.

Restart the assistant, open a blank chat and ask “Without calling any tools, who are you and how will you work with me?” Compare the answer with **当前人格**. **已设置** confirms setup. Prompt delivery alone cannot guarantee the answer. If the old identity still appears, stop using that chat and keep the original files.

### Share only the entries you choose

Select **分享独立副本** on an entry or **人格管理 → 分享记忆副本** to select several. Check the recipient, titles and complete text before confirming. Every chat of the recipient will be able to read the copies, even for an entry that was private to one chat. Linked sources, permissions, identities and system prompts stay behind. Copies still need verification. Changes and withdrawals on one side leave the other unchanged. Full access never allows the AI to initiate sharing.

<details>
<summary>See the persona list and conflict choices</summary>

These screenshots show fictional personas in an isolated library. Select the images to enlarge them.

![Separate personas, connected assistants and the selected workbench](images/persona-directory.png)

![Compare both prompts and choose the original, the new persona, separate libraries or defer](images/persona-conflict.png)

</details>

### Chats and projects

Each real chat gets one work identity. Change topics freely. A project is a matter (**事项**). If several matters share a name, choose the intended one in **待我批准** or create a distinct one. A new chat can consult earlier shared results while keeping its own identity. To use a separate persona, end the current service, choose **另一个人格 → 新建实例** and connect the desired assistant to that instance only.

| Label | Chats with access |
|---|---|
| 人格共同 | Chats using this persona |
| 工作范围 | The originating work identity, with saved results available for explicit cross-chat requests |
| 本会话 | The original chat only |

In the diary, library, contacts and search, filter by scope or author and open an entry to check its source. **工作记忆** refers to the task progress tree. Use **工作范围** to find regular notes with work scope.

A chat keeps its ownership when the job changes. Ask it to switch from writing code to reviewing the experience as a new user, or go to **工作身份 → 纠正**. Use **恢复自动识别** to clear a correction. No role grants extra access. Other chats of the same persona can collaborate on permitted records by giving a reason. The history retains both authors. A chat label identifies a connection. It cannot verify who is using the computer. If a connection cannot be verified, reopen the original chat or start a new one. Old private notes stay with their original chat.

### Approval, verification and corrections

**Where do I approve requests on DSH Desktop?** Choose **连接 DSH（桌面版）** in Lingshu 1.1.4, restart DSH, and check the permission mode in a new chat. Open **灵枢.exe → 开始使用 → 待我批准** for requests sent through this connection. You do not need to enable remote access. Requests from the old 0.12.1 plugin stay in its own queue. If you see a 403, [check the old queue](UPGRADE.md#old-approval) before resubmitting.

- **人类批准** requires an individual decision for ordinary changes. **完全访问** applies future ordinary changes directly. Switching modes does not approve old requests.
- Ask the original chat to check the status of a single request, revise it or cancel it. Another chat cannot inspect your drafts. If a request, its evidence or its chat status changes, the workbench clears that card’s old selection and keeps your edits. Review the latest version before approving it. If the request was cancelled or handled elsewhere, you can copy your unsent edits before leaving this page. **还原修改** only reverts the selected edit.
- Ask the original chat to correct the content, matter or visibility of a pending note. The card refreshes in place, keeps your edits and shows changes. Approve the final version once.
- The labels **重要知识**, **约定** and **记录** describe the purpose of a note. Check verification and protection separately. **不可遗忘** prevents removal and **不可覆盖** prevents replacement.
- If a save response is delayed, let the workbench check the receipt. Use **刷新列表** to reload a stale list. Retry a save only if the workbench confirms it did not go through.
- **已保存 · 待核实** means saved and awaiting verification. Open the record, choose **我来核对**, compare the original and evidence, then tick **我已核对这条内容和依据，确认无误** and choose **确认核对并保存新版本**. Closing without confirming keeps the current version. Independent review and task acceptance remain separate.
- Open **事项 → 纠错和整理** to correct an error, record an actual change, reclassify or split. Review affected records, relationships and tasks before moving or renaming. If dependencies are unclear, stop and review. Different notes with the same title prompt a check. Disputed material stays available for investigation.
- If a credential may have leaked, compare the chat label under **工作身份 → 会话与匹配依据** and select **停用会话** for that chat only. This cannot be undone. Its pending requests can only be rejected.

### Tasks and reminders

Ask “Remind me tomorrow at 10 to check the book club index.” Once approved, open **任务**. Select the task and choose **更新进展**. Record what happened, any blocker and the next step. Successive updates to the same pending task stay together. **排期历史** shows earlier schedules. **取消任务** stops the task and its reminders, preserving its history. A delivery may still need independent acceptance.

For Windows reminders after closing the page, choose **开启本机提醒**. A notification only prompts you to open Lingshu. It does not include private task text, launch a model or execute the task. Dates with no time default to 09:00 UTC+8. After a reboot, reminders resume when you next open the workbench or connect the service. A missed reminder can be delivered within a day. Windows settings can hide it. Use **关闭本机提醒** to disable it.

### People and experience

**Try a normal memory.** Tell your assistant “请记住，张伟是我的大学同学，他喜欢摄影” (Zhang Wei is my college classmate and likes photography). Under **待我批准**, review the source and approve the final version once. Find Zhang Wei under **联系人** and choose **查看原件** to check the evidence. Lingshu also processes existing authorized notes in this persona. You don't have to create a card.

**Why is someone missing?** A passing mention can stay a clue. Two independent notes pointing to the same person or one clear reason, such as a long-term relationship, an important event, a commitment or an explicit request, can create a contact. Repeating the same note adds no evidence. If two names could refer to different people, use **核对归属** or wait for clearer evidence.

**Find connections.** The counter shows visible people. **原始记录** lists contact notes separately. Choose **打开关系网** for the overview, **以此人为中心** to focus on one person or **共同经历** to see event participants. Use date, place, project and relationship filters. A shared event, a personal impression or a path through a third person does not establish a relationship.

**Correct a mistake.** Tell the assistant what was wrong, or choose **纠正原件** in the contact details. From a graph edge, open **查看依据与纠错** first. Check the preview and distinguish a mistake from a later change. Merges, splits and corrections have a history. Undoing them cannot bring back forgotten text. An assistant's impressions remain labeled as such.

**Check an answer.** Ask who attended an event, who made a promise or what supports a relationship. If names match, check the description and contact ID. Automatic recall can supply relevant excerpts when the assistant receives a new message. The original note is the source of record.

Persona-wide **自我六问** and individual project reviews remain separate.

**Check an opinion against its source.** [View the contact list and details](images/1.1.2-contacts.png). A comment that 张伟 and 王华 might be friends appears as the speaker’s opinion. Choose **查看原件** to see the source. These screenshots use fictional data in an isolated 1.1.2 workspace.

**Try a two-step path.** Center the graph on 张伟, set the date to March 1, 2026 and select **展开一层**. 张伟 is a friend of 李明, who collaborated with 王华. There is no direct link between 张伟 and 王华.

[![The graph shows a friendship and a collaboration through an intermediate contact.](images/1.1.2-connections.png)](images/1.1.2-connections.png)

Change **视图** to **共同经历**, select **冬展** and type **上海** to see who handled each part of the exhibition. Click **查看依据与纠错** to check the source.

[![The three participants handled the back end, front end and testing.](images/1.1.2-events.png)](images/1.1.2-events.png)

<details>
<summary>See six screenshots from setup through verification</summary>

The first two screens show a regular window and the last four show a narrow window. All six use the same 1.1.1 build. Match the chat label in step 3 to the one in step 4. Select an image to enlarge it.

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

<a id="backup-preview"></a>

### Backup and recovery

**For an encrypted copy, select 导出加密备份.** Local backups, working data and rollback copies remain readable. Keep your original program and data. Test with fictional records first.

1. Open **人格管理 → 备份与恢复**. Check the persona name. Choose **本机备份（明文）** for the existing one-click local snapshot. Restoring from that list still requires confirmation and makes a separate rollback copy.
2. For encrypted export, choose **导出加密备份**. **这台电脑用** normally requires the original Windows account and computer. Reinstalling Windows or losing access to that account may make recovery impossible. Roaming accounts may work elsewhere.
3. To move computers, choose **带到另一台电脑**. Keep the encrypted `.lingshu` backup and its matching `.lingshu-key` recovery file in separate places, ideally with the recovery file on a separate offline device. Anyone with both can read the data. There is no replacement for a lost recovery file. If the original library still exists, export again.
4. On the destination, choose **从文件恢复** in the launcher or workbench. Select the files, check the displayed temporary location, then choose **在本机核验**. Review the persona text, history, pending items and destination. Use **查看副本** to compare or **移除本次副本** to cancel. If there is a local copy of the same persona, check the differences below before deciding. Unverified copies stay separate.
5. Choose **启用此人格** only after confirming the source. Open **已恢复的记忆**. A restored library starts in **人类批准** (human approval) mode. Pause status, pending items and history remain. Existing assistant connections and permissions do not transfer. Connect an assistant explicitly when ready.

Local snapshots and automatic copies made before restoring also contain pending titles and text. Ordinary recall hides unapproved records. The local restore confirmation shows where the copies are kept.

Only the exported archive is encrypted. Working files, old snapshots, migration copies, restored data, temporary verification files, logs, synced copies and assistant chats may contain readable data. Open **查看保存位置与明文范围** and choose **查看位置** beside an entry to see its location. If interrupted, choose **查看位置** and **重试清理** on the next launch. Keep existing backups if verification fails. See the [Chinese guide](BACKUP_PREVIEW.md) for details.

**For a permanent move**, disconnect the assistants on the original PC. Choose **导出加密备份 → 迁移并保留原库**. The original stops accepting writes after verification. Check and enable the new copy on the destination computer. To cancel the move on the original PC, first check that the other copy is inactive, then choose **迁移中的原库** in the launcher. Offline PCs cannot detect each other's writes.

**If two copies have changed**, choose **核对其他文件夹里的副本** or use **从文件恢复**. Review the shared history and the changes on each side. Choose **继续原库** to keep working in the original. To switch, disconnect the assistants, select **选用副本** and confirm **留档并使用副本**. Lingshu saves the previous data and keeps the branches separate.

**For an independent persona**, select **独立继承** when reviewing a confirmed persona. By default only the persona carries over. You can select up to 20 eligible notes to copy with their sources. Private records, promises, credentials and permissions stay behind. The copy has its own identifier and library.

**If export stops**, review the batch in backup history. Choose **核验并继续交付** or **重新核验**. An export can finish while cleanup still needs attention. Closing the progress window leaves the job running. Choose **取消任务** to request cancellation and wait for the result.

<a id="preview-upgrade"></a>
### Using older versions

We test legacy compatibility with Lingshu 0.12.1 only. Releases from 1.0 onward have no pairwise upgrade and downgrade guarantee. Back up each persona, quit the old app and keep its folder. Extract into a new empty folder. Use one writer at a time. If rolling back, keep a separate complete copy of the new data and use the original backup with the old program. The earlier controls below are documented for reference.

**Using a trial with persona management (including 1.1.0, 1.1.1 and 1.1.2)**

1. In the old workbench, choose **人格管理 → 备份与恢复 → 立即备份** for each persona. If the last button says **本机备份（明文）**, use it instead. Both local snapshots contain plain text. Quit the app and assistants. Keep the old program and extract 1.1.4 into a new folder.
2. Open **灵枢.exe → 开始使用**. Check the current persona, records and pending list. Click **更新 DSH 连接** or **更新 Codex 连接** and confirm. Allow automatic recall in Codex if desired. Restart your assistant, check access and look up an earlier note.
3. If the persona, records or pending list look different, quit before confirming the switch and keep both copies. Keep older programs closed. To restore a persona, disconnect its assistants first, then preview the backup in **备份与恢复**.

**Existing DSH plugin**. The original plugin manager is still available. This trial has no npm update. Keep your plugin and data if installation is unavailable. Use the Windows connection button instead. Older plugin data and pending requests stay separate. An authorized older chat resumes while its connection is valid. An expired connection still eligible for access needs confirmation. Revoked access stays revoked.

**Upgrading from the public 1.0.10 build**

Windows sometimes shows a shorter name for the same folder. Lingshu checks whether it is the original location. You can leave the folder name and files as they are. If the app says the location has changed, cancel, check the original folder and keep the backup.

1. Close the old app and your assistants. Keep the old app and its data. Extract 1.1.4 into a new, empty folder, run **灵枢.exe** and select **开始使用**. For a separate persona, use **打开已有记忆 → 打开文件夹** and choose its original folder.
2. Review the location, number of revisions, chats, pending requests and access mode. Full access stays on if you had enabled it. Cancel to leave everything in place. Confirm to keep a backup beside the original folder and work on a separate copy. The original stays frozen while the new copy is active.
3. The app switches verified connections that it previously created for this persona. Restart your assistants and check the tools and access mode in a new chat. If a connection was left unchanged, review it in **连接 AI**. Custom settings, other personas and unverified programs stay untouched.
4. Open **工作身份** and choose a chat by its code under **按原聊天查看**. A new chat cannot take over private records or pending drafts. Under **任务**, open **排期历史** to check earlier schedules. Review relationships and experiences under **人物**.

**Returning to 1.0.10**

Close your assistants. In the launcher showing the local address, select **退回 1.0.10**. Check both locations, access modes, record counts and pending items. Once you confirm, the original folder returns to its pre-upgrade state. All new records, requests, persona changes and settings stay in the complete 1.1.4 copy. The app attempts to restore verified old connections you have kept. Reopen the saved 1.0.10 app and restart your assistants.

When you next open 1.1.4, check what changed on each side. Choose **继续使用新版完整副本** to continue from the complete copy or **仅升级旧版副本** to upgrade the old data again. Both copies remain available and are never merged automatically. You can also open the retained copy separately with **单独查看新版完整副本** or cancel with **暂不选择**. The separate copy is writable. Keep daily edits in one place. After an interruption, reopen the original entry and follow the prompts. Keep all folders and drives in place.

**For public 1.0.9 personal data**, [check the earlier steps](#upgrade-and-rollback). Inspect the destination of each batch before returning to the older format. After writing to both copies, choose **打开新版完整副本**, **仅升级旧版副本** or **暂不选择**. Keep both copies.

**Program files missing or mixed?** Quit the assistants. Select **恢复完整程序** or double-click **恢复完整程序.cmd** in the original official package. With network access, it checks the same version and build from GitHub in a new folder before switching verified connections. Keep the old program and records. If offline, retry later. This repairs program files only.

The following two groups of images show the calendar and people in the earlier 1.1.0 trial with fictional examples. See [the original guide](#first-use) for 1.0.10.

<details>
<summary>Follow a to-do into the calendar</summary>

The bookbinding task **检查样稿** has no date yet. Open **修改后批准**, add **初校** to the title and save the change. After approval, click **查看计划**. Select a date, add an owner and click **保存安排**. The final screen shows the saved task after reopening it. To get reminders, enable **开启本机提醒** under **任务**.

| 1. Check the task and work name | 2. Open the approved task | 3. Set a date and save |
| --- | --- | --- |
| <a href="images/trial-plan-pending.png"><img src="images/trial-plan-pending.png" width="260" alt="Pending proof check for the bookbinding project"></a> | <a href="images/trial-plan-approved.png"><img src="images/trial-plan-approved.png" width="260" alt="The button opens this approved plan"></a> | <a href="images/trial-plan-scheduled.png"><img src="images/trial-plan-scheduled.png" width="260" alt="Saved date and owner in the workbench calendar"></a> |

</details>

<details>
<summary>See the chat labels, an edited request and two cards with the same name</summary>

The last chat on the first screen has the same label as the request on the second. Choose **保存修改并批准** to approve your edits, or **还原修改** to discard them. On the third screen, compare the notes and codes before opening either card named 沈青.

| 1. Identify the chat | 2. Check the request | 3. Open the right card |
| --- | --- | --- |
| <a href="images/trial-chat-labels.png"><img src="images/trial-chat-labels.png" width="260" alt="Three chats share a name but have distinct labels"></a> | <a href="images/trial-edit-card.png"><img src="images/trial-edit-card.png" width="260" alt="A card request shows the originating chat label and an inline edit reminder"></a> | <a href="images/trial-approved-cards.png"><img src="images/trial-approved-cards.png" width="260" alt="Two approved cards named 沈青 have distinct notes and codes"></a> |

</details>

---

<a id="lingshu-1010-for-windows"></a>

## 1.0.10 single-persona release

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

**Using 1.0.10?** Open **待我批准**. If the request is missing, click **刷新** (Refresh). Click **拒绝** (Reject) on the misplaced request, then ask the assistant to resubmit it for the right task. For a person card, open **更多功能 → 联系人关系网 → 新建人物** in the workbench. Enter the name and click **建立人物卡**. The 1.0.10 MCP service can write contact notes but cannot create person cards. See [changes in 1.1.4](#under-review).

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
