<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import type { ConversationSummary, HistoryGroup } from '@/types/api'
import ThemeToggle from './ThemeToggle.vue'

const props = defineProps<{
  conversations: ConversationSummary[]
  groups: HistoryGroup[]
  currentId: string
  loading?: boolean
}>()

const emit = defineEmits<{
  newChat: []
  select: [id: string]
  delete: [id: string]
  settings: []
}>()

const menu = ref<{ id: string; x: number; y: number } | null>(null)
const MENU_W = 168
const MENU_H = 52
const LONG_PRESS_MS = 520

let pressTimer: ReturnType<typeof setTimeout> | undefined
let pressId: string | null = null

function title(id: string) {
  return props.conversations.find((c) => c.id === id)?.title ?? id
}

function clampPosition(x: number, y: number) {
  const pad = 8
  return {
    x: Math.max(pad, Math.min(x, window.innerWidth - MENU_W - pad)),
    y: Math.max(pad, Math.min(y, window.innerHeight - MENU_H - pad)),
  }
}

function openMenu(id: string, clientX: number, clientY: number) {
  const pos = clampPosition(clientX, clientY)
  menu.value = { id, x: pos.x, y: pos.y }
}

function closeMenu() {
  menu.value = null
}

function onContextMenu(e: MouseEvent, id: string) {
  e.preventDefault()
  openMenu(id, e.clientX, e.clientY)
}

function onTouchStart(e: TouchEvent, id: string) {
  pressId = id
  const touch = e.touches[0]
  if (!touch) return
  clearPressTimer()
  pressTimer = setTimeout(() => {
    if (pressId === id) {
      openMenu(id, touch.clientX, touch.clientY)
    }
  }, LONG_PRESS_MS)
}

function onTouchEnd() {
  clearPressTimer()
  pressId = null
}

function clearPressTimer() {
  if (pressTimer) {
    clearTimeout(pressTimer)
    pressTimer = undefined
  }
}

function onSelect(id: string) {
  closeMenu()
  emit('select', id)
}

function requestDelete() {
  if (!menu.value) return
  const id = menu.value.id
  const label = title(id)
  closeMenu()
  if (!confirm(`删除对话「${label}」？此操作不可恢复。`)) return
  emit('delete', id)
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') closeMenu()
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
  clearPressTimer()
})
</script>

<template>
  <aside class="sidebar glass-panel">
    <button type="button" class="btn primary block" @click="emit('newChat')">
      新对话
    </button>
    <div class="history scroll">
      <template v-if="loading">
        <p class="muted">加载中…</p>
      </template>
      <template v-else>
        <section v-for="g in groups" :key="g.label" class="group">
          <p class="group-label">{{ g.label }}</p>
          <div class="group-items">
            <button
              v-for="id in g.conversation_ids"
              :key="id"
              type="button"
              class="conv-btn"
              :class="{ active: id === currentId }"
              @click="onSelect(id)"
              @contextmenu="onContextMenu($event, id)"
              @touchstart.passive="onTouchStart($event, id)"
              @touchend="onTouchEnd"
              @touchcancel="onTouchEnd"
              @touchmove="onTouchEnd"
            >
              {{ title(id) }}
            </button>
          </div>
        </section>
      </template>
    </div>
    <div class="sidebar-foot">
      <ThemeToggle />
      <button type="button" class="btn block" @click="emit('settings')">
        设置
      </button>
    </div>

    <Teleport to="body">
      <template v-if="menu">
        <div
          class="ctx-backdrop"
          aria-hidden="true"
          @click="closeMenu"
          @contextmenu.prevent="closeMenu"
        />
        <div
          class="ctx-menu glass-panel"
          role="menu"
          :style="{ left: `${menu.x}px`, top: `${menu.y}px` }"
          @click.stop
        >
          <button type="button" class="ctx-item" role="menuitem" @click="requestDelete">
            删除对话
          </button>
        </div>
      </template>
    </Teleport>
  </aside>
</template>

<style scoped>
.sidebar {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  gap: 0.75rem;
  height: 100%;
  min-height: 0;
  padding: 0.85rem;
}

.history {
  min-height: 0;
  overflow-y: auto;
  padding: 0 0.1rem 0.15rem 0;
}

.group {
  margin-bottom: 0.85rem;
}

.group:last-child {
  margin-bottom: 0.25rem;
}

.group-label {
  font-size: 0.68rem;
  font-weight: 600;
  letter-spacing: 0.06em;
  color: var(--muted);
  margin: 0 0 0.45rem;
  padding: 0 0.35rem;
}

.group:first-child .group-label {
  margin-top: 0.1rem;
}

.group-items {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.conv-btn {
  display: block;
  width: 100%;
  text-align: left;
  padding: 0.54rem 0.72rem;
  margin: 0;
  border-radius: var(--radius-md);
  border: 1px solid var(--glass-border-item);
  background: var(--glass-sheen), var(--glass-layer-inset);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  cursor: pointer;
  font-size: 0.86rem;
  font-weight: 500;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  box-shadow: var(--glass-shadow-item), var(--glass-bevel-soft);
  transition:
    background 0.2s ease,
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    color 0.2s ease;
}

.conv-btn:hover:not(.active) {
  background: var(--glass-sheen), var(--glass-layer-hover);
  box-shadow: var(--glass-shadow-card), var(--glass-bevel-soft);
}

.conv-btn.active {
  background: var(--glass-sheen), var(--select-bg);
  color: var(--primary-text);
  border-color: var(--select-border);
  box-shadow: var(--glass-shadow-item), var(--glass-bevel-soft);
  font-weight: 600;
}

.sidebar-foot {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.sidebar-foot :deep(.theme-toggle) {
  margin-bottom: 0;
}

.muted {
  color: var(--muted);
  font-size: 0.85rem;
  padding: 0.25rem;
}
</style>

<style>
.ctx-backdrop {
  position: fixed;
  inset: 0;
  z-index: 9998;
  background: transparent;
}

.ctx-menu {
  position: fixed;
  z-index: 9999;
  min-width: 10.5rem;
  padding: 0.35rem;
  border-radius: var(--radius-md) !important;
  background: var(--glass-sheen), var(--glass-layer-card) !important;
  box-shadow: var(--glass-shadow-card), var(--glass-bevel) !important;
}

.ctx-item {
  display: block;
  width: 100%;
  text-align: left;
  padding: 0.5rem 0.65rem;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--error-text);
  font: inherit;
  font-size: 0.88rem;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.15s ease;
}

.ctx-item:hover {
  background: var(--glass-bg-subtle);
}
</style>