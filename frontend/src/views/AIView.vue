<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import * as ai from '../api/ai'
import type { ChatDetail, Conversation, ModelConfig, RunResult } from '../api/ai'
import { errorMessage } from '../api/client'
import { useAuthStore } from '../stores/auth'
import { registerJournalDraftGuard } from '../services/journalDraftGuard'
import { providerLabel, providerOptions } from '../utils/aiProviders'
import { renderChatReply } from '../utils/chatMarkdown'

const auth = useAuthStore()
const enabled = ref(false), ready = ref(false), initialized = ref(false)
const models = ref<ModelConfig[]>([]), conversations = ref<Conversation[]>([])
const total = ref(0), page = ref(1), detail = ref<ChatDetail | null>(null)
const selectedModel = ref(''), draft = ref(''), error = ref(''), notice = ref('')
const busy = ref(false), loading = ref(false), editor = ref<HTMLDialogElement>()
const messageList = ref<HTMLElement>(), editing = ref<ModelConfig>()
const renameDialog = ref<HTMLDialogElement>(), renameTitle = ref('')
const confirmation = ref<HTMLDialogElement>(), confirmText = ref('')
let decision: ((value: boolean) => void) | undefined
const form = reactive({ name: '', provider: 'deepseek' as ai.Provider, base_url: 'https://api.deepseek.com', model: 'deepseek-flash', api_key: '' })
const baseline = ref(''), modelOpen = ref(false)
const pendingRequest = ref<string | null>(null)
const modelDirty = computed(() => modelOpen.value && JSON.stringify(form) !== baseline.value)
const dirty = computed(() => Boolean(draft.value.trim()) || modelDirty.value)
const pending = computed(() => detail.value?.messages.some(m => m.status === 'pending') || false)
const pages = computed(() => Math.max(1, Math.ceil(total.value / 30)))
let generation = 0, viewVersion = 0, listVersion = 0, disposed = false
let releaseGuard: (() => void) | undefined
const ownerId = auth.user?.id
const current = (g = generation) => !disposed && generation === g && auth.user?.id === ownerId
const time = (value: string) => new Date(value).toLocaleString()
function ask(message: string): Promise<boolean> {
  if (decision) return Promise.resolve(false)
  confirmText.value = message
  return new Promise(resolve => { decision = resolve; confirmation.value?.showModal() })
}
function resolveConfirm(value: boolean) { confirmation.value?.close(); decision?.(value); decision = undefined }
async function confirmDiscard() { return !dirty.value || await ask('有未保存的消息或模型配置，确定放弃并离开吗？') }
function showRun(result: RunResult) {
  pendingRequest.value = result.status === 'pending' ? result.request_id : null
  if (result.status === 'completed') notice.value = '请求已完成。'
  else if (result.status === 'pending') notice.value = '请求仍在处理中，请稍后刷新状态。'
  else error.value = ai.aiFailure(result.error_code)
}
async function refreshList() {
  const g = generation, request = ++listVersion
  const result = await ai.listConversations(page.value)
  if (!current(g) || request !== listVersion) return
  conversations.value = result.items; total.value = result.total
  if (page.value > pages.value) { page.value = pages.value; await refreshList() }
}
async function openChat(chat: Conversation, discard = true) {
  if (discard && !(await confirmDiscard())) return
  const g = generation, v = ++viewVersion
  loading.value = true; if (discard) error.value = ''
  if (discard) draft.value = ''
  try {
    const result = await ai.getConversation(chat.id)
    if (!current(g) || v !== viewVersion) return
    detail.value = result; selectedModel.value = result.conversation.config_id || ''
    await nextTick(); messageList.value?.scrollTo({ top: messageList.value.scrollHeight })
  } catch (e) { if (current(g) && v === viewVersion) error.value = errorMessage(e) }
  finally { if (current(g) && v === viewVersion) loading.value = false }
}
async function loadOlder() {
  const chat = detail.value
  if (!chat || loading.value || !chat.messages.length) return
  const g = generation, v = viewVersion
  loading.value = true
  try {
    const result = await ai.getConversation(chat.conversation.id, chat.messages[0]!.sequence)
    if (!current(g) || v !== viewVersion) return
    detail.value = { ...result, messages: [...result.messages, ...chat.messages] }
  } catch (e) { if (current(g) && v === viewVersion) error.value = errorMessage(e) }
  finally { if (current(g) && v === viewVersion) loading.value = false }
}
async function perform(action: () => Promise<void>) {
  if (busy.value || !current()) return
  const g = generation
  busy.value = true; error.value = ''; notice.value = ''
  try { await action() } catch (e) { if (current(g)) error.value = errorMessage(e) }
  finally { if (current(g)) busy.value = false }
}
async function newChat() {
  if (!(await confirmDiscard())) return
  const g = generation
  await perform(async () => {
    const configId = selectedModel.value || models.value[0]?.id
    if (!configId) { error.value = '请先添加模型配置。'; return }
    const chat = await ai.createConversation(configId)
    if (!current(g)) return
    draft.value = ''; page.value = 1
    await refreshList(); if (current(g)) await openChat(chat, false)
  })
}
async function editChat(rename: boolean) {
  const chat = detail.value?.conversation
  if (!chat || !selectedModel.value) return
  if (rename) { renameTitle.value = chat.title; renameDialog.value?.showModal(); return }
  const title = chat.title
  if (!title.trim() || title.length > 100) { error.value = '名称需为 1–100 字。'; return }
  const g = generation, v = viewVersion, configId = selectedModel.value
  const target = models.value.find(item => item.id === configId)
  const old = models.value.find(item => item.id === chat.config_id)
  const transfer = Boolean(detail.value?.messages.length && target && (!old || old.provider !== target.provider || old.base_url !== target.base_url))
  if (transfer && !(await ask(`切换至 ${providerLabel(target?.provider)}（${target?.base_url}）？之后发送消息时，本聊天选取的最近历史也将发送给该服务商。站内日记、笔记等仍不自动读取。`))) {
    selectedModel.value = chat.config_id || ''; return
  }
  if (!current(g) || v !== viewVersion) return
  await perform(async () => {
    try {
      const saved = await ai.updateConversation(chat, title, configId, transfer, target?.revision)
      if (!current(g)) return
      if (v === viewVersion && detail.value) detail.value.conversation = saved
      await refreshList()
    } finally {
      if (current(g) && v === viewVersion) selectedModel.value = detail.value?.conversation.config_id || ''
    }
  })
}
async function saveTitle() {
  const chat = detail.value?.conversation, title = renameTitle.value.trim()
  if (!chat || !selectedModel.value || !title || title.length > 100) return
  const g = generation, v = viewVersion, configId = selectedModel.value
  await perform(async () => {
    const result = await ai.updateConversation(chat, title, configId)
    if (!current(g)) return
    if (v === viewVersion && detail.value) detail.value.conversation = result
    renameDialog.value?.close()
    await refreshList()
  })
}
async function removeChat() {
  const chat = detail.value?.conversation
  if (!chat || !(await ask(`删除聊天“${chat.title}”及全部消息？此操作无法恢复。`)) || !(await confirmDiscard())) return
  const g = generation, v = viewVersion
  await perform(async () => {
    await ai.deleteConversation(chat)
    if (!current(g)) return
    if (v === viewVersion) { ++viewVersion; detail.value = null; draft.value = '' }
    await refreshList()
  })
}
async function send() {
  const chat = detail.value?.conversation, content = draft.value
  if (!chat || !content.trim() || pending.value || loading.value || busy.value) return
  const g = generation, id = chat.id, requestId = crypto.randomUUID()
  const v = viewVersion
  await perform(async () => {
    pendingRequest.value = requestId
    try {
      const result = await ai.sendMessage(chat, content, requestId)
      if (!current(g)) return
      showRun(result)
      if (v === viewVersion) draft.value = ''
    } catch (e) {
      if (current(g)) error.value = errorMessage(e) + ' 请先刷新状态，避免重复调用。'
    }
    if (!current(g)) return
    if (v === viewVersion && detail.value?.conversation.id === id) await openChat(detail.value.conversation, false)
    if (current(g)) await refreshList()
  })
}
async function sync() {
  const g = generation
  await perform(async () => {
    if (pendingRequest.value) {
      try { const result = await ai.getRequest(pendingRequest.value); if (current(g)) showRun(result) }
      catch { if (current(g)) { pendingRequest.value = null; notice.value = '请求未查到，请核对聊天记录。' } }
    }
    if (!current(g)) return
    if (detail.value) await openChat(detail.value.conversation, false)
    if (current(g)) await refreshList()
  })
}
function openModel(model?: ModelConfig) {
  if (busy.value) return
  editing.value = model
  Object.assign(form, { name: model?.name || '', provider: model?.provider || 'deepseek', base_url: model?.base_url || 'https://api.deepseek.com', model: model?.model || 'deepseek-flash', api_key: '' })
  baseline.value = JSON.stringify(form); modelOpen.value = true; editor.value?.showModal()
}
function changeProvider() {
  if (editing.value) return
  const option = providerOptions.find(item => item.id === form.provider)!
  form.base_url = option.url; form.model = option.model; form.api_key = ''
}
async function closeModel() {
  if (busy.value || (modelDirty.value && !(await ask('放弃未保存的模型配置？')))) return
  form.api_key = ''; modelOpen.value = false; editor.value?.close()
}
async function saveModel(andTest = false) {
  const g = generation
  await perform(async () => {
    const body = { name: form.name, base_url: form.base_url, model: form.model, provider: form.provider, ...(form.api_key ? { api_key: form.api_key } : {}) }
    const saved = await ai.saveModel(body, editing.value)
    if (!current(g)) return
    form.api_key = ''; editing.value = saved; baseline.value = JSON.stringify(form)
    const result = await ai.listModels()
    if (!current(g)) return
    models.value = result; notice.value = '模型配置已加密保存。'
    if (!selectedModel.value && !detail.value) selectedModel.value = saved.id
    if (andTest) {
      const requestId = crypto.randomUUID(); pendingRequest.value = requestId
      const test = await ai.testModel(saved, requestId)
      if (current(g)) showRun(test)
    }
  })
}
async function removeModel(model: ModelConfig) {
  if (!(await ask(`删除配置“${model.name}”？聊天记录将保留，相关聊天需要重新选择模型。`))) return
  const g = generation
  await perform(async () => {
    await ai.deleteModel(model)
    const result = await ai.listModels()
    if (!current(g)) return
    models.value = result
    if (detail.value) await openChat(detail.value.conversation, false)
    if (current(g)) { if (!detail.value) selectedModel.value = result[0]?.id || ''; await refreshList() }
  })
}
async function initialize() {
  const g = generation
  try {
    const status = await ai.aiStatus()
    if (!current(g)) return
    enabled.value = status.enabled; ready.value = status.encryption_ready
    if (!status.enabled || !status.encryption_ready) return
    const result = await ai.listModels()
    if (!current(g)) return
    models.value = result; selectedModel.value = result[0]?.id || ''
    await refreshList()
    if (current(g) && conversations.value[0]) await openChat(conversations.value[0], false)
  } catch (e) { if (current(g)) error.value = errorMessage(e) }
  finally { if (current(g)) initialized.value = true }
}
function beforeUnload(e: BeforeUnloadEvent) { if (dirty.value || busy.value) { e.preventDefault(); e.returnValue = '' } }
async function confirmLeave() { return !busy.value && confirmDiscard() }
watch(() => auth.user?.id, () => {
  ++generation; ++viewVersion; ++listVersion
  models.value = []; conversations.value = []; detail.value = null
  draft.value = ''; form.api_key = ''; modelOpen.value = false; editor.value?.close()
  renameTitle.value = ''; renameDialog.value?.close()
  resolveConfirm(false)
  error.value = ''; notice.value = ''; pendingRequest.value = null; busy.value = false
  enabled.value = false; ready.value = false
}, { flush: 'sync' })
onBeforeRouteLeave(confirmLeave)
onMounted(() => { releaseGuard = registerJournalDraftGuard(confirmLeave); window.addEventListener('beforeunload', beforeUnload); void initialize() })
onUnmounted(() => { disposed = true; ++viewVersion; form.api_key = ''; resolveConfirm(false); releaseGuard?.(); window.removeEventListener('beforeunload', beforeUnload) })
</script>

