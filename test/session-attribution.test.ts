/**
 * session-attribution.test.ts · 会话归属（写入带身份）+ 会话视图（读取不串台）回归守卫
 *
 * 设计口径（PR #21）
 * ------------------
 *   记忆写入**必须带会话身份**（区分不同会话的记忆）；同时读取要能看遍所有会话做了什么
 *   （显式 `session="*"`）。二者分工：
 *     · 写侧：`session/event` 的 user/assistant/tool 三路 remember 都打上 `session` 归属；
 *     · 读侧 autoRecall：**只注入本会话**的记忆（防多会话串台），想读全部请显式
 *       `stg(op=timeline, session="*")`。
 *
 * 被守卫的不变量
 * --------------
 *   ① 写入带身份：三路 remember 的 extra.session 来自宿主会话标识（`id` / `sessionId`）；
 *   ② 不编造：宿主未给出标识 → **显式 `unassigned`**（H2③，2026-09-30）——不塞
 *      伪造的宿主会话 id，也不退回「不传 session」（那会让 md_cg 的 Principal 生成
 *      **进程级随机** `sess_*` 兜底桶，见 md_cg/security.py:117：一个进程内所有
 *      无标识会话共用一桶、审计上不可辨认）；
 *   ②′ 语义召回显式带会话槽（H2③）：`read(query, {k, session})`——不传则读侧归一
 *      一生效就等价于跨会话（全库）召回；
 *   ③ 读取隔离：autoRecall 的 timeline 只带本会话；
 *   ④ **取值每步稳定**：本块按 v0.4.8 契约每步都 push，session 取值若中途翻转会白付
 *      两份快照 → 优先取 ctx 上的会话，其次回落「最近一次 session/event 的会话」；
 *   ⑤ 同一会话重复召回保留未变提示，新会话首次召回仍有完整正文。
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { formatTimelineDecayed, installMemoryHooks, type MemoryHooksOptions } from '../src/hooks.ts'

interface Assembly {
  contexts: Array<{ name: string; text: string }>
  variables: Record<string, string>
}
type AssembleHandler = (a: Assembly, c: unknown, n: () => Promise<unknown>) => Promise<unknown>
type SessionEventHandler = (session: unknown, event: unknown) => void

interface TimelineCall { limit?: number; extra: Record<string, unknown> }
interface RememberCall { content: string; extra: Record<string, unknown> }
interface ReadCall { query: string; extra: Record<string, unknown> }

/** 最小 MdcgClient 形态：只实现 hooks 用到的几个方法，并记录调用。 */
function makeGraph() {
  const timelineCalls: TimelineCall[] = []
  const rememberCalls: RememberCall[] = []
  const readCalls: ReadCall[] = []
  const graph = {
    isReady: (): boolean => true,
    async timeline(limit?: number, extra: Record<string, unknown> = {}) {
      timelineCalls.push({ limit, extra })
      return {
        count: 1, limit: limit ?? 4,
        items: [{ id: 'n1', layer: 'contextual', start: 1, end: 2, preview: '会话记忆预览' }],
      }
    },
    async remember(content: string, extra: Record<string, unknown> = {}) {
      rememberCalls.push({ content, extra })
      return { ok: true }
    },
    // H2③：hooks 的语义召回走 `read(query, {k, ...sessionTag})`（与 recall 同一条
    // MCP 出口 cg(op=read)，差别只在能带会话槽）——故 stub 必须提供 read 并留痕。
    async read(query: string, extra: Record<string, unknown> = {}) {
      readCalls.push({ query, extra })
      return { ok: true }
    },
    async recall() { return { ok: true } },
  }
  return { graph, timelineCalls, rememberCalls, readCalls }
}

