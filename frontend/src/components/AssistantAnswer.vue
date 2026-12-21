<script setup lang="ts">
import { computed } from 'vue'
import { splitCitation } from '@/utils/citation'
import { renderAnswerBody } from '@/utils/renderMath'
import type { ProgressState } from '@/types/api'
import RagProgressPanel from './RagProgressPanel.vue'

const props = defineProps<{
  content?: string
  progress?: ProgressState | null
}>()

const parsed = computed(() => splitCitation(props.content))
const bodyHtml = computed(() => renderAnswerBody(parsed.value.body))
</script>

<template>
  <div class="answer glass-interactive">
    <RagProgressPanel
      v-if="progress"
      :state="progress"
      collapsed-default
    />
    <div v-if="parsed.body" class="body" v-html="bodyHtml" />
    <div v-if="parsed.files.length" class="cite" :class="{ solo: !parsed.body }">
      <span class="cite-label">参考资料：</span>
      <span v-for="f in parsed.files" :key="f" class="cite-file glass-interactive">{{ f }}</span>
    </div>
  </div>
</template>

<style scoped>
.answer {
  line-height: 1.65;
  padding: 0.85rem 1.05rem;
  border-radius: var(--radius-bubble);
  background: var(--glass-sheen), var(--glass-surface-card);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  border: 1px solid var(--border);
  box-shadow: var(--glass-shadow-card);
  color: var(--text);
  font-size: 0.95rem;
}

.body {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.body :deep(.katex-display) {
  margin: 0.65rem 0;
  overflow-x: auto;
  overflow-y: hidden;
}

.body :deep(.katex) {
  font-size: 1.02em;
}

.cite {
  margin-top: 0.75rem;
  padding-top: 0.65rem;
  border-top: 1px solid var(--border);
  font-size: 0.82rem;
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  align-items: baseline;
}

.cite.solo {
  border-top: none;
  margin-top: 0;
  padding-top: 0;
}

.cite-label {
  color: var(--muted);
  font-size: 0.78rem;
}

.cite-file {
  padding: 0.22rem 0.55rem;
  border-radius: var(--radius-pill);
  background: var(--glass-sheen), var(--glass-surface-chip);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  border: 1px solid var(--border);
  box-shadow: var(--glass-shadow-chip);
  font-size: 0.76rem;
  color: var(--text);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>