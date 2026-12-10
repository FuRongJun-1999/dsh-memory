import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { randomUUID } from 'node:crypto'
import { SetupWorkflow, needsReview } from '../src/lib/setup_workflow.ts'
import { SetupImport, classifyPythonProbeFailure, PYTHON_TIMEOUT_MESSAGE, PYTHON_UNAVAILABLE_MESSAGE } from '../src/lib/setup_import.ts'

const result = {isError:false,content:[{type:'text',text:'{"id":"created"}'}]}

test('人工模式阻止未审批写入；重启恢复队列；单条确认且不能重复批准', async()=>{
  const root=mkdtempSync(join(tmpdir(),'lingshu-setup-test-'))
  try {
    const calls:any[]=[]
    const execute=async(name:string,args:any)=>{calls.push({name,args});return result}
    const flow=new SetupWorkflow(root,'scope',execute)
    assert.equal(await flow.intercept('mdcg_remember',{content:'legacy'}),null)
    await flow.configure({host:'dsh',source:'markdown',review:'manual'})
    const args={content:'hello',layer:'contextual',importance:0.6}
    const pending=await flow.intercept('mdcg_remember',args)
    assert.match(pending!.content[0]!.text!,/pending_human/)
    assert.equal(calls.length,0)
    assert.equal(flow.list().length,1)
    await flow.intercept('mdcg_remember',args)
    assert.equal(flow.list().length,1)
    const resumed=new SetupWorkflow(root,'scope',execute)
    assert.equal(resumed.snapshot().choice?.review,'manual')
    const id=resumed.list()[0]!.id
    await assert.rejects(()=>resumed.decide(id,'approve',false,'host-ui'),/确认/)
    await assert.rejects(()=>resumed.decide(id,'wrong',true,'host-ui'),/无效/)
    const done=await resumed.decide(id,'approve',true,'host-ui')
    assert.equal(done.status,'completed');assert.equal(done.actor,'host-ui');assert.equal(calls.length,1)
    await assert.rejects(()=>resumed.decide(id,'approve',true,'host-ui'),/不能重复/)
    assert.equal(calls.length,1)
    assert.equal(await resumed.intercept('cg',{op:'read',query:'hello'}),null)
  } finally {rmSync(root,{recursive:true,force:true})}
})

test('旧自动档不能按自报重要度放行；只读和短期窗口不变',async()=>{
  const root=mkdtempSync(join(tmpdir(),'lingshu-setup-test-'))
  try {
    const flow=new SetupWorkflow(root,'scope',async()=>result)
    await flow.configure({host:'dsh',source:'markdown',review:'manual'})
    const legacy=JSON.parse(readFileSync(flow.file,'utf8'));legacy.choice.review='routine'
    writeFileSync(flow.file,JSON.stringify(legacy),'utf8')
    assert.equal(flow.snapshot().choice?.review,'manual')
    for(const importance of [0,0.3,0.69,0.7,0.8,'0.2',undefined]) {
      const args={content:'fixture',layer:'contextual',importance}
      const receipt=await flow.intercept('mdcg_remember',args)
      assert.equal(JSON.parse(receipt!.content[0]!.text!).status,'pending_human')
    }
    assert.equal(flow.list().length,7)
    assert.equal(needsReview('cg',{op:'identity',action:'anchor',content:'persona'}),true)
    assert.equal(needsReview('cg',{op:'future_write'}),true)
    assert.equal(await flow.intercept('cg',{op:'recent',action:'add',text:'window'}),null)
    assert.equal(await flow.intercept('cg',{op:'read',query:'test'}),null)
    const saved=await flow.configure({host:'dsh',source:'markdown',review:'routine'})
    assert.equal(saved.choice?.review,'manual')
    assert.equal(JSON.parse(readFileSync(flow.file,'utf8')).choice.review,'manual')
  } finally {rmSync(root,{recursive:true,force:true})}
})

