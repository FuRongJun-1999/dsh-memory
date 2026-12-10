import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { execFileSync } from 'node:child_process'
import { SESSION_STATE_MAX, SESSION_STATE_TTL_MS, SessionIdentityResolver, pythonSessionLoader } from '../src/lib/session_identity.js'
import { makeSession5 } from '../src/lib/session5.js'
import { installMemoryHooks } from '../src/hooks.js'
import { registerLingshuTools } from '../src/tools.js'

const id = 'session-11111111-1111-4111-8111-111111111111'
const header = { type: 'session', id, createdAt: 1700000000123, cwd: '/fixture/project' }
const user = (seq: number, text: string, source = { kind: 'user' }) => ({
  seq, type: 'user/message', data: { source, content: [{ type: 'text', text }] },
})
const first = '  原始首句🐳'.repeat(180)
const expected = makeSession5('dsh', 'agent', header.cwd, 1700000000, first)
const env = { MDCG_SESSION5: '1' }

function withRoot(t: test.TestContext) {
  const root = mkdtempSync(join(tmpdir(), 's5-fixture-'))
  t.after(() => rmSync(root, { recursive: true, force: true }))
  return root
}

test('I1 首句尚未落盘，创建时间和工作区取持久化头；不读当前时钟、cwd或UUID摘要', async (t) => {
  const root = withRoot(t)
  const resolver = new SessionIdentityResolver(pythonSessionLoader('python', { MDCG_DSH_SESSIONS_ROOT: root }), env)
  const host = { id, header }
  resolver.observe(host, user(0, '<system-reminder>injected</system-reminder>'))
  resolver.observe(host, user(1, 'relay', { kind: 'plugin' }))
  resolver.observe(host, user(2, first))
  assert.equal(await resolver.resolve(host), expected)
  assert.equal(await resolver.resolve({ id }), expected)
})

test('I2 真 Python 多帧会话文件重建；清缓存/重载后身份与A2解析器一致', async (t) => {
  const root = withRoot(t)
  const records = [header, user(0, '<system-reminder>x'), user(1, first), user(2, 'later')]
  execFileSync('python', ['-X', 'utf8', '-c',
    'import json,sys,pathlib,zstandard; root=pathlib.Path(sys.argv[1]); rows=json.loads(sys.stdin.read()); p=root/"arbitrary-workspace"/rows[0]["id"]/"session.v4.jsonl.zstd"; p.parent.mkdir(parents=True); p.write_bytes(b"".join(zstandard.ZstdCompressor().compress((json.dumps(r,ensure_ascii=False)+"\\n").encode("utf-8")) for r in rows))', root],
    { input: JSON.stringify(records), encoding: 'utf8' })
  const create = () => new SessionIdentityResolver(pythonSessionLoader('python', { MDCG_DSH_SESSIONS_ROOT: root }), env)
  assert.equal(await create().resolve({ id }), expected)
  assert.equal(await create().resolve({ id, header }), expected)
  const a2 = execFileSync('python', ['-X', 'utf8', '-c',
    'from md_cg.session5 import session5_resolve; import sys; print(session5_resolve(sys.argv[1],sessions_root=sys.argv[2]))', id, root], { encoding: 'utf8' }).trim()
  assert.equal(a2, expected)
})

test('I3 缺起点事件/缺头时失败可重试，退避不永久阻断后来首句', async (t) => {
  const root = withRoot(t)
  const messages: string[] = []
  const resolver = new SessionIdentityResolver(pythonSessionLoader('python', { MDCG_DSH_SESSIONS_ROOT: root }), env, (m) => messages.push(m))
  const host = { id, header }
  resolver.observe(host, user(4, '后来消息'))
  assert.equal(await resolver.resolve(host), '')
  assert.equal(await resolver.resolve(host), '')
  assert.equal(messages.length, 1)
  resolver.observe(host, user(0, first))
  assert.equal(await resolver.resolve(host), expected)
  const missing = new SessionIdentityResolver(pythonSessionLoader('python', { MDCG_DSH_SESSIONS_ROOT: root }), env)
  missing.observe({ id }, user(0, first))
  assert.equal(await missing.resolve({ id }), '')
  assert.equal(await missing.resolve(host), expected)
})

