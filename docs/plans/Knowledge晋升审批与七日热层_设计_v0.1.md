# Knowledge 晋升审批与显式采用七日热层策略 v0.1

## 状态与范围
- 状态：工程设计稿；不是已实现功能，也不改变当前写入行为。
- 目标：保留 knowledge 层逐条真实复核；默认在当前 DSH 调用里向使用者确认，用户可显式选择 AI 决策模式；另以显式采用事件而非检索访问维护可选热知识。
- 已确认约束：knowledge 晋升需真实复核；override 不是批准；MDCG_REVIEWERS 仅能力声明；MDCG_WRITE_GATE=off 不能关闭 knowledge 闸；仅对显式 usage_type opt-in 知识冷却；未标注知识不自动冷却。

## 现状取证
1. Principal.require_layer_write 负责分层闸；MdCGSecure.add 把 proof/ledger/grant 核验结果传给它。修复提交 b2b5e9a6，十组安全回归全部退出 0（Hive h_dsh端_灵枢迭代_验证单元_0723）。
2. 当前运行时已提供可选 peer @deepseek-ai/dsh-user-approval：ctx.approval.request(req) 只在当前 session 的 open turn 可用；结局只有 allowed-once/rejected/cancelled/unavailable，失败关闭。ApprovalRequest 绑定 agent/toolName/callId/signal；服务导出 ApprovalRequestId 类型但 request outcome 不返回该 id。宿主的 ToolRunContext 类型公开 rootCallId/callId/agent/session，但当前插件 registerLingshuTools → installCallGate → bridge.callTool 链只透传 name/arguments，尚未把 ToolRunContext.callId/agent 注入 approval 或 Python 写闸。
3. 当前插件 MCP bridge 仍只有 stdio JSON-RPC tools/call；Python 入口接受 name/arguments，没有 host-only _meta challenge/response 或 per-call ticket 验证面。模型参数可伪造，approved=true、reviewer 声明、聊天文字和普通 MCP 参数都不是凭据。
4. hottier.build 按 self/anchor 常驻、近 7 日 contextual、高 importance 与“常驻”标签构热层。其近期选择不是“7 日未采用降温”。last_access/access_count 是访问统计，不足以证明显式采用。

## A. Knowledge 晋升提案和用户确认
服务端生成不可变 promotion_proposal：随机 proposal_id、node_id、目标 knowledge、正文和元数据 hash、写入 actor、经校验的 DSH session、tool callId、创建时刻、短 TTL、状态 pending/approved/rejected/expired/consumed。批准前只写待审 ledger/inbox，不改 knowledge 节点。任何正文、节点、层或权限变更必须生成新 proposal 并重新确认。

默认 user_confirm：插件在 mdcg_remember(layer=knowledge) 或 contextual→knowledge promotion 写入前，使用 exec.agent、exec.agent.session、exec.callId 请求 ctx.approval.request；UI 明示 proposal 与目标节点。无 open turn、never 策略、拒绝、取消、unavailable、超时均 fail closed。

allowed-once 只代表 DSH 对当前操作的许可，不是 Python 凭据。桥接须在本次工具执行闭包中签发一次性短 TTL 票据，签名覆盖 proposal_id/node_id/payload_hash/actor/session/callId/expiry/nonce。票据只由插件私有执行闭包传递，不加入公开 MCP schema，不接受模型参数供票。

Python 服务在 MdCGSecure 写闸前验证签名、时窗、主体、payload hash，并原子消费 nonce；成功后生成现有 sign_review_attestation(pid=proposal_id,node_id=node_id,unit=reflect,actor=已批准主体) proof，继续走 _resolve_write_reviewers 和 knowledge force-enforce。伪造、重放、跨会话/节点/正文复用、并发重复消费均拒绝。

当前 approval API 的 request 公开返回值只有 outcome，不返回 ApprovalRequestId；proposal_id 应由插件预先生成并在 reason/UI 显示，服务内部 approval id 只作 DSH 审计关联。不得臆造 API 字段。

### A1. 进程内可信票据桥候选（待实现与安全评审）

