import { readFileSync } from 'node:fs';
import { randomBytes, timingSafeEqual } from 'node:crypto';

let cachedVersion = null;
/** 包版本（A5，2026-12）：/meta 之前**不提供** version，界面却只在 meta.version
 * 存在时才替换侧栏占位 ⇒ 生产者与消费者常年断开，用户看不到装的是哪一版。
 * 这里按若干候选相对路径读 package.json 并校验包名：装机后是 lib/lib/ → ../../，
 * 源码树是 payload/src/lib/ → 更上几层；找不到就返回 null（界面回退品牌占位，
 * 不假装知道版本）。
 */
function packageVersion() {
  if (cachedVersion) return cachedVersion;
  const bases = ['../../package.json', '../../../package.json',
    '../../../../package.json', '../../../../../package.json'];
  for (const rel of bases) {
    try {
      const pkg = JSON.parse(readFileSync(new URL(rel, import.meta.url), 'utf8'));
      if (pkg && pkg.name === '@furongjun1999/dsh-memory' && typeof pkg.version === 'string' && pkg.version) {
        cachedVersion = pkg.version;
        return cachedVersion;
      }
    } catch { /* 候选路径不存在或不是包根：继续试下一个 */ }
  }
  return null;
}
export const READ_OPS = new Set(['info', 'read', 'route', 'help', 'edges', 'status']);
const READ_ACTIONS = { goal: ['list'], task: ['list', 'get', 'find', 'session'], recent: ['list'], identity: ['profile'], self_state: ['snapshot'], metacognition: ['report'], review: ['list', 'records'], protect: ['stats'], evolution: ['summary'], sustain: ['status'], maintain: ['stat'], ref: ['stat'], theory: ['check'], link: ['ls'], whitebox: ['ping'] };
export function needsConfirmation(tool, args = {}) {
  const unsafe = ['content', 'text', 'goal', 'set', 'apply', 'write', 'force', 'override', 'auto_flywheel'].some(key => args[key] !== undefined);
  if (tool === 'stg') return unsafe || !['relation', 'timeline', 'anchors', 'consistency', 'state_chain'].includes(args.op);
  if (tool === 'cg') return unsafe || !(READ_OPS.has(args.op) || READ_ACTIONS[args.op]?.includes(args.action));
  return !new Set(['mdcg_recall', 'mdcg_search', 'mdcg_get', 'mdcg_review_list', 'mdcg_review_records', 'mdcg_forgetting_history', 'mdcg_health', 'mdcg_whoami', 'mdcg_service_info', 'mdcg_rejected', 'mdcg_unresolved', 'mdcg_watermarks']).has(tool);
}
export function redact(value) {
  if (Array.isArray(value)) return value.map(redact);
  if (!value || typeof value !== 'object') return value;
  return Object.fromEntries(Object.entries(value).filter(([key]) => !/^(token|secret|password|api_key|authorization|key_material|MDCG_TOKEN)$/i.test(key)).map(([key, item]) => [key, redact(item)]));
}
function reply(res, status, body, type = 'application/json; charset=utf-8') {
  res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'same-origin' });
  res.end(type.startsWith('application/json') ? JSON.stringify(body) : body);
}
async function readBody(req, limit = 131072) {
  const chunks = []; let bytes = 0;
  for await (const chunk of req) {
    bytes += chunk.length;
    if (bytes > limit) throw Object.assign(new Error('请求超过大小限制'), { status: 413 });
    chunks.push(chunk);
  }
  try { return JSON.parse(Buffer.concat(chunks).toString('utf8')); }
  catch { throw Object.assign(new Error('请求必须是有效 JSON'), { status: 400 }); }
}
// issue #699（2026-10-28）：第 4 参改为**取值函数**。原实现由挂载点 `ctx.get('connection')` 取值，
// 而 cordis 的 `Context.get(name, strict=true)` 在服务 fiber 未就绪时返回 undefined ⇒
// 空值被闭包固化，此后每次请求都命中 503「宿主鉴权不可用」，宿主就绪也不会自愈。
// 现在改为**每次请求实时取**：服务晚到也能自愈。
// 兼容：传的不是函数（旧调用方式/直接给实例）时按常量包裹，行为与旧版一致。
// issue #699 第二层（2026-11-04）：503 分不清「服务没注入」与「已注册未就绪」。
// 第 5 参 probeConnection 用 `ctx.get(name, false)` 做诊断：strict=false 时即便 fiber 未就绪
// 也能看到 impl 存在 ⇒ 可区分 not_injected / not_ready。诊断失败不影响主判据。
export function createConsoleHandler(mdcg, config, assets, getConnection, probeConnection, logger = null) {
  const connectionOf = typeof getConnection === 'function' ? getConnection : () => getConnection
  const probeOf = typeof probeConnection === 'function' ? probeConnection : null
  const csrf = randomBytes(32).toString('hex');
  let catalog = null;
  const tools = async () => catalog ?? (catalog = await mdcg.bridge.listTools());
  return async (req, res, peer) => {
    try {
      const path = new URL(req.url, 'http://localhost').pathname;
      // DSH 0.3 的 webServer 在分发前完成路由鉴权，并把 admission.peer 作为第三参传入；
      // 有 peer 时不再调 connection.admit，避免重复鉴权且不依赖 connection.authentication 的 inject 解析。
      if (!peer) {
        const connection = connectionOf()
        if (!connection || typeof connection.admit !== 'function') {
          // 三态（#699 复核）：not_admit = 服务存在但不提供 admit（服务名撞车/版本不兼容的
          // 唯一可识别指纹）；not_injected = 探测到该名字下没有 impl；not_ready = 有 impl 但未就绪。
          // 诊断异常必须可观测（probe_failed），不得默认退回 not_ready 而把「没注入」误报成「未就绪」。
          let reason = connection ? 'not_admit' : 'not_ready'
          if (!connection) {
            try {
              const p = probeOf ? probeOf() : null
              if (p && p.any === false) reason = 'not_injected'
            } catch { reason = 'probe_failed' }
          }
          return reply(res, 503, {
            error: '宿主鉴权服务尚未就绪，请稍后重试',
            reason,
            hint: reason === 'not_injected'
              ? '本插件看不到 connection 服务（inject 声明/服务名不匹配）；请把本回执贴到 issue #699'
              : reason === 'not_admit'
                ? 'connection 服务存在但不提供 admit（服务名撞车/版本不兼容）；请把本回执贴到 issue #699'
                : reason === 'probe_failed'
                  ? '诊断探针异常；请把本回执贴到 issue #699'
                  : '服务已注册但尚未就绪；若持续出现请把本回执贴到 issue #699',
          })
        }
        const admission = connection.admit(req);
        if ('rejection' in admission) return reply(res, admission.rejection, { error: admission.rejection === 401 ? '未登录，请返回 DSH 登录' : '请求来源不可信' });
      }
      if (req.method === 'GET' && assets[path]) {
        const [body, type] = assets[path]; reply(res, 200, typeof body === 'function' ? body() : body, type); return;
      }
      if (!path.startsWith('/plugins/lingshu/')) return reply(res, 404, { error: '页面不存在' });
      if (req.method === 'GET' && path === '/plugins/lingshu/meta') {
        const python = config.setupImport?.pythonStatus ? await config.setupImport.pythonStatus() : null;
        return reply(res, 200, { ready: !!mdcg?.isReady(), version: packageVersion(), csrf, identity: config.identity, memory: config.memory, capability: !!config.capability?.enabled, tools: mdcg?.isReady() ? await tools() : [], setup: config.setupWorkflow?.snapshot() ?? null, python });
      }
      if (req.method === 'GET' && path === '/plugins/lingshu/setup/pending') {
        if (!config.setupWorkflow) return reply(res, 503, { error: '首次使用服务尚未启动' });
        return reply(res, 200, config.setupWorkflow.page(Number(new URL(req.url, 'http://local').searchParams.get('offset') || 0)));
      }
      const setupRoute = ['/plugins/lingshu/setup/configure', '/plugins/lingshu/setup/decide', '/plugins/lingshu/setup/preview', '/plugins/lingshu/setup/import', '/plugins/lingshu/setup/clear'].includes(path);
      if (req.method !== 'POST' || (path !== '/plugins/lingshu/call' && !setupRoute)) return reply(res, 405, { error: '不支持的请求' });
      const origin = req.headers.origin;
      const host = req.headers.host;
      const isDecision = path === '/plugins/lingshu/setup/decide';
      // DSH Desktop 的 forwardWebRequest 会剥离 Origin。对审批路由，缺失
      // Origin 不再单独拒绝：connection.admit + 页面 CSRF 凭证仍是必要条件，
      // 而 Sec-Fetch-Site=cross-site 继续拒绝真正的跨站请求。这样桌面端的
      // 已认证页面可以完成审批，又不会把 Origin 缺失变成无 CSRF 的放行。
      const missingOrigin = typeof origin !== 'string' || !origin.trim();
      let originOk = missingOrigin || (!isDecision && origin === 'dsh-app://app');
      if (!originOk) {
        try {
          const url = new URL(origin);
          originOk = url.host === host && (!isDecision || (url.origin === origin && ['http:', 'https:'].includes(url.protocol)));
        } catch { originOk = false; }
      }
      if (!originOk || req.headers['sec-fetch-site'] === 'cross-site') return reply(res, 403, { error: '仅允许同源界面调用' });
      const supplied = String(req.headers['x-lingshu-csrf'] ?? '');
      const suppliedBuf = Buffer.from(supplied, 'utf8');
      const csrfBuf = Buffer.from(csrf, 'utf8');
      if (suppliedBuf.length !== csrfBuf.length || !timingSafeEqual(suppliedBuf, csrfBuf)) return reply(res, 403, { error: '页面凭证已过期，请刷新页面' });
      if (!String(req.headers['content-type']).startsWith('application/json')) return reply(res, 415, { error: '需要 application/json' });
      const body = await readBody(req, path === '/plugins/lingshu/setup/preview' ? 12 * 1024 * 1024 : 131072);
      if (setupRoute) {
        if (!config.setupWorkflow) return reply(res, 503, { error: '首次使用服务尚未启动' });
        if (!body || typeof body !== 'object' || Array.isArray(body)) return reply(res, 400, { error: '请求格式无效' });
        // 固定服务端来源标签，不是个人身份、真人在场证明或独立签章。
        const actor = 'authenticated-host-session';
        if (path.endsWith('/configure')) {
          if (body.confirm !== true) return reply(res, 409, { error: '请先确认该设置对日常写入的影响' });
          return reply(res, 200, { setup: await config.setupWorkflow.configure(body.choice) });
        }
        if (path.endsWith('/clear')) {
          if (body.confirm !== true) return reply(res, 409, { error: '请确认只清理已处理的审批历史，不删除记忆或待审批内容' });
          return reply(res, 200, await config.setupWorkflow.clearCompleted());
        }
        if (path.endsWith('/decide')) return reply(res, 200, { item: await config.setupWorkflow.decide(String(body.id), body.decision, body.ack, actor) });
        if (!config.setupImport) return reply(res, 503, { error: '导入服务尚未启动' });
        if (path.endsWith('/preview')) return reply(res, 200, await config.setupImport.preview(body, actor));
        return reply(res, 200, await config.setupImport.submit(body, actor));
      }
      if (!body || typeof body.tool !== 'string' || !body.args || typeof body.args !== 'object' || Array.isArray(body.args)) return reply(res, 400, { error: '工具参数格式不正确' });
      if (!mdcg?.isReady()) return reply(res, 503, { error: '灵枢大脑尚未就绪，请稍后重试' });
      if (!(await tools()).some(t => t.name === body.tool)) return reply(res, 400, { error: '该工具不在灵枢真实工具目录中' });
      if (needsConfirmation(body.tool, body.args) && body.confirm !== true) return reply(res, 409, { error: '此操作可能修改数据，请先确认' });
      // 调用计时（2026-11-15）：定位「每次点记忆等 16s」是桥重启还是单次调用慢。
      const _t0 = Date.now();
      const _label = body.tool + ':' + String(body.args?.op ?? body.args?.action ?? '');
      let result;
      if (body.tool === 'cg') result = await mdcg.cg(body.args);
      else if (body.tool === 'stg') result = await mdcg.stg(body.args);
      else if (body.tool === 'mdcg_remember') {
        const { content, ...extra } = body.args;
        if (typeof content !== 'string' || !content.trim()) return reply(res, 400, { error: '记忆内容不能为空' });
        result = await mdcg.write(content, extra);
      } else {
        const raw = await mdcg.bridge.callTool(body.tool, body.args);
        const text = (raw.content ?? []).filter(c => c.type === 'text').map(c => c.text ?? '').join('');
        if (raw.isError) return reply(res, 422, { error: text || '灵枢拒绝此次操作' });
        try { result = JSON.parse(text); } catch { result = text; }
      }
      try { logger?.info?.('dsh-memory: ui-call ' + _label + ' '
        + ((Date.now() - _t0) / 1000).toFixed(2) + 's ready=' + String(!!mdcg?.isReady())) } catch {}
      reply(res, 200, { ok: true, result: redact(result) });
    } catch (error) {
      const body = { error: String(error.message ?? error), ...(error?.code ? { code: error.code } : {}) };
      reply(res, error.status ?? 500, body);
    }
  };
}
export function installConsoleWeb(ctx, config, disposers, mdcg) {
  try {
    const web = ctx.get('webServer');
    if (!web) return;
    // 每次请求读已构建的静态页面，刷新即可看到更新，避免 apply 时缓存旧 CSS/JS。
    const asset = (name) => () => readFileSync(new URL(`../../web/${name}`, import.meta.url), 'utf8');
    const assets = {
      '/lingshu': [asset('index.html'), 'text/html; charset=utf-8'],
      '/lingshu/': [asset('index.html'), 'text/html; charset=utf-8'],
      '/plugins/lingshu/app.js': [asset('app.js'), 'application/javascript; charset=utf-8'],
      '/plugins/lingshu/style.css': [asset('style.css'), 'text/css; charset=utf-8'],
      '/plugins/lingshu/entry.js': [asset('entry.js'), 'application/javascript; charset=utf-8'],
    };
    // issue #699：传**取值函数**（每次请求实时取），不再把挂载瞬间的值闭包固化。
    const handler = createConsoleHandler(mdcg, config, assets, () => ctx.get('connection'),
      () => ({ any: !!ctx.get('connection', false) }), ctx.logger);
    for (const path of ['/lingshu', '/lingshu/', '/plugins/lingshu']) disposers.push(web.register({ kind: path === '/plugins/lingshu' ? 'prefix' : 'exact', path, handler }));
    disposers.push(web.tapIndex(html => html.includes('data-lingshu-entry') ? html : html.replace('</body>', '<script data-lingshu-entry src="/plugins/lingshu/entry.js"></script></body>')));
    ctx.logger.info('dsh-memory: 极简灵枢控制台已挂载 /lingshu（复用唯一大脑桥）');
  } catch (error) { ctx.logger.warn(`dsh-memory: 控制台加载失败（不影响大脑）：${error.message}`); }
}
