<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchKeys, fetchParams } from '@/api/config'
import {
  deleteDocument,
  fetchDocuments,
  startIngest,
} from '@/api/documents'
import { getSse } from '@/api/sse'
import type { DocumentItem, IngestStatus, KeyStatus, ParamConfig } from '@/types/api'
import ThemeToggle from '@/components/ThemeToggle.vue'

const router = useRouter()
const section = ref<'library' | 'params' | 'keys'>('library')
const docs = ref<DocumentItem[]>([])
const params = ref<ParamConfig | null>(null)
const keys = ref<KeyStatus[]>([])
const fileInput = ref<HTMLInputElement | null>(null)
const ingesting = ref(false)
const ingestStatus = ref<IngestStatus | null>(null)
const ingestLog = ref<string[]>([])

async function loadDocs() {
  const res = await fetchDocuments()
  docs.value = res.documents
}

async function loadConfig() {
  params.value = await fetchParams()
  const k = await fetchKeys()
  keys.value = k.keys
}

async function onUpload() {
  const files = fileInput.value?.files
  if (!files?.length || ingesting.value) return
  ingesting.value = true
  ingestLog.value = []
  ingestStatus.value = null
  try {
    const { job_id } = await startIngest(Array.from(files))
    const ac = new AbortController()
    await getSse(
      `/api/v1/documents/ingest/${job_id}/events`,
      (event, data) => {
        if (event === 'status' || event === 'done') {
          ingestStatus.value = data as IngestStatus
        }
        if (event === 'done') {
          const st = data as IngestStatus
          for (const r of st.results) {
            const line = r.ok
              ? r.result === '[已存在]'
                ? `${r.name}：内容没变，沿用已有索引`
                : `${r.name}：${r.result}`
              : `${r.name}：${r.result}`
            ingestLog.value.push(line)
          }
          loadDocs()
        }
      },
      ac.signal,
    )
  } catch (e) {
    ingestLog.value.push(`上传失败：${e}`)
  } finally {
    ingesting.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}

async function removeDoc(source: string) {
  if (!confirm(`删除资料「${source}」的入库登记？`)) return
  await deleteDocument(source)
  await loadDocs()
}

onMounted(() => {
  loadDocs()
  loadConfig()
})
</script>

<template>
  <div class="settings-page">
    <button type="button" class="back" @click="router.push('/')">← 返回对话</button>
    <div class="settings-grid">
      <nav class="nav glass-panel">
        <h2>设置</h2>
        <button
          type="button"
          class="btn block nav-btn"
          :class="{ active: section === 'library' }"
          @click="section = 'library'"
        >
          文献库
        </button>
        <button
          type="button"
          class="btn block nav-btn"
          :class="{ active: section === 'params' }"
          @click="section = 'params'"
        >
          参数
        </button>
        <button
          type="button"
          class="btn block nav-btn"
          :class="{ active: section === 'keys' }"
          @click="section = 'keys'"
        >
          密钥
        </button>
        <div class="nav-divider" aria-hidden="true" />
        <ThemeToggle />
      </nav>
      <section class="body glass-panel">
        <template v-if="section === 'library'">
          <h3>文献库</h3>
          <div class="upload-row glass-inset">
            <input
              ref="fileInput"
              type="file"
              multiple
              accept=".txt,.pdf,.docx"
            />
            <button
              type="button"
              class="btn primary"
              :disabled="ingesting"
              @click="onUpload"
            >
              {{ ingesting ? '解析中…' : '解析并入库' }}
            </button>
          </div>
          <p v-if="ingestStatus?.running" class="status">
            后台解析 ({{ ingestStatus.done }}/{{ ingestStatus.total }})：
            {{ ingestStatus.current }}
          </p>
          <ul v-if="ingestLog.length" class="ingest-log">
            <li v-for="(line, i) in ingestLog" :key="i">{{ line }}</li>
          </ul>
          <h4>已入库</h4>
          <p v-if="!docs.length" class="muted">还没有资料</p>
          <ul class="doc-list">
            <li v-for="d in docs" :key="d.source" class="doc-item">
              <div class="doc-meta">
                <strong>{{ d.source }}</strong>
                <span class="muted"> · {{ d.chunk_count }} 段 · {{ d.create_time }}</span>
              </div>
              <button type="button" class="btn small del-doc" @click="removeDoc(d.source)">
                删除
              </button>
            </li>
          </ul>
        </template>
        <template v-else-if="section === 'params'">
          <h3>参数</h3>
          <p class="muted">{{ params?.note }}</p>
          <dl v-if="params" class="params">
            <dt>召回段数 retrieve_k</dt>
            <dd>{{ params.retrieve_k }}</dd>
            <dt>重排保留 rerank_k</dt>
            <dd>{{ params.rerank_k }}</dd>
            <dt>重排阈值 rerank_score_min</dt>
            <dd>{{ params.rerank_score_min }}</dd>
            <dt>切块长度 chunk_size</dt>
            <dd>{{ params.chunk_size }}</dd>
            <dt>切块重叠 chunk_overlap</dt>
            <dd>{{ params.chunk_overlap }}</dd>
            <dt>嵌入模型</dt>
            <dd>{{ params.embedding_model_name }} ({{ params.embedding_dimensions }})</dd>
            <dt>对话模型</dt>
            <dd>{{ params.chat_model_name }}</dd>
          </dl>
        </template>
        <template v-else>
          <h3>密钥</h3>
          <p class="muted">完整密钥只在服务端 .env，此处为脱敏状态。</p>
          <article v-for="k in keys" :key="k.env" class="key-card">
            <h4>{{ k.name }} <code>{{ k.env }}</code></h4>
            <pre>{{ k.configured ? k.masked : '未配置' }}</pre>
            <p class="muted">{{ k.note }}</p>
          </article>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.settings-page {
  max-width: 960px;
  margin: 0 auto;
  padding: 1rem 0.85rem 1.5rem;
  min-height: 100vh;
  box-sizing: border-box;
}

.back {
  border: 1px solid var(--glass-border-outer);
  background: var(--glass-layer-inset);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  cursor: pointer;
  font-size: 0.9rem;
  font-weight: 500;
  margin-bottom: 0.75rem;
  padding: 0.45rem 0.85rem;
  border-radius: var(--radius-md);
  color: var(--text);
  box-shadow: var(--glass-shadow-sm);
  transition: background 0.18s ease;
}

.back:hover {
  background: var(--glass-layer-card);
}

.settings-grid {
  display: grid;
  grid-template-columns: minmax(8.5rem, 10rem) 1fr;
  gap: 0.85rem;
  align-items: start;
}

.nav {
  padding: 0.85rem;
  position: sticky;
  top: 0.85rem;
}

.nav h2 {
  margin: 0 0 0.75rem;
  font-size: 1.05rem;
  font-weight: 600;
}

.nav-btn.active {
  background: var(--glass-sheen), var(--select-bg);
  border-color: var(--select-border);
  color: var(--primary-text);
  box-shadow: var(--glass-shadow-sm), var(--glass-bevel);
  font-weight: 600;
}

.nav-divider {
  height: 1px;
  margin: 0.35rem 0;
  background: var(--border);
}

.nav :deep(.theme-toggle) {
  margin-bottom: 0;
}

.body {
  padding: 1rem 1.15rem 1.25rem;
  min-width: 0;
}

.body h3 {
  margin-top: 0;
  font-size: 1.05rem;
}

.body h4 {
  font-size: 0.92rem;
  margin: 1rem 0 0.5rem;
}

.upload-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.55rem;
  align-items: center;
  margin-bottom: 0.85rem;
}