test('I4 默认关闭、合法s5透传；失败短时退避，並发去重且会话隔离', async () => {
  let count = 0
  const resolver = new SessionIdentityResolver(async (input) => {
    count++; await new Promise((r) => setImmediate(r))
    return { session: makeSession5('dsh', input.unit, header.cwd, 1700000000, input.id) }
  }, { ...env, MDCG_SESSION5_UNITS: 'session-=agent;session-111=maintainer;bad' })
  const [a, b, c] = await Promise.all([resolver.resolve({ id }), resolver.resolve({ id }), resolver.resolve({ id: id.replaceAll('1', '2') })])
  assert.equal(a, b); assert.notEqual(a, c); assert.equal(count, 2); assert.match(a, /^s5.dsh.maintainer/)
  assert.equal(await resolver.resolve({ id: expected }), expected)
  const off = new SessionIdentityResolver(async () => { throw Error('must not call') }, {})
  assert.equal(await off.resolve({ id }), id)
})

function hooks(identity: SessionIdentityResolver, now?: () => number, auditPath?: string) {
  const handlers = new Map<string, Function[]>()
  const writes: string[] = [], reads: string[] = [], recent: string[] = [], queries: string[] = [], warnings: string[] = []
  const graph = { isReady: () => true, remember: async (_: unknown, extra: any) => { writes.push(extra.session) },
    read: async (query: string) => { queries.push(query); return null }, recentAdd: async (_: unknown, __: unknown, meta: any) => { recent.push(meta.session) },
    sessionRecall: async (sid: string) => { reads.push(sid); return { recent: [], nodes: [] } },
    timeline: async () => ({ items: [] }), get: async () => null }
  const ctx = { logger: { info() {}, warn(message: string) { warnings.push(message) } }, on(name: string, fn: Function) {
    handlers.set(name, [...handlers.get(name) || [], fn])
  } }
  installMemoryHooks(ctx as never, graph as never, { userMessage: true, assistantMessage: false, toolResult: false,
    autoRecall: true, importance: .6, desensitize: false, turnReminder: false,
    auditPath: auditPath ?? join(tmpdir(), 'session-identity-audit.json') }, identity, now ?? Date.now)
  return { writes, reads, recent, queries, warnings,
    send(session: unknown, event: unknown) { for (const fn of handlers.get('session/event') || []) fn(session, event) },
    dispose(session: unknown) { for (const fn of handlers.get('session/disposed') || []) fn(session) },
    async assemble(session: unknown) { const a = { contexts: [], variables: {} }; for (const fn of handlers.get('system-prompt/assemble') || []) await fn(a, { agent: { session } }, async () => a) },
  }
}

test('I4b dispose 清理缓存且旧 resolver 结果不能回填同 ID 新会话', async () => {
  let releaseOld!: (value: { session: string }) => void
  let releaseNew!: (value: { session: string }) => void
  const oldPending = new Promise<{ session: string }>((resolve) => { releaseOld = resolve })
  const newPending = new Promise<{ session: string }>((resolve) => { releaseNew = resolve })
  let calls = 0
  const resolver = new SessionIdentityResolver(async () => calls++ === 0 ? oldPending : newPending, env)
  const host = { id, header }
  resolver.observe(host, user(0, first))
  const old = resolver.resolve(host)
  resolver.dispose(host)
  releaseOld({ session: expected })
  assert.equal(await old, '')
  const fresh = resolver.resolve(host)
  await new Promise((resolve) => setImmediate(resolve))
  assert.equal(calls, 2)
  releaseNew({ session: expected })
  assert.equal(await fresh, expected)
  assert.equal(await resolver.resolve({ id: expected }), expected)
})

