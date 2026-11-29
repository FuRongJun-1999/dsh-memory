import assert from 'node:assert/strict'
import { mkdtempSync } from 'node:fs'
import { rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { MdcgClient } from '../src/lib/mdcg_client.js'
import { defaultPython } from '../src/lib/python_path.js'

test('同毫秒的会话转录和长角色、设备标识可独立写入并读回', async (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'dsh-memory-turns-'))
  const client = new MdcgClient({
    python: defaultPython(), cwd: tmpdir(), root: join(dir, 'db'), actor: 'dsh-test',
    env: { MDCG_TOKEN: '', MDCG_LEGACY_ENV_AUTH: '1', MDCG_AUX_ROOT: join(dir, 'identity'),
      HOME: dir, USERPROFILE: dir },
  })
  client.start()
  try {
    assert.ok(await client.waitReady())
    const clock = t.mock.method(Date, 'now', () => 1_790_000_000_001)
    const turns = [
      client.writeTranscript('guide', 'device', 'user', 'first turn'),
      client.writeTranscript('guide', 'device', 'assistant', 'second turn'),
    ]
    clock.mock.restore()
    const role = 'r'.repeat(64)
    const device = 'd'.repeat(64)
    const saved = await Promise.all([...turns, client.writeTranscript(role, device, 'user', 'long names')])
    const receipts = saved as Array<{ id: string; ok: boolean; committed: boolean }>
    assert.equal(new Set(receipts.map(r => r.id)).size, 3)
    for (const receipt of receipts) {
      assert.equal(receipt.ok, true)
      assert.equal(receipt.committed, true)
      assert.ok(Buffer.byteLength(receipt.id, 'utf8') <= 128)
    }
    const nodes = await Promise.all(receipts.map(r => client.get(r.id))) as Array<{
      content: string; frontmatter: { tags: string[] }
    }>
    assert.deepEqual(nodes.map(node => node.content.trim()), ['first turn', 'second turn', 'long names'])
    assert.ok(nodes[2].frontmatter.tags.includes(`role:${role}`))
    assert.ok(nodes[2].frontmatter.tags.includes(`session:${device}`))
  } finally {
    client.dispose()
    await rm(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 })
  }
})
