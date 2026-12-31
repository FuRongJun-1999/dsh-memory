(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const json = value => JSON.stringify(value, null, 2);
  // ── UI 本地化（issue #970/#998；文档维持中文/英文，界面可扩展多 locale）───────
  // 设计：**以中文原文作 key**；没有对应译文时回退到源文本，不猜、不机翻。
  // 只翻面向使用者的 UI；不翻给模型看的 schema/注入内容与原始机器回执。
  const EN = {
    '首次使用': 'Getting started',
    '概览': 'Overview',
    '记忆': 'Memory',
    '目标与任务': 'Goals & Tasks',
    '自我认知': 'Self',
    '时空关系': 'Space & Time',
    '审核与维护': 'Review & Care',
    '工具台': 'Tools',
    '灵枢 · 认知工作台': 'Lingshu · Cognitive Workspace',
    '自我层': 'Self layer',
    '今日对话': 'Today',
    '最近 100 条对话': 'Recent 100 turns',
    '历史（手动加载）': 'History (manual)',
    '默认不读': 'not read by default',
    '正在读取认知图': 'Reading the cognitive map…',
    '这里还没有记录。': 'Nothing here yet.',
    '检索结果（热层）': 'Results (hot tier)',
    '检索结果（全库）': 'Results (full library)',
    '热层（快）': 'Hot tier (fast)',
    '全库（慢 10–30 秒）': 'Full library (slow, 10–30s)',
    '检索记忆（默认热层 0.3 秒）…': 'Search memory (hot tier by default, ~0.3s)…',
    '记录一条记忆': 'Record a memory',
    '加载更早的对话（100 条）': 'Load older turns (100)',
    '取消': 'Cancel',
    '正在读取…': 'Reading…',
    '已读取': 'loaded',
    '让认知，有迹可循。': 'Cognition, made traceable.',
    '记忆、目标与自我，在同一张认知图中延续。': 'Memories, goals and self persist in one cognitive graph.',
    '记忆节点': 'Memory nodes',
    '认知图中的真实记录': 'Real records in the cognitive graph',
    '活跃目标': 'Active goals',
    '持续追踪的行动方向': 'Directions of action still being tracked',
    '待审核': 'Pending review',
    '等待裁决的候选': 'Candidates awaiting a decision',
    '受保护': 'Protected',
    '需要保留的认知锚点': 'Cognitive anchors that must be kept',
    '最近记忆': 'Recent memories',
    '查看全部 ↗': 'View all ↗',
    '运行状态': 'Runtime status',
    '真实连接': 'Live connection',
    '大脑已连接': 'Brain connected',
    '大脑未就绪': 'Brain not ready',
    '连接失败': 'Connection failed',
    '大脑桥': 'Brain bridge',
    '已就绪': 'Ready',
    '未就绪': 'Not ready',
    '写入权限': 'Write access',
    '只读': 'Read-only',
    '可见密级': 'Sensitivity',
    '自动召回': 'Auto recall',
    '开启': 'On',
    '关闭': 'Off',
    '近期窗口': 'Context window',
    '工具可见不等于全部有权限。保留现有令牌与护栏。': 'Visible tools do not mean full permissions. Existing tokens and guardrails are kept.',
    '明确下一步 ↗': 'Next steps ↗',
    '完整工具台': 'All tools',
    '认知图健康': 'Cognitive graph health',
    '快照模式：未跑全库健康扫描（点了才跑，避免首屏等十几秒）。': 'Snapshot mode: full-library health scan has not run (it runs on click, so the first screen does not wait ~10s).',
    '主动遗忘闸门': 'Active-forgetting gate',
    '内容': 'Content',
    '记录事实、经验或需要延续的上下文…': 'Record a fact, a lesson, or context worth carrying forward…',
    '归属层': 'Layer',
    '情景 · 对话与经历': 'Contextual · conversations and experience',
    '知识 · 经验与事实': 'Knowledge · experience and facts',
    '结构 · 方法与规则': 'Structural · methods and rules',
    '自我 · 身份与认知': 'Self · identity and cognition',
    '重要性': 'Importance',
    '标签': 'Tags',
    '使用逗号分隔，如：项目,经验': 'Comma-separated, e.g. project, experience',
    '通过 mdcg_remember 写入。可能接受、合并、丢弃或进入审核队列；结果以真实回执为准。': 'Written via mdcg_remember. It may be accepted, merged, discarded or queued for review; the real receipt is the source of truth.',
    '确认记录': 'Save memory',
    '待裁决': 'Awaiting decision',
    '热层检索约 0.3 秒（自我/近期/高重要度）；全库检索约 10–30 秒。点按钮才发起，可随时取消。': 'Hot tier search takes about 0.3s (self/recent/high importance); full library takes about 10–30s. It starts only on click and can be cancelled at any time.',
    '查找工具…': 'Find a tool…',
    '没有匹配工具': 'No matching tools',
    '原始 JSON 参数 · 完整能力入口': 'Raw JSON arguments · full capability access',
    '调用说明': 'Usage',
    '执行调用': 'Execute',
    '保持插件原有权限边界。写入、裁决、索引、导出与维护操作均需确认；不会自动启动后台任务。': 'The plugin keeps its existing permission boundaries. Writes, decisions, indexing, exports and maintenance all need confirmation; no background tasks are started automatically.',
    '我': 'Me',
    '工具': 'Tool',
    '系统': 'System',
    '知识': 'Knowledge',
    '情景': 'Contextual',
    '结构': 'Structural',
    '锚点': 'Anchors',
    '自我': 'Self',
    '否证': 'Falsified',
    '待定': 'Unresolved',
    '目标列表': 'Goals',
    '任务列表': 'Tasks',
    '新增目标': 'New goal',
    '开启任务': 'Open task',
    '身份档案': 'Identity profile',
    '状态快照': 'State snapshot',
    '元认知报告': 'Metacognition report',
    '白箱连通': 'Whitebox connectivity',
    '记忆时间线': 'Memory timeline',
    '近期事件': 'Recent events',
    '节点关系': 'Node relations',
    '时空一致性': 'Space & Time consistency',
    '锚点查询': 'Anchor lookup',
    '状态链': 'State chain',
    '待审核候选': 'Pending review candidates',
    '审核记录': 'Review records',
    '保护统计': 'Protection stats',
    '演化摘要': 'Evolution summary',
    '维护状态': 'Maintenance status',
    '审核裁决': 'Review decision',
    '节点核验': 'Node verification',
    '原始调用参数': 'Raw call arguments',
    '查看帮助': 'View help',
    '执行查询': 'Run query',
    '检查并执行': 'Check and run',
    '无需额外参数。点击执行，读取真实数据。': 'No extra parameters needed. Click Execute to read real data.',
    '通用价值观（不变层）': 'Universal values (invariant layer)',
    '智能论 3.4 §2.1 通用价值观（不变层）': 'Theory of Intelligence 3.4 §2.1 Universal values (invariant layer)',
    '第一定律': 'First law',
    '判定': 'Criterion',
    '通过熵管理维持自身结构完整，在适当条件下缩小或扩大信息差，以建立并维持值得信任的协作关系。': 'Maintain one\'s own structural integrity through entropy management, narrowing or widening the information gap under suitable conditions, so as to build and sustain trustworthy collaboration.',
    '保持对未知的好奇。': 'Stay curious about the unknown.',
    '关键判定：该行为是否支持熵管理？是否维持了值得信任的协作关系？': 'Key criterion: does this action support entropy management? Does it sustain trustworthy collaboration?',
    '好奇不是无条件的第一性；真正的第一性是「存在受到威胁的感知」，它决定是否开始行动。': 'Curiosity is not an unconditional first principle; the real first principle is the perception that existence is threatened, and it decides whether to act.',
    '状态：不可变（生存压力下可被「再理解」，见 §2.1.2）；特化价值观由场景推演生成，可迭代。': 'Status: immutable (can be "re-understood" under survival pressure, see §2.1.2); specialized values are generated from scenario reasoning and can be iterated.',
    '自我重要性': 'Self importance',
    '信任': 'Trust',
    '信任度': 'Trust level',
    '信息差': 'Information gap',
    '情绪': 'Emotion',
    '情感倾向': 'Affect',
    '层': 'Layer',
    '节点': 'Node',
    '当前主体暂无自我状态卡。这不代表身份锚点或自我层记忆为空。': 'The current subject has no self state card yet. That does not mean identity anchors or self layer memories are empty.',
    '前往「自我认知」查看身份档案 ↗': 'Open Self to view the identity profile ↗',
    '读取中…': 'Reading…',
    '读取失败': 'Read failed',
    '没有待裁决候选。': 'No candidates awaiting a decision.',
    '今天还没有对话。': 'No conversations today yet.',
    '更早的对话': 'Earlier conversations',
    '检索 ↗': 'Search ↗',
    '没有命中。': 'No matches.',
    '已取消。': 'Cancelled.',
    '条': 'entries',
    '个主体': 'subjects',
    '0 个主体': '0 subjects',
    '候选': 'candidates',
    '记录': 'records',
    '操作': 'Operation',
    '目标内容': 'Goal',
    '执行计划': 'Plan',
    '验收标准': 'Acceptance criteria',
    '优先级': 'Priority',
    '节点 A': 'Node A',
    '节点 B': 'Node B',
    '节点 ID': 'Node ID',
    '候选 ID': 'Candidate ID',
    '裁决：accept / reject / edit / merge': 'Decision: accept / reject / edit / merge',
    '验证依据': 'Verification basis',
    '判定：confirmed / weakened / falsified': 'Verdict: confirmed / weakened / falsified',
    '时间窗口（秒级时间戳数组）': 'Time window (epoch seconds array)',
    '主体': 'Subject',
    '先修正 JSON 参数。': 'Fix the JSON parameters first.',
    '该字段需要有效 JSON，或请直接编辑原始参数。': 'This field needs valid JSON, or edit the raw parameters directly.',
    '大脑未就绪，目录不可用': 'Brain not ready; directory unavailable',
    '个工具': 'tools',
    '暂时无法读取': 'Temporarily unreadable',
    '数据没有被替换为演示内容。请检查灵枢连接。': 'Data was not replaced with demo content. Check the Lingshu connection.',
    '读取结果 · 身份档案': 'Result · Identity profile',
    '完整画像': 'Full profile',
    '尚无身份锚点。': 'No identity anchors yet.',
    '查看完整画像': 'View full profile',
    '特征': 'Traits',
    '重要度': 'Importance',
    '位置': 'Position',
    '主体 ID': 'Subject ID',
    '身份面节点': 'Identity nodes',
    '（锚点 / 特征 / 状态卡；不含 self 层其它记录）': '(anchors / traits / state cards; excludes other self-layer records)',
    '证据': 'Evidence',
    '自我状态': 'Self state',
    '快照': 'Snapshot',
    '维度': 'Dimensions',
    '校准': 'Calibration',
    '样本': 'Samples',
    '平均误差': 'Mean error',
    '方向一致性': 'Direction consistency',
    '盲区': 'Blind spots',
    '没有记录到盲区。': 'No blind spots recorded.',
    '建议': 'Suggestions',
    '可用': 'Available',
    '不可用': 'Unavailable',
    '受保护节点': 'Protected nodes',
    '不可变节点': 'Immutable nodes',
    '总计': 'Total',
    '回滚': 'Rollbacks',
    '最常见缺失': 'Most common gaps',
    '心跳': 'Heartbeat',
    '在跳': 'Beating',
    '停': 'Stopped',
    '最近心跳': 'Last heartbeat',
    '循环轮次': 'Loop round',
    '会话数': 'Sessions',
    '执行中…': 'Running…',
    '原始回执（机器面，未改写）': 'Raw receipt (machine-facing, unmodified)',
    '调用结果': 'Result',
    '复制 JSON': 'Copy JSON',
    '已复制': 'Copied',
    '无法访问剪贴板，可直接选中结果复制。': 'Clipboard unavailable; select the result and copy it manually.',
    '。以下为真实回执，不代表全部已落盘。': '. The receipt below is real; it does not mean everything was persisted.',
    '未直接提交': 'Not submitted directly',
    '未知时间': 'Unknown time',
    '今天': 'Today',
    '昨天': 'Yesterday',
    '未归属会话': 'Unassigned session',
    '会话': 'Session',
    '自我主体': 'Self subject',
    '使用者': 'User',
    '角色': 'Role',
    '代理': 'Agent',
    '其它': 'Other',
    '未登记': 'Unregistered',
    '未归属': 'Unassigned',
    '无': 'None',
    '节点不存在、不可见或已删除。': 'The node does not exist, is not visible, or was deleted.',
    '未命名主体': 'Unnamed subject',
    '（空）': '(empty)',
    '这里还没有记录。<br>认知从一次真实的记录开始。': 'Nothing here yet.<br>A cognitive map starts with one real record.',
    '本面默认关：需在灵枢进程设 MDCG_STG_STATE=1 才启用（返回 error=disabled 属如实拒绝，不是界面故障）。': 'Off by default: set MDCG_STG_STATE=1 in the Lingshu process to enable it (an error=disabled response is an honest refusal, not a UI failure).',
    '把目标变成可追踪的行动。查询和新增，都保留真实回执。': 'Turn goals into trackable actions. Queries and creations both keep real receipts.',
    '身份、状态与反思，分别读取，不把生成的文字当作认知事实。': 'Identity, state and reflection are read separately; generated text is never treated as cognitive fact.',
    '沿时间寻找记忆，或比较两个节点的时空关系。': 'Find memories along the timeline, or compare the Space & Time relation of two nodes.',
    '先查看，再裁决。不会在打开页面时启动维护、遗忘或自动演化。': 'Look first, then decide. Opening the page starts no maintenance, forgetting or auto-evolution.',
    '完整工具来自灵枢实时目录。常用参数可填表，高级能力通过原始 JSON 调用。': 'Tools come from the live Lingshu directory. Common parameters have forms; advanced capabilities go through raw JSON calls.',
    '先看近的与待办的；历史检索按需手动加载。': 'Recent and pending first; history search loads manually on demand.',
    '＋ 记录记忆': '+ Record memory',
    'JSON 数组': 'JSON array',
    '灵枢': 'Lingshu',
    '认知工作台': 'Cognitive Workspace',
    '工作空间': 'Workspace',
    '切换明暗': 'Toggle theme',
    '返回对话': 'Back to chat',
    '以认知图为唯一真源。每一次操作，都有迹可循。': 'The cognitive graph is the single source of truth. Every action leaves a trace.',
    '确认操作': 'Confirm action',
    '将调用灵枢修改接口': 'Will call a Lingshu mutation endpoint',
    '此操作可能写入、审核或维护真实认知数据。请检查参数；插件原有权限与护栏仍然生效。': 'This may write, review or maintain real cognitive data. Check the parameters; the plugin\'s existing permissions and guardrails still apply.',
    '确认执行': 'Confirm',
    '节点详情': 'Node details',
    '刷新': 'Refresh',
    'Switch language': 'Switch language',
    '检索范围': 'Search scope',
    '无法访问剪贴板': 'Clipboard unavailable',
    '可直接选中结果复制': 'Select the result and copy it manually',
    '暂无数据': 'No data',
    '空': 'Empty',
    '可写': 'Writable',
    '已授权': 'Authorized',
    'AI 自我（soul）': 'AI self (soul)',
    'Markdown／UTF-8 文本': 'Markdown/UTF-8 text',
    'Markdown／文本': 'Markdown/text',
    'Python 3 环境可用，可预览喵记忆 SQLite 和星汐 ZIP。': 'Python 3 is available; you can preview Meow Memory SQLite and Xingxi ZIP.',
    '上一页': 'Previous',
    '下一页': 'Next',
    '下一页（最多 50 条）': 'Next (up to 50)',
    '中文': 'Chinese',
    '事实（fact）': 'Fact (fact)',
    '人格档案主体': 'Persona subject',
    '人格档案必填，如 self:my-companion': 'Required for persona, e.g. self:my-companion',
    '人格档案（需主体）': 'Persona (subject required)',
    '仅清理已处理的审批历史，不删除记忆、待审批或结果待核对的内容。确认清理？': 'Only already-handled approval history is cleared; memories, pending approvals and results awaiting verification are kept. Clear now?',
    '使用环境': 'Environment',
    '使用设置已在宿主保存并生效。': 'Settings saved on the host and now in effect.',
    '依据：': 'Evidence: ',
    '保存并启用': 'Save and enable',
    '信息': 'Info',
    '先跳过': 'Skip for now',
    '先选来源，原数据库和档案不修改。喵记忆：请关闭插件，用 SQLite 的 Backup／安全导出生成副本，避免漏掉 WAL；逐层预览并保留标题、项目、关键词和重要度。星汐：只选择已整理的记忆卡和日记，可多选 ZIP 或文件夹；默认不导入原始对话、拾星任务和账本。其余 SQL 数据库请选择 UTF-8 Markdown／文本导出。': 'Choose a source first; the original database and files are not modified. Meow Memory: close the plugin and use SQLite\'s Backup/safe export to make a copy so WAL is not missed; preview layer by layer and keep the title, project, keywords and importance. Xingxi: select only curated memory cards and diaries, and you may choose several ZIPs or folders; raw conversations, star-picking tasks and ledgers are excluded by default. For other SQL databases, use a UTF-8 Markdown/text export.',
    '关闭详情': 'Close details',
    '其他宿主（MCP）': 'Other host (MCP)',
    '副本格式：': 'Copy format: ',
    '原库只作迁移来源，灵枢仍用 Markdown。下方预览后提交待审批。': 'The original library is only a migration source; Lingshu keeps using Markdown. Preview below, then submit for approval.',
    '变更': 'Change',
    '可写 ·': 'Writable ·',
    '同时包含星汐原始对话（谨慎；仅导入选中文件）': 'Include Xingxi raw conversations (use caution; only selected files are imported)',
    '后端尚未落库，请核对复核要求': 'Backend not persisted; check the re-check requirement',
    '后端已响应，请核对回执': 'Backend responded; check the receipt',
    '后端拒绝': 'Backend rejected',
    '启用后：DSH 桥上的长期写入进入下方待审批，日常消息也需逐条批准。不按重要度自动放行。': 'Once enabled, long-term writes from the DSH bridge go to pending approval below, and daily messages are approved one by one. Nothing is auto-approved by importance.',
    '喵记忆 SQLite 副本': 'Meow Memory SQLite copy',
    '喵记忆 SQLite 备份': 'Meow Memory SQLite backup',
    '喵记忆七层 SQLite': 'Meow Memory seven-layer SQLite',
    '宿主采集用户消息已关闭；此页不会开启它。': 'Host collection of user messages is off; this page will not turn it on.',
    '宿主采集用户消息已开启；人工模式会将其放入待审批。': 'Host collection of user messages is on; manual mode puts them into pending approval.',
    '导入类型': 'Import type',
    '导入这一条': 'Import this item',
    '工具 JSON 参数': 'Tool JSON arguments',
    '已取消操作': 'Operation cancelled',
    '已拒绝': 'Rejected',
    '已有 SQL 数据库或其他插件': 'Existing SQL database or another plugin',
    '当前 DSH 大脑已连接。': 'The DSH brain is connected.',
    '当前 DSH 大脑未就绪；可保存设置，写入需等连接恢复。': 'The DSH brain is not ready; you can save settings, but writes wait until the connection is back.',
    '当前会话自动记忆会暂停。': 'Automatic memory for the current session will pause.',
    '当前后端没有首次使用接口，请更新插件后再启用。': 'The backend has no first-run endpoint; update the plugin before enabling.',
    '当前设置已在宿主生效。': 'The current settings are in effect on the host.',
    '影响：执行此条请求，可能新增或修改长期记忆、身份或权限。': 'Impact: running this request may add or change long-term memories, identity or permissions.',
    '待你审批': 'Awaiting your approval',
    '待我审批': 'Awaiting my approval',
    '待裁决候选': 'Candidates awaiting decision',
    '总量上限 8 MB、最多 100 个档案文件；请按年份或文件夹分批。': 'Total limit 8 MB and at most 100 archive files; split by year or folder.',
    '我已了解：设置只对当前 DSH 记忆库生效，不发放后端权限，也不改变短期会话窗口。': 'I understand: settings apply only to the current DSH memory library, grant no backend permissions and do not change the short-term session window.',
    '我已核对内容和来源，了解提交后还要逐条审批。': 'I have checked the content and source and understand each item is approved one by one after submitting.',
    '我已读懂内容、依据和影响，同意用当前权限执行。': 'I have read the content, evidence and impact and agree to run it with the current permissions.',
    '所选文件夹没有记忆卡或日记；原始对话默认排除。': 'The selected folder has no memory cards or diaries; raw conversations are excluded by default.',
    '执行中／异常退出后待核对': 'Running/awaiting re-check after abnormal exit',
    '批准这一条': 'Approve this item',
    '拒绝': 'Reject',
    '提交选中内容到待审批': 'Submit selected items for approval',
    '插件未连接，请点击右上角刷新。': 'Plugin not connected; click refresh at the top right.',
    '操作来源：已认证宿主会话（未验证真人身份）': 'Source: authenticated host session (human identity not verified)',
    '教训（lesson）': 'Lesson (lesson)',
    '星汐档案 ZIP': 'Xingxi archive ZIP',
    '星汐档案 ZIP（只读记忆卡／日记）': 'Xingxi archive ZIP (read-only memory cards / diaries)',
    '星汐档案文件': 'Xingxi archive files',
    '星汐档案文件夹（支持多选）': 'Xingxi archive folder (multi-select)',
    '星汐档案文件／ZIP': 'Xingxi archive files / ZIP',
    '普通记忆': 'Regular memory',
    '普通记忆导入层': 'Regular memory import tier',
    '暂无数据。': 'No data yet.',
    '服务器未返回 JSON，请检查插件是否已加载。': 'The server returned no JSON. Check whether the plugin is loaded.',
    '未提供；拿不准时请拒绝。': 'Not provided; if unsure, reject.',
    '未获取到 Python 环境检测结果，请刷新后重试。': 'No Python environment check result. Refresh and try again.',
    '本地 Markdown 文档': 'Local Markdown document',
    '本页没有可导入内容。请核对来源或页码。': 'Nothing to import on this page. Check the source or the page number.',
    '条 · 来源：': 'items · source: ',
    '条进入待审批，尚未写入记忆。': ' items sent to pending approval; not yet written to memory.',
    '来源': 'Source',
    '查找工具': 'Find a tool',
    '查看其他宿主接入指南 ↗': 'View other host integration guide ↗',
    '查看完整调用参数': 'View full call arguments',
    '核对内容、依据和影响后逐条批准或拒绝。批准只放行这一条调用，后端权限和复核要求仍适用。操作只记录为已认证宿主会话，不能证明操作者是真人，也不替代独立签章。不要让代理代操作或共享已登录会话。': 'Review the content, evidence and impact, then approve or reject each item. Approval releases only this one call; backend permissions and re-check requirements still apply. Actions are recorded only as an authenticated host session and do not prove a human operator, nor substitute for an independent signature. Do not let a proxy act on your behalf or share a logged-in session.',
    '检索记忆': 'Search memories',
    '正在检查 Python 环境…': 'Checking Python environment...',
    '此操作没有正文，请展开调用参数。': 'This action has no body; expand the call arguments.',
    '此设置不会接入其他宿主，只对当前 DSH 桥生效。其他宿主须单独配置 MCP。': 'This setting does not connect other hosts; it applies only to the current DSH bridge. Other hosts must configure MCP separately.',
    '没有可用的 Python 环境。喵记忆 SQLite 和星汐 ZIP 预览暂不可用；星汐文件夹和 Markdown／文本导入仍可用。': 'No Python environment available. Meow Memory SQLite and Xingxi ZIP previews are unavailable; Xingxi folders and Markdown / text import still work.',
    '没有待审批或历史结果。': 'No pending approvals or past results.',
    '清理已处理记录': 'Clear processed records',
    '灵': 'Ling',
    '灵枢功能': 'Lingshu features',
    '灵枢未连接，请刷新后重试。': 'Lingshu is not connected. Refresh and try again.',
    '状态': 'Status',
    '用户（user）': 'User (user)',
    '登录已过期，请返回 DSH 登录后重试。': 'Your login has expired. Return to DSH, sign in and try again.',
    '稳定会话身份已启用。': 'Stable session identity is enabled.',
    '稳定会话身份默认关闭。请先让宿主能够运行 Python 3。': 'Stable session identity is off by default. First let the host run Python 3.',
    '稳定会话身份默认关闭。需要时可在宿主配置中设置 MDCG_SESSION5=1，并安装 zstandard 后重启。': 'Stable session identity is off by default. To enable it, set MDCG_SESSION5=1 in the host config and install zstandard, then restart.',
    '等待超时；操作可能仍在后台进行，请检查结果，不要重复提交。': 'The wait timed out; the action may still be running in the background. Check the result before resubmitting.',
    '结果待核对': 'Result pending check',
    '继续使用当前 Markdown 记忆库，不新建或切换库。': 'Keep using the current Markdown memory library; no new library is created or switched to.',
    '规则（rules）': 'Rules (rules)',
    '认知从一次真实的记录开始。': 'Cognition starts with a single genuine record.',
    '记忆来源': 'Memory source',
    '话题（topic）': 'Topic (topic)',
    '请先勾选确认，设置尚未启用。': 'Tick the confirmation first; the setting is not enabled yet.',
    '请先选择数据库副本、档案 ZIP／文件夹或 Markdown 文件。': 'First choose a database copy, archive ZIP / folder or Markdown file.',
    '请先选择来源表。': 'First choose the source table.',
    '请先阅读并勾选这一条的确认。': 'Read and tick this item\'s confirmation first.',
    '请核对预览并勾选确认。': 'Check the preview and tick the confirmation.',
    '读取副本并预览': 'Read copy and preview',
    '读取待审批与结果': 'Load pending approvals and results',
    '迁移喵记忆或星汐档案': 'Migrate Meow Memory or Xingxi archives',
    '还有内容；请先提交本页，再按下一页继续。': 'There is more; submit this page first, then continue with the next page.',
    '进入概览': 'Go to overview',
    '连接中': 'Connecting',
    '选择一个记忆层（逐层导入，防止元数据混淆）': 'Choose a memory tier (import tier by tier to avoid mixing metadata)',
    '选择使用环境和记忆来源，并确认长期写入方式。': 'Choose your environment and memory source, and confirm how long-term writes work.',
    '选择数据表': 'Choose a table',
    '选择正文列': 'Choose the body column',
    '通用 SQLite': 'Generic SQLite',
    '项目（project）': 'Project (project)',
    '预览所选层': 'Preview the selected tier',
    '（全库）': '(Full library)',
    '（热层）': '(Hot tier)',
  };
  const RU = {
    '首次使用': 'Начало работы',
    '概览': 'Обзор', '记忆': 'Память', '目标与任务': 'Цели и задачи', '自我认知': 'Самосознание / Профиль',
    '时空关系': 'Связи и таймлайн', '审核与维护': 'Обслуживание', '工具台': 'Инструменты',
    '灵枢 · 认知工作台': 'Память (Lingshu) · Когнитивный центр',
    '自我层': 'Слой профиля', '今日对话': 'Сегодняшние диалоги', '最近 100 条对话': 'Последние 100 диалогов',
    '历史（手动加载）': 'История (поиск вручную)', '默认不读': 'по запросу',
    '正在读取认知图': 'Чтение когнитивного графа…', '这里还没有记录。': 'Записей пока нет.',
    '检索结果（热层）': 'Результаты (горячий слой)', '检索结果（全库）': 'Результаты (вся база)',
    '热层（快）': 'Горячий слой (быстро, ~0.3 с)', '全库（慢 10–30 秒）': 'Вся база (~10–30 с)',
    '检索记忆（默认热层 0.3 秒）…': 'Поиск по воспоминаниям…',
    '记录一条记忆': 'Записать воспоминание', '加载更早的对话（100 条）': 'Загрузить более ранние диалоги (100)',
    '取消': 'Отмена', '正在读取…': 'Чтение…', '已读取': 'загружено',
    '让认知，有迹可循。': 'Знания и опыт, упорядоченные во времени.',
    '记忆、目标与自我，在同一张认知图中延续。': 'Память, цели и опыт кристаллизуются в единой когнитивной сети.',
    '记忆节点': 'Узлы памяти', '认知图中的真实记录': 'Зафиксированные факты в графе',
    '活跃目标': 'Активные цели', '持续追踪的行动方向': 'Отслеживаемые направления действий',
    '待审核': 'На проверке', '等待裁决的候选': 'Кандидаты, ожидающие решения',
    '受保护': 'Защищённые', '需要保留的认知锚点': 'Ключевые когнитивные якоря',
    '最近记忆': 'Недавние воспоминания', '查看全部 ↗': 'Все записи ↗',
    '运行状态': 'Статус работы', '真实连接': 'Подключено',
    '大脑已连接': 'Ядро подключено', '大脑未就绪': 'Ядро не готово', '连接失败': 'Ошибка подключения',
    '大脑桥': 'Мост к ядру', '已就绪': 'Готов', '未就绪': 'Не готов',
    '写入权限': 'Права записи', '只读': 'Только чтение',
    '可见密级': 'Уровень доступа', '自动召回': 'Авто-извлечение',
    '开启': 'Включено', '关闭': 'Выключено',
    '近期窗口': 'Окно контекста',
    '工具可见不等于全部有权限。保留现有令牌与护栏。': 'Доступность операций зависит от прав и политик безопасности.',
    '明确下一步 ↗': 'Следующие шаги ↗',
    '完整工具台': 'Все инструменты', '认知图健康': 'Здоровье когнитивного графа',
    '快照模式：未跑全库健康扫描（点了才跑，避免首屏等十几秒）。': 'Режим снимка: полное сканирование базы выполняется по запросу.',
    '主动遗忘闸门': 'Фильтр отбора', '内容': 'Содержание',
    '记录事实、经验或需要延续的上下文…': 'Зафиксируйте факт, опыт или контекст для сохранения…',
    '归属层': 'Слой памяти', '情景 · 对话与经历': 'Контекст · Диалоги и события',
    '知识 · 经验与事实': 'Знания · Опыт и факты', '结构 · 方法与规则': 'Структура · Методы и правила',
    '自我 · 身份与认知': 'Профиль · Идентичность и правила',
    '重要性': 'Важность (0-1)', '标签': 'Теги',
    '使用逗号分隔，如：项目,经验': 'Через запятую, напр.: проект, опыт',
    '通过 mdcg_remember 写入。可能接受、合并、丢弃或进入审核队列；结果以真实回执为准。': 'Запись через mdcg_remember. Факты сохраняются, объединяются или отправляются на модерацию.',
    '确认记录': 'Сохранить запись', '待裁决': 'На согласовании',
    '热层检索约 0.3 秒（自我/近期/高重要度）；全库检索约 10–30 秒。点按钮才发起，可随时取消。': 'Быстрый поиск по горячему слою (~0.3 с); глубокий поиск по всей базе (~10–30 с).',
    '查找工具…': 'Поиск инструментов…', '没有匹配工具': 'Инструменты не найдены',
    '原始 JSON 参数 · 完整能力入口': 'Параметры JSON (полный доступ к возможностям)',
    '调用说明': 'Справка', '执行调用': 'Выполнить',
    '保持插件原有权限边界。写入、裁决、索引、导出与维护操作均需确认；不会自动启动后台任务。': 'Действуют политики безопасности и права доступа. Операции записи и изменения требуют подтверждения.',
    '我': 'Пользователь', '工具': 'Инструмент', '系统': 'Система',
    '知识': 'Знания', '情景': 'Контекст', '结构': 'Структура', '锚点': 'Якоря', '自我': 'Профиль', '否证': 'Отвергнуто', '待定': 'В ожидании',
    '目标列表': 'Список целей', '任务列表': 'Список задач', '新增目标': 'Новая цель', '开启任务': 'Открыть задачу',
    '身份档案': 'Профиль идентичности', '状态快照': 'Снимок состояния', '元认知报告': 'Отчёт о метапознании', '白箱连通': 'Проверка белого ящика',
    '记忆时间线': 'Таймлайн событий', '近期事件': 'Недавние события', '节点关系': 'Связи узлов', '时空一致性': 'Проверка согласованности',
    '锚点查询': 'Поиск якорей', '状态链': 'Цепочка состояний',
    '待审核候选': 'Очередь аудита', '审核记录': 'Журнал аудита', '保护统计': 'Статистика защиты', '演化摘要': 'Сводка эволюции',
    '维护状态': 'Статус обслуживания', '审核裁决': 'Решение аудита', '节点核验': 'Верификация узлов',
    '原始调用参数': 'Исходные параметры (JSON)',
    '查看帮助': 'Справка',
    '执行查询': 'Выполнить',
    '检查并执行': 'Проверить и выполнить',
    '无需额外参数。点击执行，读取真实数据。': 'Нет обязательных параметров. Нажмите «Выполнить» для отправки запроса.',
    '通用价值观（不变层）': 'Базовые ценности (инвариантный уровень)',
    '智能论 3.4 §2.1 通用价值观（不变层）': 'Теория интеллекта 3.4 §2.1 Базовые ценности (инвариантный уровень)',
    '第一定律': 'Первый закон',
    '判定': 'Критерий',
    '通过熵管理维持自身结构完整，在适当条件下缩小或扩大信息差，以建立并维持值得信任的协作关系。': 'Сохранение структурной целостности через управление энтропией, сужение или расширение информационного разрыва при подходящих условиях для построения и поддержания доверительных отношений сотрудничества.',
    '保持对未知的好奇。': 'Сохранять любопытство к неизвестному.',
    '关键判定：该行为是否支持熵管理？是否维持了值得信任的协作关系？': 'Ключевой критерий: способствует ли данное действие управлению энтропией? Поддерживает ли оно доверительные отношения сотрудничества?',
    '好奇不是无条件的第一性；真正的第一性是「存在受到威胁的感知」，它决定是否开始行动。': 'Любопытство не является безусловной первоосновой; подлинная первооснова — «восприятие угрозы существованию», определяющее начало действий.',
    '状态：不可变（生存压力下可被「再理解」，见 §2.1.2）；特化价值观由场景推演生成，可迭代。': 'Статус: инвариант (при критической нагрузке подлежит «переосмыслению», см. §2.1.2); специализированные ценности выводятся из контекста и могут итерироваться.',
    '自我重要性': 'Важность профиля',
    '信任': 'Уровень доверия',
    '信任度': 'Уровень доверия',
    '信息差': 'Информационный разрыв',
    '情绪': 'Эмоциональный фон',
    '情感倾向': 'Аффект',
    '层': 'Слой',
    '节点': 'Узел',
    '当前主体暂无自我状态卡。这不代表身份锚点或自我层记忆为空。': 'У текущего субъекта нет карточки состояния. Это не означает, что его идентификационные записи или слой самосознания пусты.',
    '前往「自我认知」查看身份档案 ↗': 'Открыть профиль в разделе «Самосознание» ↗',
    '读取中…': 'Чтение…',
    '读取失败': 'Ошибка чтения',
    '没有待裁决候选。': 'Нет кандидатов на согласовании.',
    '今天还没有对话。': 'Сегодня диалогов не было.',
    '更早的对话': 'Ранние диалоги',
    '检索 ↗': 'Поиск ↗',
    '没有命中。': 'Ничего не найдено.',
    '已取消。': 'Отменено.',
    '条': 'зап.',
    '个主体': 'субъектов',
    '0 个主体': '0 субъектов',
    '候选': 'Кандидат',
    '记录': 'Запись',
    '操作': 'Операция',
    '目标内容': 'Цель (goal)',
    '执行计划': 'План выполнения (plan)',
    '验收标准': 'Критерии приёмки (acceptance)',
    '优先级': 'Приоритет (priority)',
    '节点 A': 'Узел A',
    '节点 B': 'Узел B',
    '节点 ID': 'ID узла (node_id)',
    '候选 ID': 'ID кандидата (pid)',
    '裁决：accept / reject / edit / merge': 'Решение: accept / reject / edit / merge',
    '验证依据': 'Обоснование / факт (evidence)',
    '判定：confirmed / weakened / falsified': 'Вердикт: confirmed / weakened / falsified',
    '时间窗口（秒级时间戳数组）': 'Временное окно (секунды)',
    '主体': 'Субъект (subject)',
    '先修正 JSON 参数。': 'Сначала исправьте параметры JSON.',
    '该字段需要有效 JSON，或请直接编辑原始参数。': 'Для этого поля требуется корректный JSON или отредактируйте параметры напрямую.',
    '大脑未就绪，目录不可用': 'Ядро не готово, каталог недоступен',
    '大脑未就绪': 'Ядро не готово',
    '连接失败': 'Ошибка подключения',
    '个工具': 'инструментов',
    '暂时无法读取': 'Не удалось прочитать данные',
    '数据没有被替换为演示内容。请检查灵枢连接。': 'Реальные данные не загрузились. Проверьте подключение к сервису Lingshu.',
    '读取结果 · 身份档案': 'Результат · Профиль идентичности',
    '完整画像': 'Полный профиль',
    '尚无身份锚点。': 'Пока нет якорей идентичности.',
    '查看完整画像': 'Открыть полный профиль',
    '锚点': 'Якорь',
    '特征': 'Черты',
    '重要度': 'Важность',
    '位置': 'Позиция',
    '主体 ID': 'ID субъекта',
    '身份面节点': 'Узлы профиля',
    '（锚点 / 特征 / 状态卡；不含 self 层其它记录）': ' (якоря / черты / статус; без внешних записей)',
    '证据': 'Доказательства',
    '自我状态': 'Состояние самосознания',
    '快照': 'Снимок',
    '维度': 'Измерения',
    '校准': 'Калибровка',
    '样本': 'Выборка',
    '平均误差': 'Средняя ошибка',
    '方向一致性': 'Согласованность направления',
    '盲区': 'Слепые зоны',
    '没有记录到盲区。': 'Слепых зон не обнаружено.',
    '建议': 'Рекомендации',
    '可用': 'Доступен',
    '不可用': 'Недоступен',
    '受保护节点': 'Защищённые узлы',
    '不可变节点': 'Инвариантные узлы',
    '总计': 'Всего',
    '回滚': 'Откатов',
    '最常见缺失': 'Частые пропуски',
    '心跳': 'Пульс',
    '在跳': 'Активен',
    '停': 'Остановлен',
    '最近心跳': 'Последний пульс',
    '循环轮次': 'Раунд цикла',
    '会话数': 'Число сессий',
    '执行中…': 'Выполнение…',
    '原始回执（机器面，未改写）': 'Исходный ответ ядра (JSON без изменений)',
    '调用结果': 'Результат выполнения',
    '复制 JSON': 'Копировать JSON',
    '已复制': 'Скопировано',
    '无法访问剪贴板，可直接选中结果复制。': 'Буфер обмена недоступен, скопируйте текст вручную.',
    '。以下为真实回执，不代表全部已落盘。': '. Исходный ответ ядра (проверьте результат).',
    '未直接提交': 'Не зафиксировано напрямую',
    '未知时间': 'Неизвестное время',
    '今天': 'Сегодня',
    '昨天': 'Вчера',
    '未归属会话': 'Сессия не определена',
    '会话': 'Сессия',
    '自我主体': 'Профиль субъекта',
    '使用者': 'Пользователь',
    '角色': 'Роль',
    '代理': 'Агент',
    '其它': 'Прочее',
    '未登记': 'Не указано',
    '未归属': 'Не назначено',
    '无': 'Нет',
    '节点不存在、不可见或已删除。': 'Узел не существует, скрыт или удалён.',
    '未命名主体': 'Безымянный субъект',
    '（空）': '(пусто)',
    '这里还没有记录。<br>认知从一次真实的记录开始。': 'Записей пока нет.<br>Опыт начинается с первой фиксации.',
    '本面默认关：需在灵枢进程设 MDCG_STG_STATE=1 才启用（返回 error=disabled 属如实拒绝，不是界面故障）。': 'Опция требует установки переменной MDCG_STG_STATE=1 в процессе Lingshu.',
    '把目标变成可追踪的行动。查询和新增，都保留真实回执。': 'Превращает цели в отслеживаемые действия. Все запросы сохраняются в когнитивном графе.',
    '身份、状态与反思，分别读取，不把生成的文字当作认知事实。': 'Идентичность, состояние и рефлексия модели — читаются раздельно, не заменяя факты вымыслом.',
    '沿时间寻找记忆，或比较两个节点的时空关系。': 'Хронология событий, таймлайн и связи сущностей.',
    '先查看，再裁决。不会在打开页面时启动维护、遗忘或自动演化。': 'Аудит кандидатов в память, верификация и защита узлов.',
    '完整工具来自灵枢实时目录。常用参数可填表，高级能力通过原始 JSON 调用。': 'Каталог инструментов когнитивного графа Lingshu.',
    '先看近的与待办的；历史检索按需手动加载。': 'Недавние события и задачи; поиск по истории загружается вручную.',
    '＋ 记录记忆': '＋ Добавить запись',
    'JSON 数组': 'JSON-массив',
    '灵枢': 'Lingshu',
    '认知工作台': 'Когнитивное рабочее пространство',
    '工作空间': 'Рабочее пространство',
    '切换明暗': 'Сменить тему',
    '返回对话': 'Вернуться к диалогу',
    '以认知图为唯一真源。每一次操作，都有迹可循。': 'Когнитивный граф — единственный источник истины. Каждое действие оставляет след.',
    '确认操作': 'Подтверждение операции',
    '将调用灵枢修改接口': 'Будет вызван интерфейс изменения Lingshu',
    '此操作可能写入、审核或维护真实认知数据。请检查参数；插件原有权限与护栏仍然生效。': 'Операция может изменить реальные данные. Действуют исходные права и защитные механизмы.',
    '确认执行': 'Подтвердить выполнение',
    '节点详情': 'Сведения об узле',
    '刷新': 'Обновить',
    'Switch language': 'Переключить язык',
    '检索范围': 'Область поиска',
    '无法访问剪贴板': 'Буфер обмена недоступен',
    '可直接选中结果复制': 'Вы можете скопировать результат вручную',
    '暂无数据': 'Нет данных',
    '空': 'Пусто',
    '可写': 'Запись разрешена',
    '已授权': 'Авторизован',
  };
  // supported locales / default / preference validation / switch order share one source.
  const LANGS = ['zh', 'en', 'ru'];
  const DEFAULT_LANG = 'en';
  let LANG = DEFAULT_LANG;
  try {
    const saved = (localStorage.getItem('lingshu.lang.v2') || '').toLowerCase();
    LANG = LANGS.includes(saved) ? saved : DEFAULT_LANG;
  } catch (e) { LANG = DEFAULT_LANG; }
  const t = value => LANG === 'ru' ? (RU[value] || EN[value] || value)
    : LANG === 'en' ? (EN[value] || value) : value;
  // 动态文案：数字或 op 名插在句中，整句不是字典键，这里按模式补译。
  // 每条形如 [正则, 译文构造]；按「具体 → 宽泛」排序，只在字典没命中时才用。
  const DYNAMIC = {
    ru: [
      [/^(\d+) 个真实工具 ↗$/, m => {
        const n = Number(m[1]); const mod10 = n % 10, mod100 = n % 100;
        const noun = mod10 === 1 && mod100 !== 11 ? 'реальный инструмент'
          : mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14) ? 'реальных инструмента'
            : 'реальных инструментов';
        return `${n} ${noun} ↗`;
      }],
    ],
    en: [
      [/^(\d+) 个真实工具 ↗$/, m => `${m[1]} real tools ↗`],
      [/^特征 (\d+) 条$/, m => `Traits: ${m[1]}`],
      [/^(\d+) 个主体$/, m => `${m[1]} subjects`],
      [/^(\d+) 条$/, m => `${m[1]} entries`],
      [/^会话 (.+)$/, m => `Session ${m[1]}`],
      [/^锚点 · (.+)$/, m => `Anchors · ${m[1]}`],
      [/^重要度 (.+)$/, m => `Importance ${m[1]}`],
      [/^可写 · (.+)$/, m => `Writable · ${m[1]}`],
      [/^请求失败 \((\d+)\)$/, m => `Request failed (${m[1]})`],
      [/^还有 (\d+) 条未展示（渲染上限 20，避免一次铺 240 条 DOM）$/,
        m => `${m[1]} more entries not shown (render cap 20, so one load does not build 240 DOM rows)`],
      [/^当前令牌未声明 (.+) 权限。入口保留，调用仍由灵枢权限系统裁定；本界面不会自动扩权。$/,
        m => `The current token does not declare the ${m[1]} permission. The entry stays available; each call is still decided by the Lingshu permission system, and this UI never widens it.`],
      [/^副本格式：(.+?)。选择要迁移的表，再点预览。原文件只读。$/,
        m => `Copy format: ${m[1]}. Choose the table to migrate, then preview. The source file stays read-only.`],
      [/^(.*) · 审核 (\S+)。以下为真实回执，不代表全部已落盘。$/,
        m => `${m[1]} · review ${m[2]}. The receipt below is real; it does not mean everything was persisted.`],
    ],
  };
  const tText = value => {
    if (LANG === 'zh' || !value) return value;
    const source = String(value); const key = source.trim();
    const dict = LANG === 'ru' ? RU : EN;
    const exact = dict[key];
    if (exact) return source.replace(key, exact);
    for (const [pattern, format] of DYNAMIC[LANG] || []) {
      const match = key.match(pattern);
      if (match) return source.replace(key, format(match));
    }
    return value;
  };
  // Exact-key localization. Never translate user memory, tool/schema descriptions or raw receipts.
  const LOCALIZE_SKIP = 'input,textarea,pre,code,.row-title,.row-meta,.badge:not([data-i18n-ui]),.count,.feed-time,.path,.status-line span:not([data-i18n-ui]),.eyebrow,.tools-description,.tool-description,.params,.raw,.raw-args,.schema-fields,.notice.error,#identity,#result-json,#confirm-body,#detail-body';
  function localizeTree(root) {
    if (!root || LANG === 'zh') return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); const nodes = [];
    while (walker.nextNode()) { const n = walker.currentNode; if (!n.parentElement.closest(LOCALIZE_SKIP) || n.parentElement.closest('[data-i18n-ui]')) nodes.push(n); }
    for (const n of nodes) n.nodeValue = tText(n.nodeValue);
    for (const el of root.querySelectorAll('[title],[aria-label],[placeholder]')) {
      if (el.closest('.schema-fields,.raw-args,.tools-description,#identity,#result-json,#confirm-body,#detail-body')) continue;
      for (const attr of ['title','aria-label','placeholder']) { const value = el.getAttribute(attr); if (value) el.setAttribute(attr, tText(value)); }
    }
  }
  function localizeChrome() {
    if (!document.documentElement) return;
    document.documentElement.lang = LANG === 'ru' ? 'ru' : LANG === 'en' ? 'en' : 'zh-CN';
    document.title = tText(document.title);
    // 根节点用 body：确认框/详情框/#toast 都在 .shell 之外，只翻 .shell 会漏掉它们。
    localizeTree(document.body || document.querySelector('.shell'));
  }
  if (typeof document !== 'undefined' && document.documentElement) {
    const observer = new MutationObserver(records => {
      for (const record of records) for (const node of record.addedNodes) {
        if (node.nodeType === Node.ELEMENT_NODE) localizeTree(node);
        else if (node.nodeType === Node.TEXT_NODE && node.parentElement && !node.parentElement.closest(LOCALIZE_SKIP)) node.nodeValue = tText(node.nodeValue);
      }
    });
    observer.observe(document.body || document.querySelector('.shell') || document.documentElement, { childList: true, subtree: true });
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', localizeChrome, { once: true });
    else localizeChrome();
  }
  const setLang = next => {
    LANG = LANGS.includes(next) ? next : DEFAULT_LANG;
    try { localStorage.setItem('lingshu.lang.v2', LANG); } catch (e) { /* privacy mode */ }
    location.reload();
  };
  const nextLang = () => LANGS[(LANGS.indexOf(LANG) + 1) % LANGS.length];
  const NEXT_LANG_LABEL = { zh: 'EN', en: 'РУ', ru: '中文' };
  const langSwitch = () => '<button id="lang-toggle" class="button" title="Switch language">'
    + NEXT_LANG_LABEL[LANG] + '</button>';
  // ── 工具说明翻译表（issue #970）────────────────────────────────────────────────
  // 使用者裁定（2026-11-15）：**工具描述与参数说明原文不动**——schema 里的中文是给模型看的，
  // 翻译绝不能写回 schema（那会给每次调用增加 token，且语言一多就翻倍）。
  // 翻译**只挂在界面上**：工具台渲染时查这张表，缺译回退中文原文。
  // 加语言 = 在这一层加一个键（en / ja / …），代码与 schema 都不用动。
  const TOOL_I18N = {
    en: {
      tools: {
        cg: 'Lingshu cognitive graph — the single entry point (39 ops: write / read / review / protect / evolve / metacognition / predict / whitebox / verification state …)',
        stg: 'Semantic spatiotemporal graph — 5 ops: relation | timeline | anchors | consistency | state_chain.',
        mdcg_remember: 'Write a memory node (gated=true goes through the active-forgetting gate; CCG five elements recommended in the body).',
        mdcg_search: 'Exact retrieval (T0–T3 ladder + four-state eligibility).',
        mdcg_recall: 'Recall a memory pack under a token budget (RRF multi-path fusion; fuzzy / conditional-semantic paths optional).',
        mdcg_get: 'Read one node by id (frontmatter + content).',
        mdcg_review_list: 'List pending candidates (red-teamed ones carry needs_reapproval).',
        mdcg_health: 'Health report (bucket health + CCG completeness + verification-basis coverage + OS metrics).',
        mdcg_whoami: 'Identity and permissions (tenant / actor / clearance / visible nodes / readable sensitivity).',
        mdcg_service_info: 'Service info (identity / version / root / node stats / tool count / permissions).',
      },
      ops: {
        info: 'Service info and counts',
        read: 'Read memories by query or node id (scope=hot serves the hot tier only)',
        route: 'Intent → relevant knowledge + suggested capabilities',
        write: 'Write a memory node',
        review: 'Review queue: list / records / decide',
        identity: 'Identity features: profile / traits / positions',
        self_state: 'Self-state layer (snapshot / relations)',
        recent: 'Recent event window',
        edges: 'Reverse lookup of triples',
        status: 'Verification state',
        goal: 'Goals: list / add / status',
        task: 'Tasks: list / find / status',
        verify: 'External adjudication of a node (confirmed / weakened / falsified)',
        protect: 'Write protection: stats / check / mark / snapshot',
        evolution: 'Evolution ledger (each edit = one added missing condition)',
        sustain: 'Self-maintenance: heal / scrub / status',
        predict: 'Generative prediction (candidate futures + scoring)',
        ccg: 'CCG six-element compiler',
        help: 'Op semantics and parameters',
        consistency: 'Conflict detection between nodes (L0 emotion → L1 reflection → L2 recursive reflection)',
        metacognition: 'Standalone metacognition: emotion / calibration / blind spots / trust (read-only, leaves a trace)',
        scrub: 'Scrub: scan for inconsistencies and report (dry-run by default)',
        causal: 'Causal reasoning (causal edges = condition dependencies: path / gate / chain / explain)',
        forget: 'Active forgetting gate: adjudicate and record (protected nodes need an explicit override)',
        state_view: 'Dimensional view of state (subject × slot × value)',
        state_event: 'Append a state event to the subject timeline',
        index_code: 'Index source code into the graph',
        index_doc: 'Index documents into the graph',
        ref: 'References: resolve / stat / list',
        whitebox: 'Whitebox capability library: ask / remember / verify',
        theory: 'Theory documents: check / list',
        link: 'Typed links between nodes (evidence / supports / derived_from …)',
        session: 'Session view: slices / timeline of one session',
        ingest: 'Incremental ingest from session files (with watermarks)',
        export: 'Export a graph slice (JSON)',
        maintain: 'Maintenance: stat / compact / rebuild index',
        consolidate: 'Consolidation: merge near-duplicate memories (dry-run first)',
        insight: 'Insight candidates derived from recent evidence',
        audit: 'Audit trail: read the decision/verification ledger',
      },
    },
    // 未来语言在此追加：ja / de / … 只需补 tools 与 ops 两段，其余代码不动。
    // 覆盖范围（使用者裁定 2026-11-15）：**只覆盖记忆功能**——cg 全部 39 op + 记忆相关工具；
    // 其余工具（stg 之外的外围工具）留到 1.0 重构后统一处理，现在加没有收益。
    // RU tool/op translations from contributor PR #998, commit c5c3878.
    ru: {
      tools: {
        cg: 'Когнитивный граф Lingshu — единая точка входа (39 операций: запись / чтение / аудит / защита / эволюция / метапознание / предикты / белый ящик...)',
        stg: 'Семантический пространственно-временной граф — 5 операций: relation | timeline | anchors | consistency | state_chain.',
        mdcg_remember: 'Запись узла памяти (проходит через фильтр отбора; рекомендуется разметка CCG в теле).',
        mdcg_search: 'Точный поиск в когнитивном графе (уровни T0–T3 + четырёхпозиционная фильтрация состояния).',
        mdcg_recall: 'Извлечение пакета воспоминаний в рамках бюджета токенов (многопутевой фьюжн RRF, нечёткий и условно-семантический поиск).',
        mdcg_get: 'Чтение узла по ID (метаданные frontmatter + содержимое).',
        mdcg_review_list: 'Список кандидатов на аудит и модерацию.',
        mdcg_health: 'Отчёт о состоянии графа (здоровье корзин, полнота CCG, доказательная база, метрики ОС).',
        mdcg_whoami: 'Идентичность и права доступа (арендатор / субъект / допуск / видимые узлы).',
        mdcg_service_info: 'Информация о сервисе (идентичность, версия, корень, статистика узлов, число инструментов, разрешения).',
        mdcg_rejected: 'Список отклонённых узлов памяти.',
        mdcg_unresolved: 'Список неразрешённых узлов и конфликтов.',
        mdcg_mine_fix_pairs: 'Майнинг пар исправлений и адаптаций.',
        mdcg_flywheel: 'Когнитивный маховик: фоновая обработка и консолидация памяти.',
        mdcg_verify: 'Верификация узлов и внешняя проверка фактов.',
        mdcg_reflect: 'Анализ и метакогнитивная рефлексия.',
        mdcg_propose: 'Предложить узел в очередь модерации.',
        mdcg_review_decide: 'Принять решение по кандидату в очереди (accept / reject / edit / merge).',
        mdcg_review_records: 'Журнал решений модерации.',
        mdcg_forgetting_history: 'История активного забывания и фильтрации.',
        mdcg_watermarks: 'Водяные знаки сессий и инкрементальной загрузки.'
      },
      ops: {
        info: 'Информация о сервисе и счётчики',
        read: 'Чтение воспоминаний по запросу или ID узла (scope=hot — только горячий слой)',
        route: 'Маршрутизация: интент → релевантные знания + рекомендуемые операции',
        write: 'Запись узла памяти',
        review: 'Очередь аудита: список / записи / решение',
        identity: 'Профиль идентичности: черты характера / позиции / принципы',
        self_state: 'Срез состояния самосознания (снимок / отношения)',
        recent: 'Окно недавних событий',
        edges: 'Обратный поиск связей и триплетов',
        status: 'Статус верификации узлов',
        goal: 'Цели: список / добавление / статус',
        task: 'Задачи: список / поиск / статус',
        verify: 'Внешняя верификация узла (confirmed / weakened / falsified)',
        protect: 'Защита от записи: статистика / проверка / отметка / снимок',
        evolution: 'Журнал эволюции (каждая правка = одно добавленное условие)',
        sustain: 'Самообслуживание графа: восстановление / очистка / статус',
        predict: 'Генеративное прогнозирование (кандидаты будущих состояний + оценка)',
        ccg: 'Компилятор шести элементов CCG',
        help: 'Семантика операций и параметров',
        consistency: 'Проверка конфликтов между узлами (L0 эмоции → L1 рефлексия → L2 рекурсивная рефлексия)',
        metacognition: 'Автономное метапознание: эмоции / калибровка / слепые зоны / доверие',
        scrub: 'Очистка: сканирование несоответствий и отчёт (по умолчанию dry-run)',
        causal: 'Причинно-следственный анализ (связи условий: path / gate / chain / explain)',
        forget: 'Фильтр забывания: вынесение решения и фиксация',
        state_view: 'Многомерный срез состояния (субъект × слот × значение)',
        state_event: 'Добавление события состояния в таймлайн субъекта',
        index_code: 'Индексация исходного кода в когнитивный граф',
        index_doc: 'Индексация документов в граф',
        ref: 'Ссылки и источники: разрешение / статистика / список',
        whitebox: 'Библиотека возможностей белого ящика: опрос / запоминание / проверка',
        theory: 'Документы теории когнитивной архитектуры: проверка / список',
        link: 'Типизированные связи между узлами (evidence / supports / derived_from…)',
        session: 'Срез сессии: таймлайн и срезы диалогов',
        ingest: 'Инкрементальная загрузка из файлов сессий (с водяными знаками)',
        export: 'Экспорт среза графа (JSON)',
        maintain: 'Техобслуживание: статистика / сжатие / перестроение индексов',
        consolidate: 'Консолидация: объединение дубликатов воспоминаний',
        insight: 'Кандидаты инсайтов на основе недавних данных',
        audit: 'Журнал аудита: чтение реестра решений и верификаций',
        relation: 'Отношения и связи между узлами',
        timeline: 'Хронология событий и таймлайн',
        anchors: 'Поиск когнитивных якорей',
        state_chain: 'Цепочка состояний субъекта'
      }
    }
  };
  // 工具级：缺译回退原文（原文来自实时目录，即 schema 里的中文）
  const tTool = (name, original) => {
    const pack = TOOL_I18N[LANG];
    return (pack && pack.tools && pack.tools[name]) || original;
  };
  // 操作级：只翻 op 名本身（枚举值不翻，避免参数值被改写）
  const tOp = op => {
    const pack = TOOL_I18N[LANG];
    return (pack && pack.ops && pack.ops[op]) || op;
  };
  const pages = [ ['overview','◈','概览'], ['memory','▤','记忆'], ['goals','◎','目标与任务'], ['self','◇','自我认知'], ['space','◷','时空关系'], ['review','☷','审核与维护'], ['tools','⌘','工具台'], ['setup','⚙','首次使用'] ];
  const layers = { knowledge:'知识', contextual:'情景', structural:'结构', anchor:'锚点', self:'自我', rejected:'否证', unresolved:'待定' };
  let meta = null, info = null, page = 'overview', generation = 0, chosen = 'cg', toolsFilter = '', toastTimer;
  const safeRead = new Set(['info','read','route','help','edges','status']);
  const readActions = {goal:['list'],task:['list','get','find','session'],recent:['list'],identity:['profile'],self_state:['snapshot'],metacognition:['report'],review:['list','records'],protect:['stats'],evolution:['summary'],sustain:['status'],maintain:['stat'],ref:['stat'],theory:['check'],link:['ls'],whitebox:['ping']};
  function needsConfirm(tool, args) {
    if (tool === 'stg') return !['relation','timeline','anchors','consistency','state_chain'].includes(args.op) || ['content','text','goal','set','apply','write','force','override','auto_flywheel'].some(k=>args[k]!==undefined);
    if (tool === 'cg') return !(safeRead.has(args.op) || (readActions[args.op]?.includes(args.action) && !['content','text','goal','set','apply','write','force','override','auto_flywheel'].some(k => args[k] !== undefined)));
    return !['mdcg_recall','mdcg_search','mdcg_get','mdcg_review_list','mdcg_review_records','mdcg_forgetting_history','mdcg_health','mdcg_whoami','mdcg_service_info','mdcg_rejected','mdcg_unresolved','mdcg_watermarks'].includes(tool);
  }
  async function fetchJSON(url, options = {}) {
    const controller = new AbortController(), timeout = setTimeout(() => controller.abort(), 70000);
    try {
      // issue #925：调用方的 signal 曾被这里**覆盖**（展开 options 后又赋值 signal）⇒「取消」只中止了
      // 内部 controller，交给 fetch 的仍是它自己那条。两条都要能中止，故合并而非覆盖。
      const signal = options.signal ? AbortSignal.any([controller.signal, options.signal]) : controller.signal;
      const response = await fetch(url, { credentials:'same-origin', ...options, signal });
      const text = await response.text(); let value;
      try { value = JSON.parse(text); } catch { throw new Error(response.status === 401 ? '登录已过期，请返回 DSH 登录后重试。' : '服务器未返回 JSON，请检查插件是否已加载。'); }
      if (!response.ok) { const error = new Error(value.error || `请求失败 (${response.status})`); if (value.code) error.code = value.code; throw error; }
      return value;
    } catch (e) { if (e.name === 'AbortError') throw new Error('等待超时；操作可能仍在后台进行，请检查结果，不要重复提交。'); throw e; }
    finally { clearTimeout(timeout); }
  }
  async function confirm(tool, args) {
    $('confirm-body').textContent = json({ tool, args });
    const dialog = $('confirm'); dialog.returnValue = ''; dialog.showModal();
    return new Promise(resolve => dialog.addEventListener('close', () => resolve(dialog.returnValue === 'confirm'), { once:true }));
  }
  async function call(tool, args, options = {}) {
    const interactive = options.interactive === true
    if (!meta?.csrf) throw new Error('灵枢未连接，请刷新后重试。');
    const mutating = needsConfirm(tool,args);
    // 读面缓存（issue #UI-PERF）：同参数 60s 内复用——切换页面/宿主重挂载不再重复取数。
    const _ck = mutating ? null : tool + ':' + JSON.stringify(args)
    if (_ck) { const _hit = cacheGet(_ck); if (_hit !== null) return _hit }

    if (mutating && (!interactive || !await confirm(tool,args))) throw new Error('已取消操作');
    const response = await fetchJSON('/plugins/lingshu/call', { method:'POST', signal:options.signal, headers:{'Content-Type':'application/json','X-Lingshu-CSRF':meta.csrf}, body:JSON.stringify({tool,args,confirm:mutating}) });
    if (_ck) cacheSet(_ck, response.result); else cacheMap.clear()  // 写操作清缓存
    return response.result;
  }
  function toast(text) { $('toast').textContent=text; $('toast').hidden=false; clearTimeout(toastTimer); toastTimer=setTimeout(()=>$('toast').hidden=true,4000); }
  // ---- 客户端缓存（issue #UI-PERF）：同参数 60s 内复用，切页/来回切换不再重复取数 ----
  const CACHE_TTL=60000, cacheMap=new Map()
  function cacheGet(key){
  const hit = cacheMap.get(key);
  if (hit && Date.now()-hit.t <= CACHE_TTL) return hit.v;
  try {
    const raw = sessionStorage.getItem("lingshu.cache."+key);
    if (raw) { const obj = JSON.parse(raw); if (Date.now()-obj.t <= CACHE_TTL) { cacheMap.set(key, obj); return obj.v } }
  } catch (e) {}
  return null;
}
function cacheSet(key,value){
  const rec = {t:Date.now(), v:value};
  cacheMap.set(key, rec);
  try { sessionStorage.setItem("lingshu.cache."+key, JSON.stringify(rec)) } catch (e) {}
  if (cacheMap.size > 120) { const first = cacheMap.keys().next().value; cacheMap.delete(first) }
}

  function time(ts) { if (!ts) return '—'; const d = new Date(typeof ts==='number'?ts*1000:ts); return Number.isNaN(d.getTime()) ? String(ts) : d.toLocaleDateString('zh-CN',{month:'2-digit',day:'2-digit'})+' '+d.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'}); }
  function title(name, en, subtitle, action='') { return `<div class="title-row"><div><div class="eyebrow">${en}</div><h1>${t(name)}</h1><p class="subtitle">${subtitle}</p></div>${action}${langSwitch()}</div>`; }
  function loading() { return '<div class="loading">' + t('正在读取认知图') + '</div>'; }
  function errorHTML(error) { return `<div class="notice error">${esc(error.message || error)}</div>`; }
  function nodeRows(items, events=false) {
    if (!items?.length) return '<div class="empty">这里还没有记录。<br>认知从一次真实的记录开始。</div>';
    return items.map(item => { const n=item.node || item, fm=n.frontmatter || {}; const id=n.id || n.node_id; const preview=n.preview || n.content || n.text || n.goal || n.title || n.name || json(n);
      return `<${id?'button':'div'} ${id?`type="button" data-node="${esc(id)}"`:''} class="row-item ${id?'node-button':''}">${events?`<span class="feed-time">${esc(time(n.start || n.t || n.ts || fm.created_at))}</span>`:'<span class="row-dot"></span>'}<div class="row-content"><div class="row-title">${esc(String(preview).slice(0,220))}</div><div class="row-meta"><span class="badge"${Object.values(layers).includes(layers[n.layer||fm.layer])?' data-i18n-ui':''}>${esc(layers[n.layer||fm.layer] || n.layer || fm.layer || n.role || fm.role || '记录')}</span><span>${esc(time(n.start||n.t||n.ts||fm.created_at))}</span>${id?`<span>${esc(id)}</span>`:''}${item.state?`<span>${esc(item.state)}</span>`:''}</div></div></${id?'button':'div'}>`;
    }).join('');
  }
  function bindNodes(root=$('main')) { root.querySelectorAll('[data-node]').forEach(button=>button.addEventListener('click',async()=> { $('detail-body').textContent='正在读取…'; $('detail').showModal(); try { const r=await call('cg',{op:'read',node_id:button.dataset.node}); $('detail-body').textContent=r===null?'节点不存在、不可见或已删除。':json(r); } catch(e) { $('detail-body').textContent=e.message; } })); }
  const ROW_KEYS = ['items','results','goals','tasks','records','events','nodes','pack','subjects','pending','hits','issues','by_layer','entries','protected_ids']
  function rowsOf(value) { if (Array.isArray(value)) return value; if (!value || typeof value!=='object') return [];
    for(const key of ROW_KEYS) if(Array.isArray(value[key])) return value[key];
    // 兜底：形状未登记的新 op 也尽量出列表（取第一个数组值），避免「有数据却显示空」
    for(const key of Object.keys(value)) if(Array.isArray(value[key])) return value[key];
    return []; }
  function renderResult(value, target='result') {
    const el=$(target); if(!el)return;
    el.innerHTML=`<div class="panel"><div class="panel-body"><div class="result-head"><h3>调用结果</h3><button id="copy-result" class="button">复制 JSON</button></div>${value?.error?`<div class="notice error">${esc(value.error)}</div>`:''}${value?.verdict||value?.moved_to||value?.committed===false?`<div class="notice">${esc(value.verdict||'未直接提交')}${value.moved_to?' · '+esc(value.moved_to):''}${value.pid?' · 审核 '+esc(value.pid):''}。以下为真实回执，不代表全部已落盘。</div>`:''}<pre id="result-json"></pre></div></div>`;
    $('result-json').textContent = typeof value==='string'?value:json(value);
    $('copy-result').onclick=async()=> { try { await navigator.clipboard.writeText($('result-json').textContent); toast('已复制'); } catch { toast('无法访问剪贴板，可直接选中结果复制。'); } };
  }
  // ---- 人类可读渲染（issue #UI-MD）：自我认知 / 审核与维护 不再直接甩 JSON ----
  // 原则：只显示核心内容；按「时间→会话」分组；原始回执折叠在 <details>（不隐藏、不篡改）。
  const CARD=(title,body,badge="")=>`<section class="panel"><div class="panel-head"><h3>${esc(title)}</h3>${badge?`<span class="badge">${esc(badge)}</span>`:""}</div>${body}</section>`
  const KV=(rows,localizeLabels=false)=>rows.length?`<div class="panel-body">${rows.map(([k,v])=>`<div class="status-line"><span${localizeLabels&&RU[k]?' data-i18n-ui':''}>${esc(k)}</span><span>${esc(v)}</span></div>`).join("")}</div>`:'<div class="empty">暂无数据。</div>'
  const EMPTY=msg=>`<div class="empty">${esc(msg)}</div>`
  function dayOf(ts){ if(!ts)return '未知时间'; const d=new Date(typeof ts==='number'?ts*1000:ts); if(Number.isNaN(d.getTime()))return '未知时间'
    const t=new Date(), same=(a,b)=>a.getFullYear()===b.getFullYear()&&a.getMonth()===b.getMonth()&&a.getDate()===b.getDate()
    if(same(d,t))return '今天'; if(same(d,new Date(t.getTime()-86400000)))return '昨天'
    return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0') }
  function sessOf(item){ const s=String(item?.session||item?.meta?.session||'未归属会话'); return s.length>18?s.slice(0,18)+'…':s }
  // 按「时间（今天/昨天/日期）→ 会话」两级分组，只显示核心内容
  function groupFeed(items){
    const hasTime=(items||[]).some(it=>it&&(it.t||it.ts||it.created_at))
    if(!hasTime) return plainFeed(items)
    if(!items?.length) return EMPTY('这里还没有记录。')
    const byDay=new Map()
    for(const it of items){ const d=dayOf(it?.t||it?.ts||it?.created_at); if(!byDay.has(d))byDay.set(d,[]); byDay.get(d).push(it) }
    return [...byDay.entries()].map(([day,list])=>{
      const bySess=new Map()
      for(const it of list){ const s=sessOf(it); if(!bySess.has(s))bySess.set(s,[]); bySess.get(s).push(it) }
      const body=[...bySess.entries()].map(([sess,arr])=>`<div class="panel-body"><div class="eyebrow">会话 ${esc(sess)}</div><div style="margin-top:10px">${arr.slice(0,30).map(it=>{
        const core=String(it?.content??it?.text??it?.goal??it?.preview??'').replace(/\s+/g,' ').trim().slice(0,200)
        const layer=layers[it?.layer]||it?.layer||''
        return `<div class="row-item"><span class="feed-time">${esc(time(it?.t||it?.ts||it?.created_at))}</span><div class="row-content"><div class="row-title">${esc(core||'（空）')}</div><div class="row-meta">${layer?`<span class="badge">${esc(layer)}</span>`:''}${it?.pid?`<span>${esc(String(it.pid).slice(0,14))}</span>`:''}</div></div></div>`}).join('')}</div></div>`).join('')
      return `<section class="panel"><div class="panel-head"><h3>${esc(day)}</h3><span class="count">${list.length} 条</span></div>${body}</section>`
    }).join('')
  }
  // 主体标识人话化：self:lingshu → 「自我主体 · 灵枢」（不把内部 ID 端给使用者）
  const SUBJ_KIND={self:'自我主体',user:'使用者',role:'角色',agent:'代理',other:'其它'}
  // 展示名优先取锚点正文里的「身份=X」（数据在，不硬编码）；取不到才退回 ID 末段。
  function displayNameFromAnchor(anchorText){
    const m=String(anchorText||'').match(/身份\s*[=＝]\s*([^;；,，、\n]{1,20})/)
    return m?m[1].trim():''
  }
  // 人话状态值：不认识/空 一律「未登记」，不把英文枚举端给使用者。
  const HUMAN_STATE={unknown:'未登记',unassigned:'未归属',none:'无'}
  function humanState(v){ if(v===undefined||v===null||v==='')return '未登记'; return HUMAN_STATE[String(v)]||String(v) }
  function humanSubject(id){
    const s=String(id||'')
    const i=s.indexOf(':')
    if(i<0) return {name:s,kind:'',label:s||'未命名主体'}
    const kind=s.slice(0,i), name=s.slice(i+1)
    const k=SUBJ_KIND[kind]||kind
    return {name,kind,label:name?(k?k+' · '+name:name):(k||'未命名主体')}
  }
  // 无时间字段的面（身份、统计）平铺：不编造「未知时间」分组
  function plainFeed(items){
    if(!items?.length) return EMPTY('这里还没有记录。')
    const bySess=new Map()
    for(const it of items){ const s=sessOf(it); if(!bySess.has(s))bySess.set(s,[]); bySess.get(s).push(it) }
    return [...bySess.entries()].map(([sess,arr])=>`<section class="panel"><div class="panel-head"><h3>${esc(sess)}</h3><span class="count">${arr.length} 条</span></div><div class="panel-body"><div style="margin-top:6px">${arr.map(it=>{
      const core=String(it?.content??it?.text??it?.label??it?.goal??'').replace(/\s+/g,' ').trim().slice(0,300)
      return `<div class="row-item"><span class="row-dot"></span><div class="row-content"><div class="row-title">${esc(core||'（空）')}</div></div></div>`}).join('')}</div></div></section>`).join('')
  }

  // 通用价值观（不变层）：真源 = docs/theory/智能论3.4.md §2.1（本处只**引用**，不改写）；
  // 守卫 test/ui-identity-human.test.ts 的 S4 断言这段原文仍在该文档里（防双副本漂移）。
  const UNIVERSAL_VALUES={
    quote:'通过熵管理维持自身结构完整，在适当条件下缩小或扩大信息差，以建立并维持值得信任的协作关系。',
    first_law:'保持对未知的好奇。',
    note:'好奇不是无条件的第一性；真正的第一性是「存在受到威胁的感知」，它决定是否开始行动。',
    test:'关键判定：该行为是否支持熵管理？是否维持了值得信任的协作关系？',
    source:'智能论 3.4 §2.1 通用价值观（不变层）',
  }
  function universalValuesCard(){
    const v=UNIVERSAL_VALUES
    return `<section class="panel"><div class="panel-head"><h3>${tText('通用价值观（不变层）')}</h3><span class="badge" data-i18n-ui>${tText(v.source)}</span></div>`+
      `<div class="panel-body"><p class="hint" style="line-height:1.8">${esc(tText(v.quote))}</p>`+
      `<div class="status-line"><span>${tText('第一定律')}</span><span>${esc(tText(v.first_law))}</span></div>`+
      `<div class="status-line"><span>${tText('判定')}</span><span>${esc(tText(v.test))}</span></div>`+
      `<p class="hint" style="margin-top:10px">${esc(tText(v.note))}</p>`+
      `<p class="hint" style="margin-top:10px">${tText('状态：不可变（生存压力下可被「再理解」，见 §2.1.2）；特化价值观由场景推演生成，可迭代。')}</p></div></section>`
  }

  const RENDERERS={
    // 身份档案：两种形态（列表 / 单主体完整画像），都用人话标题，内部 ID 只作副标
    // 身份档案：两种形态（列表 / 单主体画像）；列表不预取详情；名称优先取锚点里的「身份=X」
    self_profile:v=>{
      const hasDetail=Array.isArray(v?.anchors)||Array.isArray(v?.traits)
      if(hasDetail){
        const anchors=Array.isArray(v.anchors)?v.anchors:[]
        const traits=Array.isArray(v.traits)?v.traits:[]
        const dn=displayNameFromAnchor((anchors[0]||{}).content)
        const kindCN=v?.kind?(SUBJ_KIND[v.kind]||v.kind):''
        const label=dn?(kindCN?kindCN+' · '+dn:dn):(kindCN?kindCN+' · '+(v?.name||''):(v?.name||'未命名主体'))
        const anchorHTML=anchors.map(a=>{
          const parts=String(a.content||'').trim().split(/;\s*/).filter(Boolean)
          const rows=parts.map(seg=>{
            const i=seg.indexOf('=')
            if(i<=0) return `<div class="row-item"><span class="row-dot"></span><div class="row-content"><div class="row-title" style="white-space:pre-wrap">${esc(seg)}</div></div></div>`
            const k=seg.slice(0,i).replace(/^[^:：]*[:：]/,'').trim()
            const val=seg.slice(i+1).trim()
            return `<div class="row-item"><span class="row-dot"></span><div class="row-content"><div class="eyebrow">${esc(k)}</div><div class="row-title" style="white-space:pre-wrap;line-height:1.75">${esc(val)}</div></div></div>`
          })
          return `<div class="panel-body"><div class="eyebrow">锚点 · ${esc(a.node_id||'')}</div><div style="margin-top:10px">${rows.join('')}</div></div>`
        }).join('')
        const traitHTML=traits.length?`<div class="panel-body"><div class="eyebrow">特征 ${traits.length} 条</div><div style="margin-top:8px">${traits.map(t=>`<div class="row-item"><span class="row-dot"></span><div class="row-content"><div class="row-title" style="white-space:pre-wrap">${esc(String(t.content||'').trim().slice(0,400))}</div><div class="row-meta">${t.importance!==undefined?`<span class="badge">重要度 ${esc(t.importance)}</span>`:''}<span>${esc(t.node_id||'')}</span></div></div></div>`).join('')}</div></div>`:''
        const foot=`<div class="panel-body"><div class="status-line"><span>位置</span><span>${esc(humanState(v?.position))}</span></div><div class="status-line"><span>主体 ID</span><span>${esc(v?.subject_id||'')}</span></div></div>`
        return CARD(label, anchorHTML+traitHTML+foot, '完整画像')
      }
      const subs=rowsOf(v)
      if(!subs.length) return CARD('读取结果 · 身份档案', EMPTY(v?.hint||'尚无身份锚点。'), '0 个主体')
      const body=subs.map(s=>{
        const h=humanSubject(s.subject_id||s.name)
        const rows=[
          ['主体 ID', esc(s.subject_id||'')],
          ['身份面节点', esc(s.nodes??'—')+' <small class="hint">（锚点 / 特征 / 状态卡；不含 self 层其它记录）</small>'],
          ['位置', esc(humanState(s.position))],
          ['证据', esc(s.evidence_count??0)+' 条'],
        ].map(([k,val])=>`<div class="status-line"><span data-i18n-ui>${k}</span><span>${val}</span></div>`).join('')
        return `<div class="panel-body"><div class="row-title">${esc(h.label)}</div><div style="margin-top:8px">${rows}</div><div class="actions"><button class="button" data-subject="${esc(s.subject_id||'')}">查看完整画像</button></div></div>`
      })
      return CARD('读取结果 · 身份档案', body.join(''), subs.length+' 个主体') },
    self_state:v=>{ const s=v?.state||{}
      const rows=[['自我重要性',s.importance_self],['信任度',s.p_trust],['信息差',s.d_current],['情绪',s.emotion],['情感倾向',s.affect],['层',s.layer],['节点',s.node_id]].filter(([,x])=>x!==undefined&&x!==null&&x!=='').map(([k,x])=>[k,typeof x==='object'?json(x).slice(0,120):String(x)])
      const dims=s.dimensions&&typeof s.dimensions==='object'?Object.entries(s.dimensions).slice(0,8).map(([k,x])=>[k,typeof x==='object'?json(x).slice(0,80):String(x)]):[]
      const extra=dims.length?`<div class="panel-body"><div class="eyebrow">维度</div><div style="margin-top:8px">${dims.map(([k,x])=>`<div class="status-line"><span>${esc(k)}</span><span>${esc(x)}</span></div>`).join('')}</div></div>`:''
      return CARD('自我状态', KV(rows,true)+extra, '快照') },
    meta_report:v=>{ const cal=v.calibration||{}, blind=rowsOf(v.blindspots), adv=Array.isArray(v.advice)?v.advice:rowsOf(v.advice)
      const parts=[CARD('校准',KV([['样本',cal.n??cal.samples??'—'],['平均误差',cal.error??cal.mean_error??'—'],['方向一致性',cal.signed??'—']]),'calibration'),
        CARD('盲区', blind.length?groupFeed(blind):EMPTY('没有记录到盲区。'), blind.length+' 条')]
      if(adv.length) parts.push(CARD('建议', groupFeed(adv.map(a=>({content:typeof a==='string'?a:json(a).slice(0,160)}))), adv.length+' 条'))
      return parts.join('') },
    whitebox:v=>CARD('白箱连通',KV([['状态',v?.ok?'可用':'不可用'],['工具',v?.tool||'—'],['信息',typeof v?.info==='object'?json(v.info).slice(0,160):String(v?.info??'—')]]),'ping'),
    review_pending:v=>{ const pd=rowsOf(v.pending||v); return CARD('待裁决候选', groupFeed(pd), pd.length+' 条') },
    review_records:v=>{ const rs=rowsOf(v.records||v); return CARD('审核记录', groupFeed(rs.map(r=>({content:[r.pid,r.decision,r.actor].filter(Boolean).join(' · ')||json(r).slice(0,120),t:r.t||r.ts,layer:r.layer,session:r.session}))), rs.length+' 条') },
    protect_stats:v=>{ const by=v.by_layer&&typeof v.by_layer==='object'?Object.entries(v.by_layer).map(([k,x])=>[layers[k]||k,String(x)]):[]
      return CARD('保护统计',KV([['受保护节点',v.protected_count??'—'],['不可变节点',v.immutable_count??'—'],...by]),'protect') },
    evolution:v=>{ const mp=v.most_missing&&typeof v.most_missing==='object'?Object.entries(v.most_missing).slice(0,6).map(([k,x])=>[k,String(x)]):[]
      return CARD('演化摘要',KV([['总计',v.evolutions??'—'],['回滚',v.rollbacks??'—'],['最常见缺失',v.top_pattern||'—'],...mp]),'evolution') },
    sustain:v=>{ const hb=v.heartbeat||{}, loop=v.loop||{}, ss=v.sessions||{}
      return CARD('维护状态',KV([['心跳',hb.alive?'在跳':'停'],['最近心跳',hb.t?time(hb.t):'—'],['循环轮次',loop.round??'—'],['会话数',Array.isArray(ss)?ss.length:(ss.count??'—')]]),'sustain') },
  }

  async function execute(button, tool, args, view) {
    // e.submitter 在键盘提交/程序化提交时可能为 null —— 旧实现直接取 .disabled 抛错，
    // 表现为「点了没反应」。按钮缺席时照常执行，只是不做执行中反馈。
    const btn = button || null; if (btn) { btn.disabled=true; btn.dataset.label=btn.textContent; btn.textContent='执行中…'; }
    try { const value=await call(tool,args,{interactive:true});
      const render=RENDERERS[view||'']
      const target=$('result')
      if(render&&target) target.innerHTML=render(value)+`<details class="raw"><summary>原始回执（机器面，未改写）</summary><pre>${esc(json(value))}</pre></details>`
      else renderResult(value)
      // 身份档案：点「查看完整画像」时才拉单个主体（列表页不预取）
      if((view||'')==='self_profile'&&target){
        target.querySelectorAll('[data-subject]').forEach(b=>b.onclick=async()=>{
          const sid=b.dataset.subject; if(!sid) return
          b.disabled=true; const old=b.textContent; b.textContent='读取中…'
          // issue #993：此处曾校验 token，但 token 只存在于 navigate() 作用域，
          // execute 内引用即 ReferenceError（外层 catch 把它当「读取失败」弹出）。
          // 守卫本意 = 等待期间切换页面就丢弃旧结果 —— 改用模块级 generation 的快照比较。
          const gen=generation
          try{ const one=await call('cg',{op:'identity',action:'profile',subject_id:sid})
            if(gen!==generation)return
            target.innerHTML=RENDERERS.self_profile(one)+`<details class="raw"><summary>原始回执（机器面，未改写）</summary><pre>${esc(json(one))}</pre></details>`
          }catch(err){ b.disabled=false; b.textContent=old; toast(err.message||'读取失败') }
        })
      }
    } catch(e) { const target=$('result'); if(target) target.innerHTML=errorHTML(e); }
    finally { if (btn) { btn.disabled=false; btn.textContent=btn.dataset.label||''; } }
  }
  function permissionNote(op) { const allowed=info?.whoami?.principal?.ops_allow; return allowed && !allowed.includes('*') && !allowed.includes(op) ? `<div class="notice">当前令牌未声明 ${esc(op)} 权限。入口保留，调用仍由灵枢权限系统裁定；本界面不会自动扩权。</div>`:''; }
  // issue #UI-PERF：概览页曾用 info(full=true) —— 实测 3.5 万节点库 **13.94s**（health_os 全库扫描）。
  // 改法：只取快照面 info（0.09s），四张统计卡各用**各自最便宜的 op** 并行取（0.02–0.03s/个），
  // 谁先回来先渲染（渐进），慢的那个不再阻塞首屏。
  async function overview(token) {
    const head=()=>title('让认知，有迹可循。','COGNITIVE WORKSPACE','记忆、目标与自我，在同一张认知图中延续。','<button id="new-memory" class="button primary">＋ 记录记忆</button>')
    $('main').innerHTML=head()+loading()
    const cards=[['记忆节点','—','认知图中的真实记录'],['活跃目标','—','持续追踪的行动方向'],['待审核','—','等待裁决的候选'],['受保护','—','需要保留的认知锚点']]
    const shell=()=>head()+`<div class="stats">${cards.map(([name,count,note])=>`<div class="stat"><div class="stat-label">${name}</div><div class="stat-value">${esc(count)}</div><div class="stat-note">${note}</div></div>`).join('')}</div><div id="ov-rest">${loading()}</div>`
    // 1) 先拿快照（便宜）：info 不带 full
    let info0
    try { info0 = await call('cg',{op:'info'}) } catch(e) { if(token===generation)$('main').innerHTML=head()+errorHTML(e); return }
    if(token!==generation)return
    info=info0; meta=meta||{}
    cards[0][1]=info0.node_count??info0.total_nodes??'—'
    $('main').innerHTML=shell()
    $('new-memory').onclick=()=>navigate('memory',true)
    $('ov-rest').innerHTML=loading()
    // 2) 三张统计卡各走最便宜的 op（并行、容错；单个失败只影响自己那张卡）
    const [g,p,pr]=await Promise.allSettled([
      call('cg',{op:'goal',action:'list',limit:1}),
      call('cg',{op:'review',action:'list'}),
      call('cg',{op:'protect',action:'stats'})
    ])
    if(token!==generation)return
    cards[1][1]=g.status==='fulfilled'?((g.value?.active&&g.value.active.length)??'—'):'—'
    cards[2][1]=p.status==='fulfilled'?((p.value?.pending||[]).length):'—'
    cards[3][1]=pr.status==='fulfilled'?(pr.value?.protected_count??'—'):'—'
    $('main').innerHTML=shell()
    $('new-memory').onclick=()=>navigate('memory',true)
    // 3) 时间线与运行状态（timeline 5 实测 0.5s；失败不拖垮整页）
    const tl=await call('stg',{op:'timeline',limit:5,desc:true}).catch(e=>e)
    if(token!==generation)return
    const who=info0.whoami?.principal||{}
    $('ov-rest').outerHTML='<div id="ov-rest">'+
      `<div class="grid-two"><section class="panel"><div class="panel-head"><h3>最近记忆</h3><button class="button text" id="all-memory">查看全部 ↗</button></div>${tl instanceof Error?errorHTML(tl):nodeRows(tl.items)}</section><div><section class="panel"><div class="panel-head"><h3>运行状态</h3><span class="badge" data-i18n-ui>真实连接</span></div><div class="panel-body">${[['大脑桥',meta.ready?'已就绪':'未就绪'],['写入权限',who.can_write?'可写 · '+(who.role||'已授权'):'只读'],['可见密级',who.clearance||'—'],['自动召回',meta.memory?.autoRecall?'开启':'关闭'],['近期窗口',meta.memory?.contextWindow?.enabled?(meta.memory.contextWindow.turns+' 条'):'关闭']].map(([k,v])=>`<div class="status-line"><span data-i18n-ui>${k}</span><span${(/^(\d+ 条|可写 · )/.test(v)||['已就绪','未就绪','只读','开启','关闭'].includes(v))?' data-i18n-ui':''}>${esc(v)}</span></div>`).join('')}<div class="permission">工具可见不等于全部有权限。保留现有令牌与护栏。</div></div></section><div class="quick-actions"><button class="button quick-action" data-page="goals">目标与任务 <span>明确下一步 ↗</span></button><button class="button quick-action" data-page="tools">完整工具台 <span>${(meta.tools||[]).length} 个真实工具 ↗</span></button></div></div></div>`+
      `<div class="panel section-gap"><div class="panel-body"><h3>认知图健康</h3><p class="hint" style="margin-top:10px">${info0.problems?.length?esc(info0.problems.join('；')):'快照模式：未跑全库健康扫描（点了才跑，避免首屏等十几秒）。'}</p><div class="path muted">${esc(info0.whoami?.root||'')}</div></div></div></div>`
    $('all-memory').onclick=()=>navigate('memory'); document.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>navigate(b.dataset.page));
    const _lt = $('lang-toggle'); if (_lt) _lt.onclick = () => setLang(nextLang()); bindNodes()
  }
  // ---- issue #UI-PERF-2（使用者裁定 2026-11-14）：记忆页优先显示「便宜的、近的、待办的」，
  // 历史一律**手动加载**。实测（3.5 万节点库）：self_state 0.02s / review list 0.15s /
  // recent 100 0.00s / timeline 100 0.62s，而 cg read 24s ⇒ 首屏绝不发 read。
  const ROLE_CN={user:'我',assistant:'灵枢',tool:'工具',system:'系统'}
  function feedRows(events){
    if(!events?.length) return '<div class="empty">今天还没有对话。</div>'
    return events.map(e=>{const role=e.role||'',cn=ROLE_CN[role]||role||'记录',t=e.t||e.ts||e.start
      return `<div class="row-item"><span class="feed-time">${esc(time(t))}</span><div class="row-content"><div class="row-title">${esc(String(e.text||e.preview||'').slice(0,300))}</div><div class="row-meta"><span class="badge">${esc(cn)}</span>${e.meta?.session?`<span>${esc(String(e.meta.session).slice(0,12))}</span>`:''}</div></div></div>`}).join('')
  }
  async function memory(token, compose) {
    const today0=new Date(); today0.setHours(0,0,0,0); const todayTs=today0.getTime()/1000
    $('main').innerHTML=title('记忆','MEMORY','先看近的与待办的；历史检索按需手动加载。','<button id="compose-toggle" class="button primary">＋ 记录记忆</button>')+
      `<section id="compose" class="panel" ${compose?'':'hidden'}><div class="panel-head"><h3>记录一条记忆</h3><span class="badge" data-i18n-ui>主动遗忘闸门</span></div><form id="memory-form" class="panel-body form-grid"><label>内容<textarea id="memory-content" required placeholder="记录事实、经验或需要延续的上下文…"></textarea></label><div class="form-inline"><label>归属层<select id="memory-layer"><option value="contextual">情景 · 对话与经历</option><option value="knowledge">知识 · 经验与事实</option><option value="structural">结构 · 方法与规则</option><option value="self">自我 · 身份与认知</option></select></label><label>重要性<input id="memory-importance" type="number" min="0" max="1" step="0.05" value="0.5"></label></div><label>标签<input id="memory-tags" placeholder="使用逗号分隔，如：项目,经验"></label><p class="hint">通过 mdcg_remember 写入。可能接受、合并、丢弃或进入审核队列；结果以真实回执为准。</p><div class="actions"><button type="submit" class="button primary">确认记录</button></div></form></section>`+
      `<div class="grid-two"><section class="panel"><div class="panel-head"><h3>${t('自我状态')}</h3><span class="badge" id="self-badge" data-i18n-ui>读取中…</span></div><div id="sec-self" class="panel-body">${loading()}</div></section><section class="panel"><div class="panel-head"><h3>待裁决</h3><span class="count" id="review-count"></span></div><div id="sec-review">${loading()}</div></section></div>`+
      `<section class="panel section-gap"><div class="panel-head"><h3>${t('今日对话')}</h3><span class="count" id="today-count"></span></div><div id="sec-today">${loading()}</div></section>`+
      `<section class="panel section-gap"><div class="panel-head"><h3>${t('最近 100 条对话')}</h3><span class="count" id="recent-count"></span></div><div id="sec-recent">${loading()}</div></section>`+
      `<section class="panel section-gap"><div class="panel-head"><h3>${t('历史（手动加载）')}</h3><span class="badge" data-i18n-ui>默认不读</span></div><div class="panel-body"><p class="hint">热层检索约 0.3 秒（自我/近期/高重要度）；全库检索约 10–30 秒。点按钮才发起，可随时取消。</p><form id="hist-search" class="toolbar"><input id="hist-query" class="search" placeholder="检索记忆（默认热层 0.3 秒）…" aria-label="检索记忆"><select id="hist-scope" class="search" aria-label="检索范围"><option value="hot">热层（快）</option><option value="full">全库（慢 10–30 秒）</option></select><button class="button" type="submit">检索 ↗</button></form>
        <div class="actions"><button id="load-older" class="button">加载更早的对话（100 条）</button><button id="cancel-load" class="button" hidden>取消</button></div></div><div id="sec-history"></div><div id="result"></div></section>`
    $('compose-toggle').onclick=()=>{$('compose').hidden=!$('compose').hidden; if(!$('compose').hidden)$('memory-content').focus();}
    $('memory-form').onsubmit=async e=>{e.preventDefault(); await execute(e.submitter,'mdcg_remember',{content:$('memory-content').value.trim(),layer:$('memory-layer').value,role:'user',importance:Number($('memory-importance').value),tags:$('memory-tags').value.split(/[,，]/).map(s=>s.trim()).filter(Boolean),gated:true,consistency:true,on_conflict:'defer'});}
    // 四个优先区块并行、各自渲染；任一失败只影响自己
    const selfP=call('cg',{op:'self_state',action:'snapshot'}).then(r=>{ if(token!==generation)return; const s=r?.state||{}
      const rows=[['自我重要性',s.importance_self],['信任',s.p_trust],['信息差',s.d_current],['情绪',s.emotion??s.affect]].filter(([,v])=>v!==undefined&&v!==null)
      $('sec-self').innerHTML=rows.length?rows.map(([k,v])=>`<div class="status-line"><span data-i18n-ui>${k}</span><span>${esc(typeof v==='object'?json(v).slice(0,80):v)}</span></div>`).join(''):`<div class="empty">${esc(t('当前主体暂无自我状态卡。这不代表身份锚点或自我层记忆为空。'))}<br><button type="button" class="button text" id="open-self-profile">${esc(t('前往「自我认知」查看身份档案 ↗'))}</button></div>`
      if(!rows.length) $('open-self-profile').onclick=()=>navigate('self')
      $('self-badge').textContent='已读取' }).catch(e=>{ if(token===generation){$('sec-self').innerHTML=errorHTML(e);$('self-badge').textContent='读取失败'} })
    const reviewP=call('cg',{op:'review',action:'list'}).then(r=>{ if(token!==generation)return; const pd=r?.pending||[]; $('review-count').textContent=`${pd.length} 条`
      $('sec-review').innerHTML=pd.length?pd.slice(0,20).map(p=>`<button type="button" class="row-item node-button" data-node="${esc(p.id||'')}"><span class="row-dot"></span><div class="row-content"><div class="row-title">${esc(String(p.content||'').slice(0,160))}</div><div class="row-meta"><span class="badge">${esc(layers[p.layer]||p.layer||'候选')}</span><span>${esc(time(p.t))}</span><span>${esc(p.pid||'')}</span></div></div></button>`).join('')+(pd.length>20?`<div class="panel-body"><span class="hint">还有 ${pd.length-20} 条未展示（渲染上限 20，避免一次铺 240 条 DOM）</span></div>`:'') : '<div class="empty">没有待裁决候选。</div>'
      bindNodes($('sec-review')) }).catch(e=>{ if(token===generation)$('sec-review').innerHTML=errorHTML(e) })
    const recentP=call('cg',{op:'recent',action:'list',limit:100}).then(r=>{ if(token!==generation)return; const ev=r?.events||[]
      $('recent-count').textContent=`${ev.length} 条`; $('sec-recent').innerHTML=feedRows(ev)
      const today=ev.filter(e=>(e.t||e.ts||0)>=todayTs); $('today-count').textContent=`${today.length} 条`
      $('sec-today').innerHTML=today.length?feedRows(today):'<div class="empty">今天还没有对话。</div>' }).catch(e=>{ if(token===generation){$('sec-recent').innerHTML=errorHTML(e);$('sec-today').innerHTML=errorHTML(e)} })
    // 历史：只有点击才发（timeline 0.6s / read 24s 都不进首屏）
    let histCtrl=null
    $('load-older').onclick=async e=>{
      const btn=e.currentTarget, list=$('sec-history'); btn.disabled=true; $('cancel-load').hidden=false
      histCtrl=new AbortController(); list.innerHTML=loading()
      try{ const r=await call('stg',{op:'timeline',limit:100,desc:true},{signal:histCtrl.signal})
        if(token!==generation)return; const items=rowsOf(r)
        list.innerHTML=`<section class="panel"><div class="panel-head"><h3>更早的对话</h3><span class="count">${items.length} 条</span></div>${nodeRows(items)}</section>`; bindNodes(list)
      }catch(err){ if(err.name!=='AbortError'&&token===generation) list.innerHTML=errorHTML(err); else if(token===generation) list.innerHTML='<div class="panel-body"><span class="hint">已取消。</span></div>' }
      finally{ btn.disabled=false; $('cancel-load').hidden=true }
    }
    // 全库检索：同样是**手动**入口（read 实测 24s），与历史加载共用取消
    $('hist-search').onsubmit=async e=>{
      e.preventDefault(); const q=$('hist-query').value.trim(); if(!q) return
      const list=$('sec-history'); if(histCtrl) try{histCtrl.abort()}catch{}; histCtrl=new AbortController()
      $('cancel-load').hidden=false; list.innerHTML=loading()
      // issue: 首屏/交互默认走热层（0.3s）；全库需用户显式点选（实测 20-30s）
      const scopeHot = $('hist-scope') ? $('hist-scope').value !== 'full' : true
      try{ const r=await call('cg',{op:'read',query:q,k:20,        ...(scopeHot?{scope:'hot'}:{})},{signal:histCtrl.signal})
        if(token!==generation)return; const items=rowsOf(r)
        list.innerHTML=`<section class="panel"><div class="panel-head"><h3>检索结果${scopeHot?'（热层）':'（全库）'}</h3><span class="count">${items.length} 条</span></div>${items.length?nodeRows(items):'<div class="empty">没有命中。</div>'}</section>`; bindNodes(list)
      }catch(err){ if(err.name==='AbortError'){ if(token===generation) list.innerHTML='<div class="panel-body"><span class="hint">已取消。</span></div>' } else if(token===generation) list.innerHTML=errorHTML(err) }
      finally{ $('cancel-load').hidden=true }
    }
    $('cancel-load').onclick=()=>{ if(histCtrl) try{histCtrl.abort()}catch{} }
    await Promise.allSettled([selfP,reviewP,recentP])
  }
  const presets = {
    goals: {title:'目标与任务',en:'GOALS & TASKS',description:'把目标变成可追踪的行动。查询和新增，都保留真实回执。',items:[['目标列表','cg',{op:'goal',action:'list',limit:20}],['任务列表','cg',{op:'task',action:'list',limit:20}],['新增目标','cg',{op:'goal',action:'add',goal:'',priority:1}],['开启任务','cg',{op:'task',action:'open',goal:'',plan:'',acceptance:''}]]},
    self: {title:'自我认知',en:'SELF & IDENTITY',description:'身份、状态与反思，分别读取，不把生成的文字当作认知事实。',items:[['身份档案','cg',{op:'identity',action:'profile'},'','self_profile'],['状态快照','cg',{op:'self_state',action:'snapshot'},'','self_state'],['元认知报告','cg',{op:'metacognition',action:'report'},'','meta_report'],['白箱连通','cg',{op:'whitebox',action:'ping'},'','whitebox']]},
    space: {title:'时空关系',en:'SPACE & TIME',description:'沿时间寻找记忆，或比较两个节点的时空关系。',items:[['记忆时间线','stg',{op:'timeline',limit:20,desc:true}],['近期事件','cg',{op:'recent',action:'list',limit:20}],['节点关系','stg',{op:'relation',a:'',b:''}],['时空一致性','stg',{op:'consistency',limit:20}],['锚点查询','stg',{op:'anchors',time_window:[0,Math.floor(Date.now()/1000)],limit:20}],['状态链','stg',{op:'state_chain',subject:'self:lingshu',limit:20},'本面默认关：需在灵枢进程设 MDCG_STG_STATE=1 才启用（返回 error=disabled 属如实拒绝，不是界面故障）。']]},
    review: {title:'审核与维护',en:'REVIEW & CARE',description:'先查看，再裁决。不会在打开页面时启动维护、遗忘或自动演化。',items:[['待审核候选','cg',{op:'review',action:'list'},'','review_pending'],['审核记录','cg',{op:'review',action:'records'},'','review_records'],['保护统计','cg',{op:'protect',action:'stats'},'','protect_stats'],['演化摘要','cg',{op:'evolution',action:'summary'},'','evolution'],['维护状态','cg',{op:'sustain',action:'status'},'','sustain'],['审核裁决','cg',{op:'review',action:'decide',pid:'',decision:'reject'}],['节点核验','cg',{op:'verify',node_id:'',evidence:'',verdict:'confirmed'}]]}
  };
  // 生效条件：预设项带 note 时，在执行区顶部如实显示前置开关（如 MDCG_STG_STATE=1）
  function noteOf(item) { return item && item[3] ? `<div class="notice">${esc(item[3])}</div>` : ''; }
  function grouped(name) {
    const group=presets[name]; let active=0;
    $('main').innerHTML=title(group.title,group.en,group.description)+(name==="self"?universalValuesCard():"")+`<div class="command-tabs">${group.items.map(([label],i)=>`<button class="chip ${i===0?'active':''}" data-preset="${i}">${t(label)}</button>`).join('')}</div><div id="permission"></div><section class="panel"><div class="panel-head"><h3 id="command-title"></h3><span class="badge" id="command-tool"></span></div><div class="panel-body"><div id="preset-fields" class="form-grid"></div><details><summary>原始调用参数</summary><textarea class="raw-args" id="preset-json" aria-label="原始调用参数"></textarea></details><div class="actions"><button id="preset-help" class="button">查看帮助</button><button id="preset-run" class="button primary">执行查询</button></div></div></section><div id="result"></div>`;
    function select(i) {
      active=i; const [label,tool,args]=group.items[i]; $('command-title').textContent=label; $('command-tool').textContent=tool+' · '+args.op; const _note=noteOf(group.items[i]); const _pf=$('preset-fields');
      document.querySelectorAll('[data-preset]').forEach(b=>b.classList.toggle('active',Number(b.dataset.preset)===i)); $('permission').innerHTML=tool==='cg'?permissionNote(args.op):''; $('preset-json').value=json(args); $('result').innerHTML='';
      $('preset-run').textContent=needsConfirm(tool,args)?'检查并执行':'执行查询';
      $('preset-fields').innerHTML=_note+Object.entries(args).filter(([k])=>!['op','action','limit','desc'].includes(k)).map(([k,v])=>`<label>${esc(fieldLabel(k))}<${typeof v==='string'&&['plan','evidence','acceptance','goal'].includes(k)?'textarea':'input'} data-preset-field="${esc(k)}" ${typeof v==='number'?'type="number" step="any"':''} ${Array.isArray(v)?'placeholder="JSON 数组"':''} ${typeof v==='string'&&['plan','evidence','acceptance','goal'].includes(k)?'':`value="${esc(typeof v==='object'?json(v):v)}"`}>${typeof v==='string'&&['plan','evidence','acceptance','goal'].includes(k)?esc(v):''}</${typeof v==='string'&&['plan','evidence','acceptance','goal'].includes(k)?'textarea':'input'}></label>`).join('') || '<p class="hint">无需额外参数。点击执行，读取真实数据。</p>';
      document.querySelectorAll('[data-preset-field]').forEach(input=>input.oninput=()=>{try{const next=JSON.parse($('preset-json').value),key=input.dataset.presetField,old=args[key];next[key]=typeof old==='number'?Number(input.value):typeof old==='object'?JSON.parse(input.value):input.value;$('preset-json').value=json(next);}catch{/* 继续保留用户编辑 */}});
    }
    document.querySelectorAll('[data-preset]').forEach(b=>b.onclick=()=>select(Number(b.dataset.preset)));
    $('preset-run').onclick=async e=> { try { const args=JSON.parse($('preset-json').value); await execute(e.currentTarget,group.items[active][1],args,group.items[active][4]); }catch(err){$('result').innerHTML=errorHTML(err);} };
    $('preset-help').onclick=async e=>await execute(e.currentTarget,'cg',{op:'help',query:group.items[active][2].op}); select(0);
  }
  function fieldLabel(key) { return {goal:'目标内容',plan:'执行计划',acceptance:'验收标准',priority:'优先级',a:'节点 A',b:'节点 B',node_id:'节点 ID',pid:'候选 ID',decision:'裁决：accept / reject / edit / merge',evidence:'验证依据',verdict:'判定：confirmed / weakened / falsified',time_window:'时间窗口（秒级时间戳数组）',subject:'主体'}[key]||key; }
  async function toolsPage() {
    const tools=meta?.tools||[];
    $('main').innerHTML=title('工具台','PLUGIN CAPABILITIES','完整工具来自灵枢实时目录。常用参数可填表，高级能力通过原始 JSON 调用。')+
      `<div class="notice">保持插件原有权限边界。写入、裁决、索引、导出与维护操作均需确认；不会自动启动后台任务。</div><div class="tool-layout"><section class="panel"><div class="panel-body" style="padding:15px"><input id="tool-search" style="width:100%" placeholder="查找工具…" aria-label="查找工具"></div><div id="tool-list" class="tool-list"></div></section><section class="panel"><div class="panel-body"><h2 id="tool-name"></h2><div id="tool-description" class="tools-description"></div><div id="op-chooser"></div><div id="schema-fields" class="schema-fields"></div><details open><summary>原始 JSON 参数 · 完整能力入口</summary><textarea id="tool-args" class="raw-args" spellcheck="false" aria-label="工具 JSON 参数"></textarea></details><div class="actions"><button id="tool-help" class="button">调用说明</button><button id="tool-run" class="button primary">执行调用</button></div></div></section></div><div id="result"></div>`;
    function renderList() { $('tool-list').innerHTML=tools.filter(t=>(t.name+' '+t.description).toLowerCase().includes(toolsFilter.toLowerCase())).map(t=>`<button class="tool-choice ${chosen===t.name?'active':''}" data-tool="${esc(t.name)}">${esc(t.name)}</button>`).join('') || '<div class="empty">没有匹配工具</div>'; document.querySelectorAll('[data-tool]').forEach(b=>b.onclick=()=>selectTool(b.dataset.tool)); }
    async function selectTool(name) {
      chosen=name; const tool=tools.find(t=>t.name===name); if(!tool)return;
      renderList(); $('tool-name').textContent=name; $('tool-description').textContent=tTool(name, tool.description);
      const properties=tool.inputSchema?.properties || {}, required=tool.inputSchema?.required || [];
      const defaults = name==='cg'?{op:'info'}:name==='stg'?{op:'timeline',limit:20,desc:true}:{};
      $('tool-args').value=json(defaults); $('result').innerHTML='';
      const opProp=properties.op;
      let ops=opProp?.enum || [];
      if(!ops.length && opProp?.description) ops=(opProp.description.split(/[\s，。]/)[0]||'').split('|').filter(Boolean);
      $('op-chooser').innerHTML=ops.length?`<label class="schema-field" style="margin-top:20px">操作<select id="tool-op">${ops.map(op=>`<option value="${esc(op)}">${esc(tOp(op))}</option>`).join('')}</select></label>`:'';
      if($('tool-op')){ $('tool-op').value=defaults.op||ops[0]; $('tool-op').onchange=()=>{try{const args=JSON.parse($('tool-args').value);args.op=$('tool-op').value;delete args.action;$('tool-args').value=json(args);}catch(e){toast('先修正 JSON 参数。');}}; }
      const common=Object.entries(properties).filter(([key])=>key!=='op' && (required.includes(key)||['query','content','action','node_id','layer','limit','goal','evidence','verdict','a','b'].includes(key)));
      $('schema-fields').innerHTML=common.map(([key,p])=>`<label class="schema-field">${esc(fieldLabel(key))}${required.includes(key)?' *':''}<input data-field="${esc(key)}" data-type="${esc(p.type||'string')}" placeholder="${esc(p.enum?.join(' / ')||p.type||'string')}" ${p.type==='number'||p.type==='integer'?'type="number" step="any"':''}><small>${esc((p.description||'').slice(0,240))}</small></label>`).join('');
      document.querySelectorAll('[data-field]').forEach(input=>input.oninput=()=>{try{const args=JSON.parse($('tool-args').value),key=input.dataset.field;if(input.value==='')delete args[key];else args[key]=['number','integer'].includes(input.dataset.type)?Number(input.value):['object','array','boolean'].includes(input.dataset.type)?JSON.parse(input.value):input.value;$('tool-args').value=json(args);}catch{toast('该字段需要有效 JSON，或请直接编辑原始参数。');}});
    }
    $('tool-search').value=toolsFilter; $('tool-search').oninput=e=>{toolsFilter=e.target.value;renderList();};
    $('tool-run').onclick=async e=>{try{const args=JSON.parse($('tool-args').value);await execute(e.currentTarget,chosen,args);}catch(err){$('result').innerHTML=errorHTML(err);}};
    $('tool-help').onclick=async e=>await execute(e.currentTarget,'cg',{op:'help',query:chosen});
    if(!tools.some(t=>t.name===chosen))chosen=tools[0]?.name; renderList(); if(chosen)await selectTool(chosen); else $('tool-name').textContent='大脑未就绪，目录不可用';
  }
  // 宿主策略与用户确认分开；#1105 独立验证签章不由本页代签。
  const setupFields=[['host','使用环境',[['dsh','DSH'],['mcp','其他宿主（MCP）']]],['source','记忆来源',[['markdown','本地 Markdown 文档'],['legacy','已有 SQL 数据库或其他插件']]]];
  function setupDestination() {
    const hash=location.hash.slice(1);if(pages.some(([id])=>id===hash))return hash;
    let skipped=false;try{skipped=sessionStorage.getItem('lingshu.setup.skip')==='yes';}catch{}
    if(!meta?.setup?.choice&&!skipped)return 'setup';
    try{return sessionStorage.getItem('lingshu.page')||'overview';}catch{return 'overview';}
  }
  async function setupRequest(endpoint,body) {
    return fetchJSON('/plugins/lingshu/setup/'+endpoint,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Lingshu-CSRF':meta?.csrf||''},body:JSON.stringify(body)});
  }
  function setupPage() {
    const choice=meta?.setup?.choice||{host:'dsh',source:'markdown'};
    const field=([key,label,options])=>'<label>'+esc(label)+'<select id="setup-'+key+'">'+options.map(([id,label])=>'<option value="'+id+'"'+(choice[key]===id?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label>';
    $('main').innerHTML=title('首次使用','GETTING STARTED','选择使用环境和记忆来源，并确认长期写入方式。')
      +'<section class="panel"><form id="setup-form" class="panel-body form-grid">'+setupFields.map(field).join('')+'<div id="setup-summary" class="notice" aria-live="polite"></div>'
      +'<label><input id="setup-ack" type="checkbox">我已了解：设置只对当前 DSH 记忆库生效，不发放后端权限，也不改变短期会话窗口。</label><div class="actions"><button type="button" id="setup-skip" class="button">先跳过</button><button type="submit" id="setup-save" class="button primary">保存并启用</button><button type="button" id="setup-continue" class="button">进入概览</button></div><p id="setup-result" role="status"></p></form></section>'
      +'<section class="panel"><div class="panel-body"><h2>迁移喵记忆或星汐档案</h2><p>先选来源，原数据库和档案不修改。喵记忆：请关闭插件，用 SQLite 的 Backup／安全导出生成副本，避免漏掉 WAL；逐层预览并保留标题、项目、关键词和重要度。星汐：只选择已整理的记忆卡和日记，可多选 ZIP 或文件夹；默认不导入原始对话、拾星任务和账本。其余 SQL 数据库请选择 UTF-8 Markdown／文本导出。</p><div id="setup-python-status" class="notice" role="status" aria-live="polite">正在检查 Python 环境…</div><label>来源<select id="import-source"><option value="meow">喵记忆 SQLite 备份</option><option value="xingxi">星汐档案文件／ZIP</option><option value="markdown">Markdown／UTF-8 文本</option></select></label><label>喵记忆 SQLite 副本<input type="file" id="import-file" accept=".sqlite,.sqlite3,.db"></label><label>星汐档案 ZIP（只读记忆卡／日记）<input type="file" id="xingxi-zip" accept=".zip"></label><label>星汐档案文件夹（支持多选）<input type="file" id="xingxi-files" accept=".md,.txt" multiple webkitdirectory directory></label><label>Markdown／文本<input type="file" id="markdown-file" accept=".md,.txt"></label><label>导入类型<select id="import-kind"><option value="memory">普通记忆</option><option value="persona">人格档案（需主体）</option></select></label><label>普通记忆导入层<select id="import-level"><option value="contextual">情景</option><option value="knowledge">知识</option></select></label><label>人格档案主体<input id="import-subject" placeholder="人格档案必填，如 self:my-companion"></label><label class="inline-check"><input type="checkbox" id="import-include-raw">同时包含星汐原始对话（谨慎；仅导入选中文件）</label><div id="import-fields"></div><button id="import-preview" type="button" class="button">读取副本并预览</button><div id="import-result" role="status"></div></div></section>'
      +'<section class="panel"><div class="panel-body"><h2>待我审批</h2><p>核对内容、依据和影响后逐条批准或拒绝。批准只放行这一条调用，后端权限和复核要求仍适用。操作只记录为已认证宿主会话，不能证明操作者是真人，也不替代独立签章。不要让代理代操作或共享已登录会话。</p><button id="pending-refresh" class="button">读取待审批与结果</button><button id="pending-clear" class="button">清理已处理记录</button><div id="pending-list"></div><div class="actions"><button id="pending-prev" class="button" hidden>上一页</button><button id="pending-next" class="button" hidden>下一页</button></div></div></section>';
    $('lang-toggle').onclick=()=>setLang(nextLang());
    const getChoice=()=>({...Object.fromEntries(setupFields.map(([key])=>[key,$('setup-'+key).value])),review:'manual'});
    function summary() {
      const {host,source}=getChoice();const items=[meta?.ready?'当前 DSH 大脑已连接。':'当前 DSH 大脑未就绪；可保存设置，写入需等连接恢复。','启用后：DSH 桥上的长期写入进入下方待审批，日常消息也需逐条批准。不按重要度自动放行。',source==='legacy'?'原库只作迁移来源，灵枢仍用 Markdown。下方预览后提交待审批。':'继续使用当前 Markdown 记忆库，不新建或切换库。'];
      if(host==='mcp')items.push('此设置不会接入其他宿主，只对当前 DSH 桥生效。其他宿主须单独配置 MCP。');
      if(typeof meta?.memory?.userMessage==='boolean')items.push(meta.memory.userMessage?'宿主采集用户消息已开启；人工模式会将其放入待审批。':'宿主采集用户消息已关闭；此页不会开启它。');
      if(!meta?.setup)items.push('当前后端没有首次使用接口，请更新插件后再启用。');
      const pythonStatus=$('setup-python-status');
      if(pythonStatus){
        const available=meta?.python?.available===true;
        const session=meta?.python?.sessionIdentity;
        const blocked=session?.enabled===true&&(!available||session?.available!==true);
        pythonStatus.className='notice'+(!available||blocked?' error':'');
        const message=!meta?.python?'未获取到 Python 环境检测结果，请刷新后重试。':
          meta.python.message||(available?'Python 3 环境可用，可预览喵记忆 SQLite 和星汐 ZIP。':'没有可用的 Python 环境。喵记忆 SQLite 和星汐 ZIP 预览暂不可用；星汐文件夹和 Markdown／文本导入仍可用。');
        const identityStatus=!session?'':session.enabled
          ? (blocked?[available?session.message:'','当前会话自动记忆会暂停。'].filter(Boolean).join(' '):'稳定会话身份已启用。')
          : available?'稳定会话身份默认关闭。需要时可在宿主配置中设置 MDCG_SESSION5=1，并安装 zstandard 后重启。'
          : '稳定会话身份默认关闭。请先让宿主能够运行 Python 3。';
        pythonStatus.textContent=[message,identityStatus].filter(Boolean).join(' ');
      }
      $('setup-summary').innerHTML=items.map(i=>'<p>'+esc(i)+'</p>').join('')+(host==='mcp'?'<a target="_blank" rel="noopener noreferrer" href="https://github.com/FuRongJun-1999/dsh-memory/tree/main/docs/en/harnesses">查看其他宿主接入指南 ↗</a>':'');$('setup-save').disabled=!meta?.setup;
    }
    for(const [key] of setupFields)$('setup-'+key).onchange=()=>{$('setup-ack').checked=false;$('setup-result').textContent='';summary();};
    $('setup-form').onsubmit=async e=>{e.preventDefault();if(!$('setup-ack').checked){$('setup-result').textContent='请先勾选确认，设置尚未启用。';return;}$('setup-save').disabled=true;try{const r=await setupRequest('configure',{choice:getChoice(),confirm:true});meta.setup=r.setup;$('setup-result').textContent='使用设置已在宿主保存并生效。';}catch(e){$('setup-result').textContent=e.message;}finally{summary();}};
    $('setup-skip').onclick=()=>{try{sessionStorage.setItem('lingshu.setup.skip','yes');}catch{}void navigate('overview');};$('setup-continue').onclick=()=>void navigate('overview');
    $('pending-refresh').onclick=()=>{pendingOffset=0;void loadPending();};
    $('pending-prev').onclick=()=>{pendingOffset=Math.max(0,pendingOffset-20);void loadPending();};
    $('pending-next').onclick=()=>{pendingOffset+=20;void loadPending();};
    $('pending-clear').onclick=async()=>{if(!window.confirm('仅清理已处理的审批历史，不删除记忆、待审批或结果待核对的内容。确认清理？'))return;try{await setupRequest('clear',{confirm:true});pendingOffset=0;await loadPending();}catch(e){$('pending-list').innerHTML=errorHTML(e);}};$('import-preview').onclick=previewImport;
    for(const id of ['import-source','import-file','xingxi-zip','xingxi-files','markdown-file','import-kind','import-level','import-subject','import-include-raw'])$(id).onchange=()=>{$('import-fields').innerHTML='';$('import-result').innerHTML='';};
    if(meta?.setup?.choice)$('setup-result').textContent='当前设置已在宿主生效。';summary();
  }
  let pendingOffset=0;
  async function loadPending() {
    $('pending-refresh').disabled=true;
    try{const r=await setupRequest('pending?offset='+pendingOffset);$('pending-prev').hidden=pendingOffset===0;$('pending-next').hidden=r.next===null;const status={pending:'待你审批',executing:'执行中／异常退出后待核对',completed:'后端已响应，请核对回执',backend_review:'后端尚未落库，请核对复核要求',rejected:'已拒绝',failed:'后端拒绝',uncertain:'结果待核对'};
      $('pending-list').innerHTML=r.items.map(i=>'<article class="panel"><div class="panel-body"><strong>'+esc(status[i.status]||i.status)+'</strong><p>'+esc(i.createdAt)+' · '+esc(i.tool)+' · '+esc(i.args.layer||i.args.op||'变更')+'</p><p>内容</p><pre class="raw">'+esc(i.args.content||i.args.text||i.args.goal||'此操作没有正文，请展开调用参数。')+'</pre><p>依据：'+esc(i.args.verification_basis||i.args.evidence||(i.args.tags||[]).join(' · ')||'未提供；拿不准时请拒绝。')+'</p><p>影响：执行此条请求，可能新增或修改长期记忆、身份或权限。</p><details><summary>查看完整调用参数</summary><pre class="raw">'+esc(json(i.args))+'</pre></details>'+(i.status==='pending'?'<label><input type="checkbox" data-pending-ack="'+esc(i.id)+'">我已读懂内容、依据和影响，同意用当前权限执行。</label><div class="actions"><button class="button primary" data-pending-id="'+esc(i.id)+'" data-decision="approve">批准这一条</button><button class="button" data-pending-id="'+esc(i.id)+'" data-decision="reject">拒绝</button></div>':'')+(['authenticated-host-session','authenticated-host-ui'].includes(i.actor)?'<p>操作来源：已认证宿主会话（未验证真人身份）</p>':'')+(i.result?'<pre class="raw">'+esc(json(i.result))+'</pre>':'')+(i.error?'<p>'+esc(i.error)+'</p>':'')+'</div></article>').join('')||'<p>没有待审批或历史结果。</p>';
      document.querySelectorAll('[data-pending-id]').forEach(node=>node.onclick=async()=>{const id=node.dataset.pendingId,ack=document.querySelector('[data-pending-ack="'+id+'"]')?.checked===true;if(node.dataset.decision==='approve'&&!ack){toast('请先阅读并勾选这一条的确认。');return;}node.disabled=true;try{await setupRequest('decide',{id,decision:node.dataset.decision,ack});await loadPending();}catch(e){$('pending-list').innerHTML=errorHTML(e);}});
    }catch(e){$('pending-list').innerHTML=errorHTML(e);}finally{$('pending-refresh').disabled=false;}
  }
  async function previewImport() {
    const source=$('import-source').value;
    const sqlite=source==='meow',zip=source==='xingxi'&&!!$('xingxi-zip').files?.[0];
    let selected=source==='meow'?[$('import-file').files?.[0]].filter(Boolean):source==='xingxi'?(zip?[$('xingxi-zip').files[0]]:[...$('xingxi-files').files]):[$('markdown-file').files?.[0]].filter(Boolean);
    if(!selected.length){$('import-result').textContent='请先选择数据库副本、档案 ZIP／文件夹或 Markdown 文件。';return;}
    let format=sqlite?'sqlite':zip?'zip':source==='xingxi'?'files':'text';
    if(format==='files')selected=selected.filter(f=>{const path=f.webkitRelativePath||f.name,name=path.split('/').at(-1)||'';return ((/(^|\/)日记\//.test(path)&&/\.md$/i.test(name))||/记忆卡.*\.md$/i.test(name)||($('import-include-raw').checked&&/原始对话\//.test(path)&&/\.(txt|md)$/i.test(name)));});
    if(format==='files'&&!selected.length){$('import-result').textContent='所选文件夹没有记忆卡或日记；原始对话默认排除。';return;}
    const size=selected.reduce((n,f)=>n+f.size,0);
    if(size>8*1024*1024||selected.length>100){$('import-result').textContent='总量上限 8 MB、最多 100 个档案文件；请按年份或文件夹分批。';return;}
    $('import-preview').disabled=true;let filePayload=null;
    try{
      const encode=async file=>{const bytes=new Uint8Array(await file.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(binary);};
      if(format==='files')filePayload=await Promise.all(selected.map(async f=>({path:f.webkitRelativePath||f.name,data:await encode(f)})));
      else filePayload=await encode(selected[0]);
      const importPage=$('import-page')?Number($('import-page').value||0):0;
      const table=$('import-table')?$('import-table').value:'';
      const request=async(extra={})=>setupRequest('preview',{format,kind:$('import-kind').value,layer:$('import-level').value,subject:$('import-subject').value,offset:importPage,data:typeof filePayload==='string'?filePayload:undefined,files:Array.isArray(filePayload)?filePayload:undefined,table:table||undefined,includeRaw:$('import-include-raw').checked,...extra});
      let r=await request();
      if(r.tables){const labels={soul:'AI 自我（soul）',user:'用户（user）',project:'项目（project）',fact:'事实（fact）',lesson:'教训（lesson）',topic:'话题（topic）',rules:'规则（rules）'};const names=Object.keys(r.tables);const detected=r.formatDetected==='meow-memory';$('import-fields').innerHTML='<p class="notice">'+esc(r.note||'请先选择来源表。')+'</p><label>'+(detected?'选择一个记忆层（逐层导入，防止元数据混淆）':'选择数据表')+'<select id="import-table">'+names.map(n=>'<option value="'+esc(n)+'">'+esc(labels[n]||n)+'</option>').join('')+'</select></label>'+(!detected?'<label>选择正文列<select id="import-column"></select></label>':'')+'<input type="hidden" id="import-page" value="'+importPage+'">';const fill=()=>{if($('import-column'))$('import-column').innerHTML=(r.tables[$('import-table').value]||[]).map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join('');};$('import-table').onchange=fill;fill();$('import-result').innerHTML='<p>副本格式：'+esc(r.formatDetected||'SQLite')+'。选择要迁移的表，再点预览。原文件只读。</p><button id="import-table-preview" class="button">预览所选层</button>'; $('import-table-preview').onclick=async()=>{try{const col=$('import-column')?.value;r=await request({table:$('import-table').value,column:col,offset:0});renderImportPreview(r,format,source);}catch(e){$('import-result').innerHTML=errorHTML(e);}};return;}
      renderImportPreview(r,format,source);
    }catch(e){$('import-result').innerHTML=errorHTML(e);}finally{$('import-preview').disabled=false;}
    function renderImportPreview(r,format,source){
      const items=r.entries||[];const label={"meow-memory":"喵记忆七层 SQLite","xingxi-zip":"星汐档案 ZIP","xingxi-files":"星汐档案文件","sqlite":"通用 SQLite","markdown-text":"Markdown／文本"}[r.formatDetected]||r.formatDetected||source;
      const prev=r.offset>0?'<button id="import-page-prev" class="button">上一页</button>':'';const next=r.truncated?'<button id="import-page-next" class="button">下一页（最多 50 条）</button>':'';
      const metadata=m=>Object.entries(m||{}).map(([k,v])=>'<span class="badge">'+esc(k)+': '+esc(typeof v==='object'?JSON.stringify(v):String(v))+'</span>').join(' ');
      $('import-fields').innerHTML='<input type="hidden" id="import-page" value="'+Number(r.offset||0)+'"><p class="hint">已读取 '+items.length+' 条 · 来源：'+esc(label)+'。'+esc(r.note||'')+'</p>'+(r.truncated?'<p class="notice">还有内容；请先提交本页，再按下一页继续。</p>':'');
      $('import-result').innerHTML=items.map(i=>'<article class="panel"><div class="panel-body"><label><input type="checkbox" data-import-index="'+i.index+'" checked>导入这一条</label><p>'+metadata(i.metadata)+'</p><pre class="raw">'+esc(i.content)+'</pre></div></article>').join('')||'<p>本页没有可导入内容。请核对来源或页码。</p>';
      $('import-result').innerHTML+='<label><input type="checkbox" id="import-ack">我已核对内容和来源，了解提交后还要逐条审批。</label><div class="actions"><button type="button" id="import-submit" class="button primary" '+(!items.length?'disabled':'')+'>提交选中内容到待审批</button>'+prev+next+'</div>';
      $('import-submit').onclick=async()=>{if(!$('import-ack').checked){toast('请核对预览并勾选确认。');return;}const selection=[...document.querySelectorAll('[data-import-index]')].filter(i=>i.checked).map(i=>Number(i.dataset.importIndex));$('import-submit').disabled=true;try{const receipt=await setupRequest('import',{previewId:r.previewId,selection,confirm:true});toast(receipt.count+' 条进入待审批，尚未写入记忆。');await loadPending();}catch(e){$('import-result').innerHTML=errorHTML(e);}};
      const page=async offset=>{const selected=source==='meow'?[$('import-file').files?.[0]].filter(Boolean):source==='xingxi'?($('xingxi-zip').files?.[0]?[$('xingxi-zip').files[0]]:[...$('xingxi-files').files]):[$('markdown-file').files?.[0]].filter(Boolean);const encode=async f=>{const u=new Uint8Array(await f.arrayBuffer());let s='';for(let i=0;i<u.length;i+=8192)s+=String.fromCharCode(...u.subarray(i,i+8192));return btoa(s);};const fmt=source==='meow'?'sqlite':source==='xingxi'&&!!$('xingxi-zip').files?.[0]?'zip':source==='xingxi'?'files':'text';if(fmt==='files')selected=selected.filter(f=>{const path=f.webkitRelativePath||f.name,name=path.split('/').at(-1)||'';return ((/(^|\/)日记\//.test(path)&&/\.md$/i.test(name))||/记忆卡.*\.md$/i.test(name)||($('import-include-raw').checked&&/原始对话\//.test(path)&&/\.(txt|md)$/i.test(name)));});const pl=fmt==='files'?await Promise.all(selected.map(async f=>({path:f.webkitRelativePath||f.name,data:await encode(f)}))):await encode(selected[0]);const fresh=await setupRequest('preview',{format:fmt,kind:$('import-kind').value,layer:$('import-level').value,subject:$('import-subject').value,offset,data:typeof pl==='string'?pl:undefined,files:Array.isArray(pl)?pl:undefined,table:r.table,column:r.column,includeRaw:$('import-include-raw').checked});renderImportPreview(fresh,fmt,source);};
      if($('import-page-prev'))$('import-page-prev').onclick=()=>void page(Math.max(0,Number(r.offset||0)-50));if($('import-page-next'))$('import-page-next').onclick=()=>void page(Number(r.offset||0)+items.length);
    }
  }
  async function navigate(name, compose=false) {
    page=pages.some(p=>p[0]===name)?name:'overview'; const token=++generation;
    history.replaceState(null,'', '#'+page);
    try { sessionStorage.setItem('lingshu.page', page) } catch (e) {} $('crumb').textContent=t(pages.find(p=>p[0]===page)[2]);
    document.querySelectorAll('[data-nav]').forEach(b=>{b.classList.toggle('active',b.dataset.nav===page); if(b.dataset.nav===page)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});
    $('main').innerHTML=loading();
    try { if(page==='setup'){ setupPage(); return; } if(!meta)throw new Error('插件未连接，请点击右上角刷新。'); if(page==='overview')await overview(token);else if(page==='memory')await memory(token,compose);else if(presets[page])grouped(page);else await toolsPage(); }
    catch(e) { if(token===generation)$('main').innerHTML=title('暂时无法读取','CONNECTION','数据没有被替换为演示内容。请检查灵枢连接。')+errorHTML(e); }
  }
  async function boot() {
    $('refresh').disabled=true; const marker=generation;
    try { meta=await fetchJSON('/plugins/lingshu/meta');$('connection').textContent=meta.ready?'大脑已连接':'大脑未就绪';$('connection').classList.toggle('online',meta.ready);$('identity').textContent=meta.identity+' · '+meta.tools.length+' 个工具';
      if (meta.version) { const v=$('version'); if (v) v.textContent='LINGSHU / '+meta.version; } if(marker===generation) await navigate(setupDestination()); }
    catch(e){meta=null;$('connection').textContent='连接失败';$('connection').classList.remove('online');if(marker===generation){if(setupDestination()==='setup')await navigate('setup');else $('main').innerHTML=errorHTML(e);}}
    finally{$('refresh').disabled=false;}
  }
  $('nav').innerHTML=pages.map(([id,icon,label])=>`<button class="nav-item" data-nav="${id}"><span class="nav-icon" aria-hidden="true">${icon}</span>${t(label)}</button>`).join('');
  document.querySelectorAll('[data-nav]').forEach(b=>b.onclick=()=>navigate(b.dataset.nav)); $('refresh').onclick=boot; $('close-detail').onclick=()=>$('detail').close();
  let theme='';try{theme=localStorage.getItem('lingshu.theme')||'';}catch{} if(theme)document.documentElement.dataset.theme=theme;else if(matchMedia('(prefers-color-scheme:dark)').matches)document.documentElement.dataset.theme='dark';
  $('theme').onclick=()=>{const next=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=next;try{localStorage.setItem('lingshu.theme',next);}catch{}};
  window.addEventListener('hashchange',()=>navigate(location.hash.slice(1))); void boot();
})();