test('新身份先解析完成时，旧解析也不能回填同 ID 缓存', async () => {
  let settleOld!: (value: { session: string }) => void
  const oldResult = new Promise<{ session: string }>((resolve) => { settleOld = resolve })
  const replacement = makeSession5('dsh', 'agent', header.cwd, 1700000001, 'replacement')
  let calls = 0
  const resolver = new SessionIdentityResolver(async () => (++calls === 1 ? oldResult : { session: replacement }), env)
  const host = { id, header }
  const old = resolver.resolve(host)
  await new Promise((resolve) => setImmediate(resolve))
  resolver.dispose(host)
  assert.equal(await resolver.resolve(host), replacement)
  settleOld({ session: expected })
  assert.equal(await old, '')
  assert.equal(await resolver.resolve(host), replacement)
})

test('I5 真实hook自动写入、窗口与assemble使用同一解析身份，交错会话不串台', async (t) => {
  const root = withRoot(t)
  const resolver = new SessionIdentityResolver(pythonSessionLoader('python', { MDCG_DSH_SESSIONS_ROOT: root }), env)
  const h = hooks(resolver), host = { id, header }
  const other = { id: id.replaceAll('1', '2'), header: { ...header, id: id.replaceAll('1', '2') } }
  h.send(host, user(0, first)); h.send(other, user(0, '另一会话'))
  await h.assemble(host); await h.assemble(other)
  assert.deepEqual(h.writes.sort(), [expected, makeSession5('dsh', 'agent', header.cwd, 1700000000, '另一会话')].sort())
  assert.deepEqual(h.reads, [expected, makeSession5('dsh', 'agent', header.cwd, 1700000000, '另一会话')])
  assert.deepEqual(h.recent.sort(), h.writes)
})

test('I6 工具实际注册执行：按本次agent会话写入，读面/显式目标不改；无身份拒写', async () => {
  const definitions: any[] = [], calls: any[] = []
  const identity = new SessionIdentityResolver(async (input) => ({ session: input.id === id ? expected : null }), env)
  const bridge = { listTools: async () => [{ name: 'cg', description: 'fixture', inputSchema: { type: 'object', properties: {} } }],
    callTool: async (...args: any[]) => { calls.push(args); return { content: [], isError: false } } }
  const ctx = { tools: { register(definition: any) { definitions.push(definition); return () => {} } }, logger: { info() {} } }
  await registerLingshuTools(ctx as never, bridge as never, { selection: 'all', toolPrefix: '', legacyAliases: false, sessionIdentity: identity })
  const execute = definitions[0].execute, signal = new AbortController().signal
  await execute({ op: 'write' }, { signal, agent: { session: { id } } })
  assert.equal(calls[0][1].session, expected)
  await execute({ op: 'read' }, { signal, agent: { session: { id } } }); assert.equal(calls[1][1].session, undefined)
  await execute({ op: 'write', session: 'explicit-target' }, { signal }); assert.equal(calls[2][1].session, 'explicit-target')
  await assert.rejects(execute({ op: 'write' }, { signal, agent: { session: { id: 'unknown' } } }), /身份未就绪/)
  assert.equal(calls.length, 3)
})

test('I6b session/disposed 清理 hooks 归属状态且允许同 ID 新会话重新写入', async () => {
  let release!: (value: { session: string }) => void
  let calls = 0
  const pending = new Promise<{ session: string }>((resolve) => { release = resolve })
  const identity = new SessionIdentityResolver(async () => { calls++; return pending }, env)
  const h = hooks(identity), host = { id, header }
  h.send(host, user(0, first))
  h.dispose(host)
  // Reuse the host id before the old resolver promise settles. The old task
  // must not consume or delete the replacement session's deferred event.
  h.send(host, user(0, first))
  release({ session: expected })
  await new Promise((resolve) => setImmediate(resolve))
  assert.deepEqual(h.writes, [expected])
  assert.equal(calls, 1)
})

test('I6c dispose 清掉稳定身份键下的最近用户文本，旧查询不再复用', async () => {
  const identity = new SessionIdentityResolver(async () => ({ session: expected }), env)
  const h = hooks(identity), host = { id, header }
  h.send(host, user(0, first))
  await h.assemble(host)
  const beforeDispose = h.queries.length
  assert.ok(beforeDispose > 0)
  h.dispose(host)
  await h.assemble(host)
  assert.equal(h.queries.length, beforeDispose)
})

