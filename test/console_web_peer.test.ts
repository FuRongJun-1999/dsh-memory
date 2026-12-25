/**
 * console_web_peer.test.ts · #1158 守卫：DSH 0.3 webServer 已预鉴权并传入 peer
 *
 * 病灶：DSH 0.3 的 webServer 在分发前完成路由鉴权，把 admission.peer 作为 handler
 * 第三参传入；createConsoleHandler 仍自行调用 connection.admit(req)，重复鉴权并继续
 * 依赖 connection.authentication 的 Cordis inject 解析。
 *
 * 修法：handler 接收第三参 peer；peer 存在时跳过 connectionOf() 与 connection.admit(req)。
 *
 * 钉住：
 *   A peer 存在 ⇒ 不访问 connection、不调 admit，静态页 200
 *   B peer 存在但插件看不到 connection ⇒ 仍 200（宿主已完成鉴权）
 *   C peer 缺失的旧宿主 ⇒ 仍走自鉴权，拒绝 401
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
// @ts-ignore —— console_web.mjs 是 build_ui 铺出的产物（JS，无类型声明）；本测试面向其运行时行为
import { createConsoleHandler } from '../lib/lib/console_web.mjs'

type FakeRes = { out: { status: number; body: string }; setHeader: (k: string, v: string) => void; writeHead: (c: number) => void; end: (c?: unknown) => void }

const ASSETS: Record<string, [string, string]> = {
  "/lingshu": ["<html>ok</html>", "text/html; charset=utf-8"],
}

function fakeRes(): FakeRes {
  const out = { status: 0, body: "" }
  return {
    out,
    setHeader() {},
    writeHead(code: number) { out.status = code },
    end(chunk?: unknown) { if (chunk) out.body += String(chunk) },
  }
}

const PEER = { principal: { tenant: "test", actor: "test", clearance: "private" } }

test("A peer 存在 ⇒ 不访问 connection、不调 admit，静态页 200", async () => {
  let touched = 0
  const h = (createConsoleHandler as any)({}, {}, ASSETS, () => {
    touched += 1
    return { admit: () => { touched += 1; return { peer: PEER } } }
  })
  const res = fakeRes()
  await h({ url: "/lingshu", method: "GET", headers: {} }, res, PEER)
  assert.equal(res.out.status, 200)
  assert.equal(res.out.body, "<html>ok</html>")
  assert.equal(touched, 0, "有 peer 时不得访问 connection 或重复 admit")
})

test("B peer 存在但插件看不到 connection ⇒ 仍 200（宿主已完成鉴权）", async () => {
  const h = (createConsoleHandler as any)({}, {}, ASSETS, () => undefined,
    () => ({ ready: false, any: false }))
  const res = fakeRes()
  await h({ url: "/lingshu", method: "GET", headers: {} }, res, PEER)
  assert.equal(res.out.status, 200, "host 已承认的请求不得因缺少 connection 被 503")
})

test("C peer 缺失的旧宿主 ⇒ 仍走自鉴权，拒绝 401", async () => {
  const h = (createConsoleHandler as any)({}, {}, ASSETS, () => ({ admit: () => ({ rejection: 401 }) }))
  const res = fakeRes()
  await h({ url: "/lingshu", method: "GET", headers: {} }, res)
  assert.equal(res.out.status, 401)
})
