import {test} from 'node:test'
import assert from 'node:assert/strict'
import {Readable} from 'node:stream'
// @ts-ignore 由 build_ui 同步的接口源码
import {createConsoleHandler} from '../ui/minimal/payload/src/lib/console_web.mjs'

function response(){const out={code:0,body:''};return {out,writeHead(code:number){out.code=code},end(body:string){out.body+=body}}}
async function request(h:any,path:string,body?:any,headers:any={}){
 const req:any=Readable.from(body===undefined?[]:[Buffer.from(JSON.stringify(body))]);req.url='/plugins/lingshu/'+path;req.method=body===undefined?'GET':'POST';req.headers={host:'localhost:3080',...headers}
 const res=response();await h(req,res);return {code:res.out.code,data:JSON.parse(res.out.body)}
}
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