test('I7b 身份未就绪超过64条时只累计并节流告警，恢复摘要报告丢失数', async () => {
  let release!: (value: { session: string }) => void
  const pending = new Promise<{ session: string }>((resolve) => { release = resolve })
  const identity = new SessionIdentityResolver(async () => pending, env)
  const h = hooks(identity), host = { id, header }
  for (let i = 0; i < 130; i++) h.send(host, user(i, 'event-' + i))
  const overflowWarnings = h.warnings.filter((x: string) => x.includes('累计') && x.includes('未自动写入'))
  assert.equal(overflowWarnings.length, 2)
  release({ session: expected })
  await new Promise((resolve) => setImmediate(resolve))
  assert.ok(h.warnings.some((x: string) => x.includes('此前有 66 条事件')))
  assert.equal(h.writes.length, 64)
})

test('待写队列已满时，后续事件仍可触发身份恢复', async () => {
  let now = 0
  let available = false
  const identity = new SessionIdentityResolver(async () => available
    ? { session: expected } : { session: null, reason: 'resolver_unavailable' }, env, undefined, () => now)
  const h = hooks(identity, () => now)
  const host = { id, header }
  for (let i = 0; i < 64; i++) h.send(host, user(i, 'queued-' + i))
  await new Promise((resolve) => setImmediate(resolve))
  assert.equal(h.writes.length, 0)
  now = 1000
  available = true
  h.send(host, user(64, 'recovery'))
  await new Promise((resolve) => setImmediate(resolve))
  assert.equal(h.writes.length, 64)
  h.send(host, user(65, 'after recovery'))
  await new Promise((resolve) => setImmediate(resolve))
  assert.equal(h.writes.length, 65)
})

test('关闭稳定身份解析时，宿主会话仍按空闲 TTL 回收', async () => {
  let now = 0
  const identity = new SessionIdentityResolver(async () => ({ session: null }), {})
  const h = hooks(identity, () => now)
  const host = { id, header }
  h.send(host, user(0, 'previous-session-text'))
  await h.assemble(host)
  assert.ok(h.queries.some((q) => q.includes('previous-session-text')))
  const oldQueries = () => h.queries.filter((q) => q.includes('previous-session-text')).length
  const queries = oldQueries()
  now = SESSION_STATE_TTL_MS + 1
  h.send({ id: 'unrelated-host' }, user(0, 'other'))
  await h.assemble(host)
  assert.equal(oldQueries(), queries)
})

test('I7 身份故障暂存事件，退避到期恢复后assemble补写一次；未就绪时不读全库', async () => {
  let available = false
  let now = 0
  const identity = new SessionIdentityResolver(async () => available ? { session: expected } : { session: null, reason: 'zstandard_missing' }, env, undefined, () => now)
  const h = hooks(identity), host = { id, header }
  h.send(host, user(0, first)); await h.assemble(host)
  assert.equal(h.writes.length, 0); assert.equal(h.reads.length, 0)
  available = true; now = 250; await h.assemble(host); await h.assemble(host)
  assert.deepEqual(h.writes, [expected]); assert.deepEqual(h.recent, [expected])
})

test('I9 失败期按指数退避抑制 loader，恢复后成功身份清除负缓存', async () => {
  let now = 0
  let available = false
  let calls = 0
  const identity = new SessionIdentityResolver(async () => {
    calls++
    return available ? { session: expected } : { session: null, reason: 'zstandard_missing' }
  }, env, undefined, () => now)
  const host = { id, header }
  identity.observe(host, user(0, first))
  assert.equal(await identity.resolve(host), '')
  assert.equal(await identity.resolve(host), '')
  assert.equal(calls, 1)
  now = 250
  assert.equal(await identity.resolve(host), '')
  assert.equal(calls, 2)
  available = true; now = 750
  assert.equal(await identity.resolve(host), expected)
  assert.equal(calls, 3)
  assert.equal(await identity.resolve(host), expected)
  assert.equal(calls, 3)
})

