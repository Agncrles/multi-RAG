<script setup lang="ts">
import { computed } from 'vue'
import { splitCitation } from '@/utils/citation'
import type { ProgressState } from '@/types/api'
import RagProgressPanel from './RagProgressPanel.vue'

const props = defineProps<{
  content?: string
  progress?: ProgressState | null
}>()

const parsed = computed(() => splitCitation(props.content))
</script>

<template>
  <div class="answer">
    <RagProgressPanel
      v-if="progress"
      :state="progress"
      collapsed-default
    />
    <div v-if="parsed.body" class="body">{{ parsed.body }}</div>
    <div v-if="parsed.files.length" class="cite" :class="{ solo: !parsed.body }">
      <span class="cite-label">参考资料：</span>
      <span v-for="f in parsed.files" :key="f" class="cite-file">{{ f }}</span>
    </div>
  </div>
</template>

<style scoped>
.answer {
  line-height: 1.65;
}
.body {
  white-space: pre-wrap;
}
.cite {
  margin-top: 0.75rem;
  padding-top: 0.65rem;
  border-top: 1px solid var(--border);
  font-size: 0.82rem;
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
  align-items: baseline;
}
.cite.solo {
  border-top: none;
  margin-top: 0;
  padding-top: 0;
}
.cite-label {
  color: var(--muted);
}
.cite-file {
  padding: 0.15rem 0.5rem;
  border-radius: 0.45rem;
  background: var(--chip);
  font-size: 0.78rem;
}
</style>