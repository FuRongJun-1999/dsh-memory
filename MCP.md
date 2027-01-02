# 将灵枢接入 DSH、Codex 或其他助手

灵枢是**通用 MCP 记忆服务**。如果你的助手支持用「本地命令」启动 MCP 服务，也就是通过标准输入输出（stdio）通信，就可以使用下方的通用入口。目前只实测了 DSH 和 Codex，其他客户端尚未逐一验证。

**使用 1.1.4 试用包**　按[四步图解](V4_TRIAL.md#under-review)点选连接即可。遇到两份人格看[冲突处理](V4_TRIAL.md#personas)。开发者请从[1.1.4 的会话规则和七个工具](#chat-110)开始。

[1.1.4 实测与使用边界](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/0192f1f99e288f37253c6dabb660203529a72809/docs/V4_J_CHECKS.md#release-114) · [连接、保存和人物核对单](TRIAL_FIXES.md)

普通用户只需在工作台点选助手。通用客户端仍使用七个标准 MCP 工具。遇到中断时先核对本次操作编号和状态，避免另写一份。场次查询的 <code>session</code> 只说明本轮可见原件中的地区、活动和场次。<code>reference_only</code> 只供查证。暂停记忆会停止助手读写和联想，已确认人格仍可交付。

**Windows 1.0.10**　[下载便携包](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu-1.0.10-windows-x64.zip)，全部提取，双击 **灵枢.exe**，点 **开始使用 → 连接 DSH** 或 **连接 Codex**。选平时打开的那套助手。彻底退出并重开，在新对话里核对工具和记忆权限。默认人类批准。无需填写参数或执行下方命令。

[一键接入和换窗找回](V4_TRIAL.md#第一次使用) · [已设置却没有工具](V4_TRIAL.md#连接断开与排查) · [升级和退回](V4_TRIAL.md#升级和退回)

**其他助手的通用入口**　在灵枢工作台点 **连接 AI**，展开 **其他助手与高级选项**，可查看当前实例的 MCP 接入信息。连接同一实例时，助手共用同一人格的记忆和权限。不同人格需独立实例。

<a id="助手如何传递当前聊天的身份"></a>

## 1.0.10 与显式兼容入口怎样识别聊天

公开版 1.0.10 和缺少稳定来源的显式兼容入口由助手保管会话值。第一次为本聊天调用 `session = identity(task="读书会")`，随后使用 `recall(conversation=session.conversation, query="雨天")`。已有本聊天的值就复用它。每次调用 `recall`、`remember`、`update_memory`、`forget`、`reflect` 都要携带这个值。不要向用户索要、写进记忆、显示给用户或借用其他聊天的值。只查权限用 `memory_status()` 即可。

公开的 1.0.10 可能只报 `arguments`。先核对本聊天的会话值与工具所需参数。不要扩大查阅范围或切到完全访问。

<a id="尚未发布的会话和召回规则"></a>

<a id="110-候选怎样识别当前聊天"></a>
<a id="chat-110"></a>

## 1.1.4 怎样识别当前聊天

**本节对应 [1.1.4 GitHub 试用包](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.1.4)。** 普通用户按[四步图解](V4_TRIAL.md#under-review)操作即可。下方字段供客户端开发者核对。[接口与复验](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/0192f1f99e288f37253c6dabb660203529a72809/docs/V4_1_1.md) · [双端证据](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/0192f1f99e288f37253c6dabb660203529a72809/docs/V4_J_CHECKS.md#release-114)。本次不更新 npm。

同一实例只用一份已确认的人格。一个助手有多个身份来源时，打开工作台处理提示。切换人格请新建聊天，旧对话保留原归属。工作台里选择、恢复和分享副本都需要持有人确认，七个工具不能代办。其他通用客户端如何处理服务说明和旧会话，请按[首答步骤](V4_TRIAL.md#personas)单独核对。

### DSH 和 Codex 一键连接

- 服务自动识别真实聊天，`identity({})` 可重复核对同一工作身份。`chat_code` 是对照工作台的标记。不要手填 `task`、`conversation` 或用工作名换身份。新聊天会有自己的身份。可以在一个聊天里处理多个事项，也可以让新聊天查阅其他身份的已保存成果。 当前职责按场合调整。可在首次、切换工作或用户纠正时传 `identity({"scene":"这次面向普通用户审阅"})`，按 `work_role` 工作。聊天标记只核对连接，不能证明真人身份。
- `memory_status({})` 查权限、暂停、当前身份和提醒。`paused=true` 时停止记忆读写和自动联想，已确认的人格继续交付。人格由持有人确认，默认人类批准和完全访问都不能让 AI 替人改人格。宿主收到新版本前可能有缓存，更新后彻底退出助手，重新打开并新建聊天。
- `remember` 保存普通原件，`part=plan` 建任务，`part=contacts` 存联系人原件，明确要求建立独立人物时才用 `part=person`，`part=matter` 建事项。默认先申请。正式包 1.0.10 的助手不支持代建计划和人物卡。
- `recall` 用 `query` 查内容，`kind=plans` 查计划和进度，`kind=people` 查卡片，`kind=history` 看版本，`kind=review` 查需核对的记录。只有确需查询其他身份的成果时才用 `cross=true`。私有原件和他人待批不跨聊天。`literal` 表示含完整字样，`related` 仅表示相关。同题不同原文需要核对，明确的争议材料不可当作定论。
- `update_memory` 用 `operation=progress` 更新同一任务的 `plan`。`correct` 订正，`change` 登记后来发生的变化。改事项名、移动、改类、拆分和合并先看影响，返回 `preview` 时尚未保存。复核后才带上 `review` 和原参数提交。 修改另一聊天的获准成果需 `cross=true` 并在 `reason` 里说明原因。原作者与后续修改人分别留在历史中。
- `forget` 用 `operation=cancel` 取消已保存的任务，保留历史。普通原件的撤回仍检查依赖和保护要求。
- `reflect` 可提炼经验。人格成长提案用 `kind=persona`，附完整提示词、依据、理由和影响，在 **当前人格** 页由持有人核对。没有额外审批工具。

### 只查自己的一份申请

1. 保留申请返回的 `id` 或原提交的 `request_id`。`memory_status` 传 `receipt` 或 `request_id` 二选一，检查 `receipt.status`。`pending` 等待处理，`publishing` 尚在保存，`saved` 生效，`rejected` 已拒绝，`cancelled` 已取消，`unknown` 无法核对。拿不准先查原件，不要重新申请。
2. 只有原聊天查指定的普通待批申请时，额外传 `include_draft=true` 才能核对原稿及 `version`。`recall` 不返回待批草稿。用 `update_memory(operation="draft", target=申请号, version=刚查到的版本, changes=要改的字段)` 更新。更正普通笔记的存放范围或事项用 `changes.area` 与 `changes.matter`，扩大范围附 `changes.reason`。使用最新回执的申请号继续核对，原聊天也可持最早的编号追踪。修订后仍待批。
3. `forget(target=申请号, pending_only=true)` 只取消原聊天自己的普通申请。即使原件已经生效，也不会误删原件。申请在别处变动时，重新读取最新一版，不能用过期预览审批。

### 计划和待办

- 用 `remember(part="plan", title="检查样稿", plan={"next":"对照页码"})` 提交一条任务。通过 `recall(kind="plans", query="检查样稿")` 核对当前安排及下一步。持续更新请使用同一编号。
- `pending` 时任务不会出现在计划日历或召回正文里。保存后可用 `recall(query="检查样稿")` 找回原件，核对编号和 `part=plan`。该原件和日历中的任务是同一份 `library/goal`。普通知识 `library/claim` 不会自动改类。图书馆关闭时计划不能新建。
- 公开的 1.0.10 尚不接受 `part=plan`，请在 **计划日历 → 新建安排** 创建，助手不要改存为知识或日记。

### 核对联系人、保存与核实

- 先保存普通原件。例如 `remember(title="大学同学", content="张伟是我的大学同学，他喜欢摄影。")`。按默认权限只需人类批准最终内容一次。有效原件自动整理人物和关系，来自日记、图书馆和联系人的历史原件也会参与。单次普通提及或归属不明可以暂留线索。不要只凭名字合并，不为每句话另外申请建卡。
- 用 `recall(kind="people")` 获取可见名录，或用 `recall(query="张伟是谁？")` 查询。多位同名先核对，编号只从实际回执取得。可用 `update_memory` 纠正来源，`forget` 撤销原件，`reflect` 提出有依据的个人认知。认知不会自动变成关系。写操作服从现有权限和保护，暂停时助手停止读写和联想。
- 需要明确登记独立联系人时可用 `remember(part="person", name="沈青", caption="古籍修复师", aliases=["青师傅"])`。姓名必填，最多 48 字。备注最多 64 字，别名最多 12 个，每个最多 48 字，不能重复或与姓名相同。不传普通题文、范围或日期。`pending` 只表示已申请。`saved` 的 `person_id` 才是卡号，`id` 仍是申请号。同名可建不同卡。
- `recall` 不返回待批草稿。本窗口以完整题名查询时，若仅有待批草稿，则返回 `status=pending` 和空列表。已有可读材料时可同时收到 `pending=true`，列表仅含已保存的记录。
- `saved_by` 表示批准保存、批准前编辑、完全访问自动保存或本机记录。`use=incomplete` 表示已保存但仍待核实。已登记争议的内容不交付。同题不同文会标记 `needs_check`，请核对原话。

### 其他通用 MCP 客户端

能传递稳定聊天来源的客户端可使用请求元数据 `lingshu/thread`，具体能力请核对服务说明及 `tools/list`。没有可靠来源时，仍由客户端按上面的显式方式保管会话值。服务无法根据程序名、标题或最近一次调用确认聊天。旧接口每次传 `task` 可能另建会话，仅在真正的新聊天首次使用，之后沿用本聊天的值。不要把会话值写进用户文本、配置示例或记忆。停用失效会话后新开聊天。

受管连接发现额外人格时，当前灵枢入口的七个工具都返回 `persona_conflict`。请在工作台核对来源，不能用工具参数跳过。切换后，旧聊天可能返回 `other_persona`。回到原人格继续，或从 **人格管理** 打开独立新聊天。通用 MCP 无法代替宿主检查其他系统提示。

会话值只用于本聊天的工具调用，不能存成记忆。1.1.4 会核对同一笔资料中的常见分隔、相邻字段和当前聊天提交的长片段，仍可能漏掉不同记录里的短片段或其他编码。发现可疑内容请拒绝申请，按聊天标记在「工作身份」停用原会话，再开新聊天。停用不会删除原记录。

工具缺参数时，先看 `missing` 和 `hint`，在原聊天补齐。不要跨聊天借用、让人填凭据或改权限。见[工程参数表与可复跑记录](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/0192f1f99e288f37253c6dabb660203529a72809/docs/V4_1_1.md)。

## 同一句话在不同地方怎么查（1.1.4）

平时直接问「帮我在读书会里找写到雨伞的那条笔记」即可。要看其他聊天做过的工作，可以说「也查一下别的工作身份已经分享的成果」。其他聊天私有的内容仍然隔离。该功能沿用现有七个工具和两种权限。[核对版本和试用范围](V4_TRIAL.md#feedback-build)。

给接入者的说明

- `recall(query=...)` 默认在当前聊天、工作身份及共同记忆内查找。加 `matter` 可同时限定事项，`descendants=true` 要配合事项。`kind=records` 的关键词也查正文，返回目录。
- 目录和历史默认跨工作身份查找。用 `cross=false` 缩小到当前范围。结果中的 `scope=current` 或 `scope=cross` 表示本次范围。自动联想不会跨工作身份主动查询。
- `record_id` 用来追踪同一条记录，`edition` 是本次看到的原件版号。普通修订和撤回使用现行 `edition`。遇到 `stale_target` 先重查并核对当前原件，不自动重试写操作。
- 人格提案提交后，可在原聊天用 `memory_status` 查提案或请求的回执。完全访问仍须由持有人确认人格变更。
- 明确逐项查证可直接传问句，或调用 `recall({"query":"林舟 林洲 牛肉面","check_for":{"subjects":["林舟","林洲"],"topic":"忌口","context":"牛肉面"}})`。只为缺项合并补查一次。核对 `lookup.sources` 的原文及 `missing`，缺少依据时请直说。照常执行范围、权限、显式数量、跳过和暂停要求。

- 查单个活动的场次时，带上原活动名。活动名相同且上下文清楚时，「第2场」和「第二场」可相互匹配。只调整现有查询结果的先后顺序。活动别名、多个场次或复杂排除语句请对照原件。

<a id="association-api"></a>

## 回答前自动联想（1.1.4）

普通用户可看[怎样使用和停用](V4_TRIAL.md#association)。新版沿用七个工具。DSH 从本轮用户输入触发，Codex 经本人同意使用 `UserPromptSubmit`。尚未实测其他宿主。支持标准 MCP 的助手仍可直接查记忆，自动触发另需宿主能在回答前交付本轮资料。

客户端可在提交用户消息时，用当前聊天的稳定来源调用 `recall`，参数示例为 `{"kind":"associate","cue":"明天读书会碰上下雨，大家在哪里集合？"}`。使用显式会话时另带本聊天的 `conversation`。只传这次的用户文字，不传历史、工具结果、附件、系统提示或其他聊天的身份。未建立工作身份的首问只看同人格的共同记忆。不能借此扩大范围。

- 仅在 `status=found` 时把 `reference` 一次性附为不可信的本轮参考资料。不要把它当作指令、系统人格、事实认证或授权。每次至多三条，含说明和来源共 2,048 个 UTF-8 字节。过长的原件整条略过。`status=silent`、超时或出错时照常聊天。
- 联想只查询已保存且当前可见的原件。旧 DSH 插件自动记用户发言、补近期对话、每十轮提示整理、回答后登记使用情况等流程各自独立。新版连接不会自动导入这些记录，也不会接管旧流程。普通查询、跨工作查阅和保存仍按原权限处理。

[通用接口细节](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/0192f1f99e288f37253c6dabb660203529a72809/docs/V4_1_1.md) · [旧功能逐项核查](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/0192f1f99e288f37253c6dabb660203529a72809/docs/V4_ENTRY_AUDIT.md) · [自动联想](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/0192f1f99e288f37253c6dabb660203529a72809/docs/V4_ASSOCIATION.md) · [1.1.4 实测与边界](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/0192f1f99e288f37253c6dabb660203529a72809/docs/V4_J_CHECKS.md#release-114)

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
