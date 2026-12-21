import type { KeyStatus, ParamConfig } from '@/types/api'
import { request } from './http'

export function fetchParams() {
  return request<ParamConfig>('/config/params')
}

export function fetchKeys() {
  return request<{ keys: KeyStatus[] }>('/config/keys')
}