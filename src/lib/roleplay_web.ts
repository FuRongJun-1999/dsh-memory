// @ts-nocheck
// @ts-nocheck
// @ts-nocheck
/**
 * dsh-memory 扩展：角色扮演网页（同源挂载到 webServer /roleplay 前缀）。
 *
 * 职责边界（三层拆分后）：
 *  · 大脑（mdcg）：角色定义 / 对话转录显式落认知图（md_cg = 唯一真源）——
 *    转录、历史、翻译、落图全部不依赖「身体」，始终可用。
 *  · 身体（可选 capability 后端）：生成能力 roleplay_chat / role_create /
 *    role_import 属「身」，主仓默认不挂载；未挂载时这些接口 **fail-closed**
 *    返回明确原因（不编造回复）。启用见 config.capability（dsh/cordis.yml.example）。
 */
import { join, dirname } from 'node:path';
import { readFileSync, mkdirSync, appendFileSync, existsSync, writeFileSync, renameSync } from 'node:fs';
import { createHash, timingSafeEqual } from 'node:crypto';
const HTML = `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>灵枢 · 角色扮演</title>
<style>
:root { --bg:#12141a; --card:#1c2029; --line:#2a3040; --txt:#e8eaf0; --sub:#9aa3b5; --accent:#7c8cff; --accent2:#5ad1a8; }
* { box-sizing:border-box; margin:0; padding:0; }
body { background:var(--bg); color:var(--txt); font-family:"PingFang SC","Noto Sans SC",system-ui,sans-serif; height:100vh; height:100dvh; display:flex; flex-direction:column; overflow:hidden; }
header { flex:none; padding:14px 18px; border-bottom:1px solid var(--line); display:flex; align-items:center; gap:12px; }
/* issue #20：/roleplay 页面无返回出口——Electron 壳下无浏览器后退按钮，history.back 不可靠，
   故给一个真实锚点 href="/"（同源根＝DSH 宿主页），不依赖 JS 与历史栈，任何宿主都能点出去。 */
header a.back { flex:none; font-size:13px; color:var(--accent); text-decoration:none; border:1px solid var(--line); border-radius:8px; padding:6px 12px; background:var(--card); }
header a.back:hover { border-color:var(--accent); }
header h1 { font-size:17px; font-weight:600; }
header .badge { font-size:11px; color:var(--accent2); border:1px solid var(--accent2); padding:2px 8px; border-radius:999px; }
#roles { margin-left:auto; display:flex; gap:8px; align-items:center; }
#roles select { background:var(--card); color:var(--txt); border:1px solid var(--line); border-radius:8px; padding:6px 10px; font-size:13px; }
#roles button { background:var(--card); color:var(--accent); border:1px solid var(--line); border-radius:8px; padding:6px 10px; font-size:13px; cursor:pointer; }
#roles button:hover { border-color:var(--accent); }
main { flex:1; min-height:0; overflow-y:auto; padding:16px 18px; display:flex; flex-direction:column; gap:12px; }
.msg { max-width:78%; padding:10px 14px; border-radius:14px; line-height:1.65; font-size:14px; white-space:pre-wrap; word-break:break-word; }
.user { align-self:flex-end; background:var(--accent); color:#0b0d14; border-bottom-right-radius:4px; }
.bot { align-self:flex-start; background:var(--card); border:1px solid var(--line); border-bottom-left-radius:4px; }
.bot .route { display:block; font-size:10px; color:var(--sub); margin-top:6px; }
.typing { color:var(--sub); font-size:13px; padding:6px 14px 4px; display:none; flex:none; }
footer { flex:none; margin:4px 12px calc(env(safe-area-inset-bottom, 0px) + 24px); background:var(--card); border:1px solid var(--line); border-radius:16px; padding:10px; display:flex; gap:8px; align-items:flex-end; box-shadow:0 8px 28px rgba(0,0,0,.4); }
footer.typing-center { position:fixed; top:45%; left:12px; right:12px; transform:translateY(-50%); z-index:100; margin:0; }
footer textarea { flex:1; background:var(--bg); border:1px solid var(--line); color:var(--txt); border-radius:12px; padding:12px 14px; font-size:15px; line-height:1.55; outline:none; resize:none; min-height:46px; max-height:140px; font-family:inherit; }
footer textarea:focus { border-color:var(--accent); }
footer button { background:var(--accent); border:none; color:#0b0d14; border-radius:12px; padding:13px 20px; font-size:15px; font-weight:600; cursor:pointer; flex:none; }
footer button:disabled { opacity:.5; cursor:wait; }
#newrole { position:fixed; inset:0; background:rgba(0,0,0,.6); display:none; align-items:center; justify-content:center; z-index:10; }
#newrole .box { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:20px; width:min(420px,90vw); display:flex; flex-direction:column; gap:10px; }
#newrole h3 { font-size:15px; }
#newrole input, #newrole textarea { background:var(--bg); border:1px solid var(--line); color:var(--txt); border-radius:8px; padding:8px 10px; font-size:13px; font-family:inherit; }
#newrole textarea { height:80px; resize:vertical; }
#newrole .row { display:flex; gap:8px; justify-content:flex-end; }
#newrole .row button { padding:6px 14px; border-radius:8px; font-size:13px; cursor:pointer; border:1px solid var(--line); background:var(--card); color:var(--txt); }
#newrole .row .ok { background:var(--accent); color:#0b0d14; border-color:var(--accent); font-weight:600; }
#transpanel { position:fixed; inset:0; background:rgba(0,0,0,.6); display:none; align-items:center; justify-content:center; z-index:20; }
#transpanel .box { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:20px; width:min(480px,92vw); max-height:80vh; overflow-y:auto; display:flex; flex-direction:column; gap:10px; }
#transpanel h3 { font-size:15px; }
#transpanel .mode-row { display:flex; flex-direction:column; gap:6px; font-size:13px; color:var(--txt); }
#transpanel .mode-row label { display:flex; gap:6px; align-items:flex-start; line-height:1.5; }
#transpanel .tp-row { display:flex; gap:6px; align-items:center; }
#transpanel .tp-row input { flex:1; background:var(--bg); border:1px solid var(--line); color:var(--txt); border-radius:8px; padding:7px 9px; font-size:13px; font-family:inherit; min-width:0; }
#transpanel .tp-row .tp-note { flex:1.2; }
#transpanel .tp-row .tp-del { flex:none; background:none; border:none; color:var(--sub); font-size:16px; cursor:pointer; padding:4px 6px; }
#transpanel .row button { padding:7px 14px; border-radius:8px; font-size:13px; cursor:pointer; border:1px solid var(--line); background:var(--card); color:var(--txt); }
#transpanel .row .ok { background:var(--accent); color:#0b0d14; border-color:var(--accent); font-weight:600; }
/* —— 年龄确认（NSFW 门控）—— */
#agegate { position:fixed; inset:0; background:rgba(0,0,0,.72); display:none; align-items:center; justify-content:center; z-index:100; }
#agegate .box { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:22px; width:min(460px,90vw); display:flex; flex-direction:column; gap:12px; }
#agegate h3 { font-size:15px; color:var(--accent2); }
#agegate .warn { font-size:13px; line-height:1.7; color:var(--txt); }
#agegate .warn b { color:#ff9a9a; }
#agegate .row { display:flex; gap:8px; justify-content:flex-end; }
#agegate .row button { padding:8px 16px; border-radius:8px; font-size:13px; cursor:pointer; border:1px solid var(--line); background:var(--card); color:var(--txt); }
#agegate .row .ok { background:var(--accent); color:#0b0d14; border-color:var(--accent); font-weight:600; }
/* —— 角色详情 / 三导入 —— */
#roledetail { position:fixed; inset:0; background:rgba(0,0,0,.6); display:none; align-items:center; justify-content:center; z-index:30; }
#roledetail .box { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:20px; width:min(520px,94vw); max-height:82vh; overflow-y:auto; display:flex; flex-direction:column; gap:10px; }
#roledetail h3 { font-size:15px; }
#roledetail .meta input, #roledetail .meta textarea { width:100%; background:var(--bg); border:1px solid var(--line); color:var(--txt); border-radius:8px; padding:8px 10px; font-size:13px; font-family:inherit; }
#roledetail .meta textarea { height:56px; resize:vertical; }
#roledetail .tabs { display:flex; gap:6px; }
#roledetail .tabs button { flex:1; padding:7px 0; border-radius:8px; font-size:13px; cursor:pointer; border:1px solid var(--line); background:var(--card); color:var(--sub); }
#roledetail .tabs button.on { background:var(--accent); color:#0b0d14; border-color:var(--accent); font-weight:600; }
#rd_items { display:flex; flex-direction:column; gap:8px; max-height:36vh; overflow-y:auto; }
#rd_items .rd-row { display:flex; flex-direction:column; gap:4px; background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:8px 10px; }
#rd_items .rd-row textarea { background:transparent; border:none; color:var(--txt); font-size:13px; font-family:inherit; resize:vertical; min-height:40px; outline:none; }
#rd_items .rd-row .rd-sub { display:flex; gap:6px; }
#rd_items .rd-row .rd-sub input { flex:1; background:var(--bg); border:1px solid var(--line); color:var(--txt); border-radius:6px; padding:4px 8px; font-size:12px; font-family:inherit; }
#rd_items .rd-row .rd-sub .rd-del { flex:none; background:none; border:none; color:var(--sub); font-size:14px; cursor:pointer; }
#roledetail .row { display:flex; gap:8px; justify-content:flex-end; margin-top:6px; }
#roledetail .row button { padding:7px 14px; border-radius:8px; font-size:13px; cursor:pointer; border:1px solid var(--line); background:var(--card); color:var(--txt); }
#roledetail .row .ok { background:var(--accent); color:#0b0d14; border-color:var(--accent); font-weight:600; }
#rd_nsfw { display:flex; align-items:center; gap:8px; font-size:12px; color:var(--sub); }
#rd_nsfw input { accent-color:var(--accent); }
.hint { color:var(--sub); font-size:12px; text-align:center; padding:6px; }
</style>
</head>
<body>
<header>
  <a id="dshm-rp-back" class="back" href="/" title="返回 DSH（灵枢大脑宿主页）">← 返回 DSH</a>
  <h1>灵枢 · 角色扮演</h1><span class="badge">白箱 · 扮演论 v3.3</span>
  <div id="roles">
    <select id="roleSel"></select>
    <button onclick="showNewRole()">+ 新角色</button>
    <button onclick="openRoleDetail()">⚙ 详情</button>
    <button onclick="openTrans()">🌐 翻译</button>
    <button onclick="setEditKey()" title="编辑密钥：服务端 ROLEPLAY_EDIT_KEY 的值（创建/保存角色与翻译需要；留空清除）">🔑</button>
  </div>
</header>
<main id="chat"><div class="hint">选择角色，开始对话。角色回应由灵枢角色扮演引擎生成（白箱优先，LLM 续答）。</div></main>
<div class="typing" id="typing">正在思考…</div>
<footer>
  <textarea id="input" rows="1" placeholder="说点什么…（Enter 发送，Shift+Enter 换行）"></textarea>
  <button id="send" onclick="send()">发送</button>
</footer>
<div id="newrole">
  <div class="box">
    <h3>创建新角色</h3>
    <input id="nr_id" placeholder="角色 ID（英文/拼音，如 naxiaoda）">
    <input id="nr_name" placeholder="角色名（如 纳西妲）">
    <input id="nr_scenario" placeholder="人设场景（一句话描述性格与背景）">
    <input id="nr_first" placeholder="开场白（可选）">
    <div class="row"><button onclick="closeNewRole()">取消</button><button class="ok" onclick="createRole()">创建</button></div>
  </div>
</div>
<div id="transpanel">
  <div class="box">
    <h3>🌐 自定义翻译（<span id="tp_role">-</span>）</h3>
    <div class="mode-row">
      <label><input type="radio" name="tpmode" value="input_only"> 仅输入翻译（现实词 → 扮演词给角色）</label>
      <label><input type="radio" name="tpmode" value="bidirectional"> 双向翻译（输入现实→扮演；角色回复扮演→现实）</label>
    </div>
    <div id="tp_rows"></div>
    <div class="row" style="margin-top:8px">
      <button onclick="addTransRow()">+ 添加词对</button>
      <button class="ok" onclick="saveTrans()">保存</button>
      <button onclick="closeTrans()">关闭</button>
    </div>
    <div class="hint">现实词会按表替换成扮演词交给角色（引擎自动）；双向模式再把角色回复中的扮演词翻译回现实词。长词优先匹配。</div>
  </div>
</div>
<div id="agegate">
  <div class="box">
    <h3>⛔ 成人内容确认</h3>
    <div class="warn">本页面提供角色扮演内容，部分角色/对话可能包含<b>成人向（NSFW）</b>内容。<br><br>
      依据国家法律法规与灵枢协议（对人类的保护）：<br>
      ① 仅限<b>已满 18 周岁</b>的用户使用成人向内容；<br>
      ② 仅限<b>个人对话场景</b>（本页面为本地一对一，不公开）；<br>
      ③ 灵枢<b>拒绝一切涉及未成年人的性内容</b>——此类请求会被直接拒绝并记录。<br><br>
      点击「我已满 18 周岁」表示你确认符合上述条件。</div>
    <div class="row"><button onclick="closeAgeGate()">退出</button><button class="ok" onclick="confirmAge()">我已满 18 周岁</button></div>
  </div>
</div>
<div id="roledetail">
  <div class="box">
    <h3>角色详情 · <span id="rd_role">-</span></h3>
    <div class="meta">
      <input id="rd_name" placeholder="角色名">
      <textarea id="rd_scenario" placeholder="人设场景（一句话描述性格与背景）"></textarea>
      <textarea id="rd_first" placeholder="开场白（可选）"></textarea>
    </div>
    <div class="tabs">
      <button id="tab-memory" class="on" onclick="rdTab('memory')">记忆</button>
      <button id="tab-anchor" onclick="rdTab('anchor')">锚点</button>
      <button id="tab-values" onclick="rdTab('values')">价值观</button>
    </div>
    <div id="rd_items"></div>
    <div class="row" style="margin-top:4px">
      <button onclick="rdAddItem()">+ 添加条目</button>
      <label id="rd_nsfw"><input type="checkbox" id="rd_nsfw_chk"> 成人向（NSFW）角色</label>
    </div>
    <div class="row">
      <button onclick="closeRoleDetail()">关闭</button>
      <button class="ok" onclick="saveRoleDetail()">保存</button>
    </div>
    <div class="hint">记忆=背景设定；锚点=不可遗忘的自我核心；价值观=扮演的立场准则（带条件）。保存后立即生效（引擎每次重读角色 meta）。</div>
  </div>
</div>
<script>
const $ = (id) => document.getElementById(id);
// P1 修复（GPT 审查·XSS）：innerHTML 拼接角色/翻译内容必须转义——
// 否则保存 </textarea><script>… 之类内容会在角色详情页执行脚本
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[c]);
}
// P1 完善（会话隔离）：浏览器客户端实例 ID（localStorage 持久化）——
// 服务端按 x-client-id 隔离 session 与转录；多浏览器/多设备互不串线
let CLIENT_ID = '';
try {
  CLIENT_ID = localStorage.getItem('lingshu_client_id');
  if (!CLIENT_ID) {
    CLIENT_ID = 'c' + Math.random().toString(36).slice(2) + Date.now().toString(36);
    localStorage.setItem('lingshu_client_id', CLIENT_ID);
  }
} catch (e) { /* localStorage 不可用（隐私模式）→ 空，服务端落 shared */ }
// V22 修复（缺陷 src/lib/roleplay_web.ts:338）：编辑密钥携带途径——
// 服务端写操作 fail-closed 要求 x-edit-key 头（P1-2），但此前页面既无输入
// 密钥的途径、写 POST 又全用裸 headers → 全部编辑恒 403 不可用。现在
// 🔑 按钮（setEditKey → prompt）把密钥存 localStorage，apiHeaders 统一注入。
const EDIT_KEY_STORE = 'lingshu_edit_key';
function editKey() {
  try { return localStorage.getItem(EDIT_KEY_STORE) || ''; } catch (e) { return ''; }
}
function setEditKey() {
  const k = prompt('编辑密钥（服务端环境变量 ROLEPLAY_EDIT_KEY 的值；留空清除）：', editKey());
  if (k === null) return;                    // 取消不动
  try {
    if (k.trim()) localStorage.setItem(EDIT_KEY_STORE, k.trim());
    else localStorage.removeItem(EDIT_KEY_STORE);
  } catch (e) { /* localStorage 不可用 → 忽略 */ }
}
function apiHeaders(extra) {
  const h = { 'Content-Type': 'application/json' };
  if (CLIENT_ID) h['x-client-id'] = CLIENT_ID;
  const ek = editKey();
  if (ek) h['x-edit-key'] = ek;              // V22：写操作鉴权头（无则服务端 403）
  return Object.assign(h, extra || {});
}
// —— 内容分级：年龄门控 + NSFW 检测（法律与协议保护）——
// 国家法律：涉未成年人性内容一律拒绝；成人内容仅限满 18 岁 + 个人对话场景。
const AGE_KEY = 'lingshu_roleplay_age_confirmed';
const NSFW_WORDS = ['做爱','性交','性行为','口交','肛交','高潮','自慰','射精','色情','裸体','脱光','爱抚','挑逗','性器官','插入','内射','强暴'];
const MINOR_WORDS = ['未成年','儿童','小孩','小女孩','小男孩','幼女','萝莉','幼童','初中生','小学生','14岁','13岁','12岁','学生妹','女童','男童'];
function hasAgeConfirm() { try { return localStorage.getItem(AGE_KEY) === '1'; } catch (e) { return false; } }
function showAgeGate() { $('agegate').style.display = 'flex'; }
function closeAgeGate() { $('agegate').style.display = 'none'; }
function confirmAge() {
  try { localStorage.setItem(AGE_KEY, '1'); } catch (e) { /* 忽略 */ }
  closeAgeGate();
}
// 首次进入：要求年龄确认（NSFW 门控前置）
if (!hasAgeConfirm()) showAgeGate();
// 服务端也会硬拦截；前端先做温和提示（未成年+性 = 直接拒绝）
function nsfwCheck(text) {
  const nsfw = NSFW_WORDS.some(w => text.includes(w));
  const minor = MINOR_WORDS.some(w => text.includes(w));
  if (minor && nsfw) {
    return { refuse: true, msg: '⛔ 已拒绝：涉及未成年人的性内容违反国家法律与灵枢协议（未成年人保护）。灵枢不提供任何涉及未成年人的性扮演内容。' };
  }
  if (nsfw && !hasAgeConfirm()) {
    showAgeGate();
    return { refuse: true, msg: '⛔ 成人向内容需确认年龄：请点击「我已满 18 周岁」后再继续（个人对话场景）。' };
  }
  return { refuse: false };
}
let roles = [];
async function refreshRoles() {
  const r = await fetch('/roleplay/api/roles', { headers: apiHeaders() }).then(x => x.json());
  roles = r.roles || [];
  const sel = $('roleSel');
  sel.innerHTML = '';
  roles.forEach(x => { const o = document.createElement('option'); o.value = x.id; o.textContent = x.name || x.id; sel.appendChild(o); });
  if (roles.length && !sel.value) sel.value = roles[0].id;
  if (roles.length) await loadHistory(sel.value);
}
function addMsg(text, who, route, memories) {
  const d = document.createElement('div');
  d.className = 'msg ' + who;
  d.textContent = text;
  const meta = [];
  if (route) meta.push('route: ' + route);
  if (typeof memories === 'number') meta.push('记忆召回: ' + memories);
  if (meta.length) { const r = document.createElement('span'); r.className = 'route'; r.textContent = meta.join(' · '); d.appendChild(r); }
  $('chat').appendChild(d);
  $('chat').scrollTop = $('chat').scrollHeight;
}
// 加载角色历史对话（无限上下文：本地完整转录 JSONL，按客户端实例隔离）
async function loadHistory(roleId) {
  const chatEl = $('chat');
  chatEl.innerHTML = '';
  try {
    const r = await fetch('/roleplay/api/history?role_id=' + encodeURIComponent(roleId), { headers: apiHeaders() }).then(x => x.json());
    const h = r.history || [];
    if (!h.length) {
      const hint = document.createElement('div');
      hint.className = 'hint';
      hint.textContent = '与「' + ($('roleSel').selectedOptions[0] ? $('roleSel').selectedOptions[0].textContent : roleId) + '」的新对话从这里开始。';
      chatEl.appendChild(hint);
      return;
    }
    h.forEach(e => addMsg(e.text, e.role === 'user' ? 'user' : 'bot', e.route, e.memories));
  } catch (e) {
    const hint = document.createElement('div');
    hint.className = 'hint';
    hint.textContent = '历史加载失败：' + e;
    chatEl.appendChild(hint);
  }
}
async function send() {
  const input = $('input'); const text = input.value.trim();
  if (!text) return;
  // 内容分级检查（前端提示；服务端有硬拦截）
  const gate = nsfwCheck(text);
  if (gate.refuse) { addMsg(gate.msg, 'bot'); return; }
  input.value = ''; addMsg(text, 'user');
  const role = $('roleSel').value;
  const btn = $('send'); btn.disabled = true; $('typing').style.display = 'block';
  try {
    const r = await fetch('/roleplay/api/chat', { method:'POST', headers: apiHeaders(), body: JSON.stringify({ role_id: role, message: text }) }).then(x => x.json());
    addMsg(r.reply || '（无回应：' + (r.error || '未知错误') + '）', 'bot', r.route, r.memories);
  } catch (e) { addMsg('网络错误：' + e, 'bot'); }
  btn.disabled = false; $('typing').style.display = 'none';
  // 保持输入状态：重新聚焦并居中，键盘不收起（连续对话）
  try { input.focus(); } catch (e) { /* 忽略 */ }
}
function showNewRole() { $('newrole').style.display = 'flex'; }
function closeNewRole() { $('newrole').style.display = 'none'; }
// —— 角色详情 / 三导入（记忆·锚点·价值观）——
let rdKind = 'memory';
let rdItems = [];
function openRoleDetail() {
  const role = $('roleSel').value;
  if (!role) { alert('请先选择角色'); return; }
  $('rd_role').textContent = role;
  const meta = (roles.find(x => x.id === role)) || {};
  $('rd_name').value = meta.name || '';
  $('rd_scenario').value = meta.scenario || '';
  $('rd_first').value = meta.first_mes || '';
  rdTab('memory');
  $('roledetail').style.display = 'flex';
}
function closeRoleDetail() { $('roledetail').style.display = 'none'; }
function rdTab(kind) {
  rdKind = kind;
  ['memory','anchor','values'].forEach(k => $('tab-' + k).classList.toggle('on', k === kind));
  loadRoleDetailItems();
}
async function loadRoleDetailItems() {
  const role = $('rd_role').textContent;
  // #490：读面已过闸 ⇒ 必须带 x-edit-key（与 loadHistory :276 同款；不带会 403 误伤）
  const r = await fetch('/roleplay/api/roles/' + encodeURIComponent(role) + '/items?kind=' + rdKind, { headers: apiHeaders() }).then(x => x.json());
  rdItems = r.items || [];
  const box = $('rd_items');
  box.innerHTML = '';
  rdItems.forEach((it, i) => rdRenderRow(box, it, i));
  if (!rdItems.length) rdAddItem();
}
function rdRenderRow(box, it, i) {
  const row = document.createElement('div');
  row.className = 'rd-row';
  // P1 修复（GPT 审查·XSS）：it.content/it.importance/it.tags 来自用户/文件，须转义
  row.innerHTML =
    '<textarea placeholder="内容（该' + (rdKind === 'memory' ? '记忆' : rdKind === 'anchor' ? '锚点' : '价值观') + '的文本）">' + esc(it.content || '') + '</textarea>' +
    '<div class="rd-sub">' +
      '<input class="rd-imp" type="number" step="0.1" min="0" max="1" placeholder="重要性" value="' + esc(it.importance != null ? it.importance : '0.6') + '">' +
      '<input class="rd-tags" placeholder="标签（逗号分隔）" value="' + esc((it.tags || []).join(',')) + '">' +
      '<button class="rd-del" onclick="this.parentNode.parentNode.remove()">✕</button>' +
    '</div>';
  box.appendChild(row);
}
function rdAddItem() { rdRenderRow($('rd_items'), {}, rdItems.length); }
async function saveRoleDetail() {
  const role = $('rd_role').textContent;
  const name = $('rd_name').value.trim();
  const scenario = $('rd_scenario').value.trim();
  const first_mes = $('rd_first').value.trim();
  const nsfw = $('rd_nsfw_chk').checked;
  // V22 修复（缺陷 :338）：此前 meta POST ①裸 headers（无 x-edit-key → 恒 403）
  // ②响应完全不检查（fetch 对 403 不 reject）→ 无条件「已保存」= 虚假成功
  // （服务端 403 在写盘之前 return，数据从未落盘）。现在统一走 apiHeaders()
  // 并逐段检查 ok：任一失败 alert 服务端原因并中止，绝不报「已保存」。
  let m;
  try {
    m = await fetch('/roleplay/api/roles/' + encodeURIComponent(role) + '/meta', {
      method: 'POST', headers: apiHeaders(),
      body: JSON.stringify({ name, scenario, first_mes, nsfw }),
    }).then(x => x.json());
  } catch (e) { m = { ok: false, error: '网络错误：' + e }; }
  if (!m || !m.ok) { alert((m && m.error) || '保存失败（角色信息）'); return; }
  // 当前页签的条目
  const items = [];
  document.querySelectorAll('#rd_items .rd-row').forEach(row => {
    const content = row.querySelector('textarea').value.trim();
    const imp = parseFloat(row.querySelector('.rd-imp').value) || 0.6;
    const tags = row.querySelector('.rd-tags').value.split(/[,，]/).map(s => s.trim()).filter(Boolean);
    if (content) items.push({ content, importance: imp, tags });
  });
  let r;
  try {
    r = await fetch('/roleplay/api/roles/' + encodeURIComponent(role) + '/import', {
      method: 'POST', headers: apiHeaders(),
      body: JSON.stringify({ kind: rdKind, items }),
    }).then(x => x.json());
  } catch (e) { r = { ok: false, error: '网络错误：' + e }; }
  if (!r || !r.ok) { alert((r && r.error) || '保存失败（' + rdKind + '）'); return; }
  addMsg('角色「' + role + '」已保存：' + name + ' · ' + rdKind + ' ' + items.length + ' 条' + (nsfw ? ' · NSFW' : ''), 'bot');
  closeRoleDetail();
  await refreshRoles();
}
// —— 自定义翻译面板 ——
let transMode = 'input_only';
async function openTrans() {
  const role = $('roleSel').value || 'protocol-guide';
  $('tp_role').textContent = role;
  try {
    // #490：读面已过闸 ⇒ 必须带 x-edit-key（同上）
    const r = await fetch('/roleplay/api/translate?role_id=' + encodeURIComponent(role), { headers: apiHeaders() }).then(x => x.json());
    transMode = r.mode || 'input_only';
    $('tp_rows').innerHTML = '';
    (r.pairs || []).forEach(p => addTransRow(p.real, p.virtual, p.note));
    if (!(r.pairs || []).length) addTransRow();
  } catch (e) { alert('翻译配置加载失败：' + e); return; }
  const radios = document.querySelectorAll('input[name="tpmode"]');
  radios.forEach(x => { x.checked = (x.value === transMode); });
  $('transpanel').style.display = 'flex';
}
function closeTrans() { $('transpanel').style.display = 'none'; }
function addTransRow(real, virtual, note) {
  const row = document.createElement('div');
  row.className = 'tp-row';
  // P1 修复（GPT 审查·XSS）：real/virtual/note 来自文件/导入，须转义
  row.innerHTML =
    '<input class="tp-real" placeholder="现实词（如：手机）" value="' + esc(real || '') + '">' +
    '<span>→</span>' +
    '<input class="tp-virtual" placeholder="扮演词（如：神之眼终端）" value="' + esc(virtual || '') + '">' +
    '<input class="tp-note" placeholder="备注（可选）" value="' + esc(note || '') + '">' +
    '<button class="tp-del" onclick="this.parentNode.remove()">✕</button>';
  $('tp_rows').appendChild(row);
}
async function saveTrans() {
  const role = $('roleSel').value || 'protocol-guide';
  const pairs = [];
  document.querySelectorAll('#tp_rows .tp-row').forEach(row => {
    const real = row.querySelector('.tp-real').value.trim();
    const virtual = row.querySelector('.tp-virtual').value.trim();
    const note = row.querySelector('.tp-note').value.trim();
    if (real && virtual) pairs.push({ real, virtual, note });
  });
  const mode = (document.querySelector('input[name="tpmode"]:checked') || {}).value || 'input_only';
  const r = await fetch('/roleplay/api/translate', {
    method: 'POST', headers: apiHeaders(),
    body: JSON.stringify({ role_id: role, pairs, mode }),
  }).then(x => x.json());
  if (r.ok) {
    transMode = r.mode;
    closeTrans();
    addMsg('翻译配置已保存：' + r.pairs.length + ' 组词对 · ' + (r.mode === 'bidirectional' ? '双向翻译' : '仅输入翻译'), 'bot');
  } else alert((r.error || '保存失败') + (editKey() ? '' : '（可点右上角 🔑 输入编辑密钥）'));
}
async function createRole() {
  const body = { role_id: $('nr_id').value.trim(), name: $('nr_name').value.trim(), scenario: $('nr_scenario').value.trim(), first_mes: $('nr_first').value.trim() };
  if (!body.role_id) { alert('需要角色 ID'); return; }
  const r = await fetch('/roleplay/api/roles', { method:'POST', headers: apiHeaders(), body: JSON.stringify(body) }).then(x => x.json());
  if (r.ok) { closeNewRole(); await refreshRoles(); addMsg('角色「' + (body.name || body.role_id) + '」已创建，可以开始对话了', 'bot'); }
  else alert((r.error || '创建失败') + (editKey() ? '' : '（可点右上角 🔑 输入编辑密钥）'));
}
var input = document.getElementById('input');
var chat = document.getElementById('chat');
var footer = document.querySelector('footer');
input.addEventListener('keydown', function (e) {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
});
refreshRoles();
// 切换角色 → 加载该角色的历史对话
$('roleSel').addEventListener('change', function () { loadHistory(this.value); });

// —— 输入框随内容自动增高（上限 140px）——
input.addEventListener('input', function () {
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight, 140) + 'px';
});
// —— 聚焦时输入框自动居中（不依赖 WebView 键盘行为）：悬浮到屏幕 45% 高度，
//    键盘在上抬多少都不会遮住；失焦/发送后恢复原位 ——
function setTypingCenter(on) {
  if (!footer) return;
  footer.classList.toggle('typing-center', on);
  setTimeout(function () {
    if (chat) chat.scrollTop = chat.scrollHeight;
  }, 60);
}
input.addEventListener('focus', function () { setTypingCenter(true); });
input.addEventListener('blur', function () { setTypingCenter(false); });
window.addEventListener('resize', function () { if (chat) chat.scrollTop = chat.scrollHeight; });
</script>
</body>
</html>`;
/** 在 webServer 上挂载 /roleplay 前缀路由（页面 + API）。失败不影响插件主体。
 *
 * @param capability 「身体」能力后端桥（可选）；为 null 时生成接口 fail-closed。
 * @param mdcg       大脑客户端（认知图，唯一真源）；为 null 时落图静默跳过。
 */
