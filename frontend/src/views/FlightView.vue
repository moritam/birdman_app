<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { FAILURE_LABELS, TYPE_LABELS, formatDistance, getFlight } from '../api.js'
import FlightCanvas from '../components/FlightCanvas.vue'
import ShareButtons from '../components/ShareButtons.vue'

const props = defineProps({ id: { type: String, required: true } })

const flight = ref(null)
const error = ref('')
const landed = ref(false)
const replayKey = ref(0)

const SCORE_LABELS = {
  wing_area: '翼面積',
  aspect_ratio: 'アスペクト比',
  structure: '構造',
  weight_balance: '重心',
  stability: '安定性',
  propulsion: '推進力',
}

const ev = computed(() => flight.value?.evaluation ?? {})
const rankMessage = computed(() => {
  const r = flight.value?.rank
  if (r === 1) return '🎉 新記録！ 堂々の 1 位！'
  if (r <= 3) return `🏅 表彰台！ ${r} 位`
  if (r <= 10) return `👏 トップ 10 入り！ ${r} 位`
  return `${r} 位`
})

watch(() => props.id, async (id) => {
  flight.value = null
  error.value = ''
  landed.value = false
  try {
    flight.value = await getFlight(id)
    document.title = `${flight.value.design_name} が ${formatDistance(flight.value.distance_m)} 飛行！ | 鳥人間グランプリ`
  } catch (e) {
    error.value = e.message
  }
}, { immediate: true })

function replay() {
  landed.value = false
  replayKey.value++
}
</script>

<template>
  <p v-if="error" class="rounded-xl bg-white p-8 text-center text-red-600 shadow-sm">{{ error }}</p>
  <p v-else-if="!flight" class="p-8 text-center text-slate-500">読み込み中…</p>

  <template v-else>
    <div class="mb-3 flex items-baseline justify-between gap-2">
      <h1 class="truncate text-xl font-bold">{{ flight.design_name }}</h1>
      <span class="shrink-0 text-sm text-slate-500">パイロット: {{ flight.pilot_name }}</span>
    </div>

    <FlightCanvas
      :key="replayKey"
      :path="flight.path"
      :distance="flight.distance_m"
      :failure="flight.failure"
      :wind-ms="flight.wind_ms"
      :image-url="flight.image_url"
      @finished="landed = true"
    />

    <Transition enter-from-class="opacity-0 translate-y-4" enter-active-class="transition duration-500">
      <section v-if="landed" class="mt-5 space-y-5">
        <div class="rounded-2xl bg-white p-6 text-center shadow-sm">
          <p class="text-sm font-semibold text-slate-500">記録</p>
          <p class="font-mono text-5xl font-black tabular-nums text-lake-700">{{ formatDistance(flight.distance_m) }}</p>
          <p class="mt-2 text-lg font-bold">{{ rankMessage }}<span class="text-sm font-normal text-slate-500">（全 {{ flight.total }} 機中）</span></p>
          <div class="mt-3 flex flex-wrap justify-center gap-2 text-xs">
            <span class="rounded-full bg-lake-100 px-3 py-1">{{ TYPE_LABELS[flight.aircraft_type] }}</span>
            <span class="rounded-full px-3 py-1" :class="flight.failure === 'none' ? 'bg-emerald-100' : 'bg-rose-100'">
              {{ FAILURE_LABELS[flight.failure] }}
            </span>
            <span class="rounded-full bg-slate-100 px-3 py-1">
              {{ flight.wind_ms >= 0 ? '追い風' : '向かい風' }} {{ Math.abs(flight.wind_ms).toFixed(1) }} m/s
            </span>
          </div>
        </div>

        <ShareButtons :flight="flight" />

        <div class="grid gap-5 sm:grid-cols-2">
          <div class="rounded-2xl bg-white p-5 shadow-sm">
            <h2 class="mb-3 font-bold">📝 審査員の講評</h2>
            <p class="whitespace-pre-wrap text-sm leading-relaxed">{{ ev.judge_comment }}</p>
            <div v-if="ev.strengths?.length" class="mt-4">
              <h3 class="text-xs font-semibold text-emerald-700">良い点</h3>
              <ul class="mt-1 list-inside list-disc text-sm">
                <li v-for="s in ev.strengths" :key="s">{{ s }}</li>
              </ul>
            </div>
            <div v-if="ev.weaknesses?.length" class="mt-3">
              <h3 class="text-xs font-semibold text-rose-700">改善点</h3>
              <ul class="mt-1 list-inside list-disc text-sm">
                <li v-for="s in ev.weaknesses" :key="s">{{ s }}</li>
              </ul>
            </div>
          </div>

          <div class="rounded-2xl bg-white p-5 shadow-sm">
            <h2 class="mb-3 font-bold">📊 採点</h2>
            <dl class="space-y-2">
              <div v-for="(label, key) in SCORE_LABELS" :key="key" class="flex items-center gap-2 text-sm">
                <dt class="w-24 shrink-0 text-slate-600">{{ label }}</dt>
                <dd class="h-3 flex-1 overflow-hidden rounded-full bg-slate-100">
                  <div class="h-full rounded-full bg-lake-500" :style="{ width: `${(ev.scores?.[key] ?? 0) * 10}%` }"></div>
                </dd>
                <span class="w-6 text-right font-mono tabular-nums">{{ ev.scores?.[key] ?? 0 }}</span>
              </div>
            </dl>
            <img :src="flight.image_url" alt="投稿された設計図" class="mt-4 max-h-56 w-full rounded-lg border border-slate-200 bg-white object-contain" />
          </div>
        </div>

        <div class="flex flex-wrap justify-center gap-3">
          <button type="button" @click="replay" class="rounded-xl border border-lake-600 px-4 py-2 font-bold text-lake-700 hover:bg-lake-50">
            🔁 もう一度見る
          </button>
          <RouterLink to="/design" class="rounded-xl bg-sun px-4 py-2 font-bold text-white hover:brightness-105">📐 設計を改良する</RouterLink>
          <RouterLink to="/" class="rounded-xl border border-lake-600 px-4 py-2 font-bold text-lake-700 hover:bg-lake-50">✈️ 別の機体で挑戦</RouterLink>
          <RouterLink to="/ranking" class="rounded-xl bg-lake-700 px-4 py-2 font-bold text-white hover:brightness-110">🏆 ランキング</RouterLink>
        </div>
      </section>
    </Transition>
  </template>
</template>
