import { readFileSync } from 'node:fs'
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import ts from 'typescript'

const uri = text => `data:text/javascript;base64,${Buffer.from(text).toString('base64')}`
const compile = text => ts.transpile(text, { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 })
const original = {
  id: 'local:2026-12-01', entry_date: '2026-12-01', title: 'Yesterday',
  content: '## Reflection\n\n**A good day**', revision: 'original-revision',
  created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
}
const state = {
  auth: { user: { id: 'reading-test-user', timezone: 'Asia/Shanghai' } },
  props: { encrypted: false, externalBusy: false },
  failure: false, writes: [],
  directory: { state: { value: { status: 'ready', bindingVersion: 1 } }, local: () => storage },
}
const storage = {
  async getDay(date) { return { entry_date: date, entry: { ...original } } },
  async today() { return { entry_date: original.entry_date, entry: { ...original } } },
  async list() { return { items: [], total: 0, page: 1, page_size: 10 } },
  async save(date, input) {
    if (state.failure) throw new Error('File changed; reload first')
    state.writes.push(input)
    return { ...original, entry_date: date, title: input.title, content: input.content, revision: 'saved-revision' }
  },
}
globalThis.__journalReadingTest = state
const markdown = compile(readFileSync(new URL('../src/utils/markdown.ts', import.meta.url), 'utf8'))
  .replace(/from ['"]markdown-it['"]/, `from ${JSON.stringify(import.meta.resolve('markdown-it'))}`)
const mocks = {
  vue: uri(`export { computed, reactive, ref } from ${JSON.stringify(import.meta.resolve('vue'))}; export const onMounted = () => {}; export const onUnmounted = () => {}; export const watch = () => {};`),
  'vue-router': uri('export const onBeforeRouteLeave = () => {}'),
  '../stores/auth': uri('export const useAuthStore = () => globalThis.__journalReadingTest.auth'),
  '../stores/journalStorage': uri('export const useJournalStorage = () => globalThis.__journalReadingTest.directory'),
  '../services/localJournalStorage': uri('export class LocalDirectoryError extends Error {}'),
  '../services/journalStorage': uri('export class JournalStorageError extends Error {}; export const createJournalStorage = () => globalThis.__journalReadingTest.storage'),
  '../api/journals': uri('export const encryptedJournalTransport = {}'),
  '../api/client': uri('export const errorMessage = e => e.message'),
  '../utils/markdown': uri(markdown),
  '../services/journalDraftGuard': uri('export const registerJournalDraftGuard = () => () => {}'),
}
state.storage = storage
const component = readFileSync(new URL('../src/components/LocalJournalEditor.vue', import.meta.url), 'utf8')
const { descriptor } = parse(component)
const exposed = ['form', 'saved', 'ready', 'editing', 'dirty', 'error', 'notice', 'props', 'sourceChanged', 'apply', 'openDay', 'beginEditing', 'cancelEditing', 'save', 'resolveDiscard', 'discardDialog', 'preview', 'connected', 'localReady', 'dateInput', 'selectedDate', 'busy', 'loading', 'records', 'total', 'page', 'pages', 'filters', 'historyError', 'history', 'requestSave', 'requestCopy', 'dailyTemplate', 'deleteDialog', 'transferDialog', 'transferAction', 'copySaved', 'remove', 'auth']
const prefix = 'const defineProps = () => globalThis.__journalReadingTest.props; const defineEmits = () => () => {};\n'
const script = compile(prefix + descriptor.scriptSetup.content + '\nexport { ' + exposed.join(', ') + ' };')
  .replace(/from (['"])([^'"]+)\1/g, (_, _quote, name) => `from '${mocks[name]}'`)
const view = await import(uri(script))
const rendered = compileTemplate({ source: descriptor.template.content, filename: 'LocalJournalEditor.vue', id: 'journal-reading-test', ssr: true })
assert.equal(rendered.errors.length, 0)
const renderCode = rendered.code.replace(/from (['"])(vue(?:\/server-renderer)?)\1/g, (_, _quote, name) => `from ${JSON.stringify(import.meta.resolve(name))}`)
const { ssrRender } = await import(uri(renderCode))
const html = () => renderToString(createSSRApp({ setup: () => ({ ...view, ...state.props }), ssrRender }))
beforeEach(async () => {
  view.resolveDiscard(false)
  state.props.encrypted = false; state.props.externalBusy = false
  state.auth.user = { id: 'reading-test-user', timezone: 'Asia/Shanghai' }
  state.failure = false; state.writes = []
  view.sourceChanged.value = false; view.notice.value = ''; view.error.value = ''
  view.discardDialog.value = { showModal() {}, close() {} }
  view.apply({ entry_date: original.entry_date, entry: { ...original } })
  await view.openDay(original.entry_date)
})

for (const encrypted of [false, true]) {
  test(`${encrypted ? 'encrypted' : 'local'} history renders the journal without a source editor`, async () => {
    state.props.encrypted = encrypted
    await view.openDay(original.entry_date)
    const output = await html()
    assert.match(output, /<h2>Reflection<\/h2>/)
    assert.match(output, /<strong>A good day<\/strong>/)
    assert.match(output, /编辑日记/)
    assert.doesNotMatch(output, /<textarea|正文（Markdown）|id="local-journal-title"/)
    assert.equal(state.writes.length, 0)
  })
}

test('editing is explicit and a successful save returns to reading', async () => {
  view.beginEditing()
  assert.match(await html(), /<textarea/)
  view.form.content = '## Updated'
  await view.save()
  assert.equal(state.writes[0].expected_revision, original.revision)
  assert.equal(view.editing.value, false)
  assert.match(await html(), /<h2>Updated<\/h2>/)
  assert.doesNotMatch(await html(), /<textarea/)
})

test('new dates enter editing directly', async () => {
  view.apply({ entry_date: '2026-12-03', entry: null })
  assert.equal(view.editing.value, true)
  assert.match(await html(), /<textarea/)
})

test('cancelling an empty new entry offers a way to begin writing again', async () => {
  view.apply({ entry_date: '2026-12-03', entry: null })
  await view.cancelEditing()
  assert.equal(view.editing.value, false)
  assert.match(await html(), /开始记录/)
  view.beginEditing()
  assert.equal(view.editing.value, true)
})

test('declining discard retains the draft and editing state', async () => {
  view.beginEditing(); view.form.content = 'Unsaved draft'
  const pending = view.cancelEditing()
  view.resolveDiscard(false)
  await pending
  assert.equal(view.form.content, 'Unsaved draft')
  assert.equal(view.editing.value, true)
  assert.equal(state.writes.length, 0)
})

test('confirmed cancellation restores the saved body and reading state', async () => {
  view.beginEditing(); view.form.title = 'Draft title'; view.form.content = 'Unsaved draft'
  const pending = view.cancelEditing()
  view.resolveDiscard(true)
  await pending
  assert.equal(view.form.title, original.title)
  assert.equal(view.form.content, original.content)
  assert.equal(view.dirty.value, false)
  assert.equal(view.editing.value, false)
  assert.equal(state.writes.length, 0)
})

test('a failed save keeps the draft visible for recovery', async () => {
  view.beginEditing(); view.form.content = 'Unsaved draft'; state.failure = true
  await view.save()
  assert.equal(view.editing.value, true)
  assert.equal(view.form.content, 'Unsaved draft')
  assert.equal(view.error.value, 'File changed; reload first')
})

test('a changed account cannot accept an old cancellation', async () => {
  view.beginEditing(); view.form.content = 'Unsaved draft'
  const pending = view.cancelEditing()
  state.auth.user = { id: 'other-user', timezone: 'Asia/Shanghai' }
  view.resolveDiscard(true)
  await pending
  assert.equal(view.form.content, 'Unsaved draft')
  assert.equal(state.writes.length, 0)
})
