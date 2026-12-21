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
      <nav class="nav">
        <h2>设置</h2>
        <button
          type="button"
          class="btn block"
          :class="{ primary: section === 'library' }"
          @click="section = 'library'"
        >
          文献库
        </button>
        <button
          type="button"
          class="btn block"
          :class="{ primary: section === 'params' }"
          @click="section = 'params'"
        >
          参数
        </button>
        <button
          type="button"
          class="btn block"
          :class="{ primary: section === 'keys' }"
          @click="section = 'keys'"
        >
          密钥
        </button>
      </nav>
      <section class="body">
        <template v-if="section === 'library'">
          <h3>文献库</h3>
          <div class="upload-row">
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
            <li v-for="d in docs" :key="d.source">
              <div>
                <strong>{{ d.source }}</strong>
                <span class="muted"> · {{ d.chunk_count }} 段 · {{ d.create_time }}</span>
              </div>
              <button type="button" class="btn small" @click="removeDoc(d.source)">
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
  padding: 1rem;
}
.back {
  border: none;
  background: transparent;
  cursor: pointer;
  font-size: 1rem;
  margin-bottom: 0.5rem;
}
.settings-grid {
  display: grid;
  grid-template-columns: 10rem 1fr;
  gap: 1.5rem;
}
.nav h2 {
  margin: 0 0 0.75rem;
  font-size: 1.1rem;
}
.body h3 {
  margin-top: 0;
}
.upload-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  align-items: center;
  margin-bottom: 0.75rem;
}
.status {
  font-size: 0.85rem;
  color: var(--primary);
}
.ingest-log {
  font-size: 0.82rem;
  margin: 0.5rem 0 1rem;
  padding-left: 1.2rem;
}
.doc-list {
  list-style: none;
  padding: 0;
}
.doc-list li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
  padding: 0.5rem 0;
  border-bottom: 1px solid var(--border);
}
.params {
  display: grid;
  grid-template-columns: 12rem 1fr;
  gap: 0.35rem 1rem;
  font-size: 0.9rem;
}
.params dt {
  color: var(--muted);
}
.key-card {
  border: 1px solid var(--border);
  border-radius: 0.65rem;
  padding: 0.75rem;
  margin-bottom: 0.75rem;
}
.key-card pre {
  background: var(--bg);
  padding: 0.5rem;
  border-radius: 0.45rem;
  margin: 0.35rem 0;
}
.muted {
  color: var(--muted);
  font-size: 0.85rem;
}
</style>