test('I15 同一宿主上下文重装 hooks 不叠加 handler（A13 热重载防护）', async () => {
  const handlers: Array<[string, Function]> = []
  const warnings: string[] = []
  const writes: string[] = []
  const ctx = {
    logger: { info() {}, warn(m: string) { warnings.push(m) } },
    on(name: string, fn: Function) {
      handlers.push([name, fn])
      return () => {
        const i = handlers.findIndex(([n, f]) => n === name && f === fn)
        if (i >= 0) handlers.splice(i, 1)
      }
    },
  }
  const graph = { isReady: () => true, remember: async () => { writes.push('w') }, read: async () => null,
    recentAdd: async () => {}, sessionRecall: async () => ({ recent: [], nodes: [] }), timeline: async () => ({ items: [] }), get: async () => null }
  const identity = () => new SessionIdentityResolver(async () =>
    ({ session: 's5.dsh.agent.fixture_project.1700000000.abcdef123456' }), env)
  const opts = { userMessage: true, assistantMessage: false, toolResult: false, autoRecall: false,
    importance: .6, desensitize: false, turnReminder: false, auditPath: join(tmpdir(), 'i15-audit.json') }
  const host = { id: 'session-i15-aaaaaaaa', header: { type: 'session', id: 'session-i15-aaaaaaaa', createdAt: 1700000000123, cwd: '/fixture/project' } }
  const ev = user(0, '只写一次')
  const fire = async () => {
    for (const [n, f] of handlers) if (n === 'session/event') (f as any)(host, ev)
    await new Promise((r) => setTimeout(r, 120))
  }
  const d1 = installMemoryHooks(ctx as never, graph as never, opts as never, identity())
  assert.equal(handlers.filter(([n]) => n === 'session/event').length, 1, '首次安装挂 1 个 handler')
  const d2 = installMemoryHooks(ctx as never, graph as never, opts as never, identity())
  assert.equal(handlers.filter(([n]) => n === 'session/event').length, 1,
    '重装后仍只有 1 个 handler（旧安装已被先卸载）')
  assert.ok(warnings.some((m: string) => m.includes('热重载') || m.includes('重复安装')),
    '重装须留下一条可读告警')
  await fire()
  assert.equal(writes.length, 1, '一条用户事件只能写一次（防护前实测为 2）')
  const disabled = installMemoryHooks(ctx as never, null, opts as never, identity())
  assert.equal(handlers.filter(([n]) => n === 'session/event').length, 0, '关闭认知图的重装也必须卸载旧钩子')
  await fire()
  assert.equal(writes.length, 1)
  disabled()
  d2()
  d1()
})
test('I14 被回收会话的待写事件按 role 记进审计账（A7 诊断面）', async () => {
  let now = 0
  const auditPath = join(mkdtempSync(join(tmpdir(), 'a7-audit-')), 'a7.json')
  const identity = new SessionIdentityResolver(async (input) => (
    input.id === 'session-drop-a' ? { session: null, reason: 'resolver_unavailable' }
      : { session: makeSession5('dsh', input.unit, '/fixture/project', 1700000000, input.id) }
  ), env)
  const h = hooks(identity, () => now, auditPath)
  const hostA = { id: 'session-drop-a', header: { type: 'session', id: 'session-drop-a', createdAt: 1700000000123, cwd: '/fixture/project' } }
  for (let i = 0; i < 3; i++) { h.send(hostA, user(i, 'drop-' + i)); await new Promise((r) => setImmediate(r)) }
  now = 30 * 60 * 1000 + 1
  const hostB = { id: 'session-drop-b', header: { type: 'session', id: 'session-drop-b', createdAt: 1700000000123, cwd: '/fixture/project' } }
  h.send(hostB, user(0, 'keep'))
  await new Promise((r) => setImmediate(r))
  const audit = JSON.parse(readFileSync(auditPath, 'utf8'))
  assert.equal(audit.counts.dropped.evicted, 3, '三条待写事件都必须记进 dropped 桶')
  const droppedEntries = audit.last.filter((e: any) => e.action === 'dropped')
  assert.equal(droppedEntries.length, 3, 'last 里应能看到三条 dropped 摘要')
  assert.ok(droppedEntries.every((e: any) => e.role === 'user'), '角色应如实记为 user')
  assert.ok(!JSON.stringify(droppedEntries).includes('drop-0'), '审计不得记录消息内容')
})
test('I13 回收后按稳定身份键的最近文本一并清除（assemble 不再复用旧查询）', async () => {
  let now = 0
  const identity = new SessionIdentityResolver(async (input) => ({
    session: makeSession5('dsh', input.unit, '/fixture/project', 1700000000, input.id),
  }), env)
  const h = hooks(identity, () => now)
  const hostA = { id: 'session-sid-a', header: { type: 'session', id: 'session-sid-a', createdAt: 1700000000123, cwd: '/fixture/project' } }
  const hostB = { id: 'session-sid-b', header: { type: 'session', id: 'session-sid-b', createdAt: 1700000000123, cwd: '/fixture/project' } }
  h.send(hostA, user(0, '甲的首句'))
  await h.assemble(hostA)
  // sessionRecall 只在「有本会话最近文本」时才发（hooks 用它做召回查询），
  // 比 read/timeline 更能判别 lastUserText[sid] 是否还在。
  // 判别点不是「这次 assemble 有没有发检索」（注入面本来每次都会读），
  // 而是「那次检索用的是什么文本」：只有 lastUserText[sid] 仍在，才会拿旧首句去查。
  const usedOldText = () => h.queries.filter((q: string) => q.includes('甲的首句')).length
  const beforeEvict = usedOldText()
  assert.ok(beforeEvict > 0, '首次 assemble 应拿本会话最近文本查询一次')
  now = 30 * 60 * 1000 + 1
  h.send(hostB, user(0, '乙的首句'))
  await new Promise((r) => setImmediate(r))
  assert.ok(h.warnings.some((m: string) => m.includes('已回收')), '应发生回收')
  await h.assemble(hostA)
  assert.equal(usedOldText(), beforeEvict, '回收后不得再拿旧最近文本发起检索')
})