<template>
  <header class="page-heading"><div><p class="eyebrow">YOUR AI SPACE</p><h1>AI 助手</h1><p>每一个话题，都有自己的空间。</p></div><span>个人模型 · 加密保存</span></header>
  <p v-if="!initialized" role="status">正在读取 AI 配置…</p>
  <section v-else-if="!enabled" class="panel"><h2>AI 功能暂未启用</h2><p>请由网站维护者开启 AI 功能。启用后，所有登录用户都可以配置自己的模型。</p></section>
  <section v-else-if="!ready" class="panel"><h2>内容加密尚未就绪</h2><p>服务器需要配置已有内容密钥，完成前无法保存 API Key 和聊天。请联系维护者检查密钥配置。</p></section>
  <template v-else>
    <p class="privacy">每个账号使用自己的 API Key，模型配置与聊天分别保存。普通聊天仅发送当前会话选取的消息给当前所选服务商，不自动读取日记、笔记或任务。API 按用量计费。</p>
    <div class="ai-workspace">
      <aside class="panel chat-sidebar">
        <button class="primary-button" :disabled="busy || !models.length" @click="newChat">＋ 新建聊天</button>
        <nav class="chat-list" aria-label="聊天会话">
          <button v-for="chat in conversations" :key="chat.id" class="chat-item" :aria-current="detail?.conversation.id === chat.id ? 'true' : undefined" @click="openChat(chat)"><strong>{{ chat.title }}</strong><small>{{ time(chat.updated_at) }}</small></button>
          <p v-if="!conversations.length" class="muted">添加模型后，开启第一个话题。</p>
        </nav>
        <div class="row"><button class="quiet" :disabled="page <= 1 || busy" @click="page--; refreshList().catch(e => error = errorMessage(e))">上一页</button><span>{{ page }}/{{ pages }}</span><button class="quiet" :disabled="page >= pages || busy" @click="page++; refreshList().catch(e => error = errorMessage(e))">下一页</button></div>
        <div class="model-list"><h2>我的模型</h2><button class="quiet" :disabled="busy" @click="openModel()">＋ 添加模型配置</button>
          <article v-for="model in models" :key="model.id"><strong>{{ model.name }}</strong><small>{{ model.model }} · Key 已配置</small><div class="row"><button class="quiet" :disabled="busy" @click="openModel(model)">编辑 / 测试</button><button class="quiet danger" :disabled="busy" @click="removeModel(model)">删除</button></div></article>
        </div>
      </aside>
      <section class="panel chat-main" :aria-busy="loading || busy">
        <div class="chat-toolbar"><h2>{{ detail?.conversation.title || '开启新的对话' }}</h2><div class="row"><button class="quiet" :disabled="busy || !detail || !selectedModel" @click="editChat(true)">重命名</button><button class="quiet danger" :disabled="busy || !detail" @click="removeChat">删除聊天</button></div></div>
        <label class="model-choice">当前模型<select v-model="selectedModel" :disabled="busy || pending" @change="detail && editChat(false)"><option value="" disabled>请选择模型</option><option v-for="model in models" :key="model.id" :value="model.id">{{ model.name }} · {{ model.model }}</option></select></label>
        <p class="muted context-hint">切换模型后，新回复使用所选模型。历史保留；每次最多携带最近 10 轮、合计 12000 字符的完整历史。</p>
        <p v-if="loading" role="status" class="muted">正在读取聊天…</p>
        <div ref="messageList" class="messages" role="log" aria-label="聊天消息">
          <button v-if="detail?.has_older" class="quiet" :disabled="loading" @click="loadOlder">加载更早消息</button>
          <p v-if="!detail?.messages.length" class="chat-empty">从一个问题、一个想法开始。<br>聊天记录与你的账号绑定，刷新后仍可查看。</p>
          <article v-for="message in detail?.messages" :key="message.id" class="message" :class="message.role"><div class="message-meta"><strong>{{ message.role === 'user' ? '你' : providerLabel(message.provider || 'deepseek') }}</strong><span v-if="message.model">{{ message.config_name }} · {{ message.model }}</span><time>{{ time(message.created_at) }}</time></div><div v-if="message.role === 'assistant'" class="message-body rendered" v-html="renderChatReply(message.content)"></div><div v-else class="message-body">{{ message.content }}</div><p v-if="message.status === 'pending'" class="muted">等待回复，可点击刷新状态。中断后不会自动重新调用。</p><p v-if="message.status === 'failed' || message.status === 'unknown'" class="form-error">{{ ai.aiFailure(message.error_code) }}</p><small v-if="message.context_truncated">较早历史已超出本次上下文，仍保存在聊天记录中。</small><small v-if="message.length_limited">本次回复达到长度上限，可继续追问。</small></article>
        </div>
        <form class="composer" @submit.prevent="send"><label for="ai-message" class="sr-only">发送消息</label><textarea id="ai-message" v-model="draft" rows="3" maxlength="4000" :disabled="!detail || busy || loading || pending" placeholder="输入消息（最多 4000 字符）。Enter 换行，Ctrl / ⌘ + Enter 发送。" @keydown.ctrl.enter.prevent="send" @keydown.meta.enter.prevent="send"></textarea><div class="row"><button type="button" class="quiet" :disabled="busy" @click="sync">刷新状态</button><span class="muted">{{ draft.length }}/4000</span><button class="primary-button" :disabled="busy || loading || pending || !detail || !selectedModel || !draft.trim()">{{ busy ? '处理中…' : '发送' }}</button></div></form>
      </section>
    </div>
  </template>
  <p v-if="error" class="form-error feedback" role="alert">{{ error }}</p><p v-if="notice" class="form-success feedback" role="status">{{ notice }}</p>
  <dialog ref="confirmation" class="model-dialog" aria-labelledby="confirm-title" @cancel.prevent="resolveConfirm(false)"><h2 id="confirm-title">确认操作</h2><p>{{ confirmText }}</p><div class="row"><button class="quiet" autofocus @click="resolveConfirm(false)">返回</button><button class="quiet" @click="resolveConfirm(true)">确认</button></div></dialog>
  <dialog ref="renameDialog" class="model-dialog" aria-labelledby="rename-title" @cancel="busy && $event.preventDefault()">
    <h2 id="rename-title">重命名聊天</h2><form @submit.prevent="saveTitle"><label>聊天名称<input v-model="renameTitle" required maxlength="100" :disabled="busy"></label><div class="row"><button class="primary-button" :disabled="busy || !renameTitle.trim()">保存名称</button><button type="button" class="quiet" :disabled="busy" @click="renameDialog?.close()">取消</button></div></form><p v-if="error" class="form-error" role="alert">{{ error }}</p>
  </dialog>
  <dialog ref="editor" class="model-dialog" aria-labelledby="model-title" @cancel.prevent="closeModel">
    <h2 id="model-title">{{ editing ? '编辑模型配置' : '添加模型配置' }}</h2>
    <form @submit.prevent="saveModel(false)"><fieldset :disabled="busy"><label>显示名称<input v-model="form.name" required maxlength="80" placeholder="我的 DeepSeek"></label><label>服务商<select v-model="form.provider" :disabled="Boolean(editing)" @change="changeProvider"><option v-for="option in providerOptions" :key="option.id" :value="option.id">{{ option.label }}</option></select></label><label>API 地址<input v-model="form.base_url" required type="url" :disabled="Boolean(editing)" placeholder="https://api.deepseek.com"></label><small>仅支持所选服务商的官方 HTTPS 接口。百炼可填写同地域的业务空间地址；更换服务商或地址请新增配置。</small><label>模型名称 / 版本 ID<input v-model="form.model" placeholder="填写开放平台提供的模型 ID" list="deepseek-models" pattern="[a-zA-Z0-9_.-]+" required maxlength="100"></label><datalist id="deepseek-models"><option value="deepseek-flash"></option><option value="deepseek-v4-pro"></option></datalist><label>API Key<input v-model="form.api_key" type="password" autocomplete="new-password" :required="!editing" minlength="8" maxlength="512" :placeholder="editing ? '已配置，留空保留原 Key' : '填写开放平台的 API Key'"></label><p class="muted">Key 通过 HTTPS 提交，后端加密保存，不回显明文。服务器具备解密调用能力。测试会发送一条简短请求，可能产生少量费用。</p><div class="row"><button class="primary-button">保存配置</button><button type="button" class="quiet" @click="saveModel(true)">保存并测试连接</button><button type="button" class="quiet" @click="closeModel">关闭</button></div></fieldset></form>
    <p v-if="busy" role="status">正在保存 / 请求，请稍候…</p><p v-if="error" class="form-error" role="alert">{{ error }}</p><p v-if="notice" class="form-success" role="status">{{ notice }}</p>
  </dialog>
