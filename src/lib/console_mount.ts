// 功能名：mountConsoleWeb（灵枢控制台挂载门，issue #1071）
// 生效条件：宿主提供 webServer 时挂载；connection / connection.authentication 均为可选，
//   在**请求期**解析，不作为挂载门。
// 子功能：①webServer 门 → installConsoleWeb ②嵌套 inject connection.authentication，
//   就绪时用它的上下文读 connection ③按宿主形态选择读取 connection 的上下文
// 执行：apply 中调用一次；返回值无（生命周期跟随 ctx 的 fiber）
// 验证方式：test/console_mount_1071.test.ts（rc.5 型宿主 / 0.2.3 型宿主 / 无 Web 宿主）
// 不适用条件：不改变 console_web.mjs 的鉴权语义（admit 仍是唯一准入判据）
//
// 背景（#1071）：#1024 把挂载包进了 ctx.inject(['connection','connection.authentication','webServer'])。
// 但 DSH 0.2.2-rc.x 的 client-connection 没有嵌套服务 connection.authentication（admit 就地校验），
// 该 inject 永不触发 ⇒ /lingshu 与 /plugins/lingshu/* 路由从未注册（面板 404「未连接」）。
// 0.2.3+ 的 HostConnectionService.admit() 会经 Cordis 影子上下文读 connection.authentication，
// 调用方上下文必须声明该 inject，否则抛 `cannot get property "connection.authentication" without inject`
// （#1024 的原始病灶）。两种宿主都要支持，因此：
//   - 只用 webServer 做挂载门；
//   - 另起嵌套 inject(['connection.authentication'])，就绪时记下其上下文；
//   - 请求期：嵌套上下文在 ⇒ 用它读 connection（0.2.3+）；宿主根本没有该服务 ⇒ 用 webServer
//     上下文读（rc.x）；宿主有该服务但尚未就绪 ⇒ 返回 undefined，由 handler 回 503「尚未就绪」。
import { installRoleplayWeb } from './roleplay_web.js'
import type { Context } from '@deepseek-ai/cordis'
// @ts-ignore —— console_web.mjs 由 scripts/build_ui.py 从 ui/minimal/payload 铺出（JS，无类型声明）
import { installConsoleWeb } from './console_web.mjs'

type Disposer = () => unknown

type WebContext = { get(name: string, strict?: boolean): unknown; readonly logger: Context["logger"] }
type WebInstaller = (ctx: WebContext, config: unknown, disposers: Disposer[], mdcg: unknown) => void

export function connectionResolver(webCtx: Context, getAuthCtx: () => Context | undefined): () => unknown {
  return () => {
    const authCtx = getAuthCtx()
    if (authCtx) return authCtx.get('connection')
    // strict=false：只问「宿主是否注册过该服务」，不要求其 fiber 已就绪。
    if (webCtx.get('connection.authentication' as never, false) !== undefined) return undefined
    return webCtx.get('connection')
  }
}

export function mountRoleplayWeb(
  ctx: Context,
  capability: unknown,
  config: unknown,
  disposers: Disposer[],
  mdcg: unknown,
): void {
  mountConsoleWeb(ctx, config, disposers, mdcg, (routed, cfg, cleanup, graph) => {
    void installRoleplayWeb(routed, capability, cfg, cleanup, graph, { requireHostConnection: true })
  })
}

export function mountConsoleWeb(
  ctx: Context,
  config: unknown,
  disposers: Disposer[],
  mdcg: unknown,
  install: WebInstaller = installConsoleWeb,
): void {
  ctx.inject(['webServer'], (webCtx: Context) => {
    let authCtx: Context | undefined
    webCtx.inject(['connection.authentication'], (innerCtx: Context) => {
      authCtx = innerCtx
      innerCtx.effect(() => () => { if (authCtx === innerCtx) authCtx = undefined }, 'dsh-memory: console auth context')
    })
    // installConsoleWeb 只用到 ctx.get(...) 与 ctx.logger：给它一个窄门面，把 get('connection')
    // 改道到 resolver；其余读取（get('webServer') / get('connection', false) 探针）照旧走 webCtx。
    const resolve = connectionResolver(webCtx, () => authCtx)
    const routed = {
      get: (name: string, strict?: boolean) => (
        name === 'connection' && strict !== false ? resolve() : webCtx.get(name as never, strict)
      ),
      get logger() { return webCtx.logger },
    }
    install(routed, config, disposers, mdcg)
  })
}
