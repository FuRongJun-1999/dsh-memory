import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { runInNewContext } from 'node:vm'
import { test } from 'node:test'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const APP = readFileSync(resolve(ROOT, 'ui/minimal/payload/web/app.js'), 'utf8')
const MANIFEST = JSON.parse(readFileSync(resolve(ROOT, 'ui/minimal/integrity.json'), 'utf8'))

function locale(saved, throwsOnRead = false) {
  const values = new Map(saved === undefined ? [] : [['lingshu.lang', saved]])
  const ctx = {
    localStorage: {
      getItem(key) { if (throwsOnRead) throw new Error('blocked'); return values.get(key) ?? null },
      setItem(key, value) { values.set(key, value) },
    },
    location: { reload() {} },
  }
  const begin = APP.indexOf('  const EN = {')
  const end = APP.indexOf('  const pages = [', begin)
  assert.ok(begin >= 0 && end > begin, 'locale block must remain extractable for deterministic tests')
  runInNewContext(APP.slice(begin, end) + String.fromCharCode(10) +
    'globalThis.__locale = { LANGS, DEFAULT_LANG, LANG, t, setLang, nextLang, tTool, tOp };', ctx)
  return { ...ctx.__locale, values }
}

test('locale defaults to Chinese, restores ru, and rejects unknown preferences', () => {
  assert.equal(locale().LANG, 'zh')
  assert.equal(locale('ru').LANG, 'ru')
  assert.equal(locale('en').LANG, 'en')
  assert.equal(locale('xx').LANG, 'zh')
  assert.equal(locale('ru', true).LANG, 'zh')
})

test('language switch cycles through the declared locales and persists each choice', () => {
  const l = locale()
  const seen = []
  for (let i = 0; i < l.LANGS.length; i++) {
    const next = l.nextLang()
    seen.push(next)
    l.setLang(next)
    assert.equal(l.values.get('lingshu.lang'), next)
  }
  assert.deepEqual(seen, ['en', 'ru', 'zh'])
  assert.equal(l.nextLang(), 'en')
})

test('Russian UI locale translates Russian labels and falls back to source text', () => {
  const l = locale('ru')
  assert.equal(l.t('时空关系'), 'Связи и таймлайн')
  assert.equal(l.tTool('cg', '原始说明').startsWith('Lingshu cognitive graph'), true)
  assert.equal(l.tOp('info'), 'Service info and counts')
  assert.equal(l.t('只在中文源字典出现的测试词'), '只在中文源字典出现的测试词')
})

test('integrity manifest hashes match every authoritative payload file', () => {
  for (const entry of MANIFEST.files) {
    const bytes = readFileSync(resolve(ROOT, 'ui/minimal/payload', entry.path))
    const digest = createHash('sha256').update(bytes).digest('hex').toUpperCase()
    assert.equal(entry.sha256, digest, entry.path)
  }
})
