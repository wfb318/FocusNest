<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { createIdea, deleteIdea, editIdea, listIdeas, pinIdea } from '../api/ideas'
import type { Idea, IdeaPage } from '../api/ideas'
import { errorMessage } from '../api/client'
import { useAuthStore } from '../stores/auth'
import { registerJournalDraftGuard } from '../services/journalDraftGuard'

const auth = useAuthStore()
const ownerId = auth.user?.id
const draft = ref('')
const query = ref('')
const appliedQuery = ref('')
const page = ref(1)
const data = ref<IdeaPage | null>(null)
const expanded = ref(new Set<string>())
const busy = ref(false)
const loading = ref(false)
const error = ref('')
const notice = ref('')
const editing = ref<Idea | null>(null)
const editContent = ref('')
const editError = ref('')
const deleteTarget = ref<Idea | null>(null)
const deleteError = ref('')
const editDialog = ref<HTMLDialogElement | null>(null)
const deleteDialog = ref<HTMLDialogElement | null>(null)
const discardDialog = ref<HTMLDialogElement | null>(null)
const pages = computed(() => Math.max(1, Math.ceil((data.value?.total || 0) / 20)))
const editDirty = computed(() => !!editing.value && editContent.value !== editing.value.content)
const dirty = computed(() => !!draft.value || editDirty.value)
let disposed = false
let generation = 0
let loadVersion = 0
let confirmDiscard: ((value: boolean) => void) | undefined
let releaseGuard: (() => void) | undefined

function current(version = generation) {
  return !disposed && generation === version && auth.user?.id === ownerId
}
function time(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: auth.user?.timezone || 'Asia/Shanghai', dateStyle: 'medium', timeStyle: 'short',
  }).format(new Date(value))
}
function content(item: Idea) {
  if (expanded.value.has(item.id)) return item.content
  const characters = Array.from(item.content)
  return characters.length > 300 ? characters.slice(0, 300).join('') + '…' : item.content
}
function toggleExpanded(item: Idea) {
  if (expanded.value.has(item.id)) expanded.value.delete(item.id)
  else expanded.value.add(item.id)
}
async function load() {
  if (!current() || busy.value) return
  const request = ++loadVersion
  const version = generation
  loading.value = true
  try {
    const result = await listIdeas(appliedQuery.value, page.value)
    if (!current(version) || request !== loadVersion) return
    data.value = result
    if (page.value > pages.value) {
      page.value = pages.value
      await load()
    }
  } catch (cause) {
    if (current(version) && request === loadVersion) error.value = errorMessage(cause)
  } finally {
    if (current(version) && request === loadVersion) loading.value = false
  }
}
function search() {
  if (busy.value) return
  appliedQuery.value = query.value.trim()
  page.value = 1
  error.value = ''
  void load()
}
function refresh() {
  error.value = ''
  void load()
}
async function add() {
  if (busy.value || !draft.value.trim() || !current()) return
  const version = generation
  ++loadVersion
  loading.value = false
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await createIdea(draft.value)
    if (!current(version)) return
    draft.value = ''
    query.value = ''
    appliedQuery.value = ''
    page.value = 1
    notice.value = '灵感已记录。'
  } catch (cause) {
    if (current(version)) error.value = errorMessage(cause)
  } finally {
    if (current(version)) busy.value = false
  }
  if (current(version)) await load()
}
function edit(item: Idea) {
  if (busy.value) return
  editing.value = item
  editContent.value = item.content
  editError.value = ''
  editDialog.value?.showModal()
}
function resolveDiscard(value: boolean) {
  discardDialog.value?.close()
  confirmDiscard?.(value)
  confirmDiscard = undefined
}
function mayDiscard(hasChanges: boolean): Promise<boolean> {
  if (!hasChanges) return Promise.resolve(true)
  if (confirmDiscard) return Promise.resolve(false)
  return new Promise(resolve => {
    confirmDiscard = resolve
    discardDialog.value?.showModal()
  })
}
async function closeEdit() {
  if (busy.value) return
  const version = generation
  if (!(await mayDiscard(editDirty.value)) || !current(version)) return
  editDialog.value?.close()
  editing.value = null
  editContent.value = ''
}
async function saveEdit() {
  if (busy.value || !editing.value || !editContent.value.trim() || !current()) return
  const version = generation
  ++loadVersion
  loading.value = false
  busy.value = true
  editError.value = ''
  try {
    await editIdea(editing.value, editContent.value)
    if (!current(version)) return
    editDialog.value?.close()
    editing.value = null
    editContent.value = ''
    notice.value = '灵感已更新。'
  } catch (cause) {
    if (current(version)) editError.value = errorMessage(cause)
  } finally {
    if (current(version)) busy.value = false
  }
  if (current(version)) await load()
}
async function togglePin(item: Idea) {
  if (busy.value || !current()) return
  const version = generation
  ++loadVersion
  loading.value = false
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await pinIdea(item)
    if (current(version)) notice.value = item.pinned ? '已取消置顶。' : '灵感已置顶。'
  } catch (cause) {
    if (current(version)) error.value = errorMessage(cause)
  } finally {
    if (current(version)) busy.value = false
  }
  if (current(version)) await load()
}
function askDelete(item: Idea) {
  if (busy.value) return
  deleteTarget.value = item
  deleteError.value = ''
  deleteDialog.value?.showModal()
}
async function remove() {
  if (busy.value || !deleteTarget.value || !current()) return
  const version = generation
  ++loadVersion
  loading.value = false
  busy.value = true
  deleteError.value = ''
  try {
    await deleteIdea(deleteTarget.value)
    if (!current(version)) return
    expanded.value.delete(deleteTarget.value.id)
    deleteDialog.value?.close()
    deleteTarget.value = null
    notice.value = '灵感已删除。'
  } catch (cause) {
    if (current(version)) deleteError.value = errorMessage(cause)
  } finally {
    if (current(version)) busy.value = false
  }
  if (current(version)) await load()
}
function beforeUnload(event: BeforeUnloadEvent) {
  if (dirty.value) { event.preventDefault(); event.returnValue = '' }
}
async function confirmLeave() {
  if (!current()) return true
  if (busy.value) return false
  return mayDiscard(dirty.value)
}
watch(() => auth.user?.id, () => {
  ++generation
  ++loadVersion
  draft.value = ''
  editing.value = null
  editContent.value = ''
  deleteTarget.value = null
  data.value = null
  expanded.value.clear()
  error.value = ''
  notice.value = ''
  resolveDiscard(false)
  editDialog.value?.close()
  deleteDialog.value?.close()
}, { flush: 'sync' })
onBeforeRouteLeave(confirmLeave)
onMounted(() => {
  releaseGuard = registerJournalDraftGuard(confirmLeave)
  void load()
  window.addEventListener('beforeunload', beforeUnload)
})
onUnmounted(() => {
  disposed = true
  ++loadVersion
  resolveDiscard(false)
  releaseGuard?.()
  window.removeEventListener('beforeunload', beforeUnload)
})
</script>

