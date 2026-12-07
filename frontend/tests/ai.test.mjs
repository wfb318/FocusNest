import { readFileSync } from 'node:fs'
import { test, beforeEach } from 'node:test'
import assert from 'node:assert/strict'
import { createSSRApp, reactive } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import ts from 'typescript'

const uri = code => `data:text/javascript;base64,${Buffer.from(code).toString('base64')}`
const model = { id: 'config', revision: 'revision', name: 'DeepSeek', model: 'test', provider: 'deepseek', base_url: 'https://api.deepseek.com' }
const conv = { id: 'first', title: '第一聊天', config_id: 'config', revision: 'v1', updated_at: '2026-12-07T01:00:00Z' }
const state = {
  auth: reactive({ user: { id: 'owner' } }), calls: [], fail: false, hold: null, guard: null,
  async listConversations() { return { items: [conv], total: 1 } },
  async getConversation(id) { return { conversation: { ...conv, id }, messages: [], has_older: false } },
  async updateConversation(chat, title, configId, transfer, targetRevision) { this.calls.push(['update', chat.id, title, configId, transfer, targetRevision]); return { ...chat, title, config_id: configId } },
  async saveModel(body) { this.calls.push(['save', body]); if (this.fail) throw new Error('save failed'); return model },
  async listModels() { return [model] },
  async sendMessage(chat, content, requestId) {
    this.calls.push(['send', chat.id, content, requestId]); if (this.hold) await this.hold
    if (this.fail) throw new Error('network uncertain')
    return { status: 'completed', request_id: requestId }
  },
  async getRequest() { this.calls.push(['status']); return { status: 'completed' } },
  aiFailure: () => 'failed',
}
globalThis.__aiTest = state
globalThis.window = Object.assign(new EventTarget(), { confirm: () => true, prompt: () => 'renamed' })
const transpile = source => ts.transpile(source, { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 })
const markdownCode = transpile(readFileSync(new URL('../src/utils/markdown.ts', import.meta.url), 'utf8')).replace(/from ['"]markdown-it['"]/, `from ${JSON.stringify(import.meta.resolve('markdown-it'))}`)
const markdownUri = uri(markdownCode)
const chatCode = transpile(readFileSync(new URL('../src/utils/chatMarkdown.ts', import.meta.url), 'utf8')).replace(/from ['"]\.\/markdown['"]/, `from '${markdownUri}'`)
const providerCode = transpile(readFileSync(new URL('../src/utils/aiProviders.ts', import.meta.url), 'utf8'))
const mocks = {
  '../utils/chatMarkdown': uri(chatCode),
  '../utils/aiProviders': uri(providerCode),
  vue: uri(`export { computed, nextTick, reactive, ref, watch } from ${JSON.stringify(import.meta.resolve('vue'))}; export const onMounted = () => {}; export const onUnmounted = () => {};`),
  'vue-router': uri('export const onBeforeRouteLeave = () => {}'),
  '../stores/auth': uri('export const useAuthStore = () => globalThis.__aiTest.auth'),
  '../api/client': uri('export const errorMessage = e => e.message'),
  '../services/journalDraftGuard': uri('export const registerJournalDraftGuard = fn => { globalThis.__aiTest.guard = fn; return () => {} }'),
  '../api/ai': uri(['aiStatus', 'listModels', 'saveModel', 'deleteModel', 'testModel', 'listConversations', 'createConversation', 'getConversation', 'updateConversation', 'deleteConversation', 'sendMessage', 'getRequest', 'aiFailure'].map(name => `export const ${name} = (...args) => globalThis.__aiTest.${name}(...args)`).join(';')),
}
const { descriptor } = parse(readFileSync(new URL('../src/views/AIView.vue', import.meta.url), 'utf8'))
const exposed = ['enabled','ready','initialized','models','conversations','total','page','detail','selectedModel','draft','error','notice','busy','loading','editor','editing','form','modelOpen','baseline','pendingRequest','modelDirty','dirty','pending','pages','time','confirmDiscard','showRun','refreshList','openChat','loadOlder','perform','newChat','editChat','saveTitle','renameTitle','renameDialog','removeChat','send','sync','openModel','closeModel','saveModel','removeModel','initialize','confirmLeave','confirmation','confirmText','resolveConfirm','providerOptions','providerLabel','renderChatReply','changeProvider']
const script = ts.transpile(descriptor.scriptSetup.content + `\nexport { ${exposed.join(',')} };`, { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 })
  .replace(/from (['"])([^'"]+)\1/g, (_, q, name) => `from '${mocks[name]}'`)
const view = await import(uri(script))
const template = compileTemplate({ source: descriptor.template.content, filename: 'AIView.vue', id: 'ai-test', ssr: true })
assert.equal(template.errors.length, 0)
const compiled = template.code.replace(/from (['"])(vue(?:\/server-renderer)?)\1/g, (_, q, name) => `from ${JSON.stringify(import.meta.resolve(name))}`)
const { ssrRender } = await import(uri(compiled))
const html = () => renderToString(createSSRApp({ setup: () => ({ ...view, ai: state }), ssrRender }))
beforeEach(() => {
  view.resolveConfirm(false)
  state.auth.user = { id: 'owner' }; state.calls = []; state.fail = false; state.hold = null
  view.enabled.value = true; view.ready.value = true; view.initialized.value = true
  view.models.value = [{ ...model }]; view.conversations.value = [{ ...conv }]
  view.detail.value = { conversation: { ...conv }, messages: [], has_older: false }
  view.busy.value = false; view.loading.value = false; view.selectedModel.value = 'config'
  view.draft.value = ''; view.error.value = ''; view.notice.value = ''; view.pendingRequest.value = null
  view.modelOpen.value = false; Object.assign(view.form, { name: '', provider: 'deepseek', base_url: 'https://api.deepseek.com', model: 'deepseek-flash', api_key: '' })
  view.editor.value = { showModal() {}, close() {} }; window.confirm = () => true
  view.renameDialog.value = { showModal() {}, close() {} }; view.confirmation.value = { showModal() {}, close() {} }
})

test('switching chats preserves cancelled drafts and asks before discarding', async () => {
  view.draft.value = 'unsaved'; window.confirm = () => false
  const cancelled = view.openChat({ ...conv, id: 'second' }); view.resolveConfirm(false); await cancelled
  assert.equal(view.detail.value.conversation.id, 'first'); assert.equal(view.draft.value, 'unsaved')
  const accepted = view.openChat({ ...conv, id: 'second' }); view.resolveConfirm(true); await accepted
  assert.equal(view.detail.value.conversation.id, 'second'); assert.equal(view.draft.value, '')
})
test('saving model never prefills key and removes transient key after success', async () => {
  view.openModel(model); assert.equal(view.form.api_key, '')
  view.form.api_key = 'synthetic-key'; await view.saveModel()
  assert.equal(state.calls[0][1].api_key, 'synthetic-key')
  assert.equal(view.form.api_key, ''); assert.equal(view.modelDirty.value, false)
})
test('failed save preserves configuration input', async () => {
  view.openModel(model); state.fail = true; view.form.api_key = 'new-synthetic-key'
  await view.saveModel(); assert.equal(view.form.api_key, 'new-synthetic-key')
  assert.equal(view.error.value, 'save failed')
})
test('sending binds request to current chat, refreshes and clears accepted draft', async () => {
  view.draft.value = 'hello'; await view.send()
  const sent = state.calls.find(c => c[0] === 'send')
  assert.equal(sent[1], 'first'); assert.equal(sent[2], 'hello'); assert.match(sent[3], /^[a-f0-9-]{36}$/)
  assert.equal(view.draft.value, ''); assert.equal(view.busy.value, false)
})
test('uncertain network errors preserve draft and synchronization never sends again', async () => {
  state.fail = true; view.draft.value = 'maybe accepted'; await view.send()
  assert.equal(view.draft.value, 'maybe accepted'); assert.match(view.error.value, /先刷新状态/)
  assert.ok(view.pendingRequest.value); state.fail = false; await view.sync()
  assert.equal(state.calls.filter(c => c[0] === 'send').length, 1)
  assert.ok(state.calls.some(c => c[0] === 'status'))
})
test('responses cannot replace another selected chat or erase its draft', async () => {
  let done; state.hold = new Promise(resolve => { done = resolve })
  view.draft.value = 'old'; const sending = view.send()
  const switching = view.openChat({ ...conv, id: 'second' }); view.resolveConfirm(true); await switching; view.draft.value = 'second draft'
  done(); await sending
  assert.equal(view.detail.value.conversation.id, 'second'); assert.equal(view.draft.value, 'second draft')
})
test('logout clears secrets and rejects late responses', async () => {
  let done; state.hold = new Promise(resolve => { done = resolve })
  view.draft.value = 'old'; view.form.api_key = 'secret'; const sending = view.send()
  state.auth.user = { id: 'other' }; done(); await sending
  assert.equal(view.form.api_key, ''); assert.equal(view.detail.value, null); assert.equal(view.draft.value, '')
  assert.equal(view.enabled.value, false); assert.equal(view.notice.value, '')
})
test('rendered AI output escapes HTML and does not embed remote resources', async () => {
  view.detail.value.messages = [{ id: 'm', role: 'assistant', content: '<script>attack()</script><img src="https://evil.test">', created_at: conv.updated_at, status: 'completed', model: 'model' }]
  const output = await html()
  assert.ok(output.includes('&lt;script&gt;')); assert.ok(!output.includes('<script>attack'))
  assert.ok(!output.includes('<img src="https://evil.test">'))
})
test('busy requests and unsaved drafts prevent accidental route exit', async () => {
  view.busy.value = true; assert.equal(await view.confirmLeave(), false)
  view.busy.value = false; view.draft.value = 'draft'; window.confirm = () => false
  const leaving = view.confirmLeave(); view.resolveConfirm(false); assert.equal(await leaving, false)
})
test('feature-off message describes the global switch without account allowlisting', async () => {
  view.enabled.value = false
  const output = await html()
  assert.match(output, /AI 功能暂未启用/)
  assert.match(output, /所有登录用户/)
  assert.doesNotMatch(output, /启用指定账号|当前账号没有 AI 测试权限/)
})
test('rename uses an in-page form and preserves current message draft', async () => {
  view.draft.value = 'unsent question'; await view.editChat(true)
  view.renameTitle.value = 'new chat name'; await view.saveTitle()
  assert.equal(view.detail.value.conversation.title, 'new chat name')
  assert.equal(view.draft.value, 'unsent question')
})
test('assistant replies render Markdown headings, tables, lists and fenced code', async () => {
  view.detail.value.messages = [{ id: 'md', role: 'assistant', provider: 'qwen',
    content: '# 阅读标题\n\n- **重点**\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n```js\nconst x = 1\n```',
    created_at: conv.updated_at, status: 'completed' }]
  const output = await html()
  assert.match(output, /<h1>阅读标题<\/h1>/); assert.match(output, /<table>/)
  assert.match(output, /<strong>重点<\/strong>/); assert.match(output, /<pre><code/)
  assert.match(output, /通义千问/)
})
test('whole-answer Markdown source fences are shown in reading mode', () => {
  const output = view.renderChatReply('```markdown\n# 正文\n\n**加粗**\n```')
  assert.match(output, /<h1>正文<\/h1>/); assert.doesNotMatch(output, /language-markdown/)
})
test('a parser error falls back to escaped ordinary text', async () => {
  const failingRenderer = uri('export const renderMarkdown = () => { throw new Error("parse failed") }')
  const code = transpile(readFileSync(new URL('../src/utils/chatMarkdown.ts', import.meta.url), 'utf8'))
    .replace(/from ['"]\.\/markdown['"]/, `from '${failingRenderer}'`)
  const { renderChatReply } = await import(uri(code))
  assert.equal(renderChatReply('普通文字 <script>x</script>\n下一行'), '普通文字 &lt;script&gt;x&lt;/script&gt;<br>下一行')
})
test('new provider selection resets endpoint, model and transient key', () => {
  view.openModel(); view.form.api_key = 'old-synthetic-key'; view.form.provider = 'qwen'
  view.changeProvider()
  assert.match(view.form.base_url, /dashscope/); assert.equal(view.form.api_key, '')
  assert.equal(view.form.model, 'qwen-plus')
})
test('cross-provider switches require explicit consent and bind target revision', async () => {
  view.models.value.push({ ...model, id: 'qwen', provider: 'qwen', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', revision: 'target-revision' })
  view.detail.value.messages = [{ role: 'user', content: 'private history' }]
  view.selectedModel.value = 'qwen'
  let changing = view.editChat(false); view.resolveConfirm(false); await changing
  assert.equal(view.selectedModel.value, 'config'); assert.equal(state.calls.length, 0)
  view.selectedModel.value = 'qwen'
  changing = view.editChat(false); view.resolveConfirm(true); await changing
  assert.deepEqual(state.calls[0].slice(-2), [true, 'target-revision'])
})