.glass-inset {
  padding: 0.65rem 0.75rem;
  border-radius: var(--radius-panel);
  background: var(--glass-layer-card);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  border: 1px solid var(--glass-border-outer);
  box-shadow: var(--glass-shadow-card), var(--glass-bevel);
}

.upload-row input[type='file'] {
  font-size: 0.82rem;
  color: var(--text);
  max-width: 100%;
}

.status {
  font-size: 0.85rem;
  color: var(--primary);
  font-weight: 500;
}

.ingest-log {
  font-size: 0.82rem;
  margin: 0.5rem 0 1rem;
  padding: 0.65rem 0.85rem;
  list-style: none;
  border-radius: var(--radius-md);
  background: var(--glass-layer-inset);
  border: 1px solid var(--glass-border-outer);
  box-shadow: var(--glass-shadow-sm);
}

.ingest-log li {
  padding: 0.2rem 0;
  color: var(--muted);
}

.doc-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.doc-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.65rem;
  padding: 0.65rem 0.75rem;
  border-radius: var(--radius-md);
  background: var(--glass-layer-inset);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  border: 1px solid var(--glass-border-outer);
  box-shadow: var(--glass-shadow-sm), var(--glass-bevel);
}

.doc-meta {
  min-width: 0;
  font-size: 0.88rem;
}

.doc-meta strong {
  word-break: break-all;
}

.del-doc:hover:not(:disabled) {
  color: #ef4444;
  border-color: rgba(248, 113, 113, 0.4);
}

.params {
  display: grid;
  grid-template-columns: minmax(0, 12rem) 1fr;
  gap: 0.45rem 0.85rem;
  margin: 0.5rem 0 0;
  font-size: 0.88rem;
}

.params dt {
  color: var(--muted);
  margin: 0;
  padding: 0.5rem 0.65rem;
  border-radius: var(--radius-md);
  background: var(--glass-layer-inset);
  border: 1px solid var(--glass-border-outer);
  box-shadow: var(--glass-shadow-sm);
}

.params dd {
  margin: 0;
  font-weight: 500;
  word-break: break-word;
  padding: 0.5rem 0.65rem;
  border-radius: var(--radius-md);
  background: var(--glass-layer-inset);
  border: 1px solid var(--glass-border-outer);
  box-shadow: var(--glass-shadow-sm);
}

.key-card {
  border: 1px solid var(--glass-border-outer);
  border-radius: var(--radius-bubble);
  padding: 0.85rem 0.95rem;
  margin-bottom: 0.65rem;
  background: var(--glass-layer-card);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  box-shadow: var(--glass-shadow-card), var(--glass-bevel);
}

.key-card h4 {
  margin: 0 0 0.35rem;
  font-size: 0.92rem;
}

.key-card code {
  font-size: 0.78rem;
  font-weight: 500;
  color: var(--muted);
}

.key-card pre {
  background: var(--chip);
  padding: 0.55rem 0.65rem;
  border-radius: var(--radius-sm);
  margin: 0.35rem 0;
  border: 1px solid var(--glass-border-outer);
  font-size: 0.8rem;
  overflow-x: auto;
}

.muted {
  color: var(--muted);
  font-size: 0.85rem;
}

@media (max-width: 768px) {
  .settings-grid {
    grid-template-columns: 1fr;
  }

  .nav {
    position: static;
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 0.35rem;
  }

  .nav h2 {
    grid-column: 1 / -1;
  }

  .nav .btn.block {
    margin-bottom: 0;
    font-size: 0.8rem;
    padding: 0.45rem 0.35rem;
  }

  .nav-divider,
  .nav :deep(.theme-toggle) {
    grid-column: 1 / -1;
  }

  .params {
    grid-template-columns: 1fr;
  }

  .doc-item {
    flex-direction: column;
    align-items: stretch;
  }

  .del-doc {
    align-self: flex-end;
  }
}
</style>