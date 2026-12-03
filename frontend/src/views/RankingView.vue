<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { getHallOfFame, getRanking } from '../api.js'
import RankingTable from '../components/RankingTable.vue'

const { t } = useI18n({ useScope: 'global' })
const route = useRoute()
const router = useRouter()

const PERIODS = [
  { value: 'all', en: 'All Time' },
  { value: 'season', en: 'Season' },
  { value: 'month', en: 'Month' },
  { value: 'week', en: 'Week' },
]
const TYPES = [
  { value: 'all' },
  { value: 'glider' },
  { value: 'human_powered_prop' },
]
const MODES = [
  { value: 'all' },
  { value: 'pedal' },
  { value: 'auto' },
]

const myName = (() => {
  try { return localStorage.getItem('birdman.pilotName') ?? '' } catch { return '' }
})()

// 絞り込みは URL に持たせる (そのままリンクで共有でき、戻るボタンでも戻れる)
const pick = (value, list) => (list.some((o) => o.value === value) ? value : 'all')
const period = computed(() => pick(route.query.period, PERIODS))
const type = computed(() => pick(route.query.type, TYPES))
const mode = computed(() => pick(route.query.mode, MODES))
const mine = computed(() => route.query.mine === '1' && !!myName)
const glyphOnly = computed(() => route.query.glyph === '1')

function setFilter(key, value) {
  const query = { ...route.query, [key]: value }
  if (value === 'all' || value === undefined) delete query[key]
  router.replace({ query })
}

const flights = ref([])
const loading = ref(true)
const error = ref('')

watch([period, type, mode, mine, glyphOnly], async () => {
  loading.value = true
  error.value = ''
  try {
    flights.value = await getRanking(100, {
      period: period.value, type: type.value, mode: mode.value, pilot: mine.value ? myName : '', glyph: glyphOnly.value,
    })
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}, { immediate: true })

// 殿堂入り (読み込みに失敗しても、ランキングの表示は妨げない)
const hallOfFame = ref([])
getHallOfFame().then((list) => { hallOfFame.value = list }).catch(() => {})
const seasonLabel = (season) => {
  const [year, month] = season.split('-')
  const monthName = new Intl.DateTimeFormat('en', { month: 'long' }).format(new Date(Number(year), Number(month) - 1, 1))
  return t('ranking.season', { year, month: Number(month), monthName })
}

const emptyMessage = computed(() => {
  if (mine.value) return t('ranking.emptyMine', { name: myName })
  if (period.value !== 'all' || type.value !== 'all' || mode.value !== 'all' || glyphOnly.value) return t('ranking.emptyFiltered')
  return undefined
})
</script>

<template>
  <p class="kicker text-xs text-blood">Distance Chart</p>
  <h1 class="page-title mb-4 mt-1 text-3xl">{{ t('ranking.title') }}</h1>

  <div class="mb-4 space-y-3">
    <div class="flex flex-wrap gap-2" role="group" :aria-label="t('ranking.periodLabel')">
      <button v-for="p in PERIODS" :key="p.value" type="button" :aria-pressed="period === p.value"
              class="flex flex-col items-center border-2 px-4 py-1.5 leading-none transition"
              :class="period === p.value ? 'border-blood bg-blood text-paper' : 'border-paper/40 text-paper/70 hover:border-paper hover:text-paper'"
              @click="setFilter('period', p.value)">
        <span class="kicker text-sm">{{ p.en }}</span>
        <span class="mt-1 text-[11px]">{{ t(`ranking.period.${p.value}`) }}</span>
      </button>
    </div>
    <div class="flex flex-wrap items-center gap-2 text-sm">
      <button v-for="ty in TYPES" :key="ty.value" type="button" :aria-pressed="type === ty.value"
              class="border px-3 py-1.5 transition"
              :class="type === ty.value ? 'border-paper bg-paper font-bold text-ink' : 'border-paper/40 text-paper/70 hover:border-paper hover:text-paper'"
              @click="setFilter('type', ty.value)">{{ t(`ranking.typeFilter.${ty.value}`) }}</button>
      <button type="button" :aria-pressed="glyphOnly"
              class="border px-3 py-1.5 transition"
              :class="glyphOnly ? 'border-blood bg-blood font-bold text-paper' : 'border-paper/40 text-paper/70 hover:border-paper hover:text-paper'"
              @click="setFilter('glyph', glyphOnly ? undefined : '1')">{{ t('ranking.glyphOnly') }}</button>
    </div>
    <div class="flex flex-wrap items-center gap-2 text-sm" role="group" :aria-label="t('ranking.modeLabel')">
      <button v-for="m in MODES" :key="m.value" type="button" :aria-pressed="mode === m.value"
              class="border px-3 py-1.5 transition"
              :class="mode === m.value ? 'border-paper bg-paper font-bold text-ink' : 'border-paper/40 text-paper/70 hover:border-paper hover:text-paper'"
              @click="setFilter('mode', m.value)">{{ m.value === 'all' ? t('ranking.modeFilter.all') : t(`mode.${m.value}`) }}</button>
      <label v-if="myName" class="ml-auto flex cursor-pointer items-center gap-2 py-1.5 text-paper/80">
        <input type="checkbox" class="h-5 w-5 accent-blood" :checked="mine"
               @change="setFilter('mine', $event.target.checked ? '1' : undefined)" />
        {{ t('ranking.mineOnly', { name: myName }) }}
      </label>
    </div>
  </div>

  <section class="flyer p-3">
    <p v-if="loading && !flights.length" class="py-8 text-center text-ink/60">{{ t('common.loading') }}</p>
    <p v-else-if="error" class="py-8 text-center text-blood">{{ error }}</p>
    <RankingTable v-else :flights="flights" :empty-message="emptyMessage" :class="{ 'opacity-50': loading }" />
  </section>
  <section v-if="hallOfFame.length" class="mt-8">
    <p class="kicker text-xs text-blood">Hall of Fame</p>
    <h2 class="page-title mb-3 mt-1 text-2xl">{{ t('ranking.hallOfFame') }}</h2>
    <div v-for="s in hallOfFame" :key="s.season" class="flyer mb-4 p-3">
      <h3 class="mb-1 font-bold text-ink">{{ seasonLabel(s.season) }}</h3>
      <RankingTable :flights="s.entries" />
    </div>
  </section>
  <p class="mt-4 text-xs text-steel">
    {{ t('ranking.footnote') }}
    <template v-if="mine">{{ t('ranking.footnoteMine') }}</template>
  </p>
</template>
