/** 首次使用和人工确认网关；只收窄 DSH 桥权限，不替代 md_cg 凭据或独立签章。 */
import { createHash, randomUUID } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync, renameSync, unlinkSync, openSync, closeSync, statSync } from 'node:fs'
import { dirname, join } from 'node:path'
import type { McpCallResult } from '../bridge.js'

export type SetupChoice = { host: 'dsh' | 'mcp'; source: 'markdown' | 'legacy'; review: 'routine' | 'manual' }
type Args = Record<string, unknown>
type Execute = (name: string, args: Args) => Promise<McpCallResult>
type Item = { id: string; fingerprint: string; tool: string; args: Args; createdAt: string; status: string; actor?: string; result?: McpCallResult; error?: string }
type Store = { version: 1; choice: SetupChoice | null; items: Item[] }
const reply = (value: unknown, isError = false): McpCallResult => ({ isError, content: [{ type: 'text', text: JSON.stringify(value) }] })
export function validChoice(value: any): value is SetupChoice {
  return !!value && ['dsh','mcp'].includes(value.host) && ['markdown','legacy'].includes(value.source) && ['routine','manual'].includes(value.review)
}
const readOps = new Set(['info','read','route','help','edges','status'])
const readActions: Record<string, string[]> = { goal:['list'], task:['list','get','find','session'], recent:['list'], identity:['profile'], self_state:['snapshot'], metacognition:['report'], review:['list','records'], protect:['stats','check','history'], evolution:['summary','history','entries'], sustain:['status'], maintain:['stat'], ref:['stat'], theory:['check'], link:['ls'], whitebox:['ping'], session:['recall'], ccg:['status','show','list','help'] }
const readTools = new Set(['mdcg_recall','mdcg_search','mdcg_get','mdcg_review_list','mdcg_review_records','mdcg_forgetting_history','mdcg_health','mdcg_whoami','mdcg_service_info','mdcg_watermarks'])
// 自动写入唯一放行的持久面是普通情景记录；其余变更保守入队，未知 op 不猜。
export function needsReview(tool: string, args: Args, mode: 'routine' | 'manual'): boolean {
  const unsafe = ['content','text','goal','set','apply','write','force','override','auto_flywheel'].some(k=>args[k] !== undefined)
  const op = String(args.op || ''), action = String(args.action || '')
  if (readTools.has(tool)) return false
  if (tool==='stg' && !unsafe && ['relation','timeline','anchors','consistency','state_chain'].includes(op)) return false
  if (tool==='cg' && !unsafe && (readOps.has(op) || readActions[op]?.includes(action))) return false
  // 滚动上下文不是长期记忆；这条机制仍由 contextWindow 控制。
  if (tool==='cg' && op==='recent' && action==='add' && !args.apply && !args.override) return false
  const routine = tool==='mdcg_remember' && args.layer==='contextual'
    && !args.node_id && !args.override && !args.force && args.importance !== undefined
    && typeof args.importance==='number' && Number.isFinite(args.importance) && args.importance>=0 && args.importance<0.7
    && !args.importance_hint && !args.derived_from && !args.relation
    && !JSON.stringify(args.tags||[]).match(/identity|subject:|permission|protected/i)
  return !(mode==='routine' && routine)
}
function checkArgs(args: Args): void {
  const text=JSON.stringify(args)
  if (Buffer.byteLength(text)>96000) throw Object.assign(new Error('单条候选超过 96 KB，请缩小内容'),{status:413})
  const secret = (value: unknown): boolean => !!value && typeof value==='object' && Object.entries(value).some(([k,v])=>/token|secret|password|authorization|key_material/i.test(k)||secret(v))
  if (secret(args)) throw Object.assign(new Error('候选参数含凭据字段，不能保存。请通过宿主私有配置提供凭据'),{status:400})
}
export class SetupWorkflow {
  readonly file: string
  private tail: Promise<unknown> = Promise.resolve()
  constructor(stateRoot: string, scope: string, private execute: Execute) {
    this.file=join(stateRoot,'setup',createHash('sha256').update(scope).digest('hex').slice(0,24),'workflow.json')
  }
  private load(): Store {
    if (!existsSync(this.file)) return {version:1,choice:null,items:[]}
    if(statSync(this.file).size>8*1024*1024)throw new Error('审批记录超过 8 MB，未放宽写入策略，请备份并核对记录')
    const s=JSON.parse(readFileSync(this.file,'utf8')) as Store
    const validItems=Array.isArray(s.items)&&s.items.length<=2000&&s.items.every(i=>i&&typeof i.id==='string'&&typeof i.tool==='string'&&i.args&&typeof i.args==='object'&&!Array.isArray(i.args)&&typeof i.createdAt==='string'&&['pending','executing','uncertain','rejected','failed','backend_review','completed'].includes(i.status)&&i.fingerprint===createHash('sha256').update(JSON.stringify([i.tool,i.args])).digest('hex'))
    if(s.version!==1 || !validItems || new Set(s.items.map(i=>i.id)).size!==s.items.length || (s.choice!==null&&!validChoice(s.choice))) throw new Error('使用配置或候选内容损坏，未回落默认权限。请恢复配置备份')
    return s
  }
  private save(s: Store): void {
    mkdirSync(dirname(this.file),{recursive:true})
    const content=JSON.stringify(s)
    if(Buffer.byteLength(content)>8*1024*1024)throw Object.assign(new Error('审批记录达到 8 MB，请先清理已处理记录或缩小批次；当前操作未保存'),{status:409})
    const tmp=this.file+'.'+randomUUID()+'.tmp'
    try {writeFileSync(tmp,content,{encoding:'utf8',mode:0o600,flag:'wx'});renameSync(tmp,this.file)}
    finally {if(existsSync(tmp))unlinkSync(tmp)}
  }
  private exclusive<T>(f:(s:Store)=>T|Promise<T>): Promise<T> {
    const work=this.tail.then(async()=>{
      mkdirSync(dirname(this.file),{recursive:true})
      let fd: number
      try {fd=openSync(this.file+'.lock','wx',0o600)}
      catch {throw Object.assign(new Error('另一个配置或审批操作正在执行；若上次进程异常退出，请先核对待处理操作后再清理锁'),{status:409})}
      try {return await f(this.load())}
      finally {closeSync(fd);unlinkSync(this.file+'.lock')}
    })
    this.tail=work.catch(()=>{})
    return work
  }
  snapshot() {
    const s=this.load()
    return { choice:s.choice, storage:'markdown', scope:'current-dsh-memory-library', pending:s.items.filter(i=>i.status==='pending').length,
      hive:{ configured:false, note:'此向导不改变既有验证执行路径，不签发单元令牌' } }
  }
  configure(choice: unknown) {
    if (!validChoice(choice)) throw Object.assign(new Error('使用配置无效'),{status:400})
    return this.exclusive(s=>{s.choice={host:choice.host,source:choice.source,review:choice.review};this.save(s);return this.snapshot()})
  }
  list() {return this.load().items.map(i=>({...i,args:{...i.args}})).reverse()}
  page(offset=0) {
    if(!Number.isSafeInteger(offset)||offset<0)throw Object.assign(new Error('分页参数无效'),{status:400})
    const all=this.list().sort((a,b)=>Number(b.status==='pending')-Number(a.status==='pending'))
    return {items:all.slice(offset,offset+20),total:all.length,next:offset+20<all.length?offset+20:null}
  }
  clearCompleted() {
    return this.exclusive(s=>{
      const count=s.items.length
      s.items=s.items.filter(i=>!['completed','rejected','failed','backend_review'].includes(i.status))
      this.save(s)
      return {removed:count-s.items.length,remaining:s.items.length}
    })
  }
  private enqueueIn(s:Store,tool:string,args:Args) {
    checkArgs(args)
    const fingerprint=createHash('sha256').update(JSON.stringify([tool,args])).digest('hex')
    const existing=s.items.find(i=>i.fingerprint===fingerprint && ['pending','executing','uncertain'].includes(i.status))
    if(existing)return existing
    if(s.items.length>=2000)throw Object.assign(new Error('待审批与历史记录已达 2000 条，请先处理或归档'),{status:409})
    const item:Item={id:randomUUID(),fingerprint,tool,args:JSON.parse(JSON.stringify(args)),createdAt:new Date().toISOString(),status:'pending'}
    s.items.push(item);this.save(s);return item
  }
  enqueue(tool:string,args:Args) {return this.exclusive(s=>this.enqueueIn(s,tool,args))}
  enqueueBatch(calls:Array<{tool:string;args:Args}>) {
    return this.exclusive(s=>{
      if(s.items.length+calls.length>2000)throw Object.assign(new Error('审批记录空间不足，请先清理已处理记录'),{status:409})
      calls.forEach(c=>checkArgs(c.args))
      // 同一批先完整校验，再逐项生成；一次保存，失败不会留下半批。
      const pending:Item[]=[]
      for(const c of calls){
        const fingerprint=createHash('sha256').update(JSON.stringify([c.tool,c.args])).digest('hex')
        const existing=[...s.items,...pending].find(i=>i.fingerprint===fingerprint&&['pending','executing','uncertain'].includes(i.status))
        if(existing){pending.push(existing);continue}
        pending.push({id:randomUUID(),fingerprint,tool:c.tool,args:JSON.parse(JSON.stringify(c.args)),createdAt:new Date().toISOString(),status:'pending'})
      }
      for(const i of pending)if(!s.items.some(v=>v.id===i.id))s.items.push(i)
      this.save(s);return pending
    })
  }
  async intercept(tool:string,args:Args):Promise<McpCallResult|null> {
    const choice=this.load().choice
    if(!choice || !needsReview(tool,args,choice.review))return null
    const item=await this.enqueue(tool,args)
    return reply({ok:false,proposed:true,status:'pending_human',pending_id:item.id,persisted_to_memory:false,
      next:'请在灵枢「待我审批」查看内容、依据与影响后确认；不要让 AI 自批，不需要管理员权限'})
  }
  decide(id:string,decision:string,ack:unknown,actor:string) {
    return this.exclusive(async s=>{
      const item=s.items.find(i=>i.id===id)
      if(!item)throw Object.assign(new Error('候选不存在'),{status:404})
      if(item.status!=='pending')throw Object.assign(new Error('候选已处理或结果待核对，不能重复执行'),{status:409})
      if(!['approve','reject'].includes(decision))throw Object.assign(new Error('裁决无效'),{status:400})
      if(decision==='approve'&&ack!==true)throw Object.assign(new Error('请先确认已看懂内容、依据与影响'),{status:409})
      item.actor=actor
      if(decision==='reject'){item.status='rejected';this.save(s);return item}
      item.status='executing';this.save(s)
      try {
        item.result=await this.execute(item.tool,item.args)
        const text=item.result.content.filter(c=>c.type==='text').map(c=>c.text||'').join('')
        let payload: any
        try {payload=JSON.parse(text)}catch{}
        item.status=item.result.isError?'failed':payload?.committed===false||payload?.ok===false?'backend_review':'completed'
      } catch {item.status='uncertain';item.error='调用失败或超时，尚未确认后端结果。请读回记忆核对，不会自动重试'}
      this.save(s);return item
    })
  }
}