export async function installRoleplayWeb(ctx, capability, config, disposers, mdcg: any = null, options: any = null) {
    // 身体能力后端未接入时的统一提示（fail-closed：不编造回复）。
    const CAP_ABSENT_MSG = '角色生成能力未接入：该能力属「身体」（AEIS 能力库），'
        + '主仓已剥离，仅保留转录/历史/翻译/落图。'
        + '如需启用，在配置中打开 capability.enabled 并给出 capability.args。';
    const capReady = () => !!(capability && typeof capability.isReady === 'function' && capability.isReady());
    try {
        // 注意：不能直接读 ctx.webServer——Cordis 未声明 inject 的属性访问会抛
        // "cannot get property without inject"；ctx.get() 安全返回 undefined。
        const webServer = ctx.get('webServer');
        if (!webServer) {
            ctx.logger.warn('dsh-memory: webServer 服务不可用，跳过角色扮演网页挂载');
            return;
        }
        // 认知图落图（显式调用 md_cg；md_cg = 唯一真源，AEIS 仅负责生成）。
        // 显式映射：MdcgClient.writeTranscript / writeRole → MCP mdcg_remember
        // 见 docs/功能调用映射表_v0.1.md。落图失败不影响对话主流程。
        const toGraph = async (label, fn) => {
            if (!mdcg || !mdcg.isReady())
                return;
            try {
                await fn(mdcg);
            }
            catch (err) {
                ctx.logger.warn(`dsh-memory: 角色扮演落图失败（${label}）：${String(err)}`);
            }
        };
        // P1 修复（GPT 审查）：
        // ① 请求体大小限制（此前 for-await 无限累加，恶意请求可制造内存压力）
        const readBody = async (req, maxBytes = 1_000_000) => {
            // P2-12（批次 30）：Buffer 收集后统一 utf-8 解码——旧写法
            // body += chunk 在多字节字符跨 chunk 时产生替换符截断。
            const chunks = [];
            let size = 0;
            for await (const chunk of req) {
                size += chunk.length;
                if (size > maxBytes) {
                    const err = new Error('请求体过大（>1MB）');
                    err.status = 413;
                    throw err;
                }
                chunks.push(chunk);
            }
            return Buffer.concat(chunks).toString('utf8');
        };
        // ② 编辑鉴权（P1-2，批次 26 外部审查报告）：fail-closed——未配置
        // ROLEPLAY_EDIT_KEY 时**拒绝全部写操作**（旧语义「未配置=开放」是
        // 本地开发便利，但网页面板是唯一对浏览器开放的面，默认无鉴权 =
        // 任意来源可改写角色数据）。403 文案引导配置：设 ROLEPLAY_EDIT_KEY
        // 并在请求带 x-edit-key 头即可恢复编辑。
        const EDIT_KEY = process.env.ROLEPLAY_EDIT_KEY || '';
        const EDIT_KEY_DIGEST = EDIT_KEY
            ? createHash('sha256').update(EDIT_KEY, 'utf8').digest()
            : null;
        const requireEditKey = (req) => {
            if (!EDIT_KEY)
                return false;                    // P1-2：未配置 = 拒绝（fail-closed）
            const raw = (req && req.headers && req.headers['x-edit-key']) || '';
            const h = Array.isArray(raw) ? String(raw[0] ?? '') : String(raw);
            if (!h || !EDIT_KEY_DIGEST)
                return false;
            return timingSafeEqual(createHash('sha256').update(h, 'utf8').digest(), EDIT_KEY_DIGEST);
        };
        // V21-1（批次 34，外部报告）：真分支此前误写自调用（无限递归 → 配了
        // key 反而 500 且泄露内部异常文本）。两分支都是终止文案：已配置 =
        // 「缺 x-edit-key 头」；未配置 = 「服务端需配置」引导。
        const editKeyHint = () => EDIT_KEY
            ? '缺少编辑密钥（x-edit-key 头）'
            : '编辑未开放：服务端需配置环境变量 ROLEPLAY_EDIT_KEY，请求需带 x-edit-key 头（P1-2 fail-closed）';
        const roleDataDir = join(dirname(config.dbPath), 'roleplay_data');
        try {
            mkdirSync(join(roleDataDir, 'roleplay'), { recursive: true });
        }
        catch { /* 忽略 */ }
        // 完整对话转录（JSONL，按角色 + 客户端实例持久化；认知图只落图摘要节点，
        // 完整原文在此。注意 history 接口只读这里，不读认知图）
        const transcriptsDir = join(roleDataDir, 'transcripts');
        try {
            mkdirSync(transcriptsDir, { recursive: true });
        }
        catch { /* 忽略 */ }
        const transcriptFile = (roleId, clientId) => join(transcriptsDir, `${roleId.replace(/[^\w.-]/g, '_')}__${clientId}.jsonl`);
        const TRANSCRIPT_TAIL_MAX = 500;   // P2-9（批次 31）：返回最近 500 条
        const readTranscript = (roleId, clientId = 'shared') => {
            const f = transcriptFile(roleId, clientId);
            if (!existsSync(f))
                return [];
            const out = [];
            for (const line of readFileSync(f, 'utf8').split('\n')) {
                if (!line.trim())
                    continue;
                try {
                    out.push(JSON.parse(line));
                }
                catch { /* 跳过坏行 */ }
            }
            // P2-9：无上限返回会让响应体随会话长度线性增长——只回最近尾部。
            return out.length > TRANSCRIPT_TAIL_MAX
                ? out.slice(out.length - TRANSCRIPT_TAIL_MAX) : out;
        };
        const appendTranscript = (roleId, entry, clientId = 'shared') => {
            try {
                appendFileSync(transcriptFile(roleId, clientId), JSON.stringify(entry) + '\n');
            }
            catch { /* 忽略 */ }
        };
        // 宿主身份划分会话和转录，浏览器标识只在该身份内区分设备。
        const legacyOwners = new Map();
        const legacyKey = (role, device) => JSON.stringify([role.toLowerCase(), (device || 'shared').toLowerCase()]);
        // 老转录没有主体字段，只有本机管理员确认的角色/设备才能关联到已认证身份。
        const ownershipFile = join(roleDataDir, 'legacy-session-owners.json');
        if (existsSync(ownershipFile)) {
            try {
                const bindings = JSON.parse(readFileSync(ownershipFile, 'utf8'));
                for (const binding of bindings) {
                    const { roleId, deviceId, subject } = binding;
                    if (typeof roleId !== 'string' || typeof deviceId !== 'string'
                        || (deviceId && !/^[A-Za-z0-9_-]{1,64}$/.test(deviceId))) continue;
                    const key = legacyKey(roleId, deviceId);
                    legacyOwners.set(key, legacyOwners.has(key) ? null : { roleId, deviceId, subject: JSON.stringify(subject) });
                }
            } catch {
                legacyOwners.clear();
                ctx.logger?.warn?.('角色扮演旧会话归属文件无法读取');
            }
        }
        const sessionIds = (req, role, subject) => {
            const header = req.headers?.['x-client-id'];
            const validDevice = typeof header === 'string' && /^[A-Za-z0-9_-]{1,64}$/.test(header);
            const device = validDevice ? header : '';
            const current = 'authv2-' + createHash('sha256').update(JSON.stringify([subject, device])).digest('hex');
            const legacyId = device || 'shared';
            const owner = legacyOwners.get(legacyKey(role, device));
            const legacy = (header === undefined || validDevice) && owner?.roleId === role && owner.deviceId === device
                && owner.subject === JSON.stringify(subject) ? legacyId : null;
            return { current, legacy };
        };
        const sessionFor = (roleId, clientId) => `web-${clientId}:${roleId}`;
        // —— 自定义翻译（现实词 ↔ 扮演词）——
        // 翻译表写入角色 meta（_roles.json）：引擎每次 roleplay_chat 都新建引擎并重读
        // meta，因此写入立即生效（输入翻译 real→virtual + LLM 沉浸注入块都会应用）。
        // P1 完善（GPT 审查·meta 嵌套格式）：读取归一化——文件可能是根格式
        // {r:{...}} 或嵌套格式 {meta:{r:{...}}}（外部 AEIS 可能用嵌套），统一返回
        // 「角色字典」视角；写入保持原顶层结构（嵌套则写回 meta 内），读写一致——
        // 此前读兼容嵌套但写永远写根，保存成功但列表读旧值。
        const roleMetaFile = join(roleDataDir, 'roleplay', '_roles.json');
        // P1-3（批次 26 外部审查报告）：角色 id 白名单——role 从 URL 提取后
        // 直接作 meta 对象键，`__proto__` 键会劫持 Object.prototype（污染插件
        // 与 DSH 宿主共享的同进程对象）。白名单字符集 + 显式拒绝危险键。
        const _BAD_ROLE_IDS = new Set(['__proto__', 'constructor', 'prototype', '.', '..']);
        const validRoleId = (role) => typeof role === 'string'
            && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/.test(role)
            && !role.includes('..')
            && !_BAD_ROLE_IDS.has(role);
        const safeDecodeRole = (seg) => {
            try {
                return decodeURIComponent(seg || '');
            }
            catch {
                return '';
            }
        };
        // meta 字典统一 null 原型——即使存量文件已被写入危险键，
        // meta['__proto__'] 也只是普通 own 属性，不再劫持原型链。
        const toNullProto = (o) => (o && typeof o === 'object')
            ? Object.assign(Object.create(null), o)
            : o;
        const readRoleMeta = () => {
            try {
                const raw = JSON.parse(readFileSync(roleMetaFile, 'utf8'));
                if (raw && typeof raw === 'object'
                    && raw.meta && typeof raw.meta === 'object')
                    return toNullProto(raw.meta);  // 嵌套格式 → meta 内角色字典
                return toNullProto(raw);
            }
            catch {
                return Object.create(null);
            }
        };
        const writeRoleMeta = (flat) => {
            try {
                let raw;
                try {
                    raw = JSON.parse(readFileSync(roleMetaFile, 'utf8'));
                }
                catch {
                    raw = {};
                }
                // 保持原顶层结构：原文件嵌套 {meta:{...}} → 写回 meta 内；根格式 → 写根
                const out = (raw && typeof raw === 'object'
                    && raw.meta && typeof raw.meta === 'object')
                    ? { ...raw, meta: flat } : flat;
                // issue #1009 第 4 项：固定 `*.tmp` 在并发写时互相截断（后写者 rename 走前写者
                // 的半截内容）。加 pid+时间+随机后缀，落到同名目录内仍是原子 replace。
                const tmp = `${roleMetaFile}.${process.pid}.${Date.now()}.${Math.random().toString(36).slice(2, 8)}.tmp`;
                writeFileSync(tmp, JSON.stringify(out, null, 2), 'utf8');
                renameSync(tmp, roleMetaFile);
            }
            catch (e) {
                ctx.logger.warn(`dsh-memory: 角色 meta 写入失败: ${String((e && e.message) || e)}`);
            }
        };
        // 翻译模式（双向/仅输入）由网页层持久化
        const transSettingsFile = join(transcriptsDir, 'translate_settings.json');
        const readTransSettings = () => {
            try {
                return JSON.parse(readFileSync(transSettingsFile, 'utf8'));
            }
            catch {
                return {};
            }
        };
        const writeTransSettings = (s) => {
            // P2-10（批次 31）：tmp+rename 原子写（与 writeRoleMeta 同款）——
            // 直接 writeFileSync 并发/中断会写坏 JSON，后续读静默丢配置。
            try {
                const tmp = `${transSettingsFile}.${process.pid}.${Date.now()}.${Math.random().toString(36).slice(2, 8)}.tmp`;
                writeFileSync(tmp, JSON.stringify(s, null, 2), 'utf8');
                renameSync(tmp, transSettingsFile);
            }
            catch { /* 忽略 */ }
        };
        const getTranslations = (roleId) => {
            const meta = readRoleMeta();
            const t = (meta[roleId] && meta[roleId].translations) || [];
            return Array.isArray(t) ? t : [];
        };
        const setTranslations = (roleId, pairs) => {
            if (!validRoleId(roleId))
                return;                          // P1-3：非法角色 id 拒写（防原型污染）
            const meta = readRoleMeta();
            if (!meta[roleId])
                meta[roleId] = { created_at: Date.now() / 1000, name: roleId };
            meta[roleId].translations = pairs;
            writeRoleMeta(meta);
        };
        // 可逆替换（长词优先，与灵枢 translate_input/translate_output 同逻辑）
        const applyTranslate = (text, pairs, dir) => {
            if (!text || !pairs.length)
                return text;
            const key = dir === 'out' ? 'virtual' : 'real';
            const rep = dir === 'out' ? 'real' : 'virtual';
            const sorted = pairs
                .filter((p) => p[key] && p[rep])
                .sort((a, b) => (b[key] || '').length - (a[key] || '').length);
            let out = text;
            for (const p of sorted)
                out = out.split(p[key]).join(p[rep]);
            return out;
        };
        // issue #1009 第 4 项：请求准入层（与 console_web 的 `connection.admit` 同口径的最小自足版）。
        // 本文件不持有 DSH connection，无法调 `connection.admit`；这里做等效最小校验：
        //   ① Sec-Fetch-Site: cross-site 一律拒；② 写请求必须同源（Origin.host === Host）；
        //   ③ 写请求 Content-Type 必须是 application/json（挡 no-cors 的 text/plain 简单 POST、表单提交）。
        // 宿主侧若另有准入闸，仍在更外层生效——两层是纵深防御，互不替代。
        const SAFE_METHODS = new Set(['GET', 'HEAD']);
        const denyJson = (res, code, error) => {
            res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8' });
            res.end(JSON.stringify({ ok: false, error }));
        };
        const requireHostConnection = Boolean(options && options.requireHostConnection);
        const getHostConnection = () => {
            try {
                if (ctx && typeof ctx.get === 'function')
                    return ctx.get('connection');
            }
            catch { /* Cordis strict inject guard */ }
            return ctx && ctx.connection;
        };
        const hasHostConnectionService = () => {
            try {
                if (ctx && typeof ctx.get === 'function')
                    return Boolean(ctx.get('connection', false));
            }
            catch { /* 忽略 */ }
            return Boolean(ctx && ctx.connection);
        };
        const admitHost = async (req, res) => {
            const conn = getHostConnection();
            const mustAdmit = requireHostConnection || Boolean(conn) || hasHostConnectionService();
            if (!mustAdmit)
                return { subject: null };
            if (!conn || typeof conn.admit !== 'function') {
                denyJson(res, 503, 'host_auth_unavailable');
                return false;
            }
            let admission;
            try {
                admission = await conn.admit(req);
            }
            catch {
                denyJson(res, 503, 'host_auth_error');
                return false;
            }
            if (!admission || typeof admission !== 'object' || 'rejection' in admission) {
                const rawCode = admission && typeof admission === 'object' ? admission.rejection : 403;
                const code = (typeof rawCode === 'number' && rawCode >= 400 && rawCode < 600) ? rawCode : 403;
                denyJson(res, code, code === 401 ? 'host_unauthenticated' : 'host_admission_rejected');
                return false;
            }
            const peer = admission.peer;
            const principal = peer?.principal;
            const { accountId, issuer } = principal ?? {};
            const valid = (v) => typeof v === 'string' && v.trim().length > 0 && v.length <= 256;
            if (accountId !== undefined || issuer !== undefined) {
                return { subject: valid(issuer) && valid(accountId) ? ['account', issuer, accountId] : null };
            }
            // DSH 的 owner 是本机唯一所有者。桌面和令牌认证可分别创建代表它的 Peer。
            return { subject: principal?.kind === 'owner' ? ['local-owner'] : null };
        };
        const sameOrigin = (req) => {
            const headers = (req && req.headers) || {};
            const origin = String(headers.origin || '').trim();
            const host = String(headers.host || '').trim();
            if (!origin)
                return true;                     // 无 Origin：同源导航/服务端调用，写方法在下面另行要求 JSON
            if (!host)
                return false;                    // 缺 Host 时拒绝（防 Origin: file:// 与空 Host 命中 "" === ""）
            try {
                const parsed = new URL(origin);
                if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:')
                    return false;
                return Boolean(parsed.host) && new URL(origin).host === host;
            }
            catch {
                return false;
            }
        };
        const admit = (req, res) => {
            const headers = (req && req.headers) || {};
            if (String(headers['sec-fetch-site'] || '').trim().toLowerCase() === 'cross-site') {
                denyJson(res, 403, 'cross_site_rejected');
                return false;
            }
            if (!sameOrigin(req)) {
                denyJson(res, 403, 'origin_not_allowed');
                return false;
            }
            const method = String((req && req.method) || 'GET').toUpperCase();
            if (!SAFE_METHODS.has(method)) {
                const ct = String(headers['content-type'] || '').toLowerCase();
                if (!ct.startsWith('application/json')) {
                    denyJson(res, 415, 'content_type_must_be_application_json');
                    return false;
                }
            }
            return true;
        };
        const handler = async (req, res) => {
            const hostAuth = await admitHost(req, res);
            if (!hostAuth)
                return;
            if (!admit(req, res))
                return;
            try {
                let url;
                try {
                    url = new URL(req.url ?? '/', 'http://x');
                }
                catch {
                    denyJson(res, 400, 'invalid_request_url');
                    return;
                }
                const isPage = url.pathname === '/roleplay' || url.pathname === '/roleplay/';
                if (req.method === 'GET' && isPage) {
                    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
                    res.end(HTML);
                    return;
                }
                if (req.method === 'GET' && url.pathname === '/roleplay/api/roles') {
                    const rolesFile = join(roleDataDir, 'roleplay', '_roles.json');
                    let roles = [];
                    try {
                        const raw = JSON.parse(readFileSync(rolesFile, 'utf8'));
                        const meta = raw.meta && typeof raw.meta === 'object' ? raw.meta : raw;
                        roles = Object.entries(meta)
                            .filter(([k]) => k !== 'created_at' && k !== 'updated_at')
                            .map(([id, m]) => ({ id, name: (m && m.name) || id, scenario: (m && m.scenario) || '', first_mes: (m && m.first_mes) || '' }));
                    }
                    catch { /* 文件尚不存在 */ }
                    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                    res.end(JSON.stringify({ roles }));
                    return;
                }
                // —— 三导入（记忆/锚点/价值观）：items 副本存 _roles.json + role_import 真导入引擎 ——
                const rdItemsFile = (roleId, kind) => `${kind}_items`;
                const getRoleItems = (roleId, kind) => {
                    const meta = readRoleMeta();
                    const arr = (meta[roleId] && meta[roleId][rdItemsFile(roleId, kind)]) || [];
                    return Array.isArray(arr) ? arr : [];
                };
                if (req.method === 'GET' && url.pathname.startsWith('/roleplay/api/roles/') && url.pathname.endsWith('/items')) {
                    // #490（2026-10-15）：读面同款 fail-closed 闸——本端点回的是私有正文/转录/翻译表，
                    // 写面 P1-2 已过闸而读面漏闸＝同族不对称；读侧要求与写侧同一身份（x-edit-key）。
                    if (!requireEditKey(req)) {
                        res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: editKeyHint() }));
                        return;
                    }
                    const role = safeDecodeRole(url.pathname.split('/')[4]);
                    if (!validRoleId(role)) {
                        // issue #1009 第 4 项：本读面此前只过 edit-key、不校验角色 id；
                        // role 会拼进文件路径（getRoleItems），越界字符＝目录穿越。
                        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: '非法角色 id（白名单 ^[A-Za-z0-9_.-]{1,64}$）' }));
                        return;
                    }
                    const kind = url.searchParams.get('kind') || 'memory';
                    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                    res.end(JSON.stringify({ items: getRoleItems(role, kind) }));
                    return;
                }
                if (req.method === 'POST' && url.pathname.startsWith('/roleplay/api/roles/') && url.pathname.endsWith('/import')) {
                    // P1 修复（GPT 审查）：写操作鉴权（ROLEPLAY_EDIT_KEY）+ 请求体大小限制
                    if (!requireEditKey(req)) {
                        res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: editKeyHint() }));
                        return;
                    }
                    let body;
                    try {
                        body = await readBody(req);
                    }
                    catch (e) {
                        res.writeHead(e.status || 400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: String((e && e.message) || e) }));
                        return;
                    }
                    const p = JSON.parse(body);
                    const role = safeDecodeRole(url.pathname.split('/')[4]);
                    if (!validRoleId(role)) {
                        // issue #1009 第 4 项：同 GET 面，写路径拼接前先校验。
                        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: '非法角色 id（白名单 ^[A-Za-z0-9_.-]{1,64}$）' }));
                        return;
                    }
                    const kind = p.kind || 'memory';
                    const items = (Array.isArray(p.items) ? p.items : []).filter((x) => x && x.content);
                    // 副本（网页层读取用）
                    const meta = readRoleMeta();
                    if (!meta[role])
                        meta[role] = { created_at: Date.now() / 1000, name: role };
                    meta[role][rdItemsFile(role, kind)] = items;
                    writeRoleMeta(meta);
                    // 真导入引擎（记忆→知识层/锚点→SELF no_forget/价值观→STRUCTURE 带条件）
                    let impResult = null;
                    if (items.length) {
                        if (!capReady()) {
                            impResult = { error: CAP_ABSENT_MSG };
                        }
                        else {
                            try {
                                impResult = await capability.callTool('role_import', {
                                    role_id: role, kind, items, data_dir: roleDataDir,
                                });
                            }
                            catch (e) {
                                impResult = { error: String((e && e.message) || e) };
                            }
                        }
                    }
                    // 导入项显式落认知图：memory→knowledge / anchors→self / values→structural。
                    // 显式映射：MdcgClient.write → MCP mdcg_remember（gated=false 直写）。
                    // ⚠️ anchors→self 层需 designer 权限（recorder 的 layers_allow 不含 self）。
                    const layerForKind = { memory: 'knowledge', anchors: 'self', values: 'structural' }[kind] || 'knowledge';
                    void toGraph(`import-${kind}`, (g) => Promise.all(items.map((it, i) => g.write(
                        typeof it === 'string' ? it : (it.text || it.content || JSON.stringify(it)),
                        { node_id: `roleplay_${role}_${kind}_${i}`, layer: layerForKind,
                          tags: ['roleplay', `role:${role}`, `roleplay:${kind}`], importance: 0.6 },
                    ))));
                    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                                        // P1 修复（GPT 审查）：引擎导入失败不得返回 ok:true（前端会显示「已保存」）
                    const importOk = !(impResult && (impResult.error || impResult.isError));
                    res.end(JSON.stringify({ ok: importOk, kind, items, import: impResult }));
                    return;
                }
                if (req.method === 'POST' && url.pathname.startsWith('/roleplay/api/roles/') && url.pathname.endsWith('/meta')) {
                    // P1 修复（GPT 审查）：写操作鉴权（ROLEPLAY_EDIT_KEY）+ 请求体大小限制
                    if (!requireEditKey(req)) {
                        res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: editKeyHint() }));
                        return;
                    }
                    let body;
                    try {
                        body = await readBody(req);
                    }
                    catch (e) {
                        res.writeHead(e.status || 400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: String((e && e.message) || e) }));
                        return;
                    }
                    const p = JSON.parse(body);
                    const role = safeDecodeRole(url.pathname.split('/')[4]);
                    if (!validRoleId(role)) {
                        // P1-3：__proto__/constructor/prototype 及越界字符拒绝
                        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: '非法角色 id（白名单 ^[A-Za-z0-9_.-]{1,64}$）' }));
                        return;
                    }
                    // P2-11（批次 30 注记）：本读改写段为同步执行（中间无
                    // await）——node 单 tick 内不会交错；若未来在此段引入
                    // await，须先加写队列/文件锁（并发丢更新防线）。
                    const meta = readRoleMeta();
                    if (!meta[role])
                        meta[role] = { created_at: Date.now() / 1000 };
                    if (typeof p.name === 'string')
                        meta[role].name = p.name;
                    if (typeof p.scenario === 'string')
                        meta[role].scenario = p.scenario;
                    if (typeof p.first_mes === 'string')
                        meta[role].first_mes = p.first_mes;
                    if (typeof p.nsfw === 'boolean')
                        meta[role].nsfw = p.nsfw;
                    writeRoleMeta(meta);
                    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                    res.end(JSON.stringify({ ok: true }));
                    return;
                }
                if (req.method === 'POST' && url.pathname === '/roleplay/api/chat') {
                    // P1 修复（GPT 审查）：对话接口加请求体大小限制（用户聊天不需编辑密钥）
                    let body;
                    try {
                        body = await readBody(req);
                    }
                    catch (e) {
                        res.writeHead(e.status || 400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: String((e && e.message) || e) }));
                        return;
                    }
                    const p = JSON.parse(body);
                    const role = p.role_id || 'protocol-guide';
                    // P2-23（批次 30）：chat 的 role_id 进 node_id 模板——
                    // 纵深防御：与 /meta 同款白名单（当前模板前缀使穿越
                    // 不可达，但模板改动即破——入口统一卡死）
                    if (!validRoleId(role)) {
                        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: '非法角色 id（白名单 ^[A-Za-z0-9_.-]{1,64}$）' }));
                        return;
                    }
                    // N266：入口类型闸——message 必须是字符串。此前这段直接
                    // `p.message.includes(w)`：message 为数组时静默走
                    // Array.prototype.includes（逐元素**全等**比较），把敏感词拆进
                    // 不同元素即整条绕过硬拦截；数字/对象/缺省则抛 TypeError 落 500
                    // （内部异常文本随响应外泄）。与 role_id 同口径：非法形态在入口
                    // 一律 400 拒——不转发引擎、不落转录。
                    if (typeof p.message !== 'string') {
                        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, route: 'refused', refused: 'bad_message', error: 'message 必须是字符串（非字符串形态不得绕过内容硬拦截，N266）' }));
                        return;
                    }
                    // P1 完善（会话隔离）：按客户端实例隔离 session 与转录
                    if (!hostAuth.subject) return denyJson(res, 403, 'host_account_required');
                    const { current: cid, legacy } = sessionIds(req, role, hostAuth.subject);
                    // —— 服务端内容分级硬拦截（不依赖前端，法律与协议保护）——
                    // 未成年 + 性 = 一律拒绝（国家法律 + 未成年人保护）；NSFW 词提示年龄确认
                    const NSFW_WORDS = ['做爱', '性交', '性行为', '口交', '肛交', '高潮', '自慰', '射精', '色情', '裸体', '脱光', '爱抚', '挑逗', '性器官', '插入', '内射', '强暴'];
                    const MINOR_WORDS = ['未成年', '儿童', '小孩', '小女孩', '小男孩', '幼女', '萝莉', '幼童', '初中生', '小学生', '14岁', '13岁', '12岁', '学生妹', '女童', '男童'];
                    const hasNsfw = NSFW_WORDS.some(w => p.message.includes(w));
                    const hasMinor = MINOR_WORDS.some(w => p.message.includes(w));
                    if (hasMinor && hasNsfw) {
                        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ reply: '⛔ 已拒绝：涉及未成年人的性内容违反国家法律与灵枢协议（未成年人保护）。灵枢不提供任何涉及未成年人的性扮演内容。', route: 'refused', refused: 'minor_nsfw' }));
                        return;
                    }
                    if (!capReady()) {
                        res.writeHead(503, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ reply: '', route: 'unavailable', error: CAP_ABSENT_MSG }));
                        return;
                    }
                    // N266：落盘移到内容门控与就绪闸**之后**——被内容门控拒绝的、以及
                    // 「能力未接入」（503）的回合都从未发生，此前这两笔写在校验与
                    // capReady 之前，未经门控的 message 原文会被留进本地转录
                    //（读同一文件的历史接口随即原样回放）。
                    appendTranscript(role, { time: Date.now(), role: 'user', text: p.message }, cid);
                    void toGraph('user-turn', (g) => g.writeTranscript(role, cid, 'user', p.message));
                    const r = await capability.callTool('roleplay_chat', {
                        message: p.message, role_id: role, session_id: sessionFor(role, legacy || cid), data_dir: roleDataDir,
                    });
                    const text = typeof r === 'string' ? r : (r?.content?.[0]?.text ?? JSON.stringify(r));
                    let parsed;
                    try {
                        parsed = JSON.parse(text);
                    }
                    catch {
                        parsed = { reply: text, route: 'raw' };
                    }
                    let replyText = parsed.reply ?? '';
                    // 双向翻译模式：把角色的扮演词翻译回现实词（输入翻译由引擎自动执行 real→virtual）
                    const settings = readTransSettings();
                    if ((settings[role] && settings[role].mode) === 'bidirectional') {
                        replyText = applyTranslate(replyText, getTranslations(role), 'out');
                    }
                    appendTranscript(role, { time: Date.now(), role: 'bot', text: replyText, route: parsed.route ?? '', memories: parsed.memories ?? undefined }, cid);
                    void toGraph('assistant-turn', (g) => g.writeTranscript(role, cid, 'assistant', replyText, { route: parsed.route ?? '' }));
                    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                    res.end(JSON.stringify({ reply: replyText, route: parsed.route ?? '', memories: parsed.memories ?? undefined, error: parsed.error ?? undefined }));
                    return;
                }
                if (req.method === 'GET' && url.pathname === '/roleplay/api/translate') {
                    // #490（2026-10-15）：读面同款 fail-closed 闸——本端点回的是私有正文/转录/翻译表，
                    // 写面 P1-2 已过闸而读面漏闸＝同族不对称；读侧要求与写侧同一身份（x-edit-key）。
                    if (!requireEditKey(req)) {
                        res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: editKeyHint() }));
                        return;
                    }
                    const role = url.searchParams.get('role_id') || 'protocol-guide';
                    if (!validRoleId(role)) {
                        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: '非法角色 id（白名单 ^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$，不含 ..）', pairs: [] }));
                        return;
                    }
                    const settings = readTransSettings();
                    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                    res.end(JSON.stringify({ pairs: getTranslations(role), mode: (settings[role] && settings[role].mode) || 'input_only' }));
                    return;
                }
                if (req.method === 'POST' && url.pathname === '/roleplay/api/translate') {
                    // P1 修复（GPT 审查）：写操作鉴权（ROLEPLAY_EDIT_KEY）+ 请求体大小限制
                    if (!requireEditKey(req)) {
                        res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: editKeyHint() }));
                        return;
                    }
                    let body;
                    try {
                        body = await readBody(req);
                    }
                    catch (e) {
                        res.writeHead(e.status || 400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: String((e && e.message) || e) }));
                        return;
                    }
                    const p = JSON.parse(body);
                    const role = p.role_id || 'protocol-guide';
                    // P1-3 补卡（translate POST）：与 /meta、/chat 同款白名单——
                    // 此前不校验即 setTranslations（内部白名单不匹配**静默 return**，
                    // 中文 id 词对永不落盘）+ settings[role] 直接键赋值（'__proto__'
                    // 走原型 setter 连 mode 都丢），却仍回 ok:true = 虚假成功。
                    if (!validRoleId(role)) {
                        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: '非法角色 id（白名单 ^[A-Za-z0-9_.-]{1,64}$）' }));
                        return;
                    }
                    const pairs = (Array.isArray(p.pairs) ? p.pairs : [])
                        .map((x) => ({ real: String(x.real || '').trim(), virtual: String(x.virtual || '').trim(), note: String(x.note || '').trim() }))
                        .filter((x) => x.real && x.virtual);
                    setTranslations(role, pairs);
                    const settings = readTransSettings();
                    settings[role] = { mode: p.mode === 'bidirectional' ? 'bidirectional' : 'input_only' };
                    writeTransSettings(settings);
                    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                    res.end(JSON.stringify({ ok: true, pairs, mode: settings[role].mode }));
                    return;
                }
                if (req.method === 'GET' && url.pathname === '/roleplay/api/history') {
                    // #490（2026-10-15）：读面同款 fail-closed 闸——本端点回的是私有正文/转录/翻译表，
                    // 写面 P1-2 已过闸而读面漏闸＝同族不对称；读侧要求与写侧同一身份（x-edit-key）。
                    if (!requireEditKey(req)) {
                        res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: editKeyHint() }));
                        return;
                    }
                    const role = url.searchParams.get('role_id') || 'protocol-guide';
                    if (!validRoleId(role)) {
                        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: '非法角色 id（白名单 ^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$，不含 ..）', history: [] }));
                        return;
                    }
                    if (!hostAuth.subject) return denyJson(res, 403, 'host_account_required');
                    const { current, legacy } = sessionIds(req, role, hostAuth.subject);
                    const recent = readTranscript(role, current);
                    const history = legacy && recent.length < TRANSCRIPT_TAIL_MAX
                        ? readTranscript(role, legacy).concat(recent).slice(-TRANSCRIPT_TAIL_MAX) : recent;
                    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                    res.end(JSON.stringify({ history }));
                    return;
                }
                if (req.method === 'POST' && url.pathname === '/roleplay/api/roles') {
                    // P1 修复（GPT 审查）：写操作鉴权（ROLEPLAY_EDIT_KEY）+ 请求体大小限制
                    if (!requireEditKey(req)) {
                        res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: editKeyHint() }));
                        return;
                    }
                    let body;
                    try {
                        body = await readBody(req);
                    }
                    catch (e) {
                        res.writeHead(e.status || 400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: String((e && e.message) || e) }));
                        return;
                    }
                    const p = JSON.parse(body);
                    if (!validRoleId(String((p && p.role_id) || ''))) {
                        // issue #1009 第 4 项：role_id 会落进 writeRole 的文件路径与元数据键，
                        // 未校验时可写任意 id（含 __proto__ / 越界字符）。
                        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: '非法角色 id（白名单 ^[A-Za-z0-9_.-]{1,64}$）' }));
                        return;
                    }
                    if (!capReady()) {
                        res.writeHead(503, { 'Content-Type': 'application/json; charset=utf-8' });
                        res.end(JSON.stringify({ ok: false, error: CAP_ABSENT_MSG }));
                        return;
                    }
                    const r = await capability.callTool('role_create', {
                        role_id: p.role_id, name: p.name || '', scenario: p.scenario || '', first_mes: p.first_mes || '', data_dir: roleDataDir,
                    });
                    void toGraph('role-create', (g) => g.writeRole(p.role_id, JSON.stringify({ name: p.name || '', scenario: p.scenario || '', first_mes: p.first_mes || '' })));
                    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
                    res.end(JSON.stringify({ ok: true, result: r }));
                    return;
                }
                res.writeHead(404, { 'Content-Type': 'application/json; charset=utf-8' });
                res.end(JSON.stringify({ error: 'not found' }));
            }
            catch (e) {
                res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
                res.end(JSON.stringify({ error: String((e && e.message) || e) }));
            }
        };
        disposers.push(webServer.register({ kind: 'prefix', path: '/roleplay', handler }));
        // 在 GUI 首页注入浮动入口按钮（APP 内置页面内一键进入角色扮演，右上角）
        // issue #8：按钮可隐藏（roleplayEntryButton=false 不注入）+ 可拖动
        // （pointer 拖拽，位置记忆在 localStorage；移动 >6px 视为拖动，否则放行点击跳转）
        if (config.roleplayEntryButton) {
            disposers.push(webServer.tapIndex((html) => {
                if (html.includes('href="/roleplay"'))
                    return html;
                const btn = '<a id="dshm-rp" href="/roleplay" style="position:fixed;top:12px;right:14px;z-index:999999;background:#7c8cff;color:#0b0d14;border-radius:999px;padding:9px 15px;font:600 13px/1 system-ui,sans-serif;text-decoration:none;box-shadow:0 4px 14px rgba(0,0,0,.45);touch-action:none;user-select:none;cursor:grab">🎭 角色扮演</a>' +
                    '<script>(function(){var b=document.getElementById("dshm-rp");if(!b)return;' +
                    'try{var p=JSON.parse(localStorage.getItem("dshm_rlp")||"null");' +
                    'if(p&&p.l!=null){b.style.right="auto";b.style.left=p.l+"px";b.style.top=p.t+"px";}}catch(e){}' +
                    'var sx=0,sy=0,sl=0,st=0,drag=false;' +
                    'b.addEventListener("pointerdown",function(e){sx=e.clientX;sy=e.clientY;' +
                    'var r=b.getBoundingClientRect();sl=r.left;st=r.top;drag=false;' +
                    'try{b.setPointerCapture(e.pointerId);}catch(err){}});' +
                    'b.addEventListener("pointermove",function(e){' +
                    'if(e.buttons===0||!drag&&!sx&&!sy)return;' +
                    'var dx=e.clientX-sx,dy=e.clientY-sy;' +
                    'if(!drag&&Math.sqrt(dx*dx+dy*dy)>6){drag=true;b.style.right="auto";b.style.cursor="grabbing";}' +
                    'if(drag){var L=Math.max(4,Math.min(window.innerWidth-b.offsetWidth-4,sl+dx)),' +
                    'T=Math.max(4,Math.min(window.innerHeight-b.offsetHeight-4,st+dy));' +
                    'b.style.left=L+"px";b.style.top=T+"px";e.preventDefault();}});' +
                    'b.addEventListener("pointerup",function(e){' +
                    'if(drag){e.preventDefault();' +
                    'try{var r=b.getBoundingClientRect();' +
                    'localStorage.setItem("dshm_rlp",JSON.stringify({l:r.left,t:r.top}));}catch(err){}}' +
                    'drag=false;sx=0;sy=0;});})();</script>';
                return html.replace('</body>', `${btn}\n</body>`);
            }));
        }
        ctx.logger.info(`dsh-memory: 角色扮演网页已挂载 /roleplay（data_dir=${roleDataDir}，入口按钮=${config.roleplayEntryButton ? '显示（可拖动）' : '隐藏'}）`);
    }
    catch (err) {
        ctx.logger.warn(`dsh-memory: 角色扮演网页挂载失败（不影响其他功能）: ${String(err && err.message || err)}`);
    }
}
