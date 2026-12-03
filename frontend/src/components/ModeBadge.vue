<script setup>
// 飛ばし方のバッジ (操縦 = 自分で漕いだ記録 / おまかせ = 自動計算の記録)
import { useI18n } from 'vue-i18n'

defineProps({ mode: { type: String, default: 'auto' } })
const { t } = useI18n({ useScope: 'global' })
</script>

<template>
  <span
    class="inline-block border px-2 py-0.5 text-xs font-bold leading-tight"
    :class="mode === 'pedal' ? 'border-blood bg-blood text-paper' : 'border-ink/40 text-ink/60'"
  >{{ mode === 'pedal' ? '🕹️' : '🤖' }} {{ t(mode === 'pedal' ? 'mode.pedal' : 'mode.auto') }}</span>
</template>
