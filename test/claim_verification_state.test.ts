import assert from 'node:assert/strict'
import { test } from 'node:test'
import { MdcgClient } from '../src/lib/mdcg_client.js'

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
