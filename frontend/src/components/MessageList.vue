<script setup lang="ts">
import type { ChatMessage, ProgressState } from '@/types/api'
import AssistantAnswer from './AssistantAnswer.vue'
import ErrorCard from './ErrorCard.vue'
import RagProgressPanel from './RagProgressPanel.vue'

defineProps<{
  messages: ChatMessage[]
  liveProgress?: ProgressState | null | undefined
  streaming?: boolean
}>()
</script>

<template>
  <div class="messages">
    <template v-for="(m, i) in messages" :key="i">
      <div v-if="m.role === 'user'" class="row user">
        <div class="bubble user-bubble">{{ m.content }}</div>
      </div>
      <div v-else class="row assistant">
        <p class="role">助手</p>
        <div class="assistant-col">
          <ErrorCard
            v-if="m.failed"
            :title="m.title"
            :detail="m.detail || m.content"
            :stage="m.stage"
            :exc-name="m.exc_name"
            :raw="m.raw"
          />
          <AssistantAnswer
            v-else
            :content="m.content"
            :progress="m.progress"
          />
        </div>
      </div>
    </template>
    <div v-if="streaming" class="row assistant">
      <p class="role">助手</p>
      <div class="assistant-col">
        <RagProgressPanel :state="liveProgress ?? null" live />
      </div>
    </div>
  </div>
</template>

<style scoped>
.messages {
  display: flex;
  flex-direction: column;
  gap: 1.1rem;
  padding: 0.65rem 0 1.25rem;
}

.row {
  max-width: 100%;
}

.row.user {
  display: flex;
  justify-content: flex-end;
}

.user-bubble {
  max-width: min(85%, 36rem);
  padding: 0.8rem 1.05rem;
  border-radius: var(--radius-bubble) var(--radius-bubble) 0.45rem var(--radius-bubble);
  background: var(--glass-sheen), var(--glass-user-bg);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  border: 1px solid var(--glass-user-border);
  box-shadow: var(--glass-user-shadow), var(--glass-bevel);
  color: #fff;
  text-shadow: 0 1px 2px rgba(50, 30, 18, 0.14);
  white-space: pre-wrap;
  line-height: 1.6;
  font-size: 0.95rem;
}

.row.assistant {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  max-width: min(95%, 42rem);
}

.role {
  font-size: 0.68rem;
  font-weight: 500;
  letter-spacing: 0.04em;
  color: var(--muted);
  margin: 0 0 0.35rem 0.35rem;
  opacity: 0.85;
}

.assistant-col {
  width: 100%;
  min-width: 0;
}
</style>