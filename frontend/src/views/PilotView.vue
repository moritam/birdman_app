<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { FAILURE_LABELS, formatDistance, getPilot } from '../api.js'
import { trendPoints } from '../pilot.js'

const props = defineProps({ name: { type: String, required: true } })

const pilot = ref(null)
const error = ref('')

watch(() => props.name, async (name) => {
  pilot.value = null
  error.value = ''
  try {
    pilot.value = await getPilot(name)
  } catch (e) {
    error.value = e.status === 404 ? 'このパイロットの記録は見つかりませんでした。' : e.message
  }
}, { immediate: true })

const W = 480
const H = 160
const PAD = 14
const points = computed(() => (pilot.value ? trendPoints(pilot.value.history, W, H, PAD) : ''))
// 点ごとの座標 (title に日付と距離を付けるため、polyline と同じ計算を 1 件ずつ使う)
const dots = computed(() => {
  if (!pilot.value) return []
  const xy = points.value.split(' ').map((p) => p.split(',').map(Number))
  return pilot.value.history.map((f, i) => ({ f, x: xy[i][0], y: xy[i][1] }))
})
const newestFirst = computed(() => (pilot.value ? [...pilot.value.history].reverse() : []))

const day = (iso) => iso.slice(0, 10)
</script>

<template>
  <p v-if="error" class="flyer p-8 text-center text-blood">{{ error }}</p>
  <p v-else-if="!pilot" class="p-8 text-center text-steel">読み込み中…</p>

  <template v-else>
    <p class="kicker text-xs text-blood">Pilot</p>
    <h1 class="page-title mb-4 mt-1 truncate text-3xl">{{ pilot.pilot_name }}</h1>

    <section class="space-y-5">
      <div class="flyer grid gap-4 p-5 text-center sm:grid-cols-3">
        <div>
          <p class="text-xs font-semibold text-ink/60">飛行回数</p>
          <p class="font-rock text-4xl tabular-nums">{{ pilot.total_flights }}</p>
        </div>
        <div>
          <p class="text-xs font-semibold text-ink/60">自己ベスト</p>
          <p class="font-rock text-4xl tabular-nums text-blood">{{ formatDistance(pilot.best_distance) }}</p>
          <RouterLink :to="`/flights/${pilot.best_flight_id}`" class="text-xs font-bold text-blood underline">その記録を見る</RouterLink>
        </div>
        <div class="text-sm">
          <p><span class="text-xs font-semibold text-ink/60">初飛行</span> {{ day(pilot.first_at) }}</p>
          <p><span class="text-xs font-semibold text-ink/60">最終飛行</span> {{ day(pilot.last_at) }}</p>
        </div>
      </div>

      <div class="flyer p-5">
        <h2 class="mb-3 font-bold">📈 距離の推移</h2>
        <svg :viewBox="`0 0 ${W} ${H}`" class="w-full" role="img" aria-label="飛行距離の推移">
          <line :x1="PAD" :y1="H - PAD" :x2="W - PAD" :y2="H - PAD" stroke="currentColor" stroke-opacity="0.3" />
          <polyline :points="points" fill="none" stroke="#c8102e" stroke-width="2" />
          <circle v-for="d in dots" :key="d.f.id" :cx="d.x" :cy="d.y" r="4" fill="#c8102e">
            <title>{{ day(d.f.created_at) }} {{ formatDistance(d.f.distance_m) }}</title>
          </circle>
        </svg>
        <p v-if="pilot.common_failure" class="mt-3 text-sm font-bold">
          よくある失敗: {{ FAILURE_LABELS[pilot.common_failure] }}（{{ pilot.failure_counts[pilot.common_failure] }}回）
        </p>
      </div>

      <div class="flyer p-5">
        <h2 class="mb-3 font-bold">🗂 履歴</h2>
        <ul class="divide-y divide-ink/20">
          <li v-for="f in newestFirst" :key="f.id">
            <RouterLink :to="`/flights/${f.id}`" class="flex flex-wrap items-baseline gap-x-3 py-2 text-sm hover:bg-paper-dim">
              <span class="font-mono text-ink/60">{{ day(f.created_at) }}</span>
              <span class="min-w-0 flex-1 truncate font-bold">{{ f.design_name }}</span>
              <span class="font-mono tabular-nums">{{ formatDistance(f.distance_m) }}</span>
              <span class="border border-ink px-2 text-xs" :class="f.failure === 'none' ? 'bg-ink text-paper' : 'bg-blood text-paper'">
                {{ FAILURE_LABELS[f.failure] }}
              </span>
            </RouterLink>
          </li>
        </ul>
      </div>
    </section>
  </template>
</template>