</template>

<style scoped>
.rendered{white-space:normal!important}.rendered :deep(p){margin:.6em 0}.rendered :deep(h1),.rendered :deep(h2),.rendered :deep(h3){font-size:1.2em;line-height:1.5;margin:1em 0 .5em}.rendered :deep(ul),.rendered :deep(ol){padding-left:1.6em}.rendered :deep(pre){white-space:pre;overflow:auto;padding:12px;border:1px solid #8884;border-radius:8px;max-width:100%;background:#8881}.rendered :deep(code){font-family:ui-monospace,Consolas,monospace;font-size:.9em}.rendered :deep(table){display:block;max-width:100%;overflow:auto;border-collapse:collapse;margin:12px 0}.rendered :deep(th),.rendered :deep(td){padding:7px 12px;border:1px solid #8885;text-align:left}.rendered :deep(blockquote){margin:12px 0;padding-left:14px;border-left:3px solid #8887;opacity:.85}.rendered :deep(a){overflow-wrap:anywhere;color:inherit;text-decoration:underline}
.page-heading{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}.page-heading h1{margin:8px 0}.privacy,.context-hint{font-size:calc(12px * var(--ui-font-scale,1));line-height:1.7}.privacy{margin:16px 0}.ai-workspace{display:grid;grid-template-columns:minmax(210px,260px) minmax(0,1fr);gap:18px;align-items:start}.chat-sidebar{padding:18px!important;min-width:0;max-height:calc(100dvh - 220px);overflow:auto}.chat-sidebar>.primary-button{margin:0 0 14px;width:100%}.chat-list{display:flex;flex-direction:column;gap:6px;max-height:36vh;overflow:auto}.chat-item{padding:12px;text-align:left;color:inherit;font:inherit;border:1px solid transparent;border-radius:8px;cursor:pointer}.chat-item[aria-current=true]{border-color:currentColor}.chat-item strong,.model-list strong{display:block;overflow-wrap:anywhere}.chat-item small,.model-list small{display:block;font-size:.75em;opacity:.72;margin-top:5px}.row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.quiet{padding:7px 10px;border-radius:7px;border:1px solid transparent;font:inherit;font-size:calc(12px * var(--ui-font-scale,1));color:inherit;cursor:pointer}.danger{color:#a33636}.chat-sidebar>.row{margin-top:12px;justify-content:space-between;font-size:.8em}.model-list{margin-top:22px;padding-top:14px;border-top:1px solid #8884}.model-list h2{font-size:1em}.model-list article{margin-top:14px;padding-top:10px;border-top:1px solid #8883}.chat-main{padding:22px!important;min-width:0;display:flex;flex-direction:column;height:calc(100dvh - 210px);min-height:480px}.chat-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.chat-toolbar h2{font-size:1.1em;margin:0;overflow-wrap:anywhere}.model-choice{display:flex;align-items:center;gap:12px;flex-wrap:wrap;font-size:.85em;margin-top:14px}.model-choice select{flex:1;width:auto;min-width:120px;margin:0}.messages{overflow:auto;flex:1;min-height:180px;padding:8px 4px;overscroll-behavior:contain}.message{margin:12px 0;padding:16px;border:1px solid #8883;border-radius:10px}.message.user{margin-left:6%;background:rgba(127,127,127,.04)}.message.assistant{margin-right:3%}.message-meta{display:flex;gap:10px;flex-wrap:wrap;font-size:.7em;opacity:.75}.message-meta time{margin-left:auto}.message-body{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.85;font-size:calc(14px * var(--ui-font-scale,1));margin-top:10px}.message small{display:block;opacity:.72;margin-top:12px}.chat-empty{margin:70px auto;text-align:center;line-height:2;opacity:.65}.composer{padding-top:14px;border-top:1px solid #8884}.composer textarea{width:100%;box-sizing:border-box;resize:vertical;max-height:200px;min-height:85px;padding:12px;border:1px solid #8886;border-radius:8px;color:inherit;font:inherit;line-height:1.6}.composer .row{justify-content:flex-end;margin-top:8px}.composer .primary-button{width:auto;margin:0}.model-dialog{width:min(540px,calc(100vw - 40px));max-height:87dvh;overflow:auto;border-radius:12px;padding:24px;color:var(--text-primary)}.model-dialog label{display:block;margin-top:14px}.model-dialog input,.model-dialog select{width:100%;box-sizing:border-box;margin-top:6px}.model-dialog fieldset{border:0;padding:0;margin:0;min-width:0}.model-dialog .primary-button{margin:0;width:auto}.model-dialog .row{margin-top:18px}.model-dialog small{font-size:.75em}.feedback{white-space:pre-wrap}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}@media(max-width:900px){.ai-workspace{grid-template-columns:1fr}.chat-sidebar{max-height:340px}.chat-list{max-height:160px}.chat-main{height:75dvh;min-height:500px}.model-list article{display:inline-block;vertical-align:top;width:calc(50% - 14px);margin-right:14px}}@media(max-width:480px){.chat-main{padding:14px!important}.model-list article{display:block;width:100%}.message{padding:12px}.message.user{margin-left:0}.message.assistant{margin-right:0}}
</style>