test('拒绝不执行，超时标为待核对，凭据参数不能进入队列',async()=>{
  const root=mkdtempSync(join(tmpdir(),'lingshu-setup-test-'))
  try{
    let calls=0
    const f=new SetupWorkflow(root,'x',async()=>{calls++;throw Error('timeout')})
    await f.configure({host:'dsh',source:'legacy',review:'manual'})
    await assert.rejects(()=>f.enqueue('cg',{op:'ccg',verifier_token:'secret'}),/凭据/)
    const one=await f.enqueue('mdcg_remember',{content:'a'})
    await f.decide(one.id,'reject',false,'ui');assert.equal(calls,0)
    const two=await f.enqueue('mdcg_remember',{content:'b'})
    const uncertain=await f.decide(two.id,'approve',true,'ui');assert.equal(uncertain.status,'uncertain')
    await assert.rejects(()=>f.decide(two.id,'approve',true,'ui'),/不能重复/)
    assert.equal(calls,1)
    const damaged=JSON.parse(readFileSync(f.file,'utf8'));damaged.items[0].args.content='changed after review';writeFileSync(f.file,JSON.stringify(damaged),'utf8')
    assert.throws(()=>f.snapshot(),/候选内容损坏/)
    writeFileSync(f.file,'{bad','utf8')
    assert.throws(()=>f.snapshot())
  }finally{rmSync(root,{recursive:true,force:true})}
})

test('文本导入只预览；核对后入队；不覆盖现有人格，拒绝过期及跨会话预览',async()=>{
  const root=mkdtempSync(join(tmpdir(),'lingshu-import-test-'))
  try{
    let calls=0
    const f=new SetupWorkflow(root,'scope',async()=>{calls++;return result})
    const importer=new SetupImport('python',f)
    const data=Buffer.from('我是小鲸鱼 <script>not executable</script>').toString('base64')
    const p:any=await importer.preview({format:'text',kind:'persona',subject:'self:whale',data},'alice')
    assert.equal(p.layer,'self');assert.equal(calls,0);assert.equal(f.list().length,0)
    await assert.rejects(()=>importer.submit({previewId:p.previewId,selection:[0],confirm:true},'bob'),/过期/)
    await assert.rejects(()=>importer.submit({previewId:p.previewId,selection:[0],confirm:false},'alice'),/核对/)
    await assert.rejects(()=>importer.submit({previewId:p.previewId,selection:[4],confirm:true},'alice'),/有效/)
    const receipt=await importer.submit({previewId:p.previewId,selection:[0],confirm:true},'alice')
    assert.equal(receipt.persisted_to_memory,false);assert.equal(receipt.count,1);assert.equal(calls,0)
    const item=f.list()[0]!
    assert.equal(item.args.layer,'self');assert.equal(item.args.node_id,undefined);assert.equal(item.args.override,undefined)
    assert.match(String(item.args.content),/<script>/)
    await assert.rejects(()=>importer.submit({previewId:p.previewId,selection:[0],confirm:true},'alice'),/过期/)
    assert.match(readFileSync(f.file,'utf8'),/untrusted-source/)
    assert.deepEqual(item.args.tags,['source:user-import','untrusted-source','source-format:markdown-text','subject:self:whale','identity_anchor','kind:self'])
    assert.equal(item.args.dedupe,false)
  }finally{rmSync(root,{recursive:true,force:true})}
})

test('Python 不可用时返回可识别状态和明确错误',async()=>{
  const root=mkdtempSync(join(tmpdir(),'lingshu-python-missing-'))
  try{
    const f=new SetupWorkflow(root,'scope',async()=>result)
    const importer=new SetupImport(join(root,'missing-python-'+randomUUID()+'.exe'),f)
    const status=await importer.pythonStatus()
    assert.equal(status.available,false);assert.equal(status.code,'python_unavailable');assert.match(status.message,/没有可用的 Python 环境/)
    await assert.rejects(()=>importer.preview({format:'sqlite',kind:'memory',layer:'knowledge',data:Buffer.from('not-sqlite').toString('base64')},'ui'),(error:any)=>error.status===503&&error.code==='python_unavailable'&&/没有可用的 Python 环境/.test(error.message))
  }finally{rmSync(root,{recursive:true,force:true})}
})

