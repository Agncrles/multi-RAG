import type { DocumentItem, IngestStatus } from '@/types/api'
import { request } from './http'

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