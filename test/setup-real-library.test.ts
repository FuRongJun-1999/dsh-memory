import {test} from 'node:test'
import assert from 'node:assert/strict'
import {mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {execFileSync} from 'node:child_process'
import {MdcgClient} from '../src/lib/mdcg_client.ts'
import {SetupWorkflow} from '../src/lib/setup_workflow.ts'
import {SetupImport} from '../src/lib/setup_import.ts'

const python=process.env.MDCG_TEST_PYTHON||(process.platform==='win32'?'python':'python3')
test('真实 MCP 库：人格预览未入库，批准后写入并在 identity profile 读回；record 单元原约束保留', {timeout:45000},async()=>{
 const root=mkdtempSync(join(tmpdir(),'lingshu-real-import-'))
 let client:MdcgClient|undefined
 try{
   // 2026-12-10：插件侧人工批准不是 Python 可验证的复核凭据（issue #1121：MDCG_REVIEWERS
 // 只是能力声明）。本题只验证导入/批准/读回流程，故显式走 warn 档；enforce 下 self 层
 // 需真实 human proof（待 host-local ticket broker，见设计稿 A1）。
const isolated:any={...process.env,PYTHONUTF8:'1',PYTHONDONTWRITEBYTECODE:'1',MDCG_AUX_ROOT:join(root,'support'),MDCG_TOKEN_FILE:join(root,'tokens.json'),MDCG_STATE_ROOT:join(root,'state'),MDCG_TOKEN:'',MDCG_REVIEW_CHANNELS:'subagent',MDCG_WRITE_GATE:'warn'}
  const raw=execFileSync(python,['-X','utf8','-c',"import json;from md_cg.tokens import issue;print(json.dumps(issue('designer',actor='onboarding-test',clearance='private',ops_allow=['read','write','identity']),ensure_ascii=False))"],{env:isolated,encoding:'utf8',timeout:15000})
  const token=JSON.parse(raw).token
  assert.ok(token)
  client=new MdcgClient({python,root:join(root,'memory'),cwd:root,actor:'onboarding-test',clearance:'private',env:{...Object.fromEntries(Object.entries(isolated).filter(([k])=>k.startsWith('MDCG_')).map(([k,v])=>[k,String(v)])),MDCG_TOKEN:token},timeoutMs:15000})
  let workflow:SetupWorkflow
  client.bridge.installCallGate(execute=>{workflow=new SetupWorkflow(root,'scope',execute);return (name,args)=>workflow.intercept(name,args)})
  client.start();assert.equal(await client.waitReady(),true)
  await workflow!.configure({host:'dsh',source:'legacy',review:'manual'})
  const importer=new SetupImport(python,workflow!)
  const p:any=await importer.preview({format:'text',kind:'persona',subject:'self:whale',data:Buffer.from('我是小鲸鱼，喜欢蓝色笔记本。').toString('base64')},'host-ui')
  const before:any=await client.cg({op:'identity',action:'profile',subject_id:'self:whale'})
  assert.equal(before.anchors.length,0)
  await importer.submit({previewId:p.previewId,selection:[0],confirm:true},'host-ui')
  const queued=workflow!.list()[0]!
  const notYet:any=await client.cg({op:'identity',action:'profile',subject_id:'self:whale'})
  assert.equal(notYet.anchors.length,0)
  const done=await workflow!.decide(queued.id,'approve',true,'host-ui')
  assert.equal(done.status,'completed',JSON.stringify(done.result))
  const profile:any=await client.cg({op:'identity',action:'profile',subject_id:'self:whale'})
  assert.equal(profile.anchors.length,1);assert.equal(profile.anchors[0].content,'我是小鲸鱼，喜欢蓝色笔记本。\n')
  const attempted:any=await client.cg({op:'identity',action:'anchor',subject_id:'self:blocked',content:'record cannot change self'},'record')
  assert.equal(attempted.status,'pending_human')
  const item=workflow!.list().find(i=>i.id===attempted.pending_id)!
  assert.equal(item.args.as_unit,'record')
  const denied=await workflow!.decide(item.id,'approve',true,'host-ui')
  assert.equal(denied.status,'failed',JSON.stringify(denied))
 }finally{client?.dispose();await new Promise(resolve=>setTimeout(resolve,200));rmSync(root,{recursive:true,force:true})}
})
