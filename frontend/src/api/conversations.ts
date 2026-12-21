import type {
  ConversationDetail,
  ConversationListResponse,
} from '@/types/api'
import { request } from './http'

export function fetchConversationList() {
  return request<ConversationListResponse>('/conversations')
}

export function fetchConversation(id: string) {
  return request<ConversationDetail>(`/conversations/${id}`)
}

export function createConversation() {
  return request<ConversationDetail>('/conversations', { method: 'POST' })
}

export function updateConversation(
  id: string,
  body: { title?: string; messages?: unknown[] },
) {
  return request<ConversationDetail>(`/conversations/${id}`, {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}

export function deleteConversation(id: string) {
  return request<{ ok: boolean; current_id: string }>(
    `/conversations/${id}`,
    { method: 'DELETE' },
  )
}

export function setCurrentConversation(conversationId: string) {
  return request<{ ok: boolean; current_id: string }>(
    '/chat-state/current',
    {
      method: 'PUT',
      body: JSON.stringify({ conversation_id: conversationId }),
    },
  )
}