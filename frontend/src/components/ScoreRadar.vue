<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { SCORE_KEYS, radarPoints } from '../radar.js'

const { t } = useI18n({ useScope: 'global' })

const props = defineProps({
  current: { type: Object, required: true },
  previous: { type: Object, default: null },
})

const CX = 100
const CY = 100
const R = 62 // 100% の半径。外側はラベル用に空ける

// 目安のリング (全項目が 10 と 5 のときの六角形)
const ring = (v) => radarPoints(Object.fromEntries(SCORE_KEYS.map((k) => [k, v])), CX, CY, R)
const rings = [ring(10), ring(5)]
const axes = computed(() => radarPoints(Object.fromEntries(SCORE_KEYS.map((k) => [k, 10])), CX, CY, R)
  .split(' ').map((p) => p.split(',').map(Number)))
const labels = computed(() => radarPoints(Object.fromEntries(SCORE_KEYS.map((k) => [k, 10])), CX, CY, R + 14)
  .split(' ').map((p, i) => {
    const [x, y] = p.split(',').map(Number)
    return { text: t(`score.${SCORE_KEYS[i]}`), x, y: y + 3, anchor: x < CX - 1 ? 'end' : x > CX + 1 ? 'start' : 'middle' }
  }))
const currentPoints = computed(() => radarPoints(props.current, CX, CY, R))
const previousPoints = computed(() => (props.previous ? radarPoints(props.previous, CX, CY, R) : ''))
</script>

<template>
  <figure>
    <svg viewBox="0 0 200 200" role="img" :aria-label="t('radar.aria')" class="w-full">
      <polygon v-for="(p, i) in rings" :key="i" :points="p" fill="none" stroke="#1a1a1a" stroke-opacity="0.2" stroke-width="0.8" />
      <line v-for="(a, i) in axes" :key="i" :x1="CX" :y1="CY" :x2="a[0]" :y2="a[1]" stroke="#1a1a1a" stroke-opacity="0.15" stroke-width="0.6" />
      <polygon v-if="previous" :points="previousPoints" fill="none" stroke="#1a1a1a" stroke-opacity="0.7" stroke-width="1.4" stroke-dasharray="4 3" />
      <polygon :points="currentPoints" fill="#c8102e" fill-opacity="0.3" stroke="#c8102e" stroke-width="1.8" stroke-linejoin="round" />
      <text v-for="l in labels" :key="l.text" :x="l.x" :y="l.y" :text-anchor="l.anchor" font-size="9" fill="#1a1a1a" fill-opacity="0.7">{{ l.text }}</text>
    </svg>
    <figcaption class="flex justify-center gap-4 text-xs text-ink/70">
      <span class="flex items-center gap-1"><span class="inline-block h-2 w-4 border border-blood bg-blood/30"></span>{{ t('radar.current') }}</span>
      <span v-if="previous" class="flex items-center gap-1"><span class="inline-block w-4 border-t-2 border-dashed border-ink/70"></span>{{ t('radar.previous') }}</span>
    </figcaption>
  </figure>
</template>
