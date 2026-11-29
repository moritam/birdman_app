<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getFlight, formatDistance, FAILURE_LABELS, TYPE_LABELS } from '../api.js'

const props = defineProps({ id: { type: String, required: true } })

const flight = ref(null)
const loading = ref(true)
const error = ref('')
const progress = ref(0) // 0〜1 のアニメーション進行度
let rafId = 0

// ---- シーンの座標系 (SVG viewBox 800×300) ----
const W = 800
const WATER_Y = 240
const PLATFORM_X = 70
const SCENE_RIGHT = 760
const HEIGHT_PX = 150 // 高度 10m の高さ
const PLATFORM_M = 10

const worldWidth = computed(() => Math.max((flight.value?.distance_m ?? 0) * 1.08, 30))
const sx = (x) => PLATFORM_X + (x / worldWidth.value) * (SCENE_RIGHT - PLATFORM_X)
const sy = (y) => WATER_Y - (y / PLATFORM_M) * HEIGHT_PX

const path = computed(() => flight.value?.path ?? [])

// 進行度 t における経路上の位置 (点列を線形補間)
function pointAt(t) {
  const pts = path.value
  if (pts.length === 0) return { x: 0, y: PLATFORM_M }
  const f = Math.min(Math.max(t, 0), 1) * (pts.length - 1)
  const i = Math.min(Math.floor(f), pts.length - 2)
  const r = f - i
  const a = pts[i], b = pts[i + 1] ?? pts[i]
  return { x: a.x + (b.x - a.x) * r, y: a.y + (b.y - a.y) * r }
}

const current = computed(() => pointAt(progress.value))
const landed = computed(() => progress.value >= 1)
const brokeUp = computed(() => flight.value?.failure === 'breakup' && progress.value >= 0.3)

const plane = computed(() => {
  const p = current.value
  const ahead = pointAt(Math.min(progress.value + 0.01, 1))
  const behind = pointAt(Math.max(progress.value - 0.01, 0))
  let angle = (Math.atan2(sy(ahead.y) - sy(behind.y), sx(ahead.x) - sx(behind.x)) * 180) / Math.PI
  if (!Number.isFinite(angle)) angle = 0
  if (flight.value?.failure === 'spiral') angle += Math.sin(progress.value * Math.PI * 14) * 35
  return { x: sx(p.x), y: sy(p.y), angle }
})

const trail = computed(() => {
  const pts = path.value
  const n = Math.floor(progress.value * (pts.length - 1))
  const visible = pts.slice(0, n + 1).map((p) => `${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`)
  visible.push(`${plane.value.x.toFixed(1)},${plane.value.y.toFixed(1)}`)
  return visible.join(' ')
})

// 水面の目盛り (1, 2, 5 × 10^n の切りの良い間隔)
const ticks = computed(() => {
  const raw = worldWidth.value / 5
  const pow = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].map((m) => m * pow).find((s) => s >= raw)
  const result = []
  for (let x = step; x < worldWidth.value; x += step) result.push(x)
  return result
})

const shownDistance = computed(() => formatDistance(current.value.x))

// ---- アニメーション ----
function prefersReducedMotion() {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}

function play() {
  cancelAnimationFrame(rafId)
  if (prefersReducedMotion()) {
    progress.value = 1
    return
  }
  const d = flight.value.distance_m
  const duration = 2500 + Math.min(Math.log10(d + 1), 4.6) * 900
  const start = performance.now()
  progress.value = 0
  const step = (now) => {
    progress.value = Math.min((now - start) / duration, 1)
    if (progress.value < 1) rafId = requestAnimationFrame(step)
  }
  rafId = requestAnimationFrame(step)
}

async function load(id) {
  cancelAnimationFrame(rafId)
  loading.value = true
  error.value = ''
  flight.value = null
  try {
    flight.value = await getFlight(id)
    loading.value = false
    play()
  } catch (e) {
    error.value = e.status === 404 ? 'この記録は見つかりませんでした。' : e.message
    loading.value = false
  }
}

watch(() => props.id, load, { immediate: true })
onBeforeUnmount(() => cancelAnimationFrame(rafId))

// ---- 審査結果 ----
const SCORE_LABELS = {
  wing_area: '翼面積',
  aspect_ratio: 'アスペクト比',
  structure: '構造',
  weight_balance: '重心バランス',
  stability: '安定性',
  propulsion: '推進機構',
}

const scores = computed(() => {
  const s = flight.value?.evaluation?.scores ?? {}
  return Object.entries(SCORE_LABELS).map(([key, label]) => ({
    key, label, value: Math.max(0, Math.min(10, Number(s[key]) || 0)),
  }))
})

const windLabel = computed(() => {
  const w = flight.value?.wind_ms ?? 0
  if (w === 0) return '無風'
  return `${w > 0 ? '追い風' : '向かい風'} ${Math.abs(w).toFixed(1)} m/s`
})
</script>

