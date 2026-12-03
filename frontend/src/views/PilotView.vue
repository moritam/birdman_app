<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { formatDistance, getPilot } from '../api.js'
import { flattenLineages, trendPoints } from '../pilot.js'
import ModeBadge from '../components/ModeBadge.vue'

const { t } = useI18n({ useScope: 'global' })
const props = defineProps({ name: { type: String, required: true } })

const pilot = ref(null)
const error = ref('')

watch(() => props.name, async (name) => {
  pilot.value = null
  error.value = ''
  try {
    pilot.value = await getPilot(name)
  } catch (e) {
    error.value = e.status === 404 ? t('pilot.notFound') : e.message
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

// 改良の系譜 (v1 → v2 → ...) を表示用の行にしたもの。系譜が無ければ空
const lineageRows = computed(() => flattenLineages(pilot.value?.lineages ?? []))
const SCORE_KEYS = ['wing_area', 'aspect_ratio', 'structure', 'weight_balance', 'stability', 'propulsion']
const scoreLine = (row) => SCORE_KEYS
  .map((key) => `${t(`score.${key}`)} ${row.scores?.[key] ?? 0}`).join(' / ')
const parentDelta = (row) => {
  const d = row.distance_m - row.parent_distance_m
  return `${d >= 0 ? '+' : '-'}${formatDistance(Math.abs(d))}`
}

const day = (iso) => iso.slice(0, 10)

// 「この機体と対決」の行き先。自己ベストの機体を土台に、その機体を相手 (?rival=) に指名する。
// 自己ベスト自身なら、相手は距離が次に大きい機体。比べる相手が居なければ null
function versusTarget(f) {
  if (!pilot.value) return null
  if (pilot.value.best_flight_id !== f.id) return { id: pilot.value.best_flight_id, rival: f.id }
  const other = [...pilot.value.history].sort((a, b) => b.distance_m - a.distance_m).find((x) => x.id !== f.id)
  return other ? { id: f.id, rival: other.id } : null
}
</script>

<template>
  <p v-if="error" class="flyer p-8 text-center text-blood">{{ error }}</p>
  <p v-else-if="!pilot" class="p-8 text-center text-steel">{{ t('common.loading') }}</p>

  <template v-else>
    <p class="kicker text-xs text-blood">Pilot</p>
    <h1 class="page-title mb-4 mt-1 truncate text-3xl">{{ pilot.pilot_name }}</h1>

    <section class="space-y-5">
      <div class="flyer grid gap-4 p-5 text-center sm:grid-cols-3">
        <div>
          <p class="text-xs font-semibold text-ink/60">{{ t('pilot.flights') }}</p>
          <p class="font-rock text-4xl tabular-nums">{{ pilot.total_flights }}</p>
        </div>
        <div>
          <p class="text-xs font-semibold text-ink/60">{{ t('pilot.best') }}</p>
          <p class="font-rock text-4xl tabular-nums text-blood">{{ formatDistance(pilot.best_distance) }}</p>
          <RouterLink :to="`/flights/${pilot.best_flight_id}`" class="text-xs font-bold text-blood underline">{{ t('pilot.viewBest') }}</RouterLink>
        </div>
        <div class="text-sm">
          <p><span class="text-xs font-semibold text-ink/60">{{ t('pilot.firstFlight') }}</span> {{ day(pilot.first_at) }}</p>
          <p><span class="text-xs font-semibold text-ink/60">{{ t('pilot.lastFlight') }}</span> {{ day(pilot.last_at) }}</p>
        </div>
      </div>

      <div class="flyer p-5">
        <h2 class="mb-3 font-bold">{{ t('pilot.trend') }}</h2>
        <svg :viewBox="`0 0 ${W} ${H}`" class="w-full" role="img" :aria-label="t('pilot.trendAria')">
          <line :x1="PAD" :y1="H - PAD" :x2="W - PAD" :y2="H - PAD" stroke="currentColor" stroke-opacity="0.3" />
          <polyline :points="points" fill="none" stroke="#c8102e" stroke-width="2" />
          <circle v-for="d in dots" :key="d.f.id" :cx="d.x" :cy="d.y" r="4" fill="#c8102e">
            <title>{{ day(d.f.created_at) }} {{ formatDistance(d.f.distance_m) }}</title>
          </circle>
        </svg>
        <p v-if="pilot.common_failure" class="mt-3 text-sm font-bold">
          {{ t('pilot.commonFailure', { label: t(`failure.${pilot.common_failure}`), count: pilot.failure_counts[pilot.common_failure] }) }}
        </p>
      </div>

      <div v-if="lineageRows.length" class="flyer p-5">
        <h2 class="mb-3 font-bold">{{ t('pilot.lineages') }}</h2>
        <ul>
          <li v-for="row in lineageRows" :key="row.id"
              class="flex flex-wrap items-baseline gap-x-3 py-2 text-sm"
              :class="{ 'mt-2 border-t-2 border-ink/30': row.depth === 0 && row.lineage > 0 }"
              :style="{ paddingLeft: `${row.depth * 1.5}rem` }">
            <span class="font-rock tracking-wide text-blood">v{{ row.version }}</span>
            <RouterLink :to="`/flights/${row.id}`" class="font-bold text-blood underline">{{ row.design_name }}</RouterLink>
            <span class="font-mono tabular-nums">{{ formatDistance(row.distance_m) }}</span>
            <span v-if="row.parent_distance_m != null" class="text-xs tabular-nums"
                  :class="row.distance_m - row.parent_distance_m > 0 ? 'text-emerald-700' : row.distance_m - row.parent_distance_m < 0 ? 'text-rose-700' : 'text-ink/50'">
              {{ t('pilot.vsParent', { delta: parentDelta(row) }) }}
            </span>
            <span class="w-full text-xs text-ink/60">{{ scoreLine(row) }}</span>
          </li>
        </ul>
      </div>

      <div class="flyer p-5">
        <h2 class="mb-3 font-bold">{{ t('pilot.history') }}</h2>
        <ul class="divide-y divide-ink/20">
          <li v-for="f in newestFirst" :key="f.id" class="flex items-stretch">
            <RouterLink :to="`/flights/${f.id}`" class="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-3 py-2 text-sm hover:bg-paper-dim">
              <span class="font-mono text-ink/60">{{ day(f.created_at) }}</span>
              <span class="min-w-0 flex-1 truncate font-bold">{{ f.design_name }}</span>
              <span class="font-mono tabular-nums">{{ formatDistance(f.distance_m) }}</span>
              <ModeBadge :mode="f.mode ?? 'auto'" />
              <span class="border border-ink px-2 text-xs" :class="f.failure === 'none' ? 'bg-ink text-paper' : 'bg-blood text-paper'">
                {{ t(`failure.${f.failure}`) }}
              </span>
            </RouterLink>
            <RouterLink
              v-if="versusTarget(f)"
              :to="{ name: 'flight', params: { id: versusTarget(f).id }, query: { rival: versusTarget(f).rival } }"
              class="flex shrink-0 items-center px-1.5 text-base hover:bg-paper-dim"
              :title="t('table.challenge', { name: f.design_name })"
              :aria-label="t('table.challenge', { name: f.design_name })"
            >⚔️</RouterLink>
          </li>
        </ul>
      </div>
    </section>
  </template>
</template>
