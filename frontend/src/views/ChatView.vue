<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import HistorySidebar from '@/components/HistorySidebar.vue'
import MessageList from '@/components/MessageList.vue'
import {
  createConversation,
  deleteConversation,
  fetchConversation,
  fetchConversationList,
  setCurrentConversation,
} from '@/api/conversations'
import { postSse } from '@/api/sse'
import type {
  ChatMessage,
  ConversationListResponse,
  ProgressState,
} from '@/types/api'
import { chatStreaming } from '@/state/chatSession'

defineOptions({ name: 'ChatView' })

const router = useRouter()

const list = ref<ConversationListResponse | null>(null)
const messages = ref<ChatMessage[]>([])
const currentId = ref('')
const loadingList = ref(true)
const loadingMessages = ref(false)
const useRag = ref(true)
const input = ref('')
const streaming = ref(false)
const streamingConvId = ref('')
const liveProgress = ref<ProgressState | null>(null)
const abortCtl = ref<AbortController | null>(null)
const messagesEl = ref<HTMLElement | null>(null)
const showLiveProgress = computed(
  () => streaming.value && currentId.value === streamingConvId.value,
)

const SIDEBAR_WIDTH_KEY = 'rag_chat_sidebar_width_px'
const SIDEBAR_DEFAULT_PX = 280
const SIDEBAR_MIN_PX = 200
const SIDEBAR_MAX_RATIO = 0.5

const sidebarWidthPx = ref(SIDEBAR_DEFAULT_PX)
const layoutEl = ref<HTMLElement | null>(null)
const resizing = ref(false)

function sidebarMaxPx() {
  const w = layoutEl.value?.clientWidth ?? window.innerWidth
  return Math.max(SIDEBAR_MIN_PX, Math.floor(w * SIDEBAR_MAX_RATIO))
}

function clampSidebarWidth(px: number) {
  return Math.min(sidebarMaxPx(), Math.max(SIDEBAR_MIN_PX, Math.round(px)))
}

function loadSidebarWidth() {
  try {
    const raw = localStorage.getItem(SIDEBAR_WIDTH_KEY)
    if (raw) {
      const n = Number(raw)
      if (Number.isFinite(n)) sidebarWidthPx.value = clampSidebarWidth(n)
    }
  } catch {
    /* private mode */
  }
}

function saveSidebarWidth() {
  try {
    localStorage.setItem(SIDEBAR_WIDTH_KEY, String(sidebarWidthPx.value))
  } catch {
    /* ignore */
  }
}

function resetSidebarWidth() {
  sidebarWidthPx.value = SIDEBAR_DEFAULT_PX
  saveSidebarWidth()
}

function onResizeMove(e: MouseEvent) {
  if (!resizing.value || !layoutEl.value) return
  const rect = layoutEl.value.getBoundingClientRect()
  sidebarWidthPx.value = clampSidebarWidth(e.clientX - rect.left)
}

function stopResize() {
  if (!resizing.value) return
  resizing.value = false
  document.body.classList.remove('is-resizing-sidebar')
  document.removeEventListener('mousemove', onResizeMove)
  document.removeEventListener('mouseup', stopResize)
  saveSidebarWidth()
}

function startResize(e: MouseEvent) {
  if (window.matchMedia('(max-width: 520px)').matches) return
  e.preventDefault()
  resizing.value = true
  document.body.classList.add('is-resizing-sidebar')
  document.addEventListener('mousemove', onResizeMove)
  document.addEventListener('mouseup', stopResize)
}

function onWindowResize() {
  sidebarWidthPx.value = clampSidebarWidth(sidebarWidthPx.value)
}

async function refreshList(selectId?: string) {
  loadingList.value = true
  try {
    list.value = await fetchConversationList()
    currentId.value = selectId ?? list.value.current_id
    await loadMessages(currentId.value)
  } finally {
    loadingList.value = false
  }
}

async function refreshListOnly() {
  list.value = await fetchConversationList()
}

async function loadMessages(id: string) {
  loadingMessages.value = true
  try {
    const conv = await fetchConversation(id)
    messages.value = conv.messages ?? []
    currentId.value = conv.id
  } finally {
    loadingMessages.value = false
    scrollBottom()
  }
}

async function onSelect(id: string) {
  await setCurrentConversation(id)
  currentId.value = id
  await loadMessages(id)
}

async function onNewChat() {
  const conv = await createConversation()
  await refreshList(conv.id)
}

async function onDelete(id: string) {
  if (streaming.value && id === streamingConvId.value) return
  const res = await deleteConversation(id)
  await refreshList(res.current_id)
}

