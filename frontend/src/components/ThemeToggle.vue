<script setup lang="ts">
import { useTheme } from '@/composables/useTheme'

const { isDark, toggleLightDark } = useTheme()
</script>

<template>
  <button
    type="button"
    class="theme-toggle"
    :title="isDark ? '切换到浅色' : '切换到暗色'"
    :aria-label="isDark ? '切换到浅色' : '切换到暗色'"
    @click="toggleLightDark"
  >
    <span class="theme-icon" aria-hidden="true">{{ isDark ? '☀️' : '🌙' }}</span>
    <span class="theme-label">{{ isDark ? '浅色' : '暗色' }}</span>
  </button>
</template>

<style scoped>
.theme-toggle {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.4rem;
  width: 100%;
  padding: 0.5rem 0.75rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--glass-border-outer);
  background: var(--glass-sheen), var(--glass-layer-inset);
  -webkit-backdrop-filter: var(--glass-blur);
  backdrop-filter: var(--glass-blur);
  color: var(--text);
  cursor: pointer;
  font: inherit;
  font-size: 0.86rem;
  font-weight: 500;
  box-shadow: var(--glass-shadow-sm), var(--glass-bevel);
  transition:
    background 0.18s ease,
    border-color 0.18s ease,
    transform 0.12s ease;
}

.theme-toggle:hover {
  background: var(--glass-sheen), var(--glass-layer-hover);
}

.theme-toggle:active {
  transform: scale(0.98);
}

.theme-icon {
  font-size: 1.05rem;
  line-height: 1;
}

.theme-label {
  opacity: 0.9;
}
</style>