function makeHarness(graph: object, overrides: Partial<MemoryHooksOptions> = {}) {
  const assembleHandlers: AssembleHandler[] = []
  const sessionHandlers: SessionEventHandler[] = []
  const ctx = {
    logger: { info: () => {}, warn: () => {} },
    on(ev: string, fn: unknown) {
      if (ev === 'system-prompt/assemble') assembleHandlers.push(fn as AssembleHandler)
      else if (ev === 'session/event') sessionHandlers.push(fn as SessionEventHandler)
    },
  }
  installMemoryHooks(ctx as never, graph as never, {
    userMessage: true, assistantMessage: true, toolResult: true,
    importance: 0.6, autoRecall: true, autoRecallLimit: 4, desensitize: false,
    // 落盘审计（issue #56）指向临时目录：本文件不测审计面，但**绝不得写真实 ~/.dsh**。
    auditPath: join(tmpdir(), 'dsh-hook-audit-session-attribution.json'),
    ...overrides,
  })
  const assemble = async (hostCtx: unknown): Promise<Assembly> => {
    assert.ok(assembleHandlers[0], '应注册 system-prompt/assemble 监听')
    const a: Assembly = { contexts: [], variables: {} }
    for (const h of assembleHandlers) await h(a, hostCtx, async () => a)
    return a
  }
  const send = (session: unknown, event: unknown): void => {
    assert.ok(sessionHandlers[0], '应注册 session/event 监听')
    for (const h of sessionHandlers) h(session, event)
  }
  return { assemble, send, assembleHandlerCount: () => assembleHandlers.length }
}

const userEvent = (text: string) => ({
  type: 'user/message',
  data: { source: { kind: 'user' }, content: [{ type: 'text', text }] },
})
const assistantEvent = (text: string) => ({
  type: 'assistant/message',
  data: { message: { content: [{ type: 'text', text }] } },
})
const toolEvent = (text: string) => ({
  type: 'tool/result',
  data: { message: { content: [{ type: 'text', text }] } },
})

test('1099 timeline 格式显式标注来源 session、时间与检索路径', () => {
  const body = formatTimelineDecayed({ items: [{ id: 'x', layer: 'contextual', session: 'sess-A', start: 1796400000, end: 1796400010, preview: '历史项' }] })
  assert.ok(body.includes('workspace=unknown') && body.includes('harness=unknown') && body.includes('session=sess-A') && body.includes('via=timeline') && body.includes('time='), body)
  const missing = formatTimelineDecayed({ items: [{ id: 'y', layer: 'contextual', preview: '缺来源' }] })
  assert.ok(missing.includes('session=unknown') && missing.includes('time=unknown..unknown'), missing)
})

test('① 写入带会话身份：user/assistant/tool 三路都打上 session 归属', async () => {
  const { graph, rememberCalls, readCalls } = makeGraph()
  const { send, assemble } = makeHarness(graph)

  send({ id: 'sess_A' }, userEvent('我喜欢猫'))
  send({ id: 'sess_A' }, assistantEvent('好的，记住了'))
  send({ sessionId: 'sess_B' }, toolEvent('工具结果：检索到 3 条'))
  await Promise.resolve()

  assert.equal(rememberCalls.length, 3, '三路各写一次（user/assistant/tool）')
  assert.equal(rememberCalls[0]!.extra['session'], 'sess_A', 'user 路带 session')
  assert.equal(rememberCalls[1]!.extra['session'], 'sess_A', 'assistant 路带 session')
  assert.equal(rememberCalls[2]!.extra['session'], 'sess_B', 'sessionId 字段形态也应识别')
  // 归因与授权正交：session 不得挤掉既有 role 归属
  assert.equal(rememberCalls[0]!.extra['role'], 'user')
  assert.equal(rememberCalls[2]!.extra['role'], 'tool-output')
  // ②′（H2③）：user 路那次语义召回必须显式带会话槽，且与写入同一取值
  await assemble({ agent: { session: { id: 'sess_A' } } })
  assert.equal(readCalls.length, 2, '写入预热一次、当前会话 assemble 再发起一次语义召回')
  const knowledgeRead = readCalls[readCalls.length - 1]!
  assert.equal(knowledgeRead.extra['session'], undefined, '跨会话 knowledge 路径不携带 session 过滤')
  assert.equal(knowledgeRead.extra['k'], 4, '召回条数取 autoRecallLimit')
  assert.equal(knowledgeRead.extra['layer'], 'knowledge', '跨会话路径只查询明确共享的 knowledge 层')
})

