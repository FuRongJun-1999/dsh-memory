/** 用户选择的旧记忆副本预览；内容不进模型，不执行，不连接来源数据库。 */
import { execFile } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { join } from 'node:path'
import { repoRoot } from './datapath.js'
import { mdcgChildEnv } from './python_env.js'
import type { SetupWorkflow } from './setup_workflow.js'

type ImportEntry = { content: string; metadata?: Record<string, unknown> }
type Preview = { at: number; owner: string; kind: string; subject: string; format: string; layer: string; entries: ImportEntry[] }
type SessionIdentityCode = 'zstandard_missing' | 'session_resolver_unavailable' | 'session_resolver_import_error'
const SESSION_IDENTITY_MESSAGES: Record<SessionIdentityCode, string> = {
  zstandard_missing: '会话身份解析缺少 zstandard。',
  session_resolver_unavailable: '灵枢会话身份解析模块未找到。',
  session_resolver_import_error: '会话身份模块或依赖加载失败，请检查灵枢安装。',
}

export type PythonStatus = {
  available: boolean
  /** `python_timeout` = 4 秒探测未回（解释器慢/被扫描），不是「未安装」。 */
  code?: 'python_unavailable' | 'python_timeout'
  message: string
  version?: string
  sessionIdentity: { enabled: boolean; available: boolean; code?: SessionIdentityCode; message: string }
}
export const PYTHON_UNAVAILABLE_MESSAGE = '没有可用的 Python 环境。喵记忆 SQLite 和星汐 ZIP 预览需要 Python 3；请安装 Python 3，或在插件配置中设置可用的 python / MDCG_PYTHON 后重启 DSH。星汐文件夹和 Markdown／文本导入不依赖 Python。'
export const PYTHON_TIMEOUT_MESSAGE = 'Python 3 探测超时（4 秒内没有响应）。这不等于「没安装」：常见原因是解释器冷启动慢、安全软件扫描或 conda 初始化脚本。可先在终端直接运行 python -c "import sys;print(sys.version)" 看耗时；仍超时再看 python / MDCG_PYTHON 是否指向了慢启动的包装脚本。'
/** 探测失败分型（A9）：超时与「起不来」是两条排查方向，不得合并成一句「请安装 Python」。 */
export function classifyPythonProbeFailure(error: unknown): 'python_timeout' | 'python_unavailable' {
  const e = error as { killed?: unknown; signal?: unknown; code?: unknown } | null
  if (e && (e.killed === true || e.signal === 'SIGTERM' || e.signal === 'SIGKILL')) return 'python_timeout'
  return 'python_unavailable'
}
function safeTag(value: unknown, max = 180): string | null {
  const text = String(value ?? '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim()
  return text ? text.slice(0, max) : null
}
function decodeText(data: string): string {
  const bytes = Buffer.from(data, 'base64')
  try { return new TextDecoder('utf-8', { fatal: true }).decode(bytes) }
  catch { throw Object.assign(new Error('文件必须是 UTF-8 文本'), { status: 400 }) }
}
export class SetupImport {
  private previews = new Map<string, Preview>()
  private pythonStatusCache: { at: number; value: PythonStatus } | null = null
  constructor(private python: string, private workflow: SetupWorkflow, private env: Record<string, string | undefined> = {}) {}
  async pythonStatus(): Promise<PythonStatus> {
    const cached = this.pythonStatusCache
    if (cached && Date.now() - cached.at < 30_000) return cached.value
    const effectiveEnv = { ...process.env, ...this.env }
    const sessionEnabled = effectiveEnv.MDCG_SESSION5 === '1'
    const value = await new Promise<PythonStatus>((resolve) => {
      let settled = false
      const finish = (status: PythonStatus) => { if (!settled) { settled = true; resolve(status) } }
      const script = [
        'import contextlib, json, sys',
        'result = {"version": str(sys.version_info[0]), "sessionIdentity": {"enabled": ' + (sessionEnabled ? 'True' : 'False') + ', "available": False}}',
        'try:',
        ' with contextlib.redirect_stdout(sys.stderr):',
        '  import md_cg.session_identity',
        'except ImportError as exc:',
        ' result["sessionIdentity"]["code"] = "session_resolver_unavailable" if exc.name in ("md_cg", "md_cg.session_identity") else "session_resolver_import_error"',
        'except Exception:',
        ' result["sessionIdentity"]["code"] = "session_resolver_import_error"',
        'else:',
        ' try:',
        '  with contextlib.redirect_stdout(sys.stderr):',
        '   import zstandard',
        ' except ImportError as exc:',
        '  result["sessionIdentity"]["code"] = "zstandard_missing" if exc.name == "zstandard" else "session_resolver_import_error"',
        ' except Exception:',
        '  result["sessionIdentity"]["code"] = "session_resolver_import_error"',
        ' else:',
        '  result["sessionIdentity"]["available"] = True',
        'print(json.dumps(result))',
      ].join('\n')
      const child = execFile(this.python, ['-c', script], {
        env: mdcgChildEnv(this.env), encoding: 'utf8', timeout: 4_000,
        maxBuffer: 100_000, windowsHide: true,
      }, (error, stdout) => {
        if (error) {
          const code = classifyPythonProbeFailure(error)
          finish({
            available: false, code,
            message: code === 'python_timeout' ? PYTHON_TIMEOUT_MESSAGE : PYTHON_UNAVAILABLE_MESSAGE,
            sessionIdentity: {
              enabled: sessionEnabled, available: false, code: 'session_resolver_unavailable',
              message: code === 'python_timeout'
                ? 'Python 3 探测超时，会话身份解析未验证；不代表依赖缺失。'
                : 'Python 3 或会话身份解析依赖不可用。',
            },
          })
          return
        }
        try {
          const result = JSON.parse(String(stdout || ''))
          const identity = result.sessionIdentity || {}
          const identityAvailable = identity.available === true
          const code: SessionIdentityCode | undefined = identityAvailable ? undefined
            : Object.hasOwn(SESSION_IDENTITY_MESSAGES, identity.code) ? identity.code : 'session_resolver_unavailable'
          const identityStatus = {
            enabled: sessionEnabled,
            available: identityAvailable,
            code,
            message: code ? SESSION_IDENTITY_MESSAGES[code] : '会话身份解析依赖可用。',
          }
          if (String(result.version) !== '3') { finish({ available: false, code: 'python_unavailable', message: PYTHON_UNAVAILABLE_MESSAGE, version: String(result.version || ''), sessionIdentity: identityStatus }); return }
          finish({ available: true, message: 'Python 3 环境可用，可预览喵记忆 SQLite 和星汐 ZIP。', version: String(result.version), sessionIdentity: identityStatus })
        } catch { finish({ available: false, code: 'python_unavailable', message: PYTHON_UNAVAILABLE_MESSAGE, sessionIdentity: { enabled: sessionEnabled, available: false, code: 'session_resolver_unavailable', message: 'Python 状态探测输出无效。' } }) }
      })
      child.once('error', (err: unknown) => {
        const code = classifyPythonProbeFailure(err)
        finish({
          available: false, code,
          message: code === 'python_timeout' ? PYTHON_TIMEOUT_MESSAGE : PYTHON_UNAVAILABLE_MESSAGE,
          sessionIdentity: {
            enabled: sessionEnabled, available: false, code: 'session_resolver_unavailable',
            message: code === 'python_timeout' ? 'Python 3 探测超时。' : 'Python 进程无法启动。',
          },
        })
      })
    })
    this.pythonStatusCache = { at: Date.now(), value }
    return value
  }
  private async pythonPreview(payload: Record<string, unknown>) {
    return await new Promise<any>((resolve, reject) => {
      const child = execFile(this.python, ['-X', 'utf8', join(repoRoot(), 'src', 'lib', 'ui_import.py')], {
        env: mdcgChildEnv(this.env), encoding: 'utf8', timeout: 20000,
        maxBuffer: 1600000, windowsHide: true,
      }, (error, stdout) => {
        const code = (error as NodeJS.ErrnoException | null)?.code
        if (code === 'ENOENT' || code === 'EACCES') {
          reject(Object.assign(new Error(PYTHON_UNAVAILABLE_MESSAGE), { status: 503, code: 'python_unavailable' }))
          return
        }
        try {
          const value = JSON.parse(stdout)
          if (error || value.error) reject(Object.assign(new Error(value.error || '预览未完成'), { status: 422 }))
          else resolve(value)
        } catch { reject(Object.assign(new Error('预览未完成，请确认宿主 Python 可用'), { status: 422 })) }
      })
      child.stdin?.on('error', () => {})
      child.stdin?.end(JSON.stringify(payload))
    })
  }
  private async collectFiles(payload: Record<string, unknown>): Promise<{ entries: ImportEntry[]; formatDetected: string; note: string; truncated: boolean; offset: number }> {
    const files = payload.files
    if (!Array.isArray(files) || !files.length || files.length > 100) throw Object.assign(new Error('一次最多选择 100 个档案文件'), { status: 413 })
    let total = 0, included = 0; const offset = Number(payload.offset || 0); const entries: ImportEntry[] = []
    for (const item of files) {
      if (!item || typeof item !== 'object' || typeof (item as any).path !== 'string' || typeof (item as any).data !== 'string') throw Object.assign(new Error('档案路径或内容格式无效'), { status: 400 })
      const path = (item as any).path.replace(/\\/g, '/')
      if (path.startsWith('/') || path.includes(':') || path.split('/').some((part: string) => part === '..')) throw Object.assign(new Error('档案路径不能离开所选目录'), { status: 400 })
      const name = path.split('/').at(-1) || ''
      const isDiary = /(^|\/)日记\//.test(path) && /\.md$/i.test(name)
      const isCard = /记忆卡.*\.md$/i.test(name)
      const isRaw = /原始对话\//.test(path) && /\.(txt|md)$/i.test(name)
      if (!(isDiary || isCard || (isRaw && payload.includeRaw === true))) continue
      const bytes = Buffer.from((item as any).data, 'base64'); total += bytes.length
      if (total > 8 * 1024 * 1024) throw Object.assign(new Error('所选档案总量超过 8 MB，请按年份或子目录分批选择'), { status: 413 })
      const content = decodeText((item as any).data)
      if (!content.trim()) continue
      if (Buffer.byteLength(content) > 20000) throw Object.assign(new Error(name + ' 超过 20 KB，请拆分后再选'), { status: 413 })
      if (included++ >= offset && entries.length < 50) entries.push({ content, metadata: { path, day: (name.match(/\d{4}-\d{2}-\d{2}/) || [])[0] || '', kind: isDiary ? 'diary' : isRaw ? 'raw-conversation' : 'memory-card' } })
    }
    return { entries, formatDetected: 'xingxi-files', truncated: included > offset + 50, offset, note: payload.includeRaw === true ? '包含记忆卡、日记和你明确选入的原始对话。' : '默认只读记忆卡与日记；原始对话和账本不导入。' }
  }
  async preview(payload: Record<string, unknown>, owner: string) {
    const format = String(payload.format || ''), data = payload.data
    if (format === 'files' && Array.isArray(payload.files) && payload.files.length > 100) throw Object.assign(new Error('一次最多选择 100 个档案文件'), { status: 413 })
    if (typeof data === 'string' && data.length > 12 * 1024 * 1024) throw Object.assign(new Error('文件过大；SQLite/ZIP 上限 8 MB，文本上限 20 KB'), { status: 413 })
    if ((format === 'sqlite' || format === 'zip') && typeof data === 'string' && data.length > 12 * 1024 * 1024) throw Object.assign(new Error('副本超过 8 MB'), { status: 413 })
    let result: any
    if (format === 'sqlite' || format === 'zip') {
      if (typeof data !== 'string') throw Object.assign(new Error('缺少上传副本'), { status: 400 })
      result = await this.pythonPreview({ format, data, table: payload.table, column: payload.column, offset: payload.offset || 0, includeRaw: payload.includeRaw === true })
    } else if (format === 'files') {
      result = await this.collectFiles(payload)
    } else if (format === 'text') {
      if (typeof data !== 'string') throw Object.assign(new Error('缺少 UTF-8 文本'), { status: 400 })
      const content = decodeText(data)
      if (!content.trim()) throw Object.assign(new Error('文件内容为空'), { status: 400 })
      if (Buffer.byteLength(content) > 20000) throw Object.assign(new Error('文本超过 20 KB，请按档案页分批导入'), { status: 413 })
      result = { entries: [{ content, metadata: { sourceFormat: 'markdown-text' } }], formatDetected: 'markdown-text', note: 'UTF-8 文本只读预览。' }
    } else throw Object.assign(new Error('请选择喵记忆 SQLite、星汐档案 ZIP／文件夹或 Markdown／UTF-8 文本'), { status: 400 })
    if (!result.entries) return result
    const kind = String(payload.kind || 'memory'), subject = String(payload.subject || '').trim()
    const layer = kind === 'persona' ? (subject.startsWith('self:') ? 'self' : 'anchor') : String(payload.layer || 'contextual')
    if (!['persona', 'memory'].includes(kind)) throw Object.assign(new Error('请选择人格档案或普通记忆'), { status: 400 })
    if (!['contextual', 'knowledge', 'self', 'anchor'].includes(layer)) throw Object.assign(new Error('导入目标层无效'), { status: 400 })
    if (kind === 'persona' && !/^(self|agent|role):[^\s:]{1,80}$/.test(subject)) throw Object.assign(new Error('人格档案需要明确主体，如 self:my-companion'), { status: 400 })
    const entries: ImportEntry[] = result.entries.map((entry: string | ImportEntry) => typeof entry === 'string' ? { content: entry } : entry)
    if (entries.some(entry => typeof entry.content !== 'string' || !entry.content.trim() || Buffer.byteLength(entry.content) > 20000)) throw Object.assign(new Error('某条预览为空或超过 20 KB，请拆分后再导入'), { status: 413 })
    for (const [id, value] of this.previews) if (Date.now() - value.at > 15 * 60 * 1000) this.previews.delete(id)
    if (this.previews.size >= 10) throw Object.assign(new Error('预览过多，请稍后再试'), { status: 429 })
    const id = randomUUID(), key = [id, owner, String(payload.table || ''), String(payload.offset || 0)].join(':')
    this.previews.set(key, { at: Date.now(), owner, kind, subject, format: String(result.formatDetected || format), layer, entries })
    return { previewId: key, entries: entries.map((entry, index) => ({ index, content: entry.content, metadata: entry.metadata || {} })), truncated: result.truncated === true, note: result.note, subject, formatDetected: result.formatDetected || format, offset: result.offset || 0, table: result.table, layer }
  }
  async submit(payload: Record<string, unknown>, owner: string) {
    const preview = this.previews.get(String(payload.previewId))
    if (!preview || preview.owner !== owner || Date.now() - preview.at > 15 * 60 * 1000) throw Object.assign(new Error('预览已过期，请重新选择文件'), { status: 409 })
    if (payload.confirm !== true) throw Object.assign(new Error('请先核对预览并确认只导入选中内容'), { status: 409 })
    const selection = payload.selection
    if (!Array.isArray(selection) || !selection.length || selection.length > 50 || new Set(selection).size !== selection.length || selection.some(index => !Number.isInteger(index) || index < 0 || index >= preview.entries.length)) throw Object.assign(new Error('请选择有效的记录'), { status: 400 })
    const calls = selection.map(index => {
      const entry = preview.entries[index]!, meta = entry.metadata || {}, tags = ['source:user-import', 'untrusted-source', 'source-format:' + preview.format]
      const metadata: Array<[string, unknown]> = [['source-level', meta.level], ['source-id', meta.id], ['source-title', meta.title], ['source-project', meta.project], ['source-subcategory', meta.subcategory], ['source-status', meta.status], ['source-keywords', Array.isArray(meta.keywords) ? meta.keywords.join(',') : meta.keywords], ['source-goal', meta.goal], ['source-corrected', meta.corrected], ['source-created-at', meta.created_at], ['source-updated-at', meta.updated_at], ['xingxi-path', meta.path], ['xingxi-day', meta.day], ['source-table', meta.sourceTable]]
      for (const [key, value] of metadata) { const tag = safeTag(value); if (tag) tags.push(key + ':' + tag) }
      let importance = typeof meta.importance === 'number' && Number.isFinite(meta.importance) ? Math.max(0, Math.min(1, meta.importance <= 5 ? meta.importance / 5 : meta.importance)) : 0.6
      const persona = preview.kind === 'persona'; if (persona) importance = Math.max(0.8, importance)
      return { tool: 'mdcg_remember', args: { content: entry.content, layer: preview.layer, role: 'knowledge', importance, dedupe: !persona, tags: [...tags, ...(persona ? ['subject:' + preview.subject, 'identity_anchor', 'kind:' + preview.subject.split(':')[0]] : [])] } }
    })
    const candidates = await this.workflow.enqueueBatch(calls), ids = candidates.map(item => item.id)
    this.previews.delete(String(payload.previewId))
    return { status: 'pending_human', count: ids.length, ids, persisted_to_memory: false, format: preview.format, note: '每条都须单独批准；原始副本未修改。' }
  }
}
