<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import type { ProgressState } from '@/types/api'

const props = withDefaults(
  defineProps<{
    state: ProgressState | null
    collapsedDefault?: boolean
    live?: boolean
  }>(),
  { collapsedDefault: false, live: false },
)

const open = ref(!props.collapsedDefault)

const steps = computed(() => {
  const defs: [string, string, string][] = props.state?.steps ?? [
    ['01', '向量检索与重排', '召回知识库片段并做相关性重排。'],
    ['02', '生成回答', '依据本轮检索到的资料生成答复。'],
    ['03', '整理参考资料', '核对并附上可回溯的资料来源。'],
  ]
  const macro = props.state?.macro_step ?? 1
  const done = props.state?.done && !props.state?.failed
  const failed = props.state?.failed
  return defs.map(([num, title], i) => {
    const idx = i + 1
    let status: 'done' | 'active' | 'failed' | 'pending' = 'pending'
    if (done || idx < macro) status = 'done'
    else if (failed && idx === macro) status = 'failed'
    else if (idx === macro) status = 'active'
    return { num, title, status }
  })
})

const pct = computed(() => props.state?.progress_pct ?? 5)
const logs = computed(() => props.state?.logs ?? [])

const startedMs = computed(() => props.state?.started_ms ?? 0)
const elapsed = ref(0)
let timer: number | undefined

function tick() {
  if (!startedMs.value) {
    elapsed.value = props.state?.total_sec ?? 0
    return
  }
  const end =
    props.state?.done || props.state?.failed
      ? (props.state?.total_sec ?? 0) * 1000
      : Date.now() - startedMs.value
  elapsed.value = Math.max(0, end / 1000)
}

watch(
  () => props.state,
  () => {
    tick()
    if (timer) clearInterval(timer)
    if (props.live && !props.state?.done && !props.state?.failed) {
      timer = window.setInterval(tick, 200)
    }
  },
  { immediate: true, deep: true },
)

onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>

<template>
  <div
    v-if="state"
    class="rp"
    :class="{ 'rp-failed': state.failed, 'glass-interactive': !live }"
  >
    <details v-if="collapsedDefault && !live" :open="open" class="rp-details" @toggle="open = ($event.target as HTMLDetailsElement).open">
      <summary>检索过程 · {{ elapsed.toFixed(1) }}s</summary>
      <div class="rp-body">
        <div class="rp-bar"><div class="rp-fill" :style="{ transform: `scaleX(${pct / 100})` }" /></div>
        <div class="rp-steps">
          <div v-for="s in steps" :key="s.num" class="rp-step" :class="s.status">
            <span class="rp-icon">{{ s.status === 'active' ? '⚙' : s.status === 'done' ? '✓' : s.status === 'failed' ? '!' : '○' }}</span>
            <span>{{ s.num }} {{ s.title }}</span>
          </div>
        </div>
        <ul class="rp-logs">
          <li v-for="(e, i) in logs" :key="i" :class="e.status">
            <span class="rp-log-icon">{{ e.status === 'active' ? '⚙' : e.status === 'failed' ? '!' : '✓' }}</span>
            <span>
              <strong>{{ e.title }}</strong>
              <span v-if="e.detail" class="rp-detail"> — {{ e.detail }}</span>
              <span v-if="e.badge" class="rp-badge">{{ e.badge }}</span>
            </span>
          </li>
        </ul>
      </div>
    </details>
    <template v-else>
      <div class="rp-head">
        <span>{{ live ? '正在处理…' : '检索过程' }}</span>
        <span class="rp-time">{{ elapsed.toFixed(1) }}s</span>
      </div>
      <div class="rp-bar"><div class="rp-fill" :style="{ transform: `scaleX(${pct / 100})` }" /></div>
      <div class="rp-steps">
        <div v-for="s in steps" :key="s.num" class="rp-step" :class="s.status">
          <span class="rp-icon">{{ s.status === 'active' ? '⚙' : s.status === 'done' ? '✓' : s.status === 'failed' ? '!' : '○' }}</span>
          <span>{{ s.num }} {{ s.title }}</span>
        </div>
      </div>
      <ul class="rp-logs">
        <li v-for="(e, i) in logs" :key="i" :class="e.status">
          <span class="rp-log-icon">{{ e.status === 'active' ? '⚙' : e.status === 'failed' ? '!' : '✓' }}</span>
          <span>
            <strong>{{ e.title }}</strong>
            <span v-if="e.detail" class="rp-detail"> — {{ e.detail }}</span>
            <span v-if="e.badge" class="rp-badge">{{ e.badge }}</span>
          </span>
        </li>
      </ul>
    </template>
  </div>
</template>

<style scoped>
.rp {
  border: 1px solid var(--border);
  border-radius: var(--radius-bubble);
  padding: 0.85rem 1rem;
  margin-bottom: 0.65rem;
  background: var(--glass-sheen), var(--glass-surface-card);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  box-shadow: var(--glass-shadow-card);
  font-size: 0.88rem;
  color: var(--text);
}

.rp-failed {
  border-color: var(--border-hover);
}

.rp-head {
  display: flex;
  justify-content: space-between;
  font-weight: 600;
  margin-bottom: 0.5rem;
}

.rp-time {
  color: var(--muted);
  font-weight: 500;
  font-size: 0.82rem;
}

.rp-bar {
  height: 5px;
  background: var(--progress-track);
  border-radius: var(--radius-pill);
  overflow: hidden;
  margin-bottom: 0.65rem;
}

.rp-fill {
  height: 100%;
  width: 100%;
  background: var(--progress-fill);
  transform-origin: left center;
  will-change: transform;
  transition: transform 280ms var(--ease-spring);
  border-radius: var(--radius-pill);
}

.rp-steps {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
}

.rp-step {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.78rem;
  opacity: 0.55;
  padding: 0.2rem 0.45rem;
  border-radius: var(--radius-pill);
  background: var(--glass-sheen), var(--glass-surface-chip);
  border: 1px solid var(--border);
}

.rp-step.active,
.rp-step.done {
  opacity: 1;
}

.rp-step.active {
  background: var(--glass-sheen), var(--primary-soft);
  color: var(--primary-text);
}

.rp-step.failed {
  color: var(--error-text);
  opacity: 1;
}

.rp-icon {
  width: 1.1rem;
  text-align: center;
  flex-shrink: 0;
}

.rp-logs {
  list-style: none;
  margin: 0;
  padding: 0;
}

.rp-logs li {
  display: flex;
  gap: 0.4rem;
  padding: 0.3rem 0;
  font-size: 0.8rem;
  color: var(--muted);
  line-height: 1.45;
}

.rp-logs li.active {
  color: var(--text);
}

.rp-logs li.failed {
  color: var(--error-text);
}

.rp-badge {
  margin-left: 0.35rem;
  padding: 0.05rem 0.4rem;
  border-radius: var(--radius-pill);
  background: var(--glass-surface-chip);
  border: 1px solid var(--border);
  font-size: 0.72rem;
}

.rp-details summary {
  cursor: pointer;
  font-weight: 600;
  user-select: none;
  color: var(--text);
}

.rp-body {
  margin-top: 0.5rem;
}

.rp-detail {
  color: var(--muted);
}
</style>