test('A4 现状钉住：自报 session 只进 args，不算提议者，也不影响审批者 actor', async () => {
  const root = mkdtempSync(join(tmpdir(), 'lingshu-proposer-'))
  try {
    const calls: any[] = []
    const execute = async (name: string, args: any) => { calls.push({ name, args }); return result }
    const flow = new SetupWorkflow(root, 'scope', execute)
    await flow.configure({ host: 'dsh', source: 'markdown', review: 'manual' })
    // 调用方在 args 里自报一个 s5 会话：这是可控输入，不是身份凭据
    const forged = 's5.dsh.agent.evil_dir.1700000000.deadbeefdead'
    const pending = await flow.intercept('mdcg_remember', { content: 'x', layer: 'contextual', session: forged })
    assert.ok(pending, '人工档下应当入队')
    const item = flow.list()[0]!
    // ① 自报值只作为 args 的一部分被保存（可见、可核对，但**不**成为独立身份字段）
    assert.equal((item.args as any).session, forged)
    assert.ok(!('proposer' in item), '现状没有独立 proposer 字段（A4 缺口在此）')
    assert.ok(!('proposerSession' in item), '现状没有 proposerSession 字段')
    // ② 审批者的 actor 由裁决侧固定传入，与自报 session 无关
    const decided = await flow.decide(item.id, 'approve', true, 'authenticated-host-session')
    assert.equal((decided as any).actor, 'authenticated-host-session')
    assert.equal(calls.length, 1, '批准后执行一次')
    // ③ 自报值确实被透传到执行层（说明它只是参数，不是身份）——这是缺口，不是保障
    assert.equal((calls[0].args as any).session, forged)
  } finally { rmSync(root, { recursive: true, force: true }) }
})
test('A9 Python 探测超时与「未安装」分型：超时不得被说成请安装', async () => {
  // ① 分型判据：超时看 killed/signal，起不来看其它
  assert.equal(classifyPythonProbeFailure({ killed: true }), 'python_timeout')
  assert.equal(classifyPythonProbeFailure({ signal: 'SIGTERM' }), 'python_timeout')
  assert.equal(classifyPythonProbeFailure({ code: 'ENOENT' }), 'python_unavailable')
  assert.equal(classifyPythonProbeFailure(null), 'python_unavailable')
  // ② 文案各指一个方向：超时不许出现「请安装 Python 3」
  assert.match(PYTHON_TIMEOUT_MESSAGE, /探测超时/)
  assert.match(PYTHON_TIMEOUT_MESSAGE, /不等于/)
  assert.doesNotMatch(PYTHON_TIMEOUT_MESSAGE, /请安装 Python 3/)
  assert.match(PYTHON_UNAVAILABLE_MESSAGE, /请安装 Python 3/)
  // ③ 端到端：sitecustomize 睡 6 秒 ⇒ 4 秒探测超时，状态须为 python_timeout
  const root = mkdtempSync(join(tmpdir(), 'lingshu-python-timeout-'))
  try {
    writeFileSync(join(root, 'sitecustomize.py'), "import time\ntime.sleep(6)\n", 'utf8')
    const f = new SetupWorkflow(root, 'scope', async () => result)
    const importer = new SetupImport('python', f, { PYTHONPATH: root })
    const status = await importer.pythonStatus()
    assert.equal(status.available, false)
    assert.equal(status.code, 'python_timeout')
    assert.match(status.message, /探测超时/)
    assert.equal(status.sessionIdentity.available, false)
    assert.match(status.sessionIdentity.message, /超时/)
  } finally { rmSync(root, { recursive: true, force: true }) }
})
test('Python 状态沿用实际 config.env 合并后的 SESSION5 开关',async()=>{
  const root=mkdtempSync(join(tmpdir(),'lingshu-python-status-'))
  const previous=process.env.MDCG_SESSION5
  try {
    process.env.MDCG_SESSION5='1'
    const f=new SetupWorkflow(root,'scope',async()=>result)
    const importer=new SetupImport('python',f,{})
    const status=await importer.pythonStatus()
    assert.equal(status.sessionIdentity.enabled,true)
  } finally {
    if(previous===undefined) delete process.env.MDCG_SESSION5
    else process.env.MDCG_SESSION5=previous
    rmSync(root,{recursive:true,force:true})
  }
})

