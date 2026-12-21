import { computed, onMounted, onUnmounted, ref } from 'vue'

export type ThemePreference = 'system' | 'light' | 'dark'

const STORAGE_KEY = 'rag-theme'

const preference = ref<ThemePreference>('system')
const systemDark = ref(false)

let media: MediaQueryList | null = null

function readStored(): ThemePreference {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    if (v === 'light' || v === 'dark' || v === 'system') return v
  } catch {
    /* ignore */
  }
  return 'system'
}

function applyToDocument(pref: ThemePreference) {
  const root = document.documentElement
  if (pref === 'system') {
    root.dataset.theme = 'system'
  } else {
    root.dataset.theme = pref
  }
}

function onSystemChange(e: MediaQueryListEvent | MediaQueryList) {
  systemDark.value = e.matches
}

export function initTheme() {
  preference.value = readStored()
  applyToDocument(preference.value)
  media = window.matchMedia('(prefers-color-scheme: dark)')
  systemDark.value = media.matches
  media.addEventListener('change', onSystemChange)
}

export function useTheme() {
  const effectiveTheme = computed<'light' | 'dark'>(() => {
    if (preference.value === 'light') return 'light'
    if (preference.value === 'dark') return 'dark'
    return systemDark.value ? 'dark' : 'light'
  })

  const isDark = computed(() => effectiveTheme.value === 'dark')

  function setPreference(next: ThemePreference) {
    preference.value = next
    try {
      localStorage.setItem(STORAGE_KEY, next)
    } catch {
      /* ignore */
    }
    applyToDocument(next)
  }

  /** 在 light / dark 间切换（脱离 system 时为明确指定） */
  function toggleLightDark() {
    setPreference(isDark.value ? 'light' : 'dark')
  }

  onMounted(() => {
    if (!media) {
      media = window.matchMedia('(prefers-color-scheme: dark)')
      systemDark.value = media.matches
      media.addEventListener('change', onSystemChange)
    }
    applyToDocument(preference.value)
  })

  onUnmounted(() => {
    /* 全局 listener 由 initTheme 注册一次即可 */
  })

  return {
    preference,
    effectiveTheme,
    isDark,
    setPreference,
    toggleLightDark,
  }
}

export function teardownThemeListeners() {
  media?.removeEventListener('change', onSystemChange)
}