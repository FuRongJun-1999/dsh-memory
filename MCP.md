# 将灵枢接入 DSH、Codex 或其他助手

灵枢是**通用 MCP 记忆服务**。如果你的助手支持用「本地命令」启动 MCP 服务，也就是通过标准输入输出（stdio）通信，就可以使用下方的通用入口。目前只实测了 DSH 和 Codex，其他客户端尚未逐一验证。

**Windows 1.0.10**　[下载便携包](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu-1.0.10-windows-x64.zip)，全部提取，双击 **灵枢.exe**，点 **开始使用 → 连接 DSH** 或 **连接 Codex**。选平时打开的那套助手。彻底退出并重开，在新对话里核对工具和记忆权限。默认人类批准。无需填写参数或执行下方命令。

[一键接入和换窗找回](V4_TRIAL.md#第一次使用) · [已设置却没有工具](V4_TRIAL.md#连接断开与排查) · [升级和退回](V4_TRIAL.md#升级和退回)

**其他助手的通用入口**　在灵枢工作台点 **连接 AI**，展开 **其他助手与高级选项**，可查看当前实例的 MCP 接入信息。连接同一实例时，助手共用同一人格的记忆和权限。不同人格需独立实例。

## 助手如何传递当前聊天的身份

正式包和本轮候选都由助手保管会话值。第一次为本聊天调用 `session = identity(task="读书会")`，随后使用 `recall(conversation=session.conversation, query="雨天")`。已有本聊天的值就复用它。每次调用 `recall`、`remember`、`update_memory`、`forget`、`reflect` 都要携带这个值。不要向用户索要、写进记忆、显示给用户或借用其他聊天的值。只查权限用 `memory_status()` 即可。

公开的 1.0.10 可能只报 `arguments`。先核对本聊天的会话值与工具所需参数。不要扩大查阅范围或切到完全访问。

## 尚未发布的会话和召回规则

以下是[工程 PR #307](https://github.com/FuRongJun-1999/dsh-lingshu-memory/pull/307) 已合入源码的接口变化，尚未随上方正式包发布。工具仍为七个。普通用户只需看[日常操作与审批说明](V4_TRIAL.md#under-review)，无需填写这些参数。

- 新聊天通过 `identity` 传入简短的 `task`。仅在用户明确要求继续时传 `resume=true`。若新工作名本身带「继续」「接着」等前缀，可传 `resume=false` 保留完整名称。同名默认分开，歧义交给工作台点选。恢复本窗口只回传本聊天取得的 `conversation`。不得从笔记中读取凭据，不要用跨工作查询绕过选择。
- `memory_status` 的 `paused` 与 `mode` 分开。即使是 `full`，暂停时仍不能读写或取消待批。旧包没有暂停字段，不要据此判定已经恢复。
- 申请放错位置时，在原聊天的原工作中调用 `forget(conversation=session.conversation, target=申请返回的 id, pending_only=true)`。只有 `cancelled` 表示已取消，不用人类再拒绝一次。重复取消不生效第二次，原提交重试仍返回已取消。改好后换新请求号提交。遇到 `not_pending` 先核对状态，不能自动改用普通撤回。普通 `forget` 处理已保存的原件，仍遵守当前权限。
- 新建人物卡用 `remember(conversation=session.conversation, part="person", name="沈青", caption="古籍修复师", aliases=["青师傅"])`。姓名必填，最多 48 字。备注最多 64 字，别名最多 12 个，每个最多 48 字，不能重复或与姓名相同。不传普通题文、范围或日期。`pending` 只表示已申请。`saved` 的 `person_id` 才是卡号，`id` 仍是申请号。同名可建不同卡。
- `remember(conversation=session.conversation, part="contacts", title=…, content=…)` 只记录普通联系人资料。人物卡在本机 **联系人关系网** 中查看，不作为普通笔记召回。关系维护继续用工作台。旧包不支持助手建卡时请说明情况，不能偷偷换成联系人记录。
- `recall` 的 `found` 表示找到材料。`match=literal` 表示题目或正文包含完整查询字样，忽略大小写。`match=related` 表示只相关。两者都不保证陈述准确或用户亲口确认。
- `recall` 不返回待批草稿。本窗口以完整题名查询时，若仅有待批草稿，则返回 `status=pending` 和空列表。已有可读材料时可同时收到 `pending=true`，列表仅含已保存的记录。
- `saved_by` 表示批准保存、批准前编辑、完全访问自动保存或本机记录。`use=incomplete` 表示已保存但仍待核实。已登记争议的内容不交付。同题不同文会标记 `needs_check`，请核对原话。

### 本轮候选增加的对照方法

- 会话值只用于本聊天的工具调用，不能存成记忆。候选会核对同一笔资料中的常见分隔、相邻字段和当前聊天提交的长片段，仍可能漏掉不同记录里的短片段或其他编码。发现可疑内容请拒绝申请，按聊天标记在「工作身份」停用原会话，再开新聊天。停用不会删除原记录。

- 五个工作工具的文字说明会列出必填字段。漏传时仍返回 `reason="arguments"`，另用 `missing` 列出缺少的字段，用 `hint` 说明怎样补齐。例如只传了 `query`，应从本聊天的 `identity` 结果补回 `conversation`，再按原范围查一次。

- `identity` 给出的 `chat_code` 是工作台的聊天标记，能告诉用户。不要把 `conversation` 发给用户或写入笔记，不能拿标记恢复会话。
- 保留每次申请的返回值。在原聊天、原工作用 `memory_status(conversation=原凭据, receipt=申请的 id)`，或只把 `receipt` 换成原提交时的 `request_id`。二选一，不要同时传入。无参数调用仍只查总体状态。
- 看返回的 `receipt.status`。待处理为 `pending`，正在保存为 `publishing`，最终结果为 `saved`、`rejected` 或 `cancelled`。只在 `can_cancel=true` 时考虑按用户要求取消，提交取消时仍会重新检查。人物卡已保存且联系人功能开启时才有 `person_id`。
- `unknown` 表示无法核对，`paused` 表示暂停。不要因此重提申请。查回执不会返回草稿、列出其他申请或代替人作决定。

## 保留的 1.0.9 只读接入与候选箱

以下内容供仍在用旧个人工作台的人参考。普通 DSH 或 Codex 用户请按上方按钮连接。

[回到首页](README.md) · [安装与校验](INSTALL.md) · [先照图记一次约定](FIRST_MEMORY.md)

**选连接方式时，找「本地命令」或「stdio」。** 灵枢 1.0.9 的个人工作台可以独立使用。需要让助手查资料时，宿主再启动一个本机 MCP 服务进程。入口叫 `lingshu.codex_mcp`，通过标准输入输出说话。宿主只接受远程网址时，不能直接使用这个入口。工作台的网址只供浏览器使用。

**想让助手也能提议写入？** 下方配置只读。1.0.9 的 Python 包已包含候选箱，按文末说明[生成双服务配置](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MCP_HOSTS.md)，可让支持两项本机服务的助手先查重，再用 `propose_memory` 提议新增或修订一条图书馆经验。启用时明确指定 `--parts library --with-proposals`，需要同时查日记才加入 `diary`。待审稿不参与召回，必须由持有人在本机核对并确认。原有连接不会自动获得提案权。

## 一　准备一份只装虚构约定的资料库

1. 按[安装说明](https://github.com/FuRongJun-1999/dsh-memory/blob/0cf47f748c68e77fcfa7d5203ab4d07999d4bdec/INSTALL.md)核对并安装 1.0.9 的 Python wheel。只用便携工作台记过笔记的人也要为 MCP 准备 Python 3.11+ 环境。已有资料库可以共用，**不要对已有目录再运行初始化**。
2. 按[图解教程](FIRST_MEMORY.md)保存并改期。选持久资料库，保留默认项目 `local` 和持有人 `owner`。核对部件「日记」、事项「周末读书会」、标题「雨天见面」。临时练习里的内容不会跟着服务启动。
3. 在下载目录用同一虚拟环境安装 MCP 依赖。下面两组命令按系统选一组。安装依赖可能联网。`[codex]` 是包内的依赖分组名，无需为此另装 Codex。

**Windows · PowerShell**

```powershell
$Py = ".\.venv-lingshu109\Scripts\python.exe"
& $Py -I -m pip install ".\lingshu_memory-1.0.9-py3-none-any.whl[codex]"
& $Py -I -X utf8 -B -m lingshu.codex_mcp --workspace ".\rain-notes" --event "周末读书会" --bytes 8192 --parts diary --print-config
```

**Linux · Bash**

```bash
py=.venv-lingshu109/bin/python
"$py" -I -m pip install "./lingshu_memory-1.0.9-py3-none-any.whl[codex]"
"$py" -I -X utf8 -B -m lingshu.codex_mcp --workspace "./rain-notes" --event "周末读书会" --bytes 8192 --parts diary --print-config
```

把 `rain-notes` 路径换成包含 `journal.json` 的资料库文件夹。自定义项目或持有人需另加对应的 `--project` 和 `--owner`。末行只核对资料库、打印 TOML 配置，随后退出，不会替你修改宿主。

<a id="config-check"></a>
### 旧版生成配置失败，怎样查？

**用 1.0.10 的「连接 DSH」或「连接 Codex」时，跳过这段。** 旧个人入口可能把几种原因写在同一句提示里。生成失败时不会给出可用配置。请勿把空输出粘贴给助手。

1. 先用相同的解释器和原参数查库。下面沿用练习目录和默认范围。已有 `--checkpoint` 时，务必带上原值。未设置过才可省略。项目或持有人是自定义的，也要沿用原值。
2. 出现 `scope` 时，核对目录、项目和持有人。出现 `checkpoint` 或 `history_changed` 时，先停下，核对目录、备份和原来的版本记录。不要重新建库、去掉旧锚点或用新摘要替换它。
3. 状态通过后，核对事项原名、部件和查询方式。普通模式的 `--bytes` 为 256 至 65536，双通道查证至少 1024，单位是 UTF-8 字节。能生成配置也可能装不下原文。最后再用上面的 `--print-config` 试一次。

```powershell
& $Py -I -X utf8 -B -m lingshu status --workspace ".\rain-notes" --project local --owner owner --checkpoint "原有的完整摘要"
```

TOML、`mcpServers` 或 VS Code JSON 任一种生成失败都应先停止接入。反馈时只需版本、失败步骤和错误类别。保留原配置，勿公开路径、完整摘要、原文或密钥。

## 二　把同一组参数交给宿主

**最省事的做法**是从上一步输出中复制 `command` 与完整的 `args` 数组。TOML 用等号，JSON 用冒号，只替换示例中对应的值。`command` 指向虚拟环境的 Python，`args` 包含资料库绝对路径、事项以及 `--checkpoint` 后的账本摘要。每个参数各占一项，保留原来的引号转义。不要把 `--print-config` 填进服务启动参数。

只选下面对应的一种格式。先备份原配置，已有其他服务就只在对应表中新增 `lingshu_studio`。示例路径和 `REPLACE_WITH_CHECKPOINT` 都是占位符，**用你生成的两个字段整体替换**。配置含本机路径和事项名，留在本机。

### Claude Desktop 等使用 mcpServers 的宿主

通过客户端设置打开 [Claude Desktop 本机配置](https://modelcontextprotocol.io/docs/develop/connect-local-servers)，核对实际使用的 `claude_desktop_config.json`。若设置对所有会话生效，只接虚构练习库。其他助手请先确认采用这个键名。

```json
{
  "mcpServers": {
    "lingshu_studio": {
      "command": "C:/Lingshu/.venv-lingshu109/Scripts/python.exe",
      "args": [
        "-I", "-X", "utf8", "-B", "-m", "lingshu.codex_mcp",
        "--workspace", "C:/Lingshu/rain-notes",
        "--project", "local", "--owner", "owner", "--event=周末读书会",
        "--checkpoint", "REPLACE_WITH_CHECKPOINT",
        "--bytes", "8192", "--parts", "diary"
      ]
    }
  }
}
```

### VS Code 项目配置

在自己信任的练习项目中编辑 `.vscode/mcp.json`。保留 `type`，顶层用 `servers`。参见 [VS Code 配置说明](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)。

```json
{
  "servers": {
    "lingshu_studio": {
      "type": "stdio",
      "command": "C:/Lingshu/.venv-lingshu109/Scripts/python.exe",
      "args": [
        "-I", "-X", "utf8", "-B", "-m", "lingshu.codex_mcp",
        "--workspace", "C:/Lingshu/rain-notes",
        "--project", "local", "--owner", "owner", "--event=周末读书会",
        "--checkpoint", "REPLACE_WITH_CHECKPOINT",
        "--bytes", "8192", "--parts", "diary"
      ]
    }
  }
}
```

### Codex 与其他宿主

- **Codex** 可以直接用第一步生成的 TOML，放进受信项目的本机 `.codex/config.toml`。输出含 `required = true`，服务启动失败会影响该项目会话。[项目接入与停用](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/CODEX_STUDIO.md)
- **有图形配置表的助手**，新增本地 `stdio` 服务，名称填 `lingshu_studio`，命令填 `command` 的值，参数按 `args` 的顺序逐项填写。宿主若运行在容器或远程机器上，先确认那里能访问所选解释器和练习库。
- **DSH 受管账户**需要单独的[授权与插件接入](INSTALL.md#dsh-npm)。这里的个人库没有提供多人身份认证。连接外部模型后，调阅内容可能交给模型服务商。

## 三　用三个问题验收

按宿主要求重载配置，确认启动的是自己核对过的程序。新开会话，先看这项服务是否只列出 `recall`，再试下面的委托。

> 请调用 lingshu_studio 的 recall，参数用 `{"queries":["雨天见面"]}`。只按这次返回的原文，告诉我现在下雨去哪里、几点见、她到了没有。附记录编号和修订号。若没有实际调用，请说未核查。

| 看什么 | 通过时能看到什么 |
| --- | --- |
| 确实调阅了吗？ | 工具记录里有一次成功的 `recall`。查看 `results` 的状态和 `sources` 里的 `body`、`id`、`revision`。 |
| 改期和雨天条件还在吗？ | 当前约定是下午四点、一楼大厅。三点的旧约定回工作台查历史。 |
| 助手有没有猜？ | 原话没说小夏到场，回答应保留未知。 |

**没找到时先排查连接。** 看不到工具，检查解释器、依赖和宿主是否允许启动。调用被拒，核对参数与授权。本例未启用标题提示，空查询会被拒。调用成功但无结果，再核对当前目录、事项、部件和完整标题。摘要不匹配时先查库是否换过或回退过，别直接移除校验。

**停用**时只禁用这一个服务并重启会话。它不能收回已发给模型的内容。修改记录仍由你在工作台完成。

## 验证范围

此前用 1.0.6 安装包和 Python MCP 客户端在 Windows 本机核对了生成的 TOML 和上面两份 JSON 的启动参数。三种配置都只列出只读的 `recall`。同名的另一事项日记和同事项图书馆条目均未交付。写入、临时更换事项及空查询被拒，查询前后账本摘要一致。测试使用合成数据，未调用模型，未逐一验证各宿主界面或 Linux 安装。

<a id="proposals"></a>
## 可选练习　请助手把经验放入候选箱

在装好 1.0.9 和 MCP 依赖的练习环境里，用下面的命令生成配置。沿用上文的练习目录和解释器。把输出里的两项服务合入测试配置，同名读取服务只保留一份。VS Code 改用 `--format vscode`，Codex 改用 `--format toml`。

```powershell
& $Py -I -X utf8 -B -m lingshu.codex_mcp --workspace ./rain-notes --event "周末读书会" --parts diary library --bytes 8192 --print-config --format mcpServers --with-proposals
```

1. 请助手先查「雨天见面」，再把「改期前先核对活动名称和日期」提成经验，注明出处、适用条件和保留理由。查询服务提供 `recall`，候选服务提供 `propose_memory`。
2. 收到 `pending` 时，普通查询还看不到新经验。由你在本机终端运行下面的命令，把占位文字换成生成配置里的 `--checkpoint` 值。先核对原话和范围，再决定是否批准。
3. 确认后用标题重新查询。要修订这条已确认的经验时，请助手引用最新编号，提交完整替换稿。在你确认差异前，旧版仍有效。

```powershell
& $Py -I -X utf8 -B -m lingshu.codex_inbox review --workspace ./rain-notes --project local --owner owner --event "周末读书会" --checkpoint "<配置中的64位摘要>"
```

候选箱是本机明文。请勿把终端审批权交给助手。只需查阅时，停用候选服务并重开会话，核对工具列表只剩查询。

<a id="old-disconnect"></a>
## 以前单独装过旧服务，怎么停用

用 1.0.10 首页连接的助手，请直接用[工作台断开](V4_TRIAL.md#连接断开与排查)。以下只适用于以前另外登记的旧服务。

1. 想停止提议，停用原来登记的 `lingshu_proposals`。想停止查阅，停用 `lingshu_studio`。两项独立，全部停用时要分别核对。
2. 重开助手，在新聊天里核对对应工具已消失。保留其他项目和人格使用的服务。停用不会撤回已交给助手的内容。
3. 准备卸载时，只移除这次登记的服务。确认资料库、待审候选和备份都在要移除的目录之外，才可以移除专用的 Python 虚拟环境子目录。请保留上层项目目录。
