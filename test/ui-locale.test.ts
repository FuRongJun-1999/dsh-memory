import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { runInNewContext } from 'node:vm'
import { test } from 'node:test'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const APP = readFileSync(resolve(ROOT, 'ui/minimal/payload/web/app.js'), 'utf8')
const HTML = readFileSync(resolve(ROOT, 'ui/minimal/payload/web/index.html'), 'utf8')
const MANIFEST = JSON.parse(readFileSync(resolve(ROOT, 'ui/minimal/integrity.json'), 'utf8'))

function locale(saved, throwsOnRead = false) {
  const values = new Map(saved === undefined ? [] : [['lingshu.lang', saved]])
  const ctx = {
    localStorage: {
      getItem(key) { if (throwsOnRead) throw new Error('blocked'); return values.get(key) ?? null },
      setItem(key, value) { values.set(key, value) },
    },
    document: { createTreeWalker(root) { let i = 0; return { currentNode: null, nextNode() { if (i >= root.nodes.length) return false; this.currentNode = root.nodes[i++]; return true } } } },
    NodeFilter: { SHOW_TEXT: 4 },
    location: { reload() {} },
  }
  const begin = APP.indexOf('  const EN = {')
  const end = APP.indexOf('  const pages = [', begin)
  assert.ok(begin >= 0 && end > begin, 'locale block must remain extractable for deterministic tests')
  runInNewContext(APP.slice(begin, end) + String.fromCharCode(10) +
    'globalThis.__locale = { LANGS, DEFAULT_LANG, LANG, t, tText, setLang, nextLang, tTool, tOp, RU, EN, TOOL_I18N, localizeTree };', ctx)
  return { ...ctx.__locale, values }
}

const RU_BLOCK = APP.slice(APP.indexOf('  const RU = {'), APP.indexOf('  // supported locales'))
const LOCALE_BLOCK = APP.slice(APP.indexOf('  const EN = {'), APP.indexOf('  // supported locales'))
const SOURCE_AFTER_LOCALES = APP.slice(APP.indexOf('  // supported locales')) + HTML
const DYNAMIC_LOCALE_KEYS = new Set(['检索结果（热层）'])

function dictionaryKeys(block, name) {
  const start = block.indexOf(`const ${name} = {`)
  assert.ok(start >= 0, `${name} dictionary exists`)
  const next = name === 'EN' ? block.indexOf('const RU = {', start) : block.length
  return [...block.slice(start, next).matchAll(/^\s*'((?:\\.|[^'])*)'\s*:/gm)].map(m => m[1])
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
  assert.equal(l.tTool('cg', '原始说明').startsWith('Когнитивный граф Lingshu'), true)
  assert.equal(l.tTool('mdcg_review_records', '原始说明').startsWith('Журнал'), true)
  assert.equal(l.tOp('info'), 'Информация о сервисе и счётчики')
  assert.equal(l.tOp('state_chain'), 'Цепочка состояний субъекта')
  assert.equal(l.tTool('unknown_tool', '中文说明'), '中文说明')
  assert.equal(l.t('只在中文源字典出现的测试词'), '只在中文源字典出现的测试词')
})

test('RU dictionary has only unique Chinese source keys referenced outside the dictionary', () => {
  const l = locale('ru')
  assert.ok(Object.keys(l.TOOL_I18N.ru.tools).length >= 21, 'contributor RU tool translations are included')
  assert.ok(Object.keys(l.TOOL_I18N.ru.ops).length >= 43, 'contributor RU operation translations are included')
  const keys = dictionaryKeys(LOCALE_BLOCK, 'RU')
  assert.equal(new Set(keys).size, keys.length, 'duplicate RU dictionary keys')
  const dead = keys.filter(key => !DYNAMIC_LOCALE_KEYS.has(key) && !SOURCE_AFTER_LOCALES.includes(key))
  assert.deepEqual(dead, [], 'RU keys without a source/UI reference')
  assert.equal(keys.some(key => /[\u0400-\u04ff]/.test(key)), false, 'keys must not be Russian labels')
  assert.ok(keys.length > 150, `expected broad RU UI coverage; got ${keys.length}`)
})

test('EN dictionary covers every RU source key and renders without Chinese', () => {
  const l = locale('en')
  const enKeys = dictionaryKeys(LOCALE_BLOCK, 'EN')
  const ruKeys = dictionaryKeys(RU_BLOCK, 'RU')
  assert.equal(new Set(enKeys).size, enKeys.length, 'duplicate EN dictionary keys')
  assert.deepEqual(ruKeys.filter(key => !enKeys.includes(key)), [], 'EN must translate every RU source key')
  const cjk = enKeys.filter(key => /[\u4e00-\u9fff]/.test(l.t(key)))
  assert.deepEqual(cjk, [], 'EN values must not contain Chinese text')
  assert.equal(l.t('时空关系'), 'Space & Time')
  assert.equal(l.t('灵枢 · 认知工作台'), 'Lingshu · Cognitive Workspace')
  assert.equal(l.tText('真实连接'), 'Live connection')
})