test('② 宿主未给出会话标识：不编造宿主 id → 显式 unassigned（不落进程随机 sess_*）', async () => {
  const { graph, rememberCalls, readCalls, timelineCalls } = makeGraph()
  const { send, assemble } = makeHarness(graph)

  send({}, userEvent('没有会话标识的消息'))
  await Promise.resolve()
  assert.equal(rememberCalls.length, 1)
  // H2③（2026-09-30）：此处由「不塞 session 键」改为「显式 unassigned」——
  // 不塞键会让 md_cg 的 Principal 生成进程级随机 sess_* 兜底桶（所有无标识会话
  // 共用、不可辨认）；unassigned 是显式常量，跨进程一致且可审计。
  assert.equal(rememberCalls[0]!.extra['session'], 'unassigned',
    '无标识 → 显式 unassigned（不编造宿主会话 id）')
  assert.equal(readCalls[0]!.extra['session'], 'unassigned',
    '语义召回同样显式带 unassigned（H2③：不因无标识而变成全库召回）')

  await assemble(undefined)
  assert.equal(timelineCalls.length, 0, '自动召回无标识 → fail-closed，不访问未过滤时间线')
})

test('③ 自动召回按会话隔离：只读 ctx 上标明的本会话', async () => {
  const { graph, timelineCalls } = makeGraph()
  const { assemble } = makeHarness(graph)

  await assemble({ agent: { session: { id: 'sess_A' } } })
  assert.deepEqual(timelineCalls[0]!.extra, { session: 'sess_A' })

  // 字段变体 + 两侧空白应被归一掉
  await assemble({ agent: { session: { sessionId: '  sess_B  ' } } })
  assert.deepEqual(timelineCalls[1]!.extra, { session: 'sess_B' })
})

test('④ 每步只用当前 assemble ctx 身份：缺失时不回落到最近会话', async () => {
  const { graph, timelineCalls } = makeGraph()
  const { send, assemble } = makeHarness(graph)

  // 先让宿主报一次会话（任意事件类型都会刷新 lastSession）
  send({ id: 'sess_S' }, { type: 'session/start', data: {} })

  await assemble(undefined)
  await assemble(undefined)
  assert.equal(timelineCalls.length, 0, 'ctx 缺省不得复用 session/event 的旧身份')

  await assemble({ agent: { session: { id: 'sess_T' } } })
  assert.deepEqual(timelineCalls[0]!.extra, { session: 'sess_T' }, 'ctx 上明确给出的身份生效')
})

test('⑤ 同会话重复召回提示未变，新会话仍收到全文', async () => {
  const { graph } = makeGraph()
  const { assemble } = makeHarness(graph)

  const first = await assemble({ agent: { session: { id: 'sess_A' } } })
  const second = await assemble({ agent: { session: { id: 'sess_A' } } })
  const third = await assemble({ agent: { session: { id: 'sess_A' } } })
  const other = await assemble({ agent: { session: { id: 'sess_B' } } })

  assert.equal(first.contexts.length, 1, '应注入召回块')
  assert.equal(second.contexts.length, 1, '第二步仍须注入（不许跳过 push）')
  assert.ok(first.contexts[0]!.text.includes('会话记忆预览'))
  assert.ok(second.contexts[0]!.text.includes('与上一轮相同'))
  assert.ok(!second.contexts[0]!.text.includes('会话记忆预览'))
  assert.equal(second.contexts[0]!.text, third.contexts[0]!.text)
  assert.equal(other.contexts[0]!.text, first.contexts[0]!.text)
})

test('⑥ 开关尊重既有语义：关掉 autoRecall 则不注入召回块（#657 后仍有独立的提醒监听）', async () => {
  const { graph, timelineCalls } = makeGraph()
  const { assemble } = makeHarness(graph, { autoRecall: false })
  const a = await assemble({ agent: { session: { id: 'sess_x', header: {} } } })

  // #657：autoRecall=false 时**提醒消费面仍注册**（独立配置 memory.turnReminder），
  // 故判据从「零监听」改为行为面：不注入召回块、不发起 timeline 调用。
  assert.equal(a.contexts.some((c) => c.name === 'lingshu:auto-recall'), false,
    'autoRecall=false 不应注入召回块')
  assert.equal(timelineCalls.length, 0, 'autoRecall=false 不应发起 timeline 调用')
})
