import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { MdcgClient } from '../src/lib/mdcg_client.js'
import { defaultPython } from '../src/lib/python_path.js'

test('claim verification requires a verified record with strong evidence', async (t) => {
  const client = new MdcgClient({ python: 'python', root: '.', cwd: '.' })
  const fm: Record<string, string> = { verification_basis: 'test' }
  t.mock.method(client, 'read', async () => ({
    results: [{ score: 0.8, node: { id: 'record', content: 'observation', frontmatter: fm } }],
  }))
  for (const state of [undefined, 'unverified', 'doubted', 'rechecking', 'expired', 'unknown', 'verified']) {
    if (state === undefined) delete fm.verification_state
    else fm.verification_state = state
    const result = await client.verifyClaim('observation')
    assert.equal(result.record_id, 'record')
    assert.equal(result.d_norm, state === 'verified' ? 0.8 : -1, String(state))
  }
  fm.verification_basis = 'other'
  assert.equal((await client.verifyClaim('observation')).d_norm, -1)
})

test('a revised evidence source remains pending at the claim verification endpoint', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'claim-basis-'))
  const root = join(dir, 'store')
  const python = defaultPython()
  const env = {
    PYTHONPATH: fileURLToPath(new URL('../', import.meta.url)), PYTHONUTF8: '1',
    MDCG_TOKEN: '', MDCG_LEGACY_ENV_AUTH: '1', MDCG_AUX_ROOT: join(dir, 'identity'),
    HOME: dir, USERPROFILE: dir, MDCG_ROOT: root,
  }
  const client = new MdcgClient({ root, python, env, cwd: tmpdir(), actor: 'claim-reader' })
  try {
    execFileSync(python, ['-c', `
import os
from md_cg.mdcos import MdCGSecure
from md_cg.security import Principal
root = os.environ["MDCG_ROOT"]
owner = MdCGSecure(root, principal=Principal(actor="reviewer", role="designer", can_admin=True))
body = "The sample was measured at noon"
owner.add("sample", body, layer="contextual", verification_basis="test")
assert owner.set_verification("sample", "verified", evidence="reviewed fixture", method="test")["ok"]
owner.close()
writer = MdCGSecure(root, principal=Principal(actor="recorder", role="record", ops_allow=("read", "write")))
assert not writer.principal.allows_op("verify")
writer.add("sample", body, layer="contextual", verification_basis="measurement")
writer.close()
`], { cwd: dir, env: { ...process.env, ...env }, stdio: 'pipe' })
    client.start()
    assert.ok(await client.waitReady())
    const result = await client.verifyClaim('sample measured at noon')
    assert.equal(result.record_id, 'sample')
    assert.equal(result.d_norm, -1)
    assert.match(result.judgment, /state=doubted/)
    assert.match(result.judgment, /basis=measurement/)
  } finally {
    client.dispose()
    await rm(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 })
  }
})
