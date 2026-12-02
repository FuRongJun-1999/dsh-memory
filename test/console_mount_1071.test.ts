/**
 * console_mount_1071.test.ts · #1071 守卫：控制台挂载门不得依赖宿主可能没有的服务
 *
 * 病灶（#1071）：#1024 用 ctx.inject(['connection','connection.authentication','webServer'])
 * 包住 installConsoleWeb。DSH 0.2.2-rc.x 的 client-connection 没有嵌套服务
 * connection.authentication ⇒ inject 永不触发 ⇒ /lingshu 路由从未注册（面板 404「未连接」）。
 * 反过来 0.2.3+ 的 admit() 经 Cordis 影子上下文读 connection.authentication，调用方
 * 不声明该 inject 就抛 `cannot get property ... without inject`（#1024 原始病灶）。
 *
 * 用 cordis 原生 Context + 两种形态的假宿主，钉住：
 *   A rc.x 型宿主（只有 connection，admit 就地校验）⇒ 路由注册，GET /lingshu → 200
 *   B 0.2.3 型宿主（connection.admit 委派 connection.authentication）⇒ 路由注册，200 且不抛
 *   C 对照：0.2.3 型宿主下若不经嵌套 inject 直接调 admit ⇒ 确实抛（证明 B 有意义）
 *   D 无 webServer 的宿主 ⇒ 不挂载、不抛
 *   E admit 拒绝 ⇒ 401（鉴权未被绕过）
 */
import { test } from 'node:test'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import assert from 'node:assert/strict'
import { Context, Service } from '@deepseek-ai/cordis'
import { mountConsoleWeb, mountRoleplayWeb } from '../src/lib/console_mount.js'

type Route = { kind: string; path: string; handler: (req: any, res: any) => Promise<void> }

class FakeWebServer extends Service {
  routes: Route[] = []
  constructor(ctx: Context) { super(ctx, 'webServer') }
  register(route: Route) { this.routes.push(route); return () => { this.routes = this.routes.filter(r => r !== route) } }
  tapIndex() { return () => {} }
}

/** rc.x 形态：admit 就地校验，没有 connection.authentication。 */
class LegacyConnection extends Service {
  allow = true
  constructor(ctx: Context) { super(ctx, 'connection') }
  admit() { return this.allow ? { peer: 'owner' } : { rejection: 401 } }
}

/** 0.2.3 形态：connection.authentication 为嵌套服务，admit 委派给它（与 client-connection 同构）。 */
class FakeAuthentication extends Service {
  constructor(ctx: Context) { super(ctx, 'connection.authentication') }
  authenticate() { return { peer: 'owner' } }
}
class ModernConnection extends Service {
  declare authentication: FakeAuthentication
  constructor(ctx: Context) {
    super(ctx, 'connection')
    this.authentication = (ctx as any)['connection.authentication']
  }
  admit(req: unknown) { return this.authentication.authenticate() }
}

function fakeRes() {
  const out = { status: 0, body: '' }
  return { out, setHeader() {}, writeHead(code: number) { out.status = code }, end(chunk?: unknown) { if (chunk) out.body += String(chunk) } }
}

async function get(web: FakeWebServer, path: string) {
  const route = web.routes.find(r => r.path === path || (r.kind === 'prefix' && path.startsWith(r.path + '/')))
  assert.ok(route, `路由 ${path} 未注册（#1071 病灶）`)
  const res = fakeRes()
  await route!.handler({ url: path, method: 'GET', headers: {} }, res)
  return res.out
}

const settle = () => new Promise(r => setTimeout(r, 20))

async function host(setup: (root: Context) => Promise<unknown>) {
  const root = new Context()
  let web: FakeWebServer | undefined
  await root.plugin({ name: 'web', apply: (ctx: Context) => { web = new FakeWebServer(ctx) } } as any)
  await setup(root)
  const disposers: Array<() => unknown> = []
  await root.plugin({ name: 'console', apply: (ctx: Context) => mountConsoleWeb(ctx, {}, disposers, null) } as any)
  await settle()
  return { root, web: web!, disposers }
}

