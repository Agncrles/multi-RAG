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
    </template>
    <div v-if="streaming" class="row assistant">
      <p class="role">助手</p>
      <RagProgressPanel :state="liveProgress ?? null" live />
    </div>
  </div>
</template>

<style scoped>
.messages {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 0.5rem 0 1rem;
}
.row {
  max-width: 100%;
}
.row.user {
  display: flex;
  justify-content: flex-end;
}
.user-bubble {
  max-width: 85%;
  padding: 0.65rem 0.9rem;
  border-radius: 0.8rem;
  background: var(--primary);
  color: #fff;
  white-space: pre-wrap;
}
.row.assistant {
  max-width: 95%;
}
.role {
  font-size: 0.75rem;
  color: var(--muted);
  margin: 0 0 0.35rem;
}
</style>