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
  <div class="err">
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
  border: 1px solid #fecaca;
  border-radius: 0.8rem;
  padding: 0.95rem;
  background: #fef7f7;
  font-size: 0.88rem;
  margin-bottom: 0.5rem;
}
@media (prefers-color-scheme: dark) {
  .err {
    background: rgba(63, 29, 29, 0.62);
    border-color: rgba(252, 165, 165, 0.35);
    color: #f5f5f4;
  }
}
.err-head {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  font-weight: 600;
  color: #b91c1c;
}
.err-icon {
  width: 1.25rem;
  height: 1.25rem;
  border-radius: 999px;
  background: #fee2e2;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.78rem;
}
.err-detail,
.err-stage {
  margin: 0.35rem 0 0 1.7rem;
  color: var(--muted);
  font-size: 0.8rem;
}
.err-more {
  margin: 0.5rem 0 0 1.7rem;
  font-size: 0.75rem;
}
.err-raw {
  margin-top: 0.35rem;
  padding: 0.45rem;
  border-radius: 0.5rem;
  background: var(--bg);
  font-family: ui-monospace, monospace;
  font-size: 0.72rem;
  word-break: break-all;
}
</style>