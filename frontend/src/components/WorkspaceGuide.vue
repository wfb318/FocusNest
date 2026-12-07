<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { useAuthStore } from '../stores/auth'
import { errorMessage } from '../api/client'
import { renderMarkdown } from '../utils/markdown'
import { noticeKind } from '../utils/notices'
import { GITHUB_URL, GUIDE_SECTIONS, INTRODUCTION, NOTICE_VERSION, RELEASE_NOTES } from '../content/guide'

const auth = useAuthStore()
const dialog = ref<HTMLDialogElement | null>(null)
const mode = ref<'welcome' | 'guide' | 'updates'>('welcome')
const section = ref('start')
const automatic = ref(false), busy = ref(false), error = ref('')
let generation = 0
const body = computed(() => renderMarkdown(mode.value === 'welcome' ? INTRODUCTION : mode.value === 'updates' ? RELEASE_NOTES : GUIDE_SECTIONS.find(s => s.id === section.value)?.body || ''))
function open(view: typeof mode.value) {
  mode.value = view; error.value = ''
  if (!dialog.value?.open) dialog.value?.showModal()
}
function closeLocally() { dialog.value?.close(); automatic.value = false; error.value = '' }
async function finish(showGuide = false) {
  if (busy.value) return
  const owner = auth.user?.id, version = generation
  busy.value = true; error.value = ''
  try {
    if (automatic.value) await auth.acknowledgeNotice(NOTICE_VERSION)
    if (version !== generation || auth.user?.id !== owner) return
    automatic.value = false
    if (showGuide) { section.value = 'start'; mode.value = 'guide' }
    else closeLocally()
  } catch (cause) { if (version === generation) error.value = errorMessage(cause) + ' 可暂时关闭，稍后再确认已读。' }
  finally { if (version === generation) busy.value = false }
}
watch(() => auth.user?.id, async id => {
  const version = ++generation
  closeLocally(); busy.value = false; section.value = 'start'
  if (!id) return
  const kind = noticeKind(auth.user?.notice_seen_version, NOTICE_VERSION)
  if (!kind) return
  await nextTick()
  if (version === generation && auth.user?.id === id) { automatic.value = true; open(kind) }
}, { immediate: true })
onUnmounted(() => { generation++; dialog.value?.close() })
</script>

<template>
  <header class="workspace-guide-bar" aria-label="帮助与项目说明">
    <span class="guide-wordmark">FOCUSNEST · YOUR SPACE</span>
    <div><button type="button" @click="open('welcome')">关于项目</button><button type="button" @click="open('guide')">使用指南</button><button type="button" @click="open('updates')">更新说明</button></div>
  </header>
  <dialog ref="dialog" class="workspace-guide-dialog" aria-labelledby="workspace-guide-title" @cancel.prevent="finish()">
    <div class="guide-heading"><div><span class="eyebrow">MAKE ROOM FOR YOUR DAY</span><h2 id="workspace-guide-title">{{ mode === 'welcome' ? '欢迎来到 FocusNest' : mode === 'guide' ? 'FocusNest 使用指南' : '更新与后续计划' }}</h2></div><button type="button" :disabled="busy" aria-label="关闭使用说明" @click="finish()">关闭</button></div>
    <div class="guide-body" :class="{ 'with-directory': mode === 'guide' }">
      <nav v-if="mode === 'guide'" aria-label="教程目录"><button v-for="item in GUIDE_SECTIONS" :key="item.id" type="button" :aria-current="section === item.id ? 'true' : undefined" @click="section = item.id">{{ item.title }}</button></nav>
      <article class="guide-reading" v-html="body"></article>
    </div>
    <footer><a :href="GITHUB_URL" target="_blank" rel="noopener noreferrer">GitHub · wfb318/FocusNest ↗</a><span v-if="mode === 'updates'" class="muted">公告 {{ NOTICE_VERSION }}</span><div class="guide-actions"><button v-if="mode === 'welcome'" type="button" :disabled="busy" @click="finish(true)">查看使用指南</button><button type="button" :disabled="busy" @click="finish()">{{ busy ? '保存中…' : automatic ? '开始使用 / 我知道了' : '返回工作台' }}</button><button v-if="error" type="button" @click="closeLocally">暂时关闭</button></div></footer>
    <p v-if="error" role="alert" class="form-error">{{ error }}</p>
  </dialog>
</template>

<style scoped>
.workspace-guide-bar{display:flex;justify-content:space-between;align-items:center;gap:16px;margin:-12px 0 28px;background:transparent!important;border:0!important;backdrop-filter:none!important}.guide-wordmark{font-size:11px;letter-spacing:.17em;opacity:.7}.workspace-guide-bar>div{display:flex;gap:18px;flex-wrap:wrap}.workspace-guide-bar button,.guide-heading button{padding:6px 0;border:0!important;background:transparent!important;box-shadow:none!important;backdrop-filter:none!important;font:inherit;color:var(--text-primary);cursor:pointer;font-size:13px}.workspace-guide-bar button:hover{text-decoration:underline}.workspace-guide-dialog{box-sizing:border-box;width:min(1040px,94vw);max-height:90dvh;padding:30px;border-radius:18px;border:1px solid rgba(var(--glass-rgb),.35);color:var(--text-primary);background:rgba(var(--glass-rgb),.91);backdrop-filter:blur(8px);overflow:auto}.workspace-guide-dialog::backdrop{background:#10271d55}.guide-heading{display:flex;justify-content:space-between;align-items:flex-start;gap:18px;margin-bottom:20px}.guide-heading h2{margin:9px 0;font-size:calc(25px * var(--ui-font-scale,1))}.guide-body{min-height:120px;max-height:55dvh;overflow:auto;overscroll-behavior:contain}.with-directory{display:grid;grid-template-columns:215px minmax(0,1fr);gap:28px}.guide-body nav{display:flex;flex-direction:column;gap:5px;align-self:start;position:sticky;top:0}.guide-body nav button{padding:10px 8px;text-align:left;font:inherit;font-size:13px;border:0;background:transparent;color:inherit;cursor:pointer}.guide-body nav button[aria-current=true]{font-weight:650;text-decoration:underline;text-underline-offset:5px}.guide-reading{overflow-wrap:anywhere;line-height:1.95;font-size:calc(14px * var(--ui-font-scale,1))}.guide-reading :deep(h2){font-size:calc(18px * var(--ui-font-scale,1));margin-top:0}.guide-reading :deep(h2:not(:first-child)){margin-top:28px}.guide-reading :deep(li){margin:8px 0}.guide-reading :deep(a){color:inherit;text-decoration:underline}.workspace-guide-dialog footer{display:flex;align-items:center;gap:16px;flex-wrap:wrap;margin-top:24px;padding-top:18px;border-top:1px solid currentColor}.workspace-guide-dialog footer>a{font-size:12px;color:inherit}.guide-actions{display:flex;gap:12px;margin-left:auto;flex-wrap:wrap}.guide-actions button{font:inherit;font-size:13px;color:inherit;padding:10px 13px;border:1px solid currentColor;border-radius:8px;background:transparent;cursor:pointer}@media(max-width:680px){.guide-wordmark{display:none}.workspace-guide-bar{justify-content:flex-end}.workspace-guide-dialog{padding:20px}.with-directory{grid-template-columns:1fr;gap:18px}.guide-body nav{position:static;display:flex;flex-direction:row;flex-wrap:wrap}.guide-body nav button{padding:6px}.guide-actions{margin-left:0}}
</style>