test('A rc.x 型宿主（无 connection.authentication）⇒ 路由注册，GET /lingshu 200', async () => {
  const { web } = await host(async root => {
    await root.plugin({ name: 'conn', apply: (ctx: Context) => { new LegacyConnection(ctx) } } as any)
  })
  const r = await get(web, '/lingshu')
  assert.equal(r.status, 200, r.body)
})

test('B 0.2.3 型宿主（admit 委派 connection.authentication）⇒ 200 且不抛', async () => {
  const { web } = await host(async root => {
    await root.plugin({ name: 'conn', apply: (ctx: Context) => {
      new FakeAuthentication(ctx)
      ctx.inject(['connection.authentication'], (c: Context) => { new ModernConnection(c) })
    } } as any)
  })
  const r = await get(web, '/lingshu')
  assert.equal(r.status, 200, r.body)
})

test('C 对照：0.2.3 型宿主下未声明 inject 直接调 admit ⇒ 抛（#1024 原始病灶仍真实存在）', async () => {
  const root = new Context()
  await root.plugin({ name: 'conn', apply: (ctx: Context) => {
    new FakeAuthentication(ctx)
    ctx.inject(['connection.authentication'], (c: Context) => { new ModernConnection(c) })
  } } as any)
  await settle()
  let caller: Context | undefined
  await root.plugin({ name: 'naive', apply: (ctx: Context) => { caller = ctx } } as any)
  const conn = caller!.get('connection') as any
  assert.ok(conn, '连接服务应已就绪')
  assert.throws(() => conn.admit({}), /connection\.authentication/)
})

test('D 无 webServer 的宿主 ⇒ 不挂载、不抛', async () => {
  const root = new Context()
  const disposers: Array<() => unknown> = []
  await root.plugin({ name: 'console', apply: (ctx: Context) => mountConsoleWeb(ctx, {}, disposers, null) } as any)
  await settle()
  assert.equal(disposers.length, 0)
})

test('E admit 拒绝 ⇒ 401（鉴权未被绕过）', async () => {
  let conn: LegacyConnection | undefined
  const { web } = await host(async root => {
    await root.plugin({ name: 'conn', apply: (ctx: Context) => { conn = new LegacyConnection(ctx) } } as any)
  })
  conn!.allow = false
  const r = await get(web, '/plugins/lingshu/meta')
  assert.equal(r.status, 401, r.body)
})

for (const modern of [false, true]) {
  test('角色页兼容挂载和准入拒绝：' + (modern ? '现代宿主' : 'rc.x宿主'), async (t) => {
    const dir = mkdtempSync(join(tmpdir(), 'lingshu-role-mount-'))
    t.after(() => rmSync(dir, { recursive: true, force: true }))
    const root = new Context()
    let web: FakeWebServer | undefined
    await root.plugin({ name: 'role-web', apply: (ctx: Context) => { web = new FakeWebServer(ctx) } } as any)
    let allow = true
    class RoleAuth extends Service {
      constructor(ctx: Context) { super(ctx, 'connection.authentication') }
      authenticate() { return allow ? { peer: { principal: { kind: 'owner' } } } : { rejection: 401 } }
    }
    class RoleConnection extends Service {
      constructor(ctx: Context) { super(ctx, 'connection') }
      admit() {
        if (modern) return (this.ctx as any)['connection.authentication'].authenticate()
        return allow ? { peer: { principal: { kind: 'owner' } } } : { rejection: 401 }
      }
    }
    await root.plugin({ name: 'role-conn', apply: (ctx: Context) => {
      if (modern) {
        new RoleAuth(ctx)
        ctx.inject(['connection.authentication'], (inner: Context) => { new RoleConnection(inner) })
      } else new RoleConnection(ctx)
    } } as any)
    const cleanup: Array<() => unknown> = []
    await root.plugin({ name: 'role-mount', apply: (ctx: Context) => {
      mountRoleplayWeb(ctx, null, { dbPath: join(dir, "test.db") }, cleanup, null)
    } } as any)
    await settle()
    assert.equal((await get(web!, '/roleplay')).status, 200)
    allow = false
    assert.equal((await get(web!, '/roleplay/api/roles')).status, 401)
    for (const dispose of cleanup) dispose()
  })
}