- DSH 插件启动时在内存生成每进程随机 HMAC 密钥；仅交给该次 MCP Python 子进程环境，不写配置文件、仓库、session event 或日志。服务重启后旧票据不可验证。
- `ToolRunContext.callId/rootCallId/agent/session` 必须由 `registerLingshuTools.execute` 原样传入 `installCallGate` 闭包；不得由工具参数补造。缺失 callId、agent、session 或 approval service 时，知识晋升写直接拒绝。
- 票据采用唯一保留的内部 envelope 字段（例如 `__dsh_host_ticket`），只在插件 `allowed-once` 后添加到内部 `tools/call` JSON-RPC 请求。字段本身不是授权：模型传来的同名字段在插件入口必须先剥除；Python 收到后在参数 schema/业务分发之前剥除，决不回显、持久化或写日志。
- HMAC 覆盖 canonical JSON 的 tool name、剥除 envelope 后完整 arguments hash、node_id、knowledge 目标层、服务端 actor、宿主 agent/session、真实 callId、签发/到期时间、一次性 nonce、proposal_id。它只绑定 host invocation，不赋予 review 身份。Python 还需用 MCP 服务端 Principal 检查 actor/tenant，并确认调用参数中的 session 与签名 session 完全一致。
- Python 在进程级严格文件锁内校验 MAC/期限/全部绑定，原子记账并消费 nonce。票据消费结果只能作为本次 host invocation 的内部已批准事实，不能直接冒充 reviewer proof；最终 `human`/`reflect` proof 必须来自部署侧外部 signer、已验证 reviewer token 或既有一次性 grant，并继续满足 writer actor 排除与 tier 2 的 external-human 规则。缺少该第二阶段凭据、签名缺失、时间异常、nonce 文件不可写或 key 缴失一律拒绝，不降级。
- 威胁边界：该设计防模型伪造/改参/重放，不防本机同用户恶意进程读取 Python 子进程环境或内存；如项目要求抵御同用户本机进程，需改为具备 ACL/peer credentials 的 host-local broker（Windows named pipe / POSIX UDS），不可宣称环境共享 key 等价于 OS 用户隔离。
- 必须先造红样本：裸字段 / 篡改参数 / 篡改 actor/session/callId/node/layer / 过期 / 重放 / 并发双消费 / 子进程重启旧票据 / 无 HMAC key / 原始字段被回显或落盘。两条知识写路径 `mdcg_remember` 与 `cg(op=write)` 都需覆盖。此节只是候选协议，不表示功能已实现或已有用户确认 UI。

### A2. 复核面边界（已实现，提交 5c1c1bb6）

- **#1121（能力声明不是证据）**：`MDCG_REVIEWERS` 只作能力声明；`_write_gate_verdict` 在 `reviewers is None` 时按空证据处理。knowledge 层的强制复核只作用于**未受信面**（`Principal.auth_mode` 不属 `direct`/`local-cli`/`test`，即 MCP/token/legacy_env/anonymous）。受信任本地直调保留 `MDCG_WRITE_GATE` 的 warn/off 逃生门——它本就控制进程本身，闸门要守的是模型可见的写入面。
- **#1113（token ≠ 真复核）**：受保护节点（importance ≥ 0.7）从 contextual 升到 knowledge 且显式 `override=True` 时，验签 token 不能作为唯一依据；必须另有非 token proof、可核验的 review ledger 记录（另一 actor、窗口内、带 record_hash）或受信 grant，否则返回 `promotion_review_required` 且节点层不变。`override` 仍只跳过可回滚的写保护。
- **回归**：`md_cg/test_issue1113_1121_security.py`（①未受信面声明直写 knowledge 拒、②同面带验签 reflect 令牌可写、③token+override 升受保护节点拒且层不变、④有 review ledger 时可升、⑤受信任直调保留逃生门）；`md_cg/test_issue1107_1108.py` 的 #1113 断言改用未受信面。
- 仍未实现：用户确认 UI 与 host-local ticket broker（见 E 节）。上节 A1 只是候选协议。

## B. 可选 AI 决策
配置为显式 typed 项 knowledgePromotion.mode=user_confirm|ai，缺省 user_confirm；与 MDCG_REVIEWERS / MDCG_REVIEW_CHANNELS 分离。ai 模式仍需逐条评估；决策日志记录 proposal_id/node_id/payload hash/actor、模型标识、配置版本、usage_type、结构化理由、decision 和 timestamp。只在决策日志 durable append 成功后签发短期一次性 reflect proof；失败、冲突或不确定默认为 defer。每条独立决策；不得重用上一 proposal 结果。AI 同意不意味着对外发送或跨系统授权。

