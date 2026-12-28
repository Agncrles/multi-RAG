import { ref } from 'vue'

/** 对话页是否正在后台生成回答。设置页用它提示用户可以继续浏览。 */
export const chatStreaming = ref(false)