test('English renders dynamic composite labels without Chinese', () => {
  const l = locale('en')
  for (const [source, expected] of Object.entries({
    '12 条': '12 entries',
    '3 个主体': '3 subjects',
    '特征 4 条': 'Traits: 4',
    '会话 abc': 'Session abc',
    '锚点 · n1': 'Anchors · n1',
    '重要度 0.8': 'Importance 0.8',
    '请求失败 (500)': 'Request failed (500)',
    '3 个真实工具 ↗': '3 real tools ↗',
  })) assert.equal(l.tText(source), expected, source)
})

test('Russian text localization handles whitespace, fixed badges, and dynamic tool counts', () => {
  const l = locale('ru')
  assert.equal(l.tText('目标与任务 '), 'Цели и задачи ')
  assert.equal(l.tText('完整工具台'), 'Все инструменты')
  assert.equal(l.tText('真实连接'), 'Подключено')
  assert.equal(l.tText('3 个真实工具 ↗'), '3 реальных инструмента ↗')
  assert.equal(l.tText('21 个真实工具 ↗'), '21 реальный инструмент ↗')
  assert.equal(l.tText('25 个真实工具 ↗'), '25 реальных инструментов ↗')
  assert.equal(l.tText('用户自定义内容'), '用户自定义内容')
  for (const [source, translated] of Object.entries({
    '大脑桥': 'Мост к ядру', '写入权限': 'Права записи', '可见密级': 'Уровень доступа',
    '自动召回': 'Авто-извлечение', '近期窗口': 'Окно контекста', '自我重要性': 'Важность профиля',
    '信任': 'Уровень доверия', '信息差': 'Информационный разрыв', '情绪': 'Эмоциональный фон',
  })) assert.equal(l.tText(source), translated, source)
})

test('document language tracks locale and localized tree excludes raw/data surfaces', () => {
  assert.match(APP, /document\.documentElement\.lang = LANG === 'ru' \? 'ru' : LANG === 'en' \? 'en' : 'zh-CN'/)
  assert.match(APP, /LOCALIZE_SKIP = .*\.row-title.*\.raw.*#result-json.*#confirm-body.*#detail-body/)
  assert.match(APP, /\.badge:not\(\[data-i18n-ui\]\)/)
  assert.match(APP, /NEXT_LANG_LABEL = \{ zh: 'EN', en: 'РУ', ru: '中文' \}/)
  assert.match(APP, /<span data-i18n-ui>\$\{k\}<\/span>/, 'fixed status labels explicitly opt into localization')
  assert.match(APP, /const KV=\(rows,localizeLabels=false\)/, 'KV labels opt in only at a fixed UI callsite')
  assert.match(APP, /localizeLabels&&RU\[k\]\?' data-i18n-ui':''\}/, 'unrecognized/data labels remain protected')
})

test('localizeTree translates fixed badges but protects data badges, memory, schema and receipts', () => {
  const l = locale('ru')
  const node = (text, kind = '') => ({ nodeType: 3, nodeValue: text, parentElement: { closest: selector => {
    if (kind === 'data-badge' && selector.includes('.badge')) return {}
    if (kind === 'status-value' && selector.includes('.status-line span:not([data-i18n-ui])')) return {}
    if (kind === 'protected' && selector.includes('#result-json')) return {}
    return null
  } } })
  const shellLabel = node('概览')
  const fixedBadge = node('真实连接')
  const fixedStatusLabel = node('大脑桥')
  const protectedStatusValue = node('已就绪', 'status-value')
  const dataBadge = node('知识', 'data-badge')
  const memory = node('记忆', 'protected')
  const schema = node('查询内容', 'protected')
  const receipt = node('记忆节点已写入', 'protected')
  const root = { nodes: [shellLabel, fixedBadge, fixedStatusLabel, protectedStatusValue, dataBadge, memory, schema, receipt], querySelectorAll: () => [] }
  l.localizeTree(root)
  assert.equal(shellLabel.nodeValue, 'Обзор')
  assert.equal(fixedBadge.nodeValue, 'Подключено')
  assert.equal(fixedStatusLabel.nodeValue, 'Мост к ядру')
  for (const [source, translated] of Object.entries({
    '写入权限': 'Права записи', '可见密级': 'Уровень доступа', '自动召回': 'Авто-извлечение',
    '近期窗口': 'Окно контекста', '自我重要性': 'Важность профиля', '信任': 'Уровень доверия',
    '信息差': 'Информационный разрыв', '情绪': 'Эмоциональный фон',
  })) assert.equal(l.tText(source), translated)
  assert.equal(protectedStatusValue.nodeValue, '已就绪')
  assert.equal(dataBadge.nodeValue, '知识')
  assert.equal(memory.nodeValue, '记忆')
  assert.equal(schema.nodeValue, '查询内容')
  assert.equal(receipt.nodeValue, '记忆节点已写入')
})

test('integrity manifest hashes match every authoritative payload file', () => {
  for (const entry of MANIFEST.files) {
    const bytes = readFileSync(resolve(ROOT, 'ui/minimal/payload', entry.path))
    const digest = createHash('sha256').update(bytes).digest('hex').toUpperCase()
    assert.equal(entry.sha256, digest, entry.path)
  }
})