<template>
  <header class="page-header"><div><h1>灵感 Idea</h1><p class="muted">把刚刚想到的事，先记下来。</p></div></header>
  <section class="panel idea-composer" aria-label="记录新灵感">
    <form @submit.prevent="add">
      <label for="idea-draft">此刻有什么想法？</label>
      <textarea id="idea-draft" v-model="draft" rows="4" maxlength="10000" required :disabled="busy" placeholder="一个点子、一句提醒，或还没想清楚的方向…"></textarea>
      <div class="composer-actions"><button class="primary-button" :disabled="busy || !draft.trim()">{{ busy ? '处理中…' : '记录灵感' }}</button></div>
    </form>
  </section>
  <p v-if="error" class="form-error" role="alert">{{ error }}</p>
  <p v-if="notice" class="form-success" role="status">{{ notice }}</p>
  <form class="idea-toolbar" @submit.prevent="search">
    <label for="idea-query" class="sr-only">搜索灵感</label>
    <input id="idea-query" v-model="query" maxlength="100" :disabled="busy" placeholder="搜索想法中的关键词">
    <button class="quiet" :disabled="busy">搜索</button>
    <button class="quiet" type="button" :disabled="busy || loading" @click="refresh">刷新</button>
  </form>
  <p v-if="loading" class="muted" role="status">正在读取灵感…</p>
  <div v-if="data?.items.length" class="idea-grid" aria-label="灵感列表" :aria-busy="loading">
    <article v-for="item in data.items" :key="item.id" class="panel idea-card">
      <div class="idea-meta"><time :datetime="item.created_at">{{ time(item.created_at) }}</time><span v-if="item.pinned">已置顶</span></div>
      <p class="idea-content">{{ content(item) }}</p>
      <div class="idea-actions">
        <button v-if="item.content.length > 300" class="quiet" :aria-expanded="expanded.has(item.id)" @click="toggleExpanded(item)">{{ expanded.has(item.id) ? '收起全文' : '展开全文' }}</button>
        <button class="quiet" :disabled="busy || loading" @click="edit(item)">编辑</button>
        <button class="quiet" :disabled="busy || loading" :aria-pressed="item.pinned" @click="togglePin(item)">{{ item.pinned ? '取消置顶' : '置顶' }}</button>
        <button class="quiet danger" :disabled="busy || loading" @click="askDelete(item)">删除</button>
      </div>
    </article>
  </div>
  <p v-else-if="data && !loading" class="panel muted">{{ appliedQuery ? '没有找到匹配的灵感。' : '还没有记录灵感，先写下此刻的一个想法。' }}</p>
  <nav v-if="data" class="pagination" aria-label="灵感分页">
    <span>共 {{ data.total }} 条 · {{ page }} / {{ pages }}</span>
    <button class="quiet" :disabled="busy || loading || page <= 1" @click="page--; load()">上一页</button>
    <button class="quiet" :disabled="busy || loading || page >= pages" @click="page++; load()">下一页</button>
  </nav>
  <dialog ref="editDialog" class="idea-dialog" aria-labelledby="idea-edit-title" @cancel.prevent="closeEdit">
    <h2 id="idea-edit-title">编辑灵感</h2>
    <form @submit.prevent="saveEdit">
      <label for="idea-edit-content">想法内容</label>
      <textarea id="idea-edit-content" v-model="editContent" rows="9" maxlength="10000" required :disabled="busy"></textarea>
      <p v-if="editError" class="form-error" role="alert">{{ editError }}</p>
      <div class="idea-actions"><button class="primary-button" :disabled="busy || !editContent.trim()">保存修改</button><button class="quiet" type="button" :disabled="busy" @click="closeEdit">取消编辑</button></div>
    </form>
  </dialog>
  <dialog ref="deleteDialog" class="idea-dialog" aria-labelledby="idea-delete-title" @cancel="busy && $event.preventDefault()">
    <h2 id="idea-delete-title">删除这条灵感？</h2>
    <p class="delete-excerpt">{{ deleteTarget?.content.slice(0, 160) }}</p>
    <p>删除后无法通过 FocusNest 恢复。</p>
    <p v-if="deleteError" class="form-error" role="alert">{{ deleteError }}</p>
    <div class="idea-actions"><button class="quiet" :disabled="busy" @click="deleteDialog?.close()">返回</button><button class="quiet danger" :disabled="busy" @click="remove">确认删除</button></div>
  </dialog>
  <dialog ref="discardDialog" class="idea-dialog" aria-labelledby="idea-discard-title" @cancel.prevent="resolveDiscard(false)">
    <h2 id="idea-discard-title">放弃未保存的输入？</h2>
    <p>可以先继续记录，保存后再离开。</p>
    <div class="idea-actions"><button class="quiet" autofocus @click="resolveDiscard(false)">继续记录</button><button class="quiet" @click="resolveDiscard(true)">放弃修改</button></div>
  </dialog>
