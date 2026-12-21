<script setup lang="ts">
defineProps<{
  title?: string
  detail?: string
  stage?: string
  excName?: string
  raw?: string
}>()
</script>

<template>
  <div class="err glass-interactive">
    <div class="err-head">
      <span class="err-icon">!</span>
      <span>{{ title || '这一轮没能完成' }}</span>
    </div>
    <p v-if="detail" class="err-detail">{{ detail }}</p>
    <p v-if="stage" class="err-stage">中断在：{{ stage }}</p>
    <details v-if="excName || raw" class="err-more">
      <summary>技术详情</summary>
      <div class="err-raw">
        <strong v-if="excName">{{ excName }}</strong>
        {{ raw }}
      </div>
    </details>
  </div>
</template>

<style scoped>
.err {
  border: 1px solid var(--border);
  border-radius: var(--radius-bubble);
  padding: 0.95rem 1rem;
  background: var(--glass-sheen), var(--glass-surface-card);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  box-shadow: var(--glass-shadow-card);
  font-size: 0.88rem;
  margin-bottom: 0.25rem;
  max-width: 100%;
}

.err-head {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  font-weight: 600;
  color: var(--error-text);
}

.err-icon {
  width: 1.3rem;
  height: 1.3rem;
  border-radius: var(--radius-pill);
  background: var(--glass-surface-chip);
  border: 1px solid var(--border);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.78rem;
  flex-shrink: 0;
}

.err-detail,
.err-stage {
  margin: 0.4rem 0 0 1.75rem;
  color: var(--muted);
  font-size: 0.8rem;
  line-height: 1.5;
}

.err-more {
  margin: 0.55rem 0 0 1.75rem;
  font-size: 0.75rem;
  color: var(--muted);
}

.err-raw {
  margin-top: 0.4rem;
  padding: 0.5rem 0.6rem;
  border-radius: var(--radius-item);
  background: var(--glass-sheen), var(--glass-surface-chip);
  border: 1px solid var(--border);
  box-shadow: var(--glass-shadow-chip);
  font-family: ui-monospace, monospace;
  font-size: 0.72rem;
  word-break: break-all;
  color: var(--text);
}
</style>