test('I12 空闲超 TTL 的会话被回收并如实报告丢弃的待写事件', async () => {
  let now = 0
  const identity = new SessionIdentityResolver(async () => ({ session: null, reason: 'resolver_unavailable' }), env)
  const h = hooks(identity, () => now)
  const hostA = { id: 'session-ttl-a', header: { type: 'session', id: 'session-ttl-a', createdAt: 1700000000123, cwd: '/fixture/project' } }
  for (let i = 0; i < 3; i++) { h.send(hostA, user(i, 'ttl-' + i)); await new Promise((r) => setImmediate(r)) }
  now = 30 * 60 * 1000 + 1
  const hostB = { id: 'session-ttl-b', header: { type: 'session', id: 'session-ttl-b', createdAt: 1700000000123, cwd: '/fixture/project' } }
  h.send(hostB, user(0, 'other'))
  await new Promise((r) => setImmediate(r))
  const evict = h.warnings.filter((m: string) => m.includes('已回收'))
  assert.equal(evict.length, 1, '应有一次回收提示')
  assert.match(evict[0], /丢弃 3 条未写入事件/, '丢弃条数必须如实可见')
})

test('I11 宿主会话超上限时回收空闲会话本地状态，该会话可重建', async () => {
  const identity = new SessionIdentityResolver(async (input) => ({
    session: makeSession5('dsh', input.unit, '/fixture/project', 1700000000, input.id),
  }), env)
  const h = hooks(identity)
  const mk = (i: number) => {
    const sid = 'session-cap-' + i
    return { id: sid, header: { type: 'session', id: sid, createdAt: 1700000000123, cwd: '/fixture/project' } }
  }
  for (let i = 0; i < 300; i++) {
    const host = mk(i)
    h.send(host, user(0, 'cap-' + i))
    await h.assemble(host)
  }
  assert.equal(h.writes.length, 300)
  assert.ok(h.warnings.some((m: string) => m.includes('已回收')),
    '应有一次上限回收提示')
  const reused = mk(0)
  h.send(reused, user(0, 'cap-again'))
  await h.assemble(reused)
  assert.equal(h.writes.length, 301)
})