function scrollBottom() {
  nextTick(() => {
    messagesEl.value?.scrollTo({
      top: messagesEl.value.scrollHeight,
      behavior: 'smooth',
    })
  })
}

async function send() {
  const q = input.value.trim()
  if (!q || streaming.value || !currentId.value) return
  const answeringId = currentId.value
  input.value = ''
  messages.value.push({ role: 'user', content: q })
  scrollBottom()

  streaming.value = true
  streamingConvId.value = answeringId
  chatStreaming.value = true
  liveProgress.value = {
    macro_step: 1,
    progress_pct: 8,
    started_ms: Date.now(),
    logs: [
      {
        title: '正在接收问题...',
        detail: '准备连接并处理当前问题。',
        status: 'done',
      },
    ],
    done: false,
    failed: false,
  }
  abortCtl.value = new AbortController()

  try {
    await postSse(
      '/api/v1/chat/stream',
      {
        question: q,
        use_rag: useRag.value,
        conversation_id: answeringId,
      },
      (event, data) => {
        if (event === 'progress') {
          liveProgress.value = data as ProgressState
          if (currentId.value === answeringId) scrollBottom()
        } else if (event === 'done') {
          const payload = data as {
            answer: string
            progress: ProgressState
          }
          liveProgress.value = payload.progress
        } else if (event === 'error') {
          liveProgress.value = (data as { progress: ProgressState }).progress
        }
      },
      abortCtl.value.signal,
    )
    // 服务端已写入 SQLite。若用户已切到别的对话，只刷新侧栏，不覆盖当前页。
    if (currentId.value === answeringId) {
      await loadMessages(answeringId)
    }
    await refreshListOnly()
  } catch (e) {
    console.error(e)
    if (currentId.value === answeringId) {
      await loadMessages(answeringId)
    }
  } finally {
    streaming.value = false
    streamingConvId.value = ''
    chatStreaming.value = false
    liveProgress.value = null
    abortCtl.value = null
  }
}

watch(messages, () => scrollBottom(), { deep: true })

onMounted(() => {
  loadSidebarWidth()
  window.addEventListener('resize', onWindowResize)
  refreshList()
})

onUnmounted(() => {
  window.removeEventListener('resize', onWindowResize)
  stopResize()
})
</script>

<template>
  <div ref="layoutEl" class="layout">
  <div
    class="layout-sidebar-col"
    :style="{ width: `${sidebarWidthPx}px` }"
  >
    <HistorySidebar
      v-if="list"
      class="layout-sidebar"
      :conversations="list.conversations"
      :groups="list.groups"
      :current-id="currentId"
      :loading="loadingList"
      @new-chat="onNewChat"
      @select="onSelect"
      @delete="onDelete"
      @settings="router.push('/settings')"
    />
    <aside v-else class="layout-sidebar sidebar-skel glass-panel">
      对话列表加载中…
    </aside>
  </div>
    <div
      class="splitter"
      role="separator"
      aria-orientation="vertical"
      aria-label="拖动调节侧栏宽度"
      title="拖动调节宽度；双击恢复默认"
      @mousedown="startResize"
      @dblclick.prevent="resetSidebarWidth"
    />
    <main class="chat glass-panel layout-main">
      <header class="chat-head">
        <h1>知识库助手</h1>
        <p v-if="streaming && currentId !== streamingConvId" class="bg-hint">
          另一则对话正在后台回答，可继续浏览。
        </p>
      </header>
      <div ref="messagesEl" class="chat-scroll">
        <p v-if="!messages.length && !showLiveProgress" class="hint">从这里开始提问。</p>
        <p v-if="loadingMessages" class="hint">加载消息…</p>
        <MessageList
          :messages="messages"
          :streaming="showLiveProgress"
          :live-progress="liveProgress"
        />
      </div>
      <div class="chat-foot">
        <div class="foot-controls">
          <label class="toggle">
            <input v-model="useRag" type="checkbox" />
            <span>文献查询</span>
          </label>
          <p class="toggle-hint">
            打开后按已入库文献检索再回答。关闭后不查本地文献，仍可联网。
          </p>
        </div>
        <form class="input-row input-glass glass-layer-card" @submit.prevent="send">
          <input
            v-model="input"
            type="text"
            placeholder="今天想问点什么 ✨"
            autocomplete="off"
          />
          <button type="submit" class="btn primary send-btn" :disabled="streaming || !input.trim()">
            发送
          </button>
        </form>
      </div>
    </main>
  </div>
</template>

<style scoped>
.layout {
  display: flex;
  align-items: stretch;
  gap: 0;
  height: 100vh;
  max-height: 100vh;
  padding: 0.85rem;
  box-sizing: border-box;
  overflow: hidden;
}

