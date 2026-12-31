import type { DocumentItem, IngestStatus } from '@/types/api'
import { request } from './http'

const API = '/api/v1'

/** 参考资料文件名 → 原始文献 URL（开发环境直连后端，避免 blob / 代理导致内置浏览器打不开） */
function apiBaseUrl() {
  if (import.meta.env.DEV) {
    return 'http://127.0.0.1:8000' + API
  }
  return API
}

export function documentFileUrl(source: string) {
  return `${apiBaseUrl()}/documents/${encodeURIComponent(source)}/file`
}

export async function fetchDocumentText(source: string) {
  return request<{ source: string; content: string }>(
    `/documents/${encodeURIComponent(source)}/content`,
    {},
  )
}

export function fetchDocuments() {
  return request<{ documents: DocumentItem[] }>('/documents')
}

export function deleteDocument(source: string) {
  return request<{ ok: boolean }>(
    `/documents/${encodeURIComponent(source)}`,
    { method: 'DELETE' },
  )
}

export async function startIngest(files: File[]) {
  const form = new FormData()
  for (const f of files) form.append('files', f)
  const res = await fetch('/api/v1/documents/ingest', {
    method: 'POST',
    body: form,
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<{ job_id: string }>
}

export function fetchIngestStatus(jobId: string) {
  return request<IngestStatus>(`/documents/ingest/${jobId}`)
}