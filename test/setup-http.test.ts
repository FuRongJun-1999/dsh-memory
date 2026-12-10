import {test} from 'node:test'
import assert from 'node:assert/strict'
import {Readable} from 'node:stream'
// @ts-ignore 由 build_ui 同步的接口源码
import {readFileSync} from 'node:fs'
import {createConsoleHandler} from '../ui/minimal/payload/src/lib/console_web.mjs'

function response(){const out={code:0,body:''};return {out,writeHead(code:number){out.code=code},end(body:string){out.body+=body}}}
async function request(h:any,path:string,body?:any,headers:any={}){
 const req:any=Readable.from(body===undefined?[]:[Buffer.from(JSON.stringify(body))]);req.url='/plugins/lingshu/'+path;req.method=body===undefined?'GET':'POST';req.headers={host:'localhost:3080',...headers}
 const res=response();await h(req,res);return {code:res.out.code,data:JSON.parse(res.out.body)}
}
test('A5 /meta 提供包版本，且与 package.json 一致（生产者—消费者不再断开）', async () => {
  const pkg = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8'))
  const h = createConsoleHandler({ isReady: () => false }, {}, {}, () => ({ admit: () => ({ ok: true }) }))
  const meta = await request(h, 'meta')
  assert.equal(typeof meta.data.version, 'string')
  assert.ok(meta.data.version.length > 0, '版本不得为空，否则界面占位不会被替换')
  assert.equal(meta.data.version, pkg.version, '版本必须来自 package.json，不得硬编码')
  // 界面侧确实消费这个字段（D4 的另一半：消费者存在 → 这里补生产者）
  const app = readFileSync(new URL('../ui/minimal/payload/web/app.js', import.meta.url), 'utf8')
  assert.match(app, /meta\.version/)
})
test('A6 来源矩阵：缺 Origin 的 configure/import 现状；decide 必须带 Origin（dsh-app 短路放行）', async () => {
  const importCalls: any[] = []
  const workflow = {
    snapshot: () => ({ choice: null }), page: () => ({ items: [], next: null, total: 0 }),
    configure: () => ({ choice: 'configured' }), decide: () => ({ status: 'completed' }),
  }
  const setupImport = {
    preview: async (b: any, actor: string) => { importCalls.push(['preview', b, actor]); return { ok: true, items: [] } },
    submit: async (b: any, actor: string) => { importCalls.push(['submit', b, actor]); return { ok: true, queued: 1 } },
  }
  const h = createConsoleHandler({ isReady: () => false }, { setupWorkflow: workflow, setupImport } as any,
    {}, () => ({ admit: () => ({ ok: true }) }))
  const meta = await request(h, 'meta')
  const csrf = meta.data.csrf
  const json = { 'content-type': 'application/json', 'x-lingshu-csrf': csrf }
  const body = { choice: { host: 'dsh', source: 'markdown', review: 'manual' }, confirm: true }

  // ① 有效 CSRF + 缺 Origin：configure 放行（现状），但确认仍强制
  assert.equal((await request(h, 'setup/configure', { ...body, confirm: false }, json)).code, 409)
  assert.equal((await request(h, 'setup/configure', body, json)).code, 200)
  // ② 有效 CSRF + 缺 Origin：import 只入队（不走 execute）
  assert.equal((await request(h, 'setup/import', { format: 'text', text: 'x' }, json)).code, 200)
  assert.equal(importCalls.at(-1)[0], 'submit')
  // ③ 有效 CSRF + 缺 Origin：decide 一律拒绝，且理由指向 Origin
  const denied = await request(h, 'setup/decide', { id: 'a', decision: 'approve', ack: true }, json)
  assert.equal(denied.code, 403)
  assert.match(String(denied.data.error), /Origin/)
  // ④ dsh-app://app：handler 层**短路放行**（configure 与 decide 都是 200）。
  //    实测差异（2026-12）：原以为 decision 面上还有「必须 http(s) 同源」这条
  //    更严判据，实际 `originOk = !origin || origin === 'dsh-app://app'` 先短路，
  //    `url.origin === origin && http(s)` 那段只在非 originOk 分支才生效。
  //    即 handler 的决定面同源门比注释描述的宽：余下防线是宿主 connection.admit
  //    （当前 DSH 0.2.2-rc.5 的 Host/Origin fence 只接受 http(s)，故实际部署里
  //    dsh-app scheme 会在 admission 被挡）。此处如实钉住现状，供将来收紧时红灯。
  assert.equal((await request(h, 'setup/configure', body, { ...json, origin: 'dsh-app://app' })).code, 200)
  assert.equal((await request(h, 'setup/decide', { id: 'a', decision: 'approve', ack: true },
    { ...json, origin: 'dsh-app://app' })).code, 200)
  // ⑤ 同 host 的 http(s) 同源：decide 放行
  const ok = await request(h, 'setup/decide', { id: 'a', decision: 'approve', ack: true },
    { ...json, origin: 'https://localhost:3080' })
  assert.equal(ok.code, 200)
  // ⑥ 跨站标记与伪造来源同样拒绝
  assert.equal((await request(h, 'setup/configure', body,
    { ...json, origin: 'https://localhost:3080', 'sec-fetch-site': 'cross-site' })).code, 403)
  assert.equal((await request(h, 'setup/import', { format: 'text', text: 'x' },
    { ...json, origin: 'https://evil.invalid' })).code, 403)
})
test('配置和审批接口遵守 admission、同源、CSRF、确认；不接受前端自报 actor',async()=>{
 let admission:any={ok:true},written:any[]=[]
 const workflow={snapshot:()=>({choice:null}),page:()=>({items:[],next:null,total:0}),configure:(v:any)=>{written.push(v);return {choice:v}},decide:(...a:any[])=>{written.push(a);return {status:'completed'}}}
 const h=createConsoleHandler({isReady:()=>false},{setupWorkflow:workflow},{},()=>({admit:()=>admission}))
 const meta=await request(h,'meta');const csrf=meta.data.csrf
 const body={choice:{host:'dsh',source:'markdown',review:'manual'},confirm:true}
 admission={rejection:401};assert.equal((await request(h,'setup/pending')).code,401);admission={ok:true}
 assert.equal((await request(h,'setup/configure',body,{'content-type':'application/json'})).code,403)
 const headers={'content-type':'application/json','x-lingshu-csrf':csrf,origin:'http://localhost:3080'}
 assert.equal((await request(h,'setup/configure',body,{...headers,origin:'https://evil.invalid'})).code,403)
 assert.equal((await request(h,'setup/configure',{...body,confirm:false},headers)).code,409)
 assert.equal(written.length,0)
 assert.equal((await request(h,'setup/configure',body,headers)).code,200)
 assert.deepEqual(written[0],body.choice)
 const decision={id:'abc',decision:'approve',ack:true,actor:'client-claim'}
 const {'origin':_origin,...missingOrigin}=headers
 for(const origin of [undefined,'','null','http://different.invalid']) {
   assert.equal((await request(h,'setup/decide',decision,{...missingOrigin,origin})).code,403)
 }
 assert.equal((await request(h,'setup/decide',{...decision,decision:'reject'},missingOrigin)).code,403)
 assert.equal((await request(h,'setup/decide',decision,{...headers,'sec-fetch-site':'cross-site'})).code,403)
 assert.equal(written.length,1)
 assert.equal((await request(h,'setup/decide',decision,headers)).code,200)
 assert.equal(written[1][3],'authenticated-host-session')
 assert.equal((await request(h,'setup/preview',{format:'text'},headers)).code,503)
})