</template>

<style scoped>
h1{margin:12px 0}.idea-composer{margin-top:24px}.idea-composer label{display:block;margin-bottom:12px}textarea{width:100%;box-sizing:border-box;resize:vertical;padding:14px;border:1px solid rgba(127,127,127,.3);border-radius:9px;font:inherit;line-height:1.8;color:var(--text-primary)}.composer-actions{display:flex;justify-content:flex-end;margin-top:14px}.primary-button{width:auto;margin:0}.quiet{padding:8px 12px;border:1px solid transparent;border-radius:7px;font:inherit;font-size:calc(13px * var(--ui-font-scale,1));color:inherit;cursor:pointer}.idea-toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:24px 0}.idea-toolbar input{flex:1;min-width:140px;max-width:420px;margin:0}.idea-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px;align-items:start}.idea-card{min-width:0;padding:22px!important}.idea-meta{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;font-size:calc(12px * var(--ui-font-scale,1));color:var(--text-muted)}.idea-content{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.9;font-size:calc(15px * var(--ui-font-scale,1));max-height:520px;overflow:auto;margin:18px 0}.idea-actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:16px}.idea-actions .danger{margin-left:auto;color:#ad4141}.pagination{display:flex;justify-content:center;align-items:center;gap:12px;flex-wrap:wrap;margin:24px 0;font-size:calc(13px * var(--ui-font-scale,1))}.idea-dialog{width:min(620px,calc(100vw - 32px));max-height:88vh;overflow:auto;padding:26px;border-radius:14px;color:var(--text-primary)}.idea-dialog label{display:block;margin-bottom:10px}.delete-excerpt{white-space:pre-wrap;overflow-wrap:anywhere;max-height:200px;overflow:auto}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}@media(max-width:850px){.idea-grid{grid-template-columns:1fr}}@media(max-width:480px){.idea-card{padding:18px!important}.idea-toolbar input{max-width:none;width:100%}}
</style>
