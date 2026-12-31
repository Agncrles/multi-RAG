<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { documentFileUrl, fetchDocumentText } from '@/api/documents'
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

const txtPreview = ref<{ name: string; content: string } | null>(null)
const txtLoading = ref(false)

function isTxtFile(name: string) {
  return name.toLowerCase().endsWith('.txt')
}

async function onCiteClick(name: string, event: MouseEvent) {
  if (!isTxtFile(name)) return
  event.preventDefault()
  txtLoading.value = true
  txtPreview.value = null
  try {
    const data = await fetchDocumentText(name)
    txtPreview.value = { name: data.source, content: data.content }
  } catch {
    window.alert(`无法读取「${name}」，请确认后端已启动且 data/ 下有该文件。`)
  } finally {
    txtLoading.value = false
  }
}

function closeTxtPreview() {
  txtPreview.value = null
  txtLoading.value = false
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') closeTxtPreview()
}

window.addEventListener('keydown', onKeydown)
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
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
      <a
        v-for="f in parsed.files"
        :key="f"
        class="cite-file glass-interactive"
        :href="isTxtFile(f) ? '#' : documentFileUrl(f)"
        :target="isTxtFile(f) ? undefined : '_blank'"
        rel="noopener noreferrer"
        :title="isTxtFile(f) ? `阅读 ${f}` : `打开 ${f}`"
        @click="onCiteClick(f, $event)"
      >{{ f }}</a>
    </div>

    <Teleport to="body">
      <div
        v-if="txtPreview || txtLoading"
        class="txt-overlay"
        role="dialog"
        aria-modal="true"
        :aria-label="txtPreview?.name || '正在加载文献'"
        @click.self="closeTxtPreview"
      >
        <div class="txt-modal glass-interactive">
          <header class="txt-head">
            <h2 class="txt-title">{{ txtPreview?.name || '加载中…' }}</h2>
            <button type="button" class="txt-close" @click="closeTxtPreview">关闭</button>
          </header>
          <pre v-if="txtPreview" class="txt-body">{{ txtPreview.content }}</pre>
          <p v-else class="txt-loading">正在读取全文…</p>
        </div>
      </div>
    </Teleport>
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
  text-decoration: none;
  cursor: pointer;
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease,
    color 0.15s ease;
}

.cite-file:hover {
  border-color: var(--accent, #4f8cff);
  color: var(--accent, #4f8cff);
  box-shadow: var(--glass-shadow-chip), 0 0 0 1px color-mix(in srgb, var(--accent, #4f8cff) 35%, transparent);
}

.cite-file:focus-visible {
  outline: 2px solid var(--accent, #4f8cff);
  outline-offset: 2px;
}

.txt-overlay {
  position: fixed;
  inset: 0;
  z-index: 9999;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1.25rem;
  background: rgba(8, 12, 20, 0.45);
  -webkit-backdrop-filter: blur(6px);
  backdrop-filter: blur(6px);
}

.txt-modal {
  width: min(42rem, 100%);
  max-height: min(80vh, 36rem);
  display: flex;
  flex-direction: column;
  border-radius: 16px;
  border: 1px solid var(--border);
  background: var(--glass-sheen), var(--glass-surface-card);
  box-shadow: var(--glass-shadow-card);
  overflow: hidden;
}

.txt-head {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--border);
}

.txt-title {
  margin: 0;
  flex: 1;
  font-size: 0.9rem;
  font-weight: 600;
  word-break: break-all;
}

.txt-close {
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 0.25rem 0.75rem;
  font-size: 0.78rem;
  background: var(--glass-surface-chip);
  color: var(--text);
  cursor: pointer;
}

.txt-body,
.txt-loading {
  margin: 0;
  padding: 1rem 1.1rem 1.25rem;
  overflow: auto;
  font-size: 0.88rem;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--text);
}

.txt-loading {
  color: var(--muted);
}
</style>