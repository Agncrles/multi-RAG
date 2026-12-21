<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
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

const router = useRouter()

const list = ref<ConversationListResponse | null>(null)
const messages = ref<ChatMessage[]>([])
const currentId = ref('')
const loadingList = ref(true)
const loadingMessages = ref(false)
const useRag = ref(true)
const input = ref('')
const streaming = ref(false)
const liveProgress = ref<ProgressState | null>(null)
const abortCtl = ref<AbortController | null>(null)
const messagesEl = ref<HTMLElement | null>(null)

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
  if (streaming.value) return
  await setCurrentConversation(id)
  currentId.value = id
  await loadMessages(id)
}

async function onNewChat() {
  if (streaming.value) return
  const conv = await createConversation()
  await refreshList(conv.id)
}

async function onDelete(id: string) {
  if (streaming.value) return
  if (!confirm('删除这段对话？')) return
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
  input.value = ''
  messages.value.push({ role: 'user', content: q })
  scrollBottom()

  streaming.value = true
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
        conversation_id: currentId.value,
      },
      (event, data) => {
        if (event === 'progress') {
          liveProgress.value = data as ProgressState
          scrollBottom()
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
    // 服务端已写入 SQLite，重新拉取保证与后端一致
    await loadMessages(currentId.value)
    await refreshList(currentId.value)
  } catch (e) {
    console.error(e)
    await loadMessages(currentId.value)
  } finally {
    streaming.value = false
    liveProgress.value = null
    abortCtl.value = null
  }
}

watch(messages, () => scrollBottom(), { deep: true })

onMounted(() => refreshList())
</script>

<template>
  <div class="layout">
    <HistorySidebar
      v-if="list"
      :conversations="list.conversations"
      :groups="list.groups"
      :current-id="currentId"
      :loading="loadingList"
      @new-chat="onNewChat"
      @select="onSelect"
      @delete="onDelete"
      @settings="router.push('/settings')"
    />
    <main class="chat">
      <header class="chat-head">
        <h1>知识库助手</h1>
      </header>
      <div ref="messagesEl" class="chat-scroll">
        <p v-if="!messages.length && !streaming" class="hint">从这里开始提问。</p>
        <p v-if="loadingMessages" class="hint">加载消息…</p>
        <MessageList
          :messages="messages"
          :streaming="streaming"
          :live-progress="liveProgress"
        />
      </div>
      <div class="chat-foot">
        <label class="toggle">
          <input v-model="useRag" type="checkbox" :disabled="streaming" />
          <span>文献查询</span>
        </label>
        <p class="toggle-hint">
          打开后按已入库文献检索再回答。关闭后不查本地文献，仍可联网。
        </p>
        <form class="input-row" @submit.prevent="send">
          <input
            v-model="input"
            type="text"
            placeholder="今天想问点什么 ✨"
            :disabled="streaming"
            autocomplete="off"
          />
          <button type="submit" class="btn primary" :disabled="streaming || !input.trim()">
            发送
          </button>
        </form>
      </div>
    </main>
  </div>
</template>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: minmax(12rem, 1fr) minmax(0, 2.6fr);
  gap: 0.75rem;
  height: 100vh;
  max-height: 100vh;
  padding: 0.75rem;
  box-sizing: border-box;
}
.chat {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  min-height: 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 0.85rem;
  overflow: hidden;
}
.chat-head {
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--border);
}
.chat-head h1 {
  margin: 0;
  font-size: 1.15rem;
}
.chat-scroll {
  overflow-y: auto;
  padding: 0 1rem;
  min-height: 0;
}
.hint {
  color: var(--muted);
  font-size: 0.85rem;
}
.chat-foot {
  border-top: 1px solid var(--border);
  padding: 0.65rem 1rem 0.85rem;
}
.toggle {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.9rem;
  font-weight: 500;
}
.toggle-hint {
  margin: 0.25rem 0 0.5rem;
  font-size: 0.75rem;
  color: var(--muted);
}
.input-row {
  display: flex;
  gap: 0.5rem;
}
.input-row input {
  flex: 1;
  padding: 0.55rem 0.75rem;
  border-radius: 0.65rem;
  border: 1px solid var(--border);
  background: var(--bg);
  font: inherit;
}
@media (max-width: 768px) {
  .layout {
    grid-template-columns: 1fr;
    grid-template-rows: auto 1fr;
  }
}
</style>