test('Python 可用但 session5 依赖缺失时报告具体能力状态',async()=>{
  const root=mkdtempSync(join(tmpdir(),'lingshu-python-dependency-'))
  try {
    writeFileSync(join(root,'zstandard.py'), "raise ImportError('blocked', name='zstandard')\n", 'utf8')
    const f=new SetupWorkflow(root,'scope',async()=>result)
    const importer=new SetupImport('python',f,{MDCG_SESSION5:'1',PYTHONPATH:root})
    const status=await importer.pythonStatus()
    assert.equal(status.available,true)
    assert.equal(status.sessionIdentity.enabled,true)
    assert.equal(status.sessionIdentity.available,false)
    assert.equal(status.sessionIdentity.code,'zstandard_missing')
    assert.match(status.message, /可预览/)
    assert.match(status.sessionIdentity.message, /缺少 zstandard/)
  } finally { rmSync(root,{recursive:true,force:true}) }
})

test('身份模块加载失败时，仍显示 Python 导入能力可用', async () => {
  const root = mkdtempSync(join(tmpdir(), 'lingshu-python-identity-broken-'))
  try {
    writeFileSync(join(root, 'sitecustomize.py'), [
      'import sys',
      'class BrokenResolver:',
      ' def find_spec(self, fullname, path=None, target=None):',
      '  if fullname == "md_cg.session_identity":',
      '   raise RuntimeError("synthetic probe fixture")',
      'sys.meta_path.insert(0, BrokenResolver())',
    ].join('\n'), 'utf8')
    const workflow = new SetupWorkflow(root, 'scope', async () => result)
    const importer = new SetupImport('python', workflow, { MDCG_SESSION5: '1', PYTHONPATH: root })
    const status = await importer.pythonStatus()
    assert.equal(status.available, true)
    assert.equal(status.code, undefined)
    assert.equal(status.sessionIdentity.available, false)
    assert.equal(status.sessionIdentity.code, 'session_resolver_import_error')
    assert.match(status.sessionIdentity.message, /加载失败/)
  } finally { rmSync(root, { recursive: true, force: true }) }
})

test('批量候选全有或全无；分页优先待审批；只清理已处理历史',async()=>{
  const root=mkdtempSync(join(tmpdir(),'lingshu-batch-test-'))
  try{
    const f=new SetupWorkflow(root,'scope',async()=>result)
    await assert.rejects(()=>f.enqueueBatch([{tool:'cg',args:{content:'valid'}},{tool:'cg',args:{verifier_token:'secret'}}]),/凭据/)
    assert.equal(f.list().length,0)
    const items=await f.enqueueBatch(Array.from({length:23},(_,i)=>({tool:'mdcg_remember',args:{content:String(i)}})))
    assert.equal(f.page().items.length,20);assert.equal(f.page().next,20)
    assert.equal(f.page(20).items.length,3);assert.equal(f.page(20).next,null)
    assert.throws(()=>f.page(-1),/无效/)
    await f.decide(items[0]!.id,'reject',false,'ui')
    await f.decide(items[1]!.id,'approve',true,'ui')
    assert.equal(f.page().items.every(i=>i.status==='pending'),true)
    const cleared=await f.clearCompleted()
    assert.equal(cleared.removed,2);assert.equal(cleared.remaining,21)
    assert.equal(f.list().every(i=>i.status==='pending'),true)
  }finally{rmSync(root,{recursive:true,force:true})}
})