.layout-sidebar-col {
  flex-shrink: 0;
  min-width: 0;
  min-height: 0;
  max-height: 100%;
  display: flex;
  flex-direction: column;
  isolation: isolate;
  contain: layout paint;
}

.layout-sidebar {
  flex: 1;
  min-height: 0;
  min-width: 0;
  max-height: 100%;
  width: 100%;
}

.splitter {
  flex-shrink: 0;
  width: 10px;
  margin: 0 0.15rem;
  cursor: col-resize;
  border-radius: var(--radius-pill);
  background: transparent;
  position: relative;
  touch-action: none;
  transition: background 0.15s ease;
}

.splitter::after {
  content: '';
  position: absolute;
  top: 12%;
  bottom: 12%;
  left: 50%;
  width: 2px;
  margin-left: -1px;
  border-radius: 1px;
  background: var(--border);
  transition: background 0.15s ease, width 0.15s ease, margin 0.15s ease;
}

.splitter:hover::after,
.splitter:active::after {
  background: var(--border-hover);
  width: 3px;
  margin-left: -1.5px;
}

.layout-main {
  flex: 1;
  min-width: min(16rem, 40vw);
  min-height: 0;
}

.sidebar-skel {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1rem;
  font-size: 0.88rem;
  color: var(--hint);
}

.chat {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  min-height: 0;
  overflow: hidden;
}

.chat-head {
  padding: 0.95rem 1.15rem;
  border-bottom: 1px solid var(--border);
  background: var(--glass-sheen), var(--glass-header-footer);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
}

.chat-head h1 {
  margin: 0;
  font-size: 1.12rem;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.bg-hint {
  margin: 0.35rem 0 0;
  font-size: 0.78rem;
  color: var(--hint);
}

.chat-scroll {
  overflow-y: auto;
  padding: 0.35rem 1rem 0.5rem;
  min-height: 0;
  background: transparent;
}

.hint {
  color: var(--hint);
  font-size: 0.85rem;
  padding: 0.5rem 0.25rem;
}

.chat-foot {
  padding: 0.75rem 1rem 1rem;
  border-top: 1px solid var(--border);
  background: var(--glass-sheen), var(--glass-header-footer);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
}

.foot-controls {
  margin-bottom: 0.55rem;
}

.toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--text);
  cursor: pointer;
}

.toggle input {
  width: 1rem;
  height: 1rem;
  padding: 0;
  accent-color: var(--primary);
  cursor: pointer;
}

.toggle-hint {
  margin: 0.3rem 0 0;
  font-size: 0.74rem;
  color: var(--hint);
  line-height: 1.45;
  max-width: 36rem;
}

.input-row {
  display: flex;
  gap: 0.55rem;
  align-items: center;
}

.input-glass {
  padding: 0.45rem 0.45rem 0.45rem 0.85rem;
  border-radius: var(--radius-panel);
  transition: var(--transition);
}

.input-glass:focus-within {
  border-color: var(--border-hover);
  box-shadow: var(--glass-shadow-hover), var(--glass-focus-ring);
}

.input-row input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  background-color: transparent;
  box-shadow: none;
  border-radius: 0;
  padding: 0.55rem 0;
  font: inherit;
  font-size: 0.95rem;
  color: var(--text);
  outline: none;
}

.input-row input:focus,
.input-row input:focus-visible {
  border: 0;
  background: transparent;
  background-color: transparent;
  box-shadow: none;
  outline: none;
}

.input-row input::placeholder {
  color: var(--hint);
}

.send-btn {
  flex-shrink: 0;
  padding-inline: 1.1rem;
}

/* 默认即左右分栏（侧栏 | 对话）。仅极窄屏（如手机竖屏）才上下堆叠；
   原先 768px 断点会把 Cursor 内置预览、分屏等偏窄窗口也变成上下布局。 */
@media (max-width: 520px) {
  .layout {
    flex-direction: column;
    padding: 0.65rem;
    gap: 0.65rem;
  }

  .layout-sidebar-col {
    width: 100% !important;
    max-height: 36vh;
  }

  .splitter {
    display: none;
  }

  .chat {
    min-height: 0;
  }

  .input-glass {
    flex-wrap: wrap;
    padding: 0.55rem;
  }

  .input-row input {
    width: 100%;
    padding: 0.55rem 0;
  }

  .send-btn {
    width: 100%;
  }
}
</style>

<style>
body.is-resizing-sidebar {
  cursor: col-resize !important;
  user-select: none;
}
</style>