import { readFileSync } from 'node:fs'
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { createSSRApp, reactive } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import ts from 'typescript'

const uri = text => `data:text/javascript;base64,${Buffer.from(text).toString('base64')}`
const compile = text => ts.transpile(text, { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 })
const original = {
  id: 'idea-1', content: 'A passing thought', pinned: false, revision: 'original-revision',
  created_at: '2026-12-03T02:00:00Z', updated_at: '2026-12-03T02:00:00Z',
}
const state = {
  auth: reactive({ user: { id: 'idea-test-owner', timezone: 'Asia/Shanghai' } }),
  calls: [], rows: [], failure: false, createWait: null, mount: null, guard: null,
  async listIdeas(q, page) {
    this.calls.push(['list', q, page])
    return { items: this.rows.map(row => ({ ...row })), total: this.rows.length, page, page_size: 20 }
  },
  async createIdea(content) {
    this.calls.push(['create', content])
    if (this.createWait) await this.createWait
    if (this.failure) throw new Error('Network failed')
    const row = { ...original, id: 'new-idea', content }
    this.rows.push(row)
    return row
  },
  async editIdea(item, content) {
    this.calls.push(['edit', item, content])
    if (this.failure) throw new Error('Idea changed; reload')
    this.rows = [{ ...item, content, revision: 'updated-revision' }]
  },
  async pinIdea(item) { this.calls.push(['pin', item]); this.rows = [{ ...item, pinned: !item.pinned }] },
  async deleteIdea(item) {
    this.calls.push(['delete', item])
    if (this.failure) throw new Error('Idea changed; reload')
    this.rows = []
  },
}
globalThis.__ideasTest = state
globalThis.window = new EventTarget()
const mocks = {
  vue: uri(`export { computed, ref, watch } from ${JSON.stringify(import.meta.resolve('vue'))}; export const onMounted = fn => globalThis.__ideasTest.mount = fn; export const onUnmounted = () => {};`),
  'vue-router': uri('export const onBeforeRouteLeave = () => {}'),
  '../stores/auth': uri('export const useAuthStore = () => globalThis.__ideasTest.auth'),
  '../api/ideas': uri(['createIdea', 'deleteIdea', 'editIdea', 'listIdeas', 'pinIdea'].map(name => `export const ${name} = (...args) => globalThis.__ideasTest.${name}(...args)`).join(';')),
  '../api/client': uri('export const errorMessage = e => e.message'),
  '../services/journalDraftGuard': uri('export const registerJournalDraftGuard = fn => { globalThis.__ideasTest.guard = fn; return () => {} }'),
}
const component = readFileSync(new URL('../src/views/IdeasView.vue', import.meta.url), 'utf8')
const { descriptor } = parse(component)
const exposed = ['draft', 'query', 'appliedQuery', 'page', 'data', 'expanded', 'busy', 'loading', 'error', 'notice', 'editing', 'editContent', 'editError', 'deleteTarget', 'deleteError', 'editDialog', 'deleteDialog', 'discardDialog', 'pages', 'dirty', 'editDirty', 'time', 'content', 'toggleExpanded', 'load', 'search', 'refresh', 'add', 'edit', 'resolveDiscard', 'closeEdit', 'saveEdit', 'togglePin', 'askDelete', 'remove', 'confirmLeave']
const script = compile(descriptor.scriptSetup.content + '\nexport { ' + exposed.join(', ') + ' };')
  .replace(/from (['"])([^'"]+)\1/g, (_, _quote, name) => `from '${mocks[name]}'`)
const view = await import(uri(script))
const template = compileTemplate({ source: descriptor.template.content, filename: 'IdeasView.vue', id: 'ideas-test', ssr: true })
assert.equal(template.errors.length, 0)
const renderCode = template.code.replace(/from (['"])(vue(?:\/server-renderer)?)\1/g, (_, _quote, name) => `from ${JSON.stringify(import.meta.resolve(name))}`)
const { ssrRender } = await import(uri(renderCode))
const html = () => renderToString(createSSRApp({ setup: () => view, ssrRender }))
beforeEach(async () => {
  view.resolveDiscard(false)
  state.auth.user = { id: 'idea-test-owner', timezone: 'Asia/Shanghai' }
  state.calls = []; state.rows = [{ ...original }]; state.failure = false; state.createWait = null
  view.busy.value = false; view.loading.value = false
  view.draft.value = ''; view.query.value = ''; view.appliedQuery.value = ''; view.page.value = 1
  view.error.value = ''; view.notice.value = ''; view.editing.value = null
  view.editContent.value = ''; view.editError.value = ''; view.deleteError.value = ''
  view.editDialog.value = { showModal() {}, close() {} }
  view.deleteDialog.value = { showModal() {}, close() {} }
  view.discardDialog.value = { showModal() {}, close() {} }
  await view.load()
})

test('quick capture sends the body and refreshes the list after success', async () => {
  view.draft.value = 'Just a new idea\nKeep it.'
  await view.add()
  assert.deepEqual(state.calls.find(call => call[0] === 'create'), ['create', 'Just a new idea\nKeep it.'])
  assert.equal(view.draft.value, '')
  assert.equal(view.data.value.total, 2)
})

test('failed capture retains the draft', async () => {
  state.failure = true; view.draft.value = 'Do not lose this'
  await view.add()
  assert.equal(view.draft.value, 'Do not lose this')
  assert.equal(view.error.value, 'Network failed')
})

test('search sends literal keywords and resets pagination', async () => {
  view.query.value = '  %_idea  '; view.page.value = 4
  view.search()
  await Promise.resolve()
  assert.deepEqual(state.calls.at(-1), ['list', '%_idea', 1])
})

test('edit cancellation can preserve or discard only the edited body', async () => {
  view.draft.value = 'Separate new draft'
  view.edit({ ...original }); view.editContent.value = 'Changed text'
  let pending = view.closeEdit()
  view.resolveDiscard(false); await pending
  assert.equal(view.editContent.value, 'Changed text')
  assert.ok(view.editing.value)
  pending = view.closeEdit()
  view.resolveDiscard(true); await pending
  assert.equal(view.editing.value, null)
  assert.equal(view.draft.value, 'Separate new draft')
})

test('save conflicts preserve the visible editor and its original revision', async () => {
  view.edit({ ...original }); view.editContent.value = 'Changed text'; state.failure = true
  await view.saveEdit()
  assert.equal(view.editContent.value, 'Changed text')
  assert.equal(view.editing.value.revision, original.revision)
  assert.equal(view.editError.value, 'Idea changed; reload')
})

test('pinning and deletion use the displayed version', async () => {
  await view.togglePin({ ...original })
  assert.equal(view.data.value.items[0].pinned, true)
  const pinned = view.data.value.items[0]
  view.askDelete(pinned)
  await view.remove()
  assert.equal(state.calls.find(call => call[0] === 'delete')[1].revision, pinned.revision)
  assert.equal(view.data.value.total, 0)
})

test('delete conflicts keep the confirmation open and preserve the list', async () => {
  view.askDelete({ ...original }); state.failure = true
  await view.remove()
  assert.equal(view.deleteError.value, 'Idea changed; reload')
  assert.equal(view.deleteTarget.value.id, original.id)
  assert.equal(view.data.value.total, 1)
})

test('old account responses cannot repopulate the new account view', async () => {
  let finish
  state.createWait = new Promise(resolve => { finish = resolve })
  view.draft.value = 'Old account idea'
  const pending = view.add()
  state.auth.user = { id: 'other-owner', timezone: 'Asia/Shanghai' }
  finish(); await pending
  assert.equal(view.data.value, null)
  assert.equal(view.draft.value, '')
  assert.equal(view.notice.value, '')
})

test('logout and navigation use the unsaved-input confirmation', async () => {
  state.mount()
  view.draft.value = 'Not saved yet'
  const pending = state.guard()
  view.resolveDiscard(false)
  assert.equal(await pending, false)
  assert.equal(view.draft.value, 'Not saved yet')
})

test('long ideas expand without splitting Unicode and HTML is displayed as text', async () => {
  const item = { ...original, content: '🐦'.repeat(301) + '\n<script>alert(1)</script>' }
  assert.equal(Array.from(view.content(item)).length, 301)
  view.toggleExpanded(item)
  assert.equal(view.content(item), item.content)
  view.data.value.items = [item]
  const output = await html()
  assert.match(output, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/)
  assert.doesNotMatch(output, /<script>alert/)
})
