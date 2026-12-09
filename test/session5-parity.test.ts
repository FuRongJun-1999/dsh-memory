/**
 * 守卫 · 端侧会话五元组与 Python 真源**逐位一致**（可复算才是身份，不是标签）。
 * 对拍方式：把同一组输入分别喂 TS 与 python 的 make_session5，比较输出字符串。
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { makeSession5, isSession5, parseSession5, slugWorkspace, digestMessage } from '../src/lib/session5.ts'

const cases = [
  { harness: 'dsh', unit: 'maintainer', workspace: 'X:\\ws\\demo', epoch: 1791340000, msg: '灵枢的记忆该怎么分类？' },
  { harness: 'dsh', unit: 'agent', workspace: '/home/x/y', epoch: 1791340001, msg: 'hi' },
  { harness: 'zcode', unit: 'verifier', workspace: 'C-proj-app', epoch: 1791340002, msg: '第一条消息' },
  { harness: 'dsh', unit: 'agent', workspace: '/emoji', epoch: 1791340002, msg: '🐳'.repeat(1023) + '末尾截断' },
]

test('S1 端侧与 Python 真源逐位一致（跨端可复算）', () => {
  const py = [
    'import sys, json',
    'sys.path.insert(0, __import__("os").path.dirname(__import__("os").getcwd()))',
    'from md_cg.session5 import make_session5',
    'cases = json.loads(sys.argv[1])',
    'print(json.dumps([make_session5(c["harness"], c["unit"], c["workspace"], c["epoch"], c["msg"]) for c in cases], ensure_ascii=False))',
  ].join('\n')
  const out = execFileSync('python', ['-X', 'utf8', '-c', py, JSON.stringify(cases)], { encoding: 'utf8' })
  const want: string[] = JSON.parse(out)
  const got = cases.map((c) => makeSession5(c.harness, c.unit, c.workspace, c.epoch, c.msg))
  assert.deepEqual(got, want, '端侧与 Python 生成的会话标识不一致')
})

test('S2 形态可解析、非法形态返回 null（不猜）', () => {
  const s = makeSession5('dsh', 'maintainer', 'X:\\ws\\demo', 1791340000, 'x')
  assert.ok(isSession5(s))
  const p = parseSession5(s)
  assert.equal(p?.unit, 'maintainer')
  assert.equal(parseSession5('session-abc'), null)
  assert.equal(parseSession5('s5.dsh.agent'), null)
})

test('S3 工作区 slug 归一（两种写法同值）', () => {
  assert.equal(slugWorkspace('X:\\ws\\demo'), slugWorkspace('X-ws-demo'))
  assert.equal(slugWorkspace('/home/x/y'), 'home_x_y')
})

test('S4 首条消息摘要取前 12 位十六进制', () => {
  assert.equal(digestMessage('abc'), digestMessage('abc'))
  assert.match(digestMessage('abc'), /^[0-9a-f]{12}$/)
})

test('S5 实例默认关闭，不调解析器、不改已有宿主标识', async () => {
  const { SessionIdentityResolver } = await import('../src/lib/session_identity.js')
  const r = new SessionIdentityResolver(async () => { throw Error('must not call') }, {})
  assert.equal(await r.resolve({ id: 'session-existing' }), 'session-existing')
})

test('S6 开启但解析失败时不编造五元组，也不回退宿主ID写入', async () => {
  const { SessionIdentityResolver } = await import('../src/lib/session_identity.js')
  const r = new SessionIdentityResolver(async () => ({ session: null, reason: 'missing' }), { MDCG_SESSION5: '1' })
  assert.equal(await r.resolve({ id: 'session-existing' }), '')
})

test('S7 身份来自配置登记；前缀优先，未匹配回退，非法登记忽略', async () => {
  const { SessionIdentityResolver } = await import('../src/lib/session_identity.js')
  const units: string[] = []
  const r = new SessionIdentityResolver(async (input) => {
    units.push(input.unit)
    return { session: makeSession5('dsh', input.unit, '/fixture', 1700000000, input.id) }
  }, { MDCG_SESSION5: '1', MDCG_UNIT: 'designer', MDCG_SESSION5_UNITS: 'sess=agent;sess-long=maintainer;invalid' })
  await r.resolve({ id: 'sess-long-1' }); await r.resolve({ id: 'sess-2' }); await r.resolve({ id: 'other' })
  assert.deepEqual(units, ['maintainer', 'agent', 'designer'])
})
