# Trial checklist for connections, saves and contacts

**Use this checklist only for a build that includes the ten fixes.** Open **About Lingshu** and check the build number. The [1.1.3 download](V4_TRIAL.en.md#under-review) is build `cceb67e8a3f1`. It does not include these changes. We tested the changes internally with build `7dcff04beadd`. If you have the public build, follow its guide and keep your settings.

Use fictional data in a separate test environment. Lingshu is a general MCP service. This round covers DSH and Codex. For other clients, see the [MCP guide](MCP.md). [中文](TRIAL_FIXES.md)

## Connect once

Select **开始使用** and keep **人类批准** (human approval). Choose **连接 DSH** or **连接 Codex**. If DSH offers several choices, select the one you normally open. After **已设置** (configured) appears, quit the assistant completely and reopen it. In a new chat, ask the assistant to check Lingshu's memory status only.

The connection page should change to **已连接** (connected) after the assistant lists the seven tools and successfully checks its status. Each new connection needs its own response. If you already use the DSH plugin, keep it in place. The app checks which connection to use. You do not need to edit the settings.

After using **恢复完整程序** (restore program files), check each assistant. If **接回这个人格** appears, confirm that you want this persona to use the restored copy before clicking it. Connections for a different persona and disabled connections stay untouched.

## If the screen stops updating

| What you see | What to do |
| --- | --- |
| Saved, contacts still being organized | Continue working. Check the result of each item in a batch. Avoid submitting saved items again. |
| Saved, page could not refresh | Click **重新加载** or **刷新列表**. This only reads the latest state. |
| Still checking the result | Wait for confirmation. For a pending request, review the original under **待我批准**. |
| **这次没有保存** | Reopen the same page. Check the restored inputs, selected records and destination. Review the latest version before confirming. |

If a pending request can only create a separate project, check the reason shown. Tell the assistant to continue the original project if it needs to request collaboration. If the aliases differ, ask it to check the names first. Choose **另建独立事项** to keep the projects separate.

Another chat of the same persona can help update a shared note. For example, ask it to move the meeting to the second floor because a new venue notice arrived. The assistant should give the reason and preserve the original author and history. Private chat notes stay private.

## Check the people behind a memory

After approval, open **联系人**. No manual contact setup is needed.

- Try “我的大学同学张伟喜欢摄影” and “我的同事张伟在北京工作”. Keep the two people separate. An uncertain mention should remain a clue.
- Try a plan with “我的同事张三丰负责设计。” The complete name matters. A shorter name in a hint must not take over the assignment.
- Record “周扬是我的同事，陈晨是我的同学。周扬喜欢大海，陈晨喜欢网球。” Ask about both in reverse order with “给陈晨和周扬准备生日礼物。” Tennis belongs to 陈晨 and the sea to 周扬. You can still look up the original even when the person's identity is uncertain.
- Try “请记住赵红和沈青。赵红和沈青是同事。赵红和沈青是朋友。后来赵红和沈青不再是同事。” The friendship should stay active. The past colleague relationship should still have a history. When adding a separate note about the same pair, you can say “刚才说的赵红和沈青不再是同事。” Names alone can leave a clue for later review.
- Before undoing a merge, use **查看关联变更**. Lingshu should stop an undo that would restore material removed later.

[Send feedback](https://github.com/FuRongJun-1999/dsh-memory/issues/new) with the build number, assistant, steps and a fictional example. Keep private data, credentials and configuration files out of the report.