当前仅有隔离的策略/审计模块原型：默认值与非法模式回落 user_confirm；AI 决策日志 durable append 失败时记录结果 fail-closed，且不签发授权凭据。此原型尚未接入插件配置、审批 UI 或 MdCG 写闸，不构成 knowledge 晋升授权。

## C. 显式采用与七日热层
新增追加式 knowledge_usage.jsonl。事件含 node_id、usage_type、actor、session、timestamp、source/tool_call_id、operation_id。仅在用户/agent 将节点用于已完成决策、执行、引用或交付并显式确认 adopt 时记账；搜索、打开、注入、预取、展示不算 adoption。operation_id 去重。

仅当 knowledge 节点显式携带 usage_type:<type> 标签或登记 usage_type 字段才 opt-in；没有 opt-in 的知识永不自动冷却。最近一次 adoption 起七日（7×24h）内保持热；之后由 plan/dry-run 报告候选，apply 才将可逆状态改为 cold 或移出派生 _hot 索引。绝不删除/改写 knowledge 正文，也不使用检索访问字段。审计保留 before/after/原因/type/阈值版本，并支持 restore/reheat。坏 ledger、非法时间戳、权限不足、索引不完整时 fail closed 保持热。新 adoption 将节点 reheat。

本设计暂定“常驻”、self、anchor 不冷却；importance 高不覆盖显式 opt-in 要求。规则若与用户策略有偏差，须先确认后改设计稿。

## D. 验收（先造红样本）
1. allowed-once 对唯一 proposal 放行；拒绝/取消/unavailable/no open turn 拒绝。
2. 票据伪造、重放、过期、换节点/body/hash/session/actor 和并发双消费均拒绝；合法票据只消费一次并可审计读回。
3. user_confirm 是缺省；未显式设置 AI 不自动放行。AI 每条独立审计；日志写失败阻断；环境 reviewer/channel/override 不能绕闸。
4. 搜索/注入/read 不写 adoption；显式 adopt 写一次，重复 operation_id 幂等；未 opt-in 知识永不 cooling。
5. <7 日不冷，恰好 7 日边界明确，>7 日 dry-run 不改库、apply 可逆冷却；非法时钟/坏账本不误冷；新 adopt reheat。
6. default/off/warn/enforce、受保护节点 override、contextual→knowledge promotion 覆盖；proof/ledger/grant 正路径保留。
7. broker IPC 权限/跨平台、Python 全回归、TS build/test、discipline/cogmap/workspace-index/publish-artifact/python-tests 门禁全绿才可 PR；不合并、不打 tag、不发布。

本轮验证补充（2026-12-10）：提交 5c1c1bb6 后，Issue 1107/1108/1113 与 1113/1121 专项，以及 action_derive/autonomy_modes/b1_foreign_read/b1_auto_id_multiproc、1009 dual review、1009 structural external、writegate defaults/tiers 均经官方 runner 通过。scripts/run_tests.py --list 显示 md_cg 749 个目标；-k promotion_policy 显示并纳入 md_cg.test_promotion_policy；官方 -k cond_term_fold 2/2 通过。官方 md_cg 全量任务在 Hive 300 秒上限内未完成并终态 timeout，不能视为全量通过。pytest md_cg -q 会因历史脚本式测试模块在收集期 SystemExit 而 INTERNALERROR；项目 CI 的权威入口是 scripts/run_tests.py，不是 pytest。

## E. 未决依赖
- 已确认宿主提供 @deepseek-ai/dsh-user-approval optional peer 与 ctx.approval.request 契约；仍需在插件注册/类型面 optional inject，且缺服务必须 fail-closed。
- 仍需选定 Python 跨进程可信票据通道与密钥供给；普通 MCP JSON-RPC 参数不可作为可信通道。应优先 host-local broker/带 ACL 的 named pipe 或 Unix domain socket，测试权限、重放与并发原子消费。现有 md_cg.signer 的 hmac-local 只能作为单机过渡签名器，不能替代 host-only broker 或结构层外部 signer。
- 需约定 adoption ledger 与现有 node schema 的 usage_type 字段，以及冷却任务调度、租约和回滚策略。
- 公开 PR/issue 不得暴露用户私有内容、机器路径、凭据。

## 不适用条件
不适用于 contextual 普通写入、搜索/访问次数、未 opt-in knowledge、对外发送/发版/跨系统批准、删除记忆或改写已有知识正文。自然语言“同意”、MDCG_REVIEWERS、工具 schema 确认字段、检索/注入次数均不得当可信票据或 adopted event。
