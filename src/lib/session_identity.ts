/** #1119：会话身份只由持久化会话头及原始事件复算；失败短时退避、不造身份。 */
import { execFile } from 'node:child_process'
import { runRoot } from './datapath.js'
import { mdcgChildEnv } from './python_env.js'
import { isSession5 } from './session5.js'

export type SessionResolution = { session: string | null; reason?: string }
export type SessionInput = { id: string; header?: unknown; events: unknown[]; unit: string }
export type SessionLoader = (input: SessionInput) => Promise<SessionResolution>

/** Bounds for resolver state when the host never emits session/disposed. */
export const SESSION_STATE_MAX = 256
export const SESSION_STATE_TTL_MS = 30 * 60 * 1000

export function hostSessionId(session: unknown): string {
  const s = session as { id?: unknown; sessionId?: unknown } | null
  const id = s?.id ?? s?.sessionId
  return typeof id === 'string' && id !== '*' ? id.trim() : ''
}

export function pythonSessionLoader(python: string, env: Record<string, string> = {}): SessionLoader {
  return (input) => new Promise((resolve) => {
    // 原始首句走 stdin，不出现在进程 argv 或日志里；不启动 shell。
    const child = execFile(python, ['-X', 'utf8', '-m', 'md_cg.session_identity'], {
      cwd: runRoot(), timeout: 15_000, maxBuffer: 256 * 1024, encoding: 'utf8',
      env: mdcgChildEnv(env),
      windowsHide: true,
    }, (err, stdout) => {
      if (err) { resolve({ session: null, reason: 'resolver_unavailable' }); return }
      try {
        const result = JSON.parse(stdout)
        if (!result || typeof result !== 'object' || (result.session !== null && typeof result.session !== 'string')) {
          resolve({ session: null, reason: 'resolver_invalid_output' }); return
        }
        resolve(result as SessionResolution)
      }
      catch { resolve({ session: null, reason: 'resolver_invalid_output' }) }
    })
    child.stdin?.on('error', () => {})
    child.stdin?.end(JSON.stringify(input))
  })
}

export class SessionIdentityResolver {
  private resolved = new Map<string, string>()
  private observed = new Map<string, Map<number, unknown>>()
  private inflight = new Map<string, Promise<string>>()
  private warned = new Map<string, string>()
  private failed = new Map<string, { reason: string; retryAt: number; attempts: number; fingerprint: string }>()
  private generations = new Map<string, number>()
  // Lazy TTL: the hook has no background timer, so pruning runs at resolver
  // interaction boundaries. This also bounds sessions that never announce.
  private lastSeen = new Map<string, number>()
  constructor(private load: SessionLoader, private env: Record<string, string | undefined> = process.env,
    private warn: (message: string) => void = () => {}, private now: () => number = Date.now) {}
  private dropState(id: string, keepGeneration = false): void {
    this.resolved.delete(id)
    this.observed.delete(id)
    this.warned.delete(id)
    this.failed.delete(id)
    this.lastSeen.delete(id)
    if (!keepGeneration && !this.inflight.has(id)) this.generations.delete(id)
  }
  private prune(): void {
    const now = this.now()
    for (const [id, seen] of this.lastSeen) {
      if (!this.inflight.has(id) && now - seen >= SESSION_STATE_TTL_MS) this.dropState(id)
    }
    const evictable = [...this.lastSeen.keys()].filter((id) => !this.inflight.has(id))
    if (evictable.length <= SESSION_STATE_MAX) return
    evictable.sort((a, b) => (this.lastSeen.get(a)! - this.lastSeen.get(b)!))
    for (const id of evictable.slice(0, evictable.length - SESSION_STATE_MAX)) this.dropState(id)
  }
  private touch(id: string): void {
    this.prune()
    this.lastSeen.set(id, this.now())
    this.prune()
  }
  private retryDelayMs(attempts: number): number {
    return Math.min(5_000, 250 * 2 ** Math.min(Math.max(0, attempts - 1), 5))
  }
  private fingerprint(id: string, session: unknown): string {
    const header = (session as { header?: unknown })?.header
    const h = header && typeof header === 'object' ? header as Record<string, unknown> : {}
    const prefix = this.observed.get(id)?.has(0) ? 'prefix' : 'no-prefix'
    return [h.id, h.createdAt, h.cwd, prefix].map((v) => String(v ?? '')).join('|')
  }
  enabled(): boolean { return this.env.MDCG_SESSION5 === '1' }
  observe(session: unknown, event: unknown): void {
    if (!this.enabled()) return
    const id = hostSessionId(session)
    if (!id) return
    const seq = (event as { seq?: unknown })?.seq
    if (typeof seq !== 'number' || !Number.isSafeInteger(seq) || seq < 0) return
    this.touch(id)
    if (this.resolved.has(id)) return
    let events = this.observed.get(id)
    if (!events) { events = new Map(); this.observed.set(id, events) }
    // 仅缓存尚未落盘的前 256 个事件；超额后靠持久化前缀补足，不保存整场对话。
    if (events.size < 256) events.set(seq, event)
    // A new sequence-zero prefix is fresh evidence that a previously missing
    // session head may now be available; retry immediately instead of waiting
    // for the cooldown. Other events leave the cooldown intact.
    if (seq === 0) this.failed.delete(id)
  }
  private unit(id: string): string {
    const pairs = String(this.env.MDCG_SESSION5_UNITS || '').split(';').map((x) => {
      const i = x.indexOf('='); return i > 0 ? [x.slice(0, i).trim(), x.slice(i + 1).trim().toLowerCase()] : []
    }).filter((x) => x[0] && x[1]).sort((a, b) => b[0]!.length - a[0]!.length)
    return pairs.find(([prefix]) => id.startsWith(prefix!))?.[1]
      || String(this.env.MDCG_UNIT || 'agent').trim().toLowerCase() || 'agent'
  }
  /** Drop all per-session state on host session/disposed.
   * Delayed resolver promises are uncancellable; generation guards prevent
   * an old promise from repopulating a reused session id. */
  dispose(session: unknown): string | null {
    const id = hostSessionId(session)
    if (!id) return null
    const stable = this.resolved.get(id) ?? null
    const keepGeneration = this.inflight.has(id)
    if (keepGeneration) this.generations.set(id, (this.generations.get(id) ?? 0) + 1)
    this.dropState(id, keepGeneration)
    this.inflight.delete(id)
    return stable
  }

