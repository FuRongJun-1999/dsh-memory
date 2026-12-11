import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'

const app=readFileSync(new URL('../ui/minimal/payload/web/app.js',import.meta.url),'utf8')
async function launch({choice=null as any,hash='',offline=false,deny=false,old=false,python={available:true,message:'Python 3 环境可用。'} as any}={}) {
  const ids=new Map<string,any>(), session=new Map<string,string>()
  const get=(id:string)=>{
    if(!ids.has(id))ids.set(id,{innerHTML:'',textContent:'',value:'',hidden:false,checked:false,classList:{toggle(){},remove(){}}})
    return ids.get(id)
  }
  Object.defineProperty(get('main'),'innerHTML',{set(markup:string){
    get('main').markup=markup
    for(const match of markup.matchAll(/<select id="(setup-[^"]+)">([^<]*(?:<option[^>]*>[^<]*<\/option>)*)<\/select>/g)){
      const options=[...match[2].matchAll(/<option value="([^"]+)"( selected)?>/g)]
      get(match[1]).value=(options.find(x=>x[2])??options[0])?.[1]??''
    }
  }})
  const calls:any[]=[],location={hash}
  let current=choice
  runInNewContext(app,{
    document:{getElementById:get,querySelectorAll:()=>[],documentElement:{dataset:{}},querySelector:()=>null},
    window:{addEventListener(){}},location,MutationObserver:class{observe(){}},Node:{},
    history:{replaceState(_a:any,_b:any,value:string){location.hash=value}},
    localStorage:{getItem:()=>null,setItem(){throw Error('preference must not use local storage')}},
    sessionStorage:{getItem:(k:string)=>session.get(k)??null,setItem:(k:string,v:string)=>session.set(k,v)},
    matchMedia:()=>({matches:false}),AbortController,AbortSignal,setTimeout,clearTimeout,
    async fetch(url:string,opts:RequestInit){
      calls.push({url,method:opts.method??'GET',body:opts.body?JSON.parse(String(opts.body)):null,headers:opts.headers})
      if(offline)throw Error('offline')
      let data:any={}
      if(url.endsWith('/meta'))data={ready:true,tools:[],identity:'test',csrf:'test',memory:{userMessage:true},python:python??undefined,setup:old?null:{choice:current}}
      if(url.endsWith('/configure')){if(deny)return {ok:false,text:async()=>JSON.stringify({error:'没有配置权限'})};current=JSON.parse(String(opts.body)).choice;data={setup:{choice:current}}}
      return {ok:true,text:async()=>JSON.stringify(data)}
    },
  })
  await new Promise<void>(resolve=>setImmediate(resolve))
  return {get,calls,location,session,getChoice:()=>current}
}

test('没有 Python 时明确提示 SQLite/ZIP 不可用但文件夹和文本仍可用',async()=>{
  const x=await launch({python:{available:false,code:'python_unavailable',sessionIdentity:{enabled:false}}})
  assert.match(x.get('setup-python-status').textContent,/没有可用的 Python 环境/)
  assert.match(x.get('setup-python-status').textContent,/请先让宿主能够运行 Python 3/)
  assert.doesNotMatch(x.get('setup-python-status').textContent,/MDCG_SESSION5|zstandard/)
  assert.match(x.get('setup-python-status').className,/error/)
})

test('缺少 Python 探测结果时标红并提示重试', async () => {
  const x = await launch({python: null})
  const status = x.get('setup-python-status')
  assert.match(status.className, /error/)
  assert.match(status.textContent, /未获取到 Python 环境检测结果/)
  assert.doesNotMatch(status.textContent, /没有可用的 Python|MDCG_SESSION5/)
})

test('Python 可用时显示可预览提示',async()=>{
  const x=await launch({python:{available:true,message:'Python 3 环境可用。'}})
  assert.match(x.get('setup-python-status').textContent,/Python 3 环境可用/)
  assert.doesNotMatch(x.get('setup-python-status').className,/error/)
})

test('启用 SESSION5 但解析依赖缺失时明确提示会暂停自动记忆',async()=>{
  const x=await launch({python:{available:true,message:'Python 3 环境可用，但会话身份解析依赖不可用。',sessionIdentity:{enabled:true,available:false,code:'zstandard_missing',message:'会话身份解析不可用'}}})
  assert.match(x.get('setup-python-status').textContent,/当前会话自动记忆会暂停/)
  assert.match(x.get('setup-python-status').className,/error/)
})

test('首次使用页显示稳定会话身份关闭及启用方式', async () => {
  const x = await launch({ python: { available: true, sessionIdentity: { enabled: false, available: true } } })
  assert.match(x.get('setup-python-status').textContent, /稳定会话身份默认关闭/)
  assert.match(x.get('setup-python-status').textContent, /MDCG_SESSION5=1/)
  assert.doesNotMatch(x.get('setup-python-status').className, /error/)
})

test('首次向导只提供逐条确认，需明确确认后才能向宿主持久保存',async()=>{
  const x=await launch()
  assert.equal(x.location.hash,'#setup')
  assert.deepEqual(['host','source'].map(k=>x.get('setup-'+k).value),['dsh','markdown'])
  await x.get('setup-form').onsubmit({preventDefault(){}})
  assert.equal(x.calls.length,1);assert.match(x.get('setup-result').textContent,/尚未启用/)
  assert.doesNotMatch(x.get('main').markup,/id="setup-review"|AI 自动记日常/)
  assert.match(x.get('main').markup,/不能证明操作者是真人/)
  assert.match(x.get('setup-summary').innerHTML,/日常消息也需逐条批准/)
  x.get('setup-ack').checked=true
  await x.get('setup-form').onsubmit({preventDefault(){}})
  assert.equal(x.getChoice().review,'manual')
  assert.equal(x.calls[1].url,'/plugins/lingshu/setup/configure')
  assert.deepEqual(x.calls[1].body,{choice:{host:'dsh',source:'markdown',review:'manual'},confirm:true})
  assert.equal(x.calls[1].headers['X-Lingshu-CSRF'],'test')
  assert.match(x.get('setup-result').textContent,/宿主保存并生效/)
  const next=await launch({choice:x.getChoice(),hash:'#setup'})
  assert.match(next.get('setup-summary').innerHTML,/不按重要度自动放行/)
})

test('断连可看向导并跳过；深链不重定向；已有设置不再拦首页',async()=>{
  const x=await launch({offline:true})
  assert.equal(x.location.hash,'#setup')
  assert.equal(x.get('setup-save').disabled,true)
  x.get('setup-skip').onclick()
  assert.equal(x.location.hash,'#overview')
  assert.equal(x.session.get('lingshu.setup.skip'),'yes')
  assert.equal(x.calls.length,1)
  assert.equal((await launch({hash:'#tools'})).location.hash,'#tools')
  assert.equal((await launch({choice:{host:'dsh',source:'markdown',review:'routine'}})).location.hash,'#overview')
})

test('旧后端不可启用；保存失败不宣称成功；其他宿主明确作用域',async()=>{
  assert.equal((await launch({old:true})).get('setup-save').disabled,true)
  const x=await launch({deny:true})
  x.get('setup-host').value='mcp';x.get('setup-source').value='legacy';x.get('setup-host').onchange()
  assert.match(x.get('setup-summary').innerHTML,/只对当前 DSH 桥生效/)
  assert.match(x.get('setup-summary').innerHTML,/仍用 Markdown/)
  x.get('setup-ack').checked=true
  await x.get('setup-form').onsubmit({preventDefault(){}})
  assert.match(x.get('setup-result').textContent,/没有配置权限/)
  assert.equal(x.getChoice(),null)
})
