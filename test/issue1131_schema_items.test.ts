import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'
import { parameterSchemaSpecToJsonSchema } from '@deepseek-ai/dsh-tools'
import { schemaToParameters } from '../src/tools.ts'
import { LingshuBridge } from '../src/bridge.ts'
import { defaultPython } from '../src/lib/python_path.ts'
const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
function cleanup(dir: string): void { try { rmSync(dir, { recursive: true, force: true }) } catch {} }
function createBridge(root: string): LingshuBridge { return new LingshuBridge({ python: defaultPython(), args: ['-m', 'md_cg.mcp_server'], env: { PYTHONPATH: REPO_ROOT, PYTHONIOENCODING: 'utf-8', MDCG_ROOT: root, MDCG_MCP_SURFACE: 'full', MDCG_TOKEN: '', MDCG_LEGACY_ENV_AUTH: '1', MDCG_ACTOR: 'dsh-test', MDCG_TENANT: 'default', MDCG_CLEARANCE: 'private' }, cwd: REPO_ROOT, timeoutMs: 15000, maxRetryDelayMs: 5000 }) }
function collectBareArrays(node: any, prefix: string, out: string[]): void { if (!node || typeof node !== 'object' || Array.isArray(node)) return; if (node.type === 'array' && node.items === undefined) out.push(prefix); for (const [key, value] of Object.entries(node)) collectBareArrays(value, prefix + '.' + key, out) }
test('issue1131: bare array gets valid json items schema', () => { const spec: any = schemaToParameters({ type: 'object', properties: { tags: { type: 'array' }, typed: { type: 'array', items: { type: 'string' } } } }); assert.deepEqual(spec.tags.items, { type: 'json' }); assert.deepEqual(spec.typed.items, { type: 'string' }); const compiled: any = parameterSchemaSpecToJsonSchema(spec); assert.deepEqual(compiled.properties.tags.items, {}); assert.deepEqual(compiled.properties.typed.items, { type: 'string' }) })
test('issue1131: every full MCP tool schema compiles without bare arrays', async () => { const dir = mkdtempSync(join(tmpdir(), 'lingshu-1131-')); const bridge = createBridge(join(dir, 'mdcg')); bridge.start(); try { assert.equal(await bridge.waitReady(), true); const tools: any[] = await bridge.listTools(); assert.ok(tools.length >= 31); const problems: string[] = []; for (const tool of tools) { try { const jsonSchema: any = parameterSchemaSpecToJsonSchema(schemaToParameters(tool.inputSchema)); collectBareArrays(jsonSchema, tool.name, problems) } catch (error) { problems.push(tool.name + ': ' + String(error)) } } assert.deepEqual(problems, []) } finally { bridge.dispose(); cleanup(dir) } })