<template>
  <p v-if="loading" class="py-16 text-center text-slate-500">読み込み中…</p>

  <div v-else-if="error" class="py-16 text-center">
    <p class="text-red-600">{{ error }}</p>
    <RouterLink to="/" class="mt-4 inline-block text-lake-600 hover:underline">トップへ戻る</RouterLink>
  </div>

  <template v-else-if="flight">
    <div class="mb-3 flex flex-wrap items-baseline justify-between gap-2">
      <h1 class="text-2xl font-bold">
        {{ flight.design_name }}
        <span class="ml-1 align-middle text-sm font-normal text-slate-500">{{ TYPE_LABELS[flight.aircraft_type] }}</span>
      </h1>
      <p class="text-sm text-slate-600">パイロット: {{ flight.pilot_name }}</p>
    </div>

    <!-- 飛行シーン -->
    <section class="relative overflow-hidden rounded-2xl shadow-sm">
      <svg :viewBox="`0 0 ${W} 300`" class="block w-full" role="img"
           :aria-label="`${flight.design_name} の飛行。記録 ${formatDistance(flight.distance_m)}`">
        <defs>
          <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color="#7dd3fc" />
            <stop offset="1" stop-color="#e0f2fe" />
          </linearGradient>
          <linearGradient id="lake" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color="#0284c7" />
            <stop offset="1" stop-color="#0c3a5a" />
          </linearGradient>
        </defs>
        <rect width="800" height="300" fill="url(#sky)" />
        <!-- 遠くの山 -->
        <path d="M0 240 L90 200 L170 225 L260 185 L360 228 L470 195 L560 230 L650 205 L800 235 L800 240 Z"
              fill="#94a3b8" opacity="0.45" />
        <rect :y="WATER_Y" width="800" :height="300 - WATER_Y" fill="url(#lake)" />

        <!-- 距離の目盛り -->
        <g font-size="11" fill="#e0f2fe" text-anchor="middle">
          <g v-for="t in ticks" :key="t">
            <line :x1="sx(t)" :x2="sx(t)" :y1="WATER_Y" :y2="WATER_Y + 6" stroke="#e0f2fe" />
            <text :x="sx(t)" :y="WATER_Y + 20">{{ formatDistance(t).replace('.00', '') }}</text>
          </g>
        </g>

        <!-- プラットフォーム -->
        <g>
          <rect :x="PLATFORM_X - 46" :y="sy(PLATFORM_M)" width="46" height="6" fill="#f8fafc" />
          <line :x1="PLATFORM_X - 40" :x2="PLATFORM_X - 40" :y1="sy(PLATFORM_M)" :y2="WATER_Y" stroke="#cbd5e1" stroke-width="4" />
          <line :x1="PLATFORM_X - 8" :x2="PLATFORM_X - 8" :y1="sy(PLATFORM_M)" :y2="WATER_Y" stroke="#cbd5e1" stroke-width="4" />
          <line :x1="PLATFORM_X - 40" :x2="PLATFORM_X - 8" :y1="sy(PLATFORM_M) + 20" :y2="WATER_Y" stroke="#cbd5e1" stroke-width="2" />
          <line :x1="PLATFORM_X - 8" :x2="PLATFORM_X - 40" :y1="sy(PLATFORM_M) + 20" :y2="WATER_Y" stroke="#cbd5e1" stroke-width="2" />
        </g>

        <!-- 軌跡 -->
        <polyline :points="trail" fill="none" stroke="#f59e0b" stroke-width="2" stroke-dasharray="5 4" />

        <!-- 機体 (分解後は破片) -->
        <g v-if="!landed" :transform="`translate(${plane.x} ${plane.y}) rotate(${plane.angle})`">
          <template v-if="!brokeUp">
            <line x1="-18" y1="0" x2="14" y2="0" stroke="#1e293b" stroke-width="3" stroke-linecap="round" />
            <ellipse cx="0" cy="-2" rx="16" ry="3" fill="#f8fafc" stroke="#1e293b" stroke-width="1.5" />
            <path d="M-18 0 L-22 -9 L-14 -1 Z" fill="#f59e0b" stroke="#1e293b" stroke-width="1" />
            <circle cx="3" cy="2.5" r="3" fill="#ef4444" />
            <line v-if="flight.aircraft_type === 'human_powered_prop'" x1="15" y1="-7" x2="15" y2="7"
                  stroke="#475569" stroke-width="2" />
          </template>
          <g v-else>
            <line x1="-14" y1="-6" x2="-2" y2="-2" stroke="#1e293b" stroke-width="3" />
            <line x1="4" y1="4" x2="14" y2="8" stroke="#1e293b" stroke-width="3" />
            <ellipse cx="2" cy="-6" rx="7" ry="2" fill="#f8fafc" stroke="#1e293b" transform="rotate(30)" />
          </g>
        </g>
        <text v-if="flight.failure === 'breakup' && progress >= 0.3 && progress < 0.42"
              :x="sx(pointAt(0.3).x)" :y="sy(pointAt(0.3).y) - 8" font-size="26" text-anchor="middle">💥</text>

        <!-- 着水 -->
        <g v-if="landed">
          <text :x="sx(flight.distance_m)" :y="WATER_Y + 6" font-size="28" text-anchor="middle">💦</text>
          <line :x1="sx(flight.distance_m)" :x2="sx(flight.distance_m)" :y1="WATER_Y - 40" :y2="WATER_Y"
                stroke="#f59e0b" stroke-width="2" />
        </g>
      </svg>

      <!-- 距離カウンター -->
      <div class="absolute left-3 top-3 rounded-lg bg-white/85 px-3 py-1.5 shadow-sm backdrop-blur">
        <p class="text-[10px] font-semibold tracking-widest text-slate-500">DISTANCE</p>
        <p class="font-mono text-xl font-black tabular-nums text-lake-900 sm:text-2xl">{{ shownDistance }}</p>
      </div>
      <div class="absolute right-3 top-3 rounded-lg bg-white/85 px-2 py-1 text-xs text-slate-700 shadow-sm">
        🌬️ {{ windLabel }}
      </div>
    </section>

    <!-- 結果 -->
    <section class="mt-4 grid gap-4 sm:grid-cols-3"
             :class="landed ? 'opacity-100' : 'opacity-0'" style="transition: opacity .5s">
      <div class="rounded-2xl bg-white p-4 text-center shadow-sm sm:col-span-1">
        <p class="text-xs font-semibold tracking-widest text-slate-500">記録</p>
        <p class="mt-1 font-mono text-3xl font-black tabular-nums text-lake-700">{{ formatDistance(flight.distance_m) }}</p>
        <p class="mt-1 text-sm"
           :class="flight.failure === 'none' ? 'text-emerald-600' : 'text-amber-600'">
          {{ FAILURE_LABELS[flight.failure] }}
        </p>
        <p class="mt-3 text-sm text-slate-600">
          <span class="text-2xl font-black text-slate-800">{{ flight.rank }}</span> 位 / {{ flight.total }} 機中
        </p>
        <img :src="flight.image_url" alt="投稿された設計図"
             class="mt-3 aspect-[4/3] w-full rounded-lg border border-slate-200 bg-white object-contain" />
      </div>

      <div class="rounded-2xl bg-white p-4 shadow-sm sm:col-span-2">
        <h2 class="font-bold">🧐 審査員の講評</h2>
        <p v-if="flight.evaluation.is_aircraft_design === false"
           class="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          飛行機の設計図ではないと判定されたため、ほとんど飛べませんでした。
        </p>
        <p class="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">{{ flight.evaluation.judge_comment }}</p>

        <dl class="mt-4 space-y-1.5">
          <div v-for="s in scores" :key="s.key" class="flex items-center gap-3 text-sm">
            <dt class="w-24 shrink-0 text-slate-600">{{ s.label }}</dt>
            <dd class="flex flex-1 items-center gap-2">
              <span class="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                <span class="block h-full rounded-full bg-lake-500" :style="{ width: `${s.value * 10}%` }"></span>
              </span>
              <span class="w-10 text-right font-mono tabular-nums">{{ s.value }}/10</span>
            </dd>
          </div>
        </dl>

        <div class="mt-4 grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <h3 class="font-semibold text-emerald-700">👍 良い点</h3>
            <ul class="mt-1 list-disc space-y-0.5 pl-5 text-slate-700">
              <li v-for="(t, i) in flight.evaluation.strengths" :key="i">{{ t }}</li>
            </ul>
          </div>
          <div>
            <h3 class="font-semibold text-amber-700">🔧 改善点</h3>
            <ul class="mt-1 list-disc space-y-0.5 pl-5 text-slate-700">
              <li v-for="(t, i) in flight.evaluation.weaknesses" :key="i">{{ t }}</li>
            </ul>
          </div>
        </div>
      </div>
    </section>

    <div class="mt-5 flex flex-wrap justify-center gap-3">
      <button type="button" class="rounded-xl border border-lake-600 px-4 py-2 font-bold text-lake-700 hover:bg-lake-100"
              @click="play">🔁 もう一度見る</button>
      <RouterLink to="/" class="rounded-xl bg-sun px-4 py-2 font-bold text-white shadow hover:brightness-105">
        ✏️ 設計を改良して再挑戦
      </RouterLink>
      <RouterLink to="/ranking" class="rounded-xl px-4 py-2 font-bold text-lake-700 hover:bg-lake-100">
        🏆 ランキング
      </RouterLink>
    </div>
  </template>
</template>
