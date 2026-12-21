<script setup lang="ts">
import type { ConversationSummary, HistoryGroup } from '@/types/api'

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

function title(id: string) {
  return props.conversations.find((c) => c.id === id)?.title ?? id
}
</script>

<template>
  <aside class="sidebar">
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
          <div
            v-for="id in g.conversation_ids"
            :key="id"
            class="conv-row"
          >
            <button
              type="button"
              class="conv-btn"
              :class="{ active: id === currentId }"
              @click="emit('select', id)"
            >
              {{ title(id) }}
            </button>
            <button
              type="button"
              class="del-btn"
              title="删除"
              @click.stop="emit('delete', id)"
            >
              ×
            </button>
          </div>
        </section>
      </template>
    </div>
    <button type="button" class="btn block" @click="emit('settings')">
      设置
    </button>
  </aside>
</template>

<style scoped>
.sidebar {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  gap: 0.65rem;
  height: 100%;
  min-height: 0;
}
.history {
  min-height: 0;
  overflow-y: auto;
}
.group-label {
  font-size: 0.72rem;
  color: var(--muted);
  margin: 0.5rem 0 0.25rem;
  text-transform: none;
}
.conv-row {
  display: flex;
  gap: 0.25rem;
  margin-bottom: 0.25rem;
}
.conv-btn {
  flex: 1;
  text-align: left;
  padding: 0.45rem 0.6rem;
  border-radius: 0.55rem;
  border: 1px solid var(--border);
  background: var(--surface);
  cursor: pointer;
  font-size: 0.85rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.conv-btn.active {
  background: var(--primary);
  color: #fff;
  border-color: var(--primary);
}
.del-btn {
  width: 2rem;
  border: 1px solid var(--border);
  border-radius: 0.55rem;
  background: transparent;
  cursor: pointer;
  color: var(--muted);
}
.del-btn:hover {
  color: #b91c1c;
  border-color: #fecaca;
}
.muted {
  color: var(--muted);
  font-size: 0.85rem;
}
</style>