test('I10 resolver 状态上限淘汰最旧非 inflight 会话', async () => {
  let now = 0
  let calls = 0
  const resolver = new SessionIdentityResolver(async (input) => {
    calls++
    return { session: makeSession5('dsh', input.unit, '/fixture/project', 1700000000, input.id) }
  }, env, undefined, () => now)
  const ids = Array.from({ length: SESSION_STATE_MAX + 1 }, (_, i) => 'session-cap-' + i)
  for (const sid of ids) {
    now++
    assert.match(await resolver.resolve({ id: sid }), /^s5\.dsh\.agent\./)
  }
  assert.equal(calls, SESSION_STATE_MAX + 1)
  now++
  assert.match(await resolver.resolve({ id: ids[0] }), /^s5\.dsh\.agent\./)
  assert.equal(calls, SESSION_STATE_MAX + 2)
})

test('I10 resolver TTL 到期后重新解析并释放旧状态', async () => {
  let now = 0
  let calls = 0
  const resolver = new SessionIdentityResolver(async (input) => {
    calls++
    return { session: makeSession5('dsh', input.unit, '/fixture/project', 1700000000, input.id) }
  }, env, undefined, () => now)
  const host = { id: 'session-ttl', header }
  assert.match(await resolver.resolve(host), /^s5\.dsh\.agent\./)
  assert.equal(calls, 1)
  now = SESSION_STATE_TTL_MS
  assert.match(await resolver.resolve(host), /^s5\.dsh\.agent\./)
  assert.equal(calls, 2)
})

test('I8 Python解析器拒绝冲突/损坏/缺依赖；人工首句不能被插件消息或relay替代', () => {
  const out = execFileSync('python', ['-X', 'utf8', '-c', [
    'import json,sys,tempfile,pathlib,os',
    'from unittest.mock import patch',
    'from md_cg.session_identity import resolve_identity',
    'from md_cg.session5 import first_user_text',
    'a=json.loads(sys.stdin.read()); root=tempfile.TemporaryDirectory(); os.environ["MDCG_DSH_SESSIONS_ROOT"]=root.name',
    'base={"id":a["id"],"header":a["header"],"events":[a["user"]]}',
    'good=resolve_identity(base); assert good["session"]',
    'assert first_user_text({**a["user"],"data":{"source":{"kind":"plugin"},"content":"wrong"}}) is None',
    'assert first_user_text({**a["user"],"data":{"source":{"kind":"user","form":"relay"},"content":"wrong"}}) is None',
    'assert resolve_identity({**base,"events":[{**a["user"],"seq":2}]})["reason"]=="event_prefix_missing"',
    'assert resolve_identity({**base,"header":{**a["header"],"createdAt":0}})["reason"]=="header_incomplete"',
    'assert resolve_identity({**base,"header":{**a["header"],"id":"wrong"}})["reason"]=="header_id_mismatch"',
    'p=pathlib.Path(root.name)/"ws"/a["id"]/"session.v4.jsonl.zstd";p.parent.mkdir(parents=True);p.write_bytes(b"bad")',
    'with patch.dict(sys.modules,{"zstandard":None}): assert resolve_identity(base)["reason"]=="zstandard_missing"',
    'assert resolve_identity(base)["reason"].startswith("session_read_failed")',
    'import zstandard; p.write_bytes(zstandard.ZstdCompressor().compress((json.dumps({**a["header"],"cwd":"/other"})+chr(10)).encode()))',
    'assert resolve_identity(base)["reason"]=="header_conflict"',
    'print("8 failure/filter assertions passed")',
  ].join('\n')], { input: JSON.stringify({ id, header, user: user(0, first) }), encoding: 'utf8' })
  assert.match(out, /assertions passed/)
})
