import { delimiter } from 'node:path'
import { repoRoot } from './datapath.js'

/** Build the UTF-8 child environment shared by Python-backed plugin features. */
export function mdcgChildEnv(env: Record<string, string | undefined> = {}): NodeJS.ProcessEnv {
  const inherited = process.env.PYTHONPATH
  return {
    ...process.env,
    ...env,
    PYTHONUTF8: '1',
    PYTHONIOENCODING: 'utf-8',
    PYTHONPATH: [repoRoot(), env.PYTHONPATH || inherited].filter(Boolean).join(delimiter),
  }
}
