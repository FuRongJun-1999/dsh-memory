# Trial checklist for connections, saves and contacts

**For the [1.1.4 trial](V4_TRIAL.en.md#under-review), build 45c5223af03e.** Choose **关于灵枢** in the launcher or workbench to check your copy.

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

## Check the source and the current plan

- In a second chat, ask to continue an existing book club project or start a new one with the same name. If several match, choose the one you mean. Another chat can cite permitted records and explain why it is changing shared work. The original author, editor and versions remain available. Private material stays in its original chat.
- Save “请记住李四和张三。李四说，张三喜欢茶。李四计划明天交付展板”. Check who made the statement, whose preference was reported and who plans to deliver the board. A quoted instruction gives no permission to act. A personal opinion does not establish a mutual relationship.
- Save “柳台第一场航模赛取消，第二场正常进行” and “柳台第二场航模赛改到周五”. Ask when the second event takes place. Ask why the first was cancelled. The source gives no reason. Other places, similar names or different sessions are only leads. Past events remain available for review.

- For a selected 0.12.1 copy that says “我的大学同学周扬喜欢摄影”, look for 周扬 under contacts. The label **转述 · 待核对** means the source is a reported statement. The new persona does not acquire the relationship. Ambiguous references stay separate.

[Back up and move your library](V4_TRIAL.en.md#backup-preview) · [Engineering checks](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_J_CHECKS.md)