  resolve(session: unknown): Promise<string> {
    const id = hostSessionId(session)
    if (!id || isSession5(id) || !this.enabled()) return Promise.resolve(id)
    this.touch(id)
    const generation = this.generations.get(id) ?? 0
    const cached = this.resolved.get(id)
    if (cached) return Promise.resolve(cached)
    const fingerprint = this.fingerprint(id, session)
    const failed = this.failed.get(id)
    if (failed && failed.fingerprint === fingerprint && this.now() < failed.retryAt) return Promise.resolve('')
    if (failed && failed.fingerprint !== fingerprint) this.failed.delete(id)
    const active = this.inflight.get(id)
    if (active) return active
    const header = (session as { header?: unknown })?.header
    const input = { id, header, events: [...(this.observed.get(id)?.values() || [])], unit: this.unit(id) }
    const task = Promise.resolve().then(() => this.load(input)).catch(() => ({ session: null, reason: 'resolver_unavailable' }))
      .then((result) => {
        if ((this.generations.get(id) ?? 0) !== generation) return ''
        if (result.session && isSession5(result.session)) {
          this.resolved.set(id, result.session); this.observed.delete(id); this.warned.delete(id); this.failed.delete(id); this.lastSeen.set(id, this.now())
          return result.session
        }
        const reason = result.reason || 'invalid_session5'
        const attempts = (this.failed.get(id)?.attempts ?? 0) + 1
        this.failed.set(id, { reason, attempts, retryAt: this.now() + this.retryDelayMs(attempts), fingerprint })
        if (this.warned.get(id) !== reason) {
          this.warn('dsh-memory: 会话身份暂不可解析（' + reason + '），本次自动记忆/本会话召回暂停；退避后重试')
          this.warned.set(id, reason)
        }
        return ''
      }).finally(() => {
        if (this.inflight.get(id) === task) {
          this.inflight.delete(id)
          this.generations.delete(id)
        } else if (!this.inflight.has(id) && (this.generations.get(id) ?? 0) !== generation) {
          // A disposed task was removed from inflight; its tombstone is no
          // longer needed once that delayed promise has settled.
          this.generations.delete(id)
        }
      })
    this.inflight.set(id, task)
    return task
  }
}
