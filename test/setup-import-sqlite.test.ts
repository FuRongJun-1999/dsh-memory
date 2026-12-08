import {test} from 'node:test'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {mkdtempSync,rmSync,readFileSync} from 'node:fs'
import {join} from 'node:path'
import {tmpdir} from 'node:os'
import {SetupWorkflow} from '../src/lib/setup_workflow.ts'
import {SetupImport} from '../src/lib/setup_import.ts'
const python=process.env.MDCG_TEST_PYTHON || (process.platform==='win32'?'python':'python3')
const run=(code:string,...args:string[])=>execFileSync(python,['-X','utf8','-c',code,...args],{env:{...process.env,PYTHONUTF8:'1'},encoding:'utf8'})
test('SQLite 只读副本预览、字段映射、原库不变',async()=>{
 const dir=mkdtempSync(join(tmpdir(),'lingshu-sqlite-test-'))
 try{
  const db=join(dir,'old.db');run("import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);c.execute('CREATE TABLE memories (text TEXT)');c.execute('INSERT INTO memories VALUES (?)',('我是鲸鱼 <script>hello</script>',));c.commit();c.close()",db)
  const before=readFileSync(db),data=before.toString('base64'),workflow=new SetupWorkflow(dir,'generic',async()=>{throw Error('preview must not write')}),importer=new SetupImport(python,workflow)
  const schema:any=await importer.preview({format:'sqlite',kind:'memory',data},'ui');assert.deepEqual(schema.tables,{memories:['text']})
  await assert.rejects(()=>importer.preview({format:'sqlite',kind:'memory',data,table:'memories; DELETE FROM memories',column:'text'},'ui'))
  const p:any=await importer.preview({format:'sqlite',kind:'memory',layer:'knowledge',data,table:'memories',column:'text'},'ui')
  assert.equal(p.entries[0].content,'我是鲸鱼 <script>hello</script>');assert.equal(p.entries[0].metadata.sourceTable,'memories');assert.equal(p.layer,'knowledge')
  await importer.submit({previewId:p.previewId,selection:[0],confirm:true},'ui');assert.equal(workflow.list()[0].args.layer,'knowledge');assert.deepEqual(readFileSync(db),before)
 }finally{rmSync(dir,{recursive:true,force:true})}
})
test('喵记忆七层 SQLite 识别并保留分类字段、重要度和源库字节',async()=>{
 const dir=mkdtempSync(join(tmpdir(),'lingshu-meow-test-'))
 try{
  const db=join(dir,'memory.db'), common='id TEXT PRIMARY KEY,title TEXT,content TEXT NOT NULL,importance INTEGER NOT NULL,keywords TEXT NOT NULL,status TEXT NOT NULL,created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL'
  const code="import sqlite3,sys,json;c=sqlite3.connect(sys.argv[1]);common='"+common+"';tables=['soul','user','project','fact','lesson','topic','rules'];extras={'project':',project TEXT NOT NULL,subcategory TEXT','fact':',project TEXT','lesson':',corrected INTEGER,project TEXT','topic':',goal TEXT,project TEXT','rules':',project TEXT'};[c.execute('CREATE TABLE '+t+' ('+common+extras.get(t,'')+')') for t in tables];c.execute('INSERT INTO fact(id,title,content,importance,keywords,status,created_at,updated_at,project) VALUES (?,?,?,?,?,?,?,?,?)',('fact-01','鲸鱼偏好','喜欢蓝色鲸鱼',4,json.dumps(['鲸鱼','蓝色'],ensure_ascii=False),'active',100,101,'星汐项目'));c.commit();c.close()"
  run(code,db);const before=readFileSync(db),data=before.toString('base64'),workflow=new SetupWorkflow(dir,'meow',async()=>{throw Error('preview must not write')}),importer=new SetupImport(python,workflow)
  const schema:any=await importer.preview({format:'sqlite',data,kind:'memory'},'ui');assert.equal(schema.formatDetected,'meow-memory');assert.equal(Object.keys(schema.tables).length,7)
  const p:any=await importer.preview({format:'sqlite',data,table:'fact',kind:'memory',layer:'knowledge'},'ui')
  assert.equal(p.entries[0].content,'喜欢蓝色鲸鱼');assert.deepEqual(p.entries[0].metadata,{id:'fact-01',title:'鲸鱼偏好',importance:4,keywords:['鲸鱼','蓝色'],status:'active',project:'星汐项目',created_at:100,updated_at:101,level:'fact'})
  await importer.submit({previewId:p.previewId,selection:[0],confirm:true},'ui');const args:any=workflow.list()[0].args
  assert.equal(args.layer,'knowledge');assert.equal(args.importance,0.8);assert.ok(args.tags.includes('source-level:fact'));assert.ok(args.tags.includes('source-title:鲸鱼偏好'));assert.ok(args.tags.includes('source-project:星汐项目'));assert.ok(args.tags.includes('source-keywords:鲸鱼,蓝色'));assert.deepEqual(readFileSync(db),before)
 }finally{rmSync(dir,{recursive:true,force:true})}
})
test('星汐 ZIP 只读导入记忆卡与日记，不自动导入原始对话',async()=>{
 const dir=mkdtempSync(join(tmpdir(),'lingshu-xingxi-test-'))
 try{
  const zip=join(dir,'archive.zip'),code="import sys,zipfile;z=zipfile.ZipFile(sys.argv[1],'w');z.writestr('鲸鱼的档案/记忆卡.md','# 偏好\\n喜欢鲸鱼');z.writestr('鲸鱼的档案/日记/2026-11-20.md','# 11-20\\n今天一起看海。');z.writestr('鲸鱼的档案/原始对话/2026-11-20.md','私密原文');z.close()"
  run(code,zip);const before=readFileSync(zip),workflow=new SetupWorkflow(dir,'xingxi',async()=>{throw Error('preview must not write')}),importer=new SetupImport(python,workflow)
  const p:any=await importer.preview({format:'zip',data:before.toString('base64'),kind:'memory',layer:'knowledge'},'ui')
  assert.equal(p.formatDetected,'xingxi-zip');assert.equal(p.entries.length,2);assert.ok(p.entries.every((x:any)=>!x.content.includes('私密原文')))
  const raw:any=await importer.preview({format:'zip',data:before.toString('base64'),kind:'memory',layer:'knowledge',includeRaw:true},'ui');assert.equal(raw.entries.length,3);assert.ok(raw.entries.some((x:any)=>x.content.includes('私密原文')))
  await importer.submit({previewId:p.previewId,selection:[0],confirm:true},'ui');const args:any=workflow.list()[0].args
  assert.equal(args.layer,'knowledge');assert.ok(args.tags.some((tag:string)=>tag.startsWith('xingxi-path:')));assert.deepEqual(readFileSync(zip),before)
 }finally{rmSync(dir,{recursive:true,force:true})}
})
