<script setup>
// 審査が終わった機体を「自分で漕いで」飛ばす画面。JobView から使う。
// 物理は src/pedal.js。シミュレーションは固定刻み (1/60 秒) で進めるので、
// タップログをサーバー (backend/app/pedal.py) で再計算すると同じ距離になる。
// 着水したらタップログと主張距離を送り、記録はサーバーの再計算値で確定する。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { completeFlightJob, formatDistance } from '../api.js'
import { aircraftShape, drawAircraft } from '../aircraftArt.js'
import { createAircraft, createFlight, stepFlight, tapRate } from '../pedal.js'

const props = defineProps({
  jobId: { type: String, required: true },
  pending: { type: Object, required: true }, // { pilot_name, glyph, image_url, evaluation }
})
const emit = defineEmits(['recorded'])
const { t } = useI18n({ useScope: 'global' })

const ev = computed(() => props.pending.evaluation ?? {})
const aircraft = createAircraft(ev.value.scores ?? {})
const shape = aircraftShape(ev.value.scores ?? {})

const STEP = 1 / 60 // サーバーの再計算とそろえた固定刻み

const canvas = ref(null)
const phase = ref('choose') // choose | flying | splash | recording | failed
const distance = ref(0)
const altitude = ref(10)
const speedKmh = ref(0)
const rate = ref(0)
const stamina = ref(1)

let state = createFlight(aircraft)
let tapLog = []
let payload = null // 記録に送った内容 (失敗したときの再試行用)
let raf = null
let lastNow = null
let acc = 0
let propAngle = 0
let maxAltSeen = 12
let tapFlash = 0

const ripples = ref([])
let rippleId = 0

const staminaPct = computed(() => Math.round(stamina.value * 100))
const staminaColor = computed(() => (stamina.value > 0.35 ? '#3d9970' : '#c8102e'))

function startPedal() {
  state = createFlight(aircraft)
  tapLog = []
  propAngle = 0
  maxAltSeen = 12
  acc = 0
  lastNow = null
  distance.value = 0
  altitude.value = state.y
  speedKmh.value = 0
  rate.value = 0
  stamina.value = 1
  phase.value = 'flying'
  raf = requestAnimationFrame(loop)
}

function tap() {
  if (phase.value !== 'flying') return
  tapLog.push(state.t)
  // タップへの反応: ボタンに波紋、機体まわりに速度線、軽い振動
  tapFlash = 1
  const id = ++rippleId
  ripples.value.push(id)
  setTimeout(() => { ripples.value = ripples.value.filter((r) => r !== id) }, 480)
  if (navigator.vibrate) navigator.vibrate(8)
}

function onPedalButton(e) {
  e.preventDefault() // ダブルタップズーム等のブラウザ既定動作を抑止する
  tap()
  e.currentTarget.blur() // スペースキーの連打がボタンの再押下にならないように
}

function onKeydown(e) {
  if (e.code !== 'Space' || e.repeat) return
  if (phase.value === 'flying') {
    e.preventDefault()
    tap()
  }
}

function loop(now) {
  if (phase.value !== 'flying') return
  if (lastNow == null) lastNow = now
  const frameDt = Math.min((now - lastNow) / 1000, 0.1)
  acc += frameDt
  lastNow = now

  while (acc >= STEP && !state.done) {
    const r = tapRate(tapLog, state.t)
    stepFlight(state, STEP, r)
    acc -= STEP
  }
  tapFlash = Math.max(0, tapFlash - frameDt * 3)
  propAngle += state.thrust * frameDt * 1.5
  maxAltSeen = Math.max(maxAltSeen, state.y)

  distance.value = state.x
  altitude.value = state.y
  speedKmh.value = Math.hypot(state.vx, state.vy) * 3.6
  rate.value = tapRate(tapLog, state.t)
  stamina.value = state.stamina
  draw()

  if (state.done) {
    phase.value = 'splash'
    // 水しぶきと記録を少し見せてから、サーバーへ送る
    setTimeout(() => record({ mode: 'pedal', taps: [...tapLog], distance: state.x }), 900)
    return
  }
  raf = requestAnimationFrame(loop)
}

async function record(p) {
  payload = p
  phase.value = 'recording'
  try {
    const flight = await completeFlightJob(props.jobId, p)
    emit('recorded', flight)
  } catch {
    phase.value = 'failed'
  }
}

function retry() {
  if (payload) record(payload)
}

function flyAuto() {
  record({ mode: 'auto' })
}

function draw() {
  const cv = canvas.value
  if (!cv) return
  const ctx = cv.getContext('2d')
  const W = cv.clientWidth
  const H = cv.clientHeight
  const dpr = window.devicePixelRatio || 1
  if (cv.width !== Math.round(W * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr) }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)

  const viewM = 110 // 画面に映す横幅 (m)
  const pxX = W / viewM
  const waterY = H * 0.8
  const pxY = (H * 0.66) / Math.max(16, maxAltSeen * 1.2)
  const camX = state.x - viewM * 0.3
  const toPx = (x, y) => [(x - camX) * pxX, waterY - y * pxY]

  // 空と水
  const sky = ctx.createLinearGradient(0, 0, 0, waterY)
  sky.addColorStop(0, '#a8d4e6')
  sky.addColorStop(1, '#e8f2e9')
  ctx.fillStyle = sky
  ctx.fillRect(0, 0, W, waterY)
  ctx.fillStyle = '#4a7d99'
  ctx.fillRect(0, waterY, W, H - waterY)
  ctx.strokeStyle = 'rgba(255,255,255,0.5)'
  ctx.beginPath()
  ctx.moveTo(0, waterY)
  ctx.lineTo(W, waterY)
  ctx.stroke()

  // 雲 (視差つきで等間隔に配置)
  ctx.fillStyle = 'rgba(255,255,255,0.85)'
  for (let i = Math.floor(camX / 90) - 1; i < camX / 90 + 3; i++) {
    const cx = (i * 90 - camX * 0.85) % (W + 160)
    const wx = ((cx % (W + 160)) + W + 160) % (W + 160) - 80
    const wy = 24 + ((i * 53) % 50)
    ctx.beginPath()
    ctx.ellipse(wx, wy, 30, 10, 0, 0, Math.PI * 2)
    ctx.ellipse(wx + 22, wy + 3, 20, 8, 0, 0, Math.PI * 2)
    ctx.fill()
  }

  // プラットフォーム (x が -14〜0 の範囲)
  const [pfX, pfTop] = toPx(0, 10)
  const [, pfBase] = toPx(0, 0)
  ctx.fillStyle = '#0d0d0d'
  ctx.fillRect(pfX - 14 * pxX, pfTop, 14 * pxX, pfBase - pfTop)
  ctx.fillStyle = '#c8102e'
  ctx.fillRect(pfX - 14 * pxX, pfTop, 14 * pxX, 4)

  // 距離ブイ (50m ごと、100m ごとにラベル)
  ctx.textAlign = 'center'
  for (let m = 50; m < camX + viewM + 50; m += 50) {
    if (m < camX - 50) continue
    const [bx] = toPx(m, 0)
    ctx.fillStyle = '#ede6d6'
    ctx.fillRect(bx - 1, waterY + 4, 2, 8)
    if (m % 100 === 0) {
      ctx.fillStyle = '#ede6d6'
      ctx.font = '11px sans-serif'
      ctx.fillText(`${m}m`, bx, waterY + 26)
    }
  }

  // 機体 (スコアで姿が変わるプロペラ機のイラスト)
  const [px, py] = toPx(state.x, state.y)
  const ang = Math.max(-0.5, Math.min(0.5, Math.atan2(-state.vy, state.vx)))
  ctx.save()
  ctx.translate(px, py)
  ctx.rotate(ang)
  drawAircraft(ctx, {
    size: 92, shape, propAngle,
    spin: Math.min(1, state.thrust / 50),
    broken: 0,
  })
  ctx.restore()

  // タップへの反応: 機体後方の速度線 (タップ直後ほど強い)
  if (!state.done && tapFlash > 0.02) {
    const lines = 5
    ctx.lineWidth = 2
    for (let i = 0; i < lines; i++) {
      const ly = py - 12 + i * 6 + Math.sin(state.t * 9 + i * 1.7) * 1.5
      const len = 14 + 46 * tapFlash + state.thrust * 18
      const lx = px - 24 - (i % 3) * 9
      ctx.strokeStyle = `rgba(255,255,255,${0.25 + 0.5 * tapFlash})`
      ctx.beginPath()
      ctx.moveTo(lx, ly)
      ctx.lineTo(lx - len, ly)
      ctx.stroke()
    }
    ctx.lineWidth = 1
  }

  // 着水の水しぶき
  if (state.done) {
    ctx.strokeStyle = 'rgba(255,255,255,0.9)'
    ctx.lineWidth = 2
    for (const [dx, h] of [[-10, 10], [-4, 16], [3, 13], [9, 8]]) {
      ctx.beginPath()
      ctx.moveTo(px + dx, waterY)
      ctx.quadraticCurveTo(px + dx + 2, waterY - h, px + dx + 5, waterY - 2)
      ctx.stroke()
    }
    ctx.lineWidth = 1
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  draw()
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  if (raf) cancelAnimationFrame(raf)
})
</script>

<template>
  <div class="mx-auto max-w-3xl touch-manipulation">
    <div class="flyer p-6">
      <p class="kicker text-sm text-blood">{{ t('fly.readyTitle') }}</p>
      <h1 class="mt-1 font-display text-2xl">{{ ev.design_name }}</h1>
      <p class="mt-2 text-sm leading-relaxed">{{ t('fly.readyLead', { name: ev.design_name }) }}</p>

      <div class="mt-3 flex items-start gap-3">
        <figure class="w-28 shrink-0">
          <img :src="pending.image_url" :alt="t('fly.designLabel')" class="w-full border-2 border-ink bg-paper object-contain" />
          <figcaption class="mt-1 text-center text-xs text-steel">{{ t('fly.designLabel') }}</figcaption>
        </figure>
        <p class="text-sm">
          <span class="border border-ink px-2 py-0.5 text-xs">{{ t(`type.${ev.aircraft_type}`) }}</span>
        </p>
      </div>

      <canvas ref="canvas" class="mt-4 h-[320px] w-full border-2 border-ink bg-[#a8d4e6]"></canvas>

      <!-- HUD -->
      <div class="mt-4 grid grid-cols-4 gap-3 text-center">
        <div>
          <p class="text-xs text-steel">{{ t('fly.hudDistance') }}</p>
          <p class="font-rock text-xl">{{ formatDistance(distance) }}</p>
        </div>
        <div>
          <p class="text-xs text-steel">{{ t('fly.hudAltitude') }}</p>
          <p class="font-rock text-xl">{{ altitude.toFixed(1) }} m</p>
        </div>
        <div>
          <p class="text-xs text-steel">{{ t('fly.hudSpeed') }}</p>
          <p class="font-rock text-xl">{{ speedKmh.toFixed(0) }} km/h</p>
        </div>
        <div>
          <p class="text-xs text-steel">{{ t('fly.hudRate') }}</p>
          <p class="font-rock text-xl">{{ rate.toFixed(1) }} <span class="text-xs">{{ t('fly.rateUnit') }}</span></p>
        </div>
      </div>
      <div class="mt-3">
        <div class="flex justify-between text-xs text-steel">
          <span>{{ t('fly.stamina') }}</span><span>{{ staminaPct }}%</span>
        </div>
        <div class="h-4 border-2 border-ink bg-paper-dim">
          <div class="h-full transition-[width] duration-100" :style="{ width: `${staminaPct}%`, background: staminaColor }"></div>
        </div>
      </div>

      <!-- 操作 -->
      <div v-if="phase === 'choose'" class="mt-5 flex flex-col items-center gap-3">
        <button type="button" class="btn-blood px-8 py-4 text-lg" @click="startPedal">
          {{ t('fly.pedalStart') }}
        </button>
        <button type="button" class="border-2 border-ink px-5 py-2 font-bold hover:bg-ink hover:text-paper" @click="flyAuto">
          {{ t('fly.autoButton') }}
        </button>
        <p class="text-xs text-steel">{{ t('fly.autoNote') }}</p>
      </div>
      <div v-else class="mt-5 flex flex-wrap items-center justify-center gap-4">
        <span class="relative inline-flex">
          <span
            v-for="id in ripples"
            :key="id"
            class="pedal-ripple pointer-events-none absolute inset-0 rounded-full border-4 border-blood"
          ></span>
          <button
            type="button"
            class="btn-blood h-28 w-28 rounded-full text-xl select-none touch-manipulation transition-transform active:scale-90"
            :disabled="phase !== 'flying'"
            :class="{ 'opacity-40': phase !== 'flying' }"
            @pointerdown="onPedalButton"
          >
            {{ t('fly.pedalButton') }}
          </button>
        </span>
        <p class="w-full text-center text-xs text-steel">{{ t('fly.pedalHint') }}</p>
      </div>

      <!-- 状態 -->
      <div v-if="phase === 'splash' || phase === 'recording'" class="mt-5 border-2 border-ink bg-paper-dim p-4 text-center">
        <p class="font-display text-lg">{{ t('fly.splashed', { distance: formatDistance(distance) }) }}</p>
        <p v-if="phase === 'recording'" class="mt-1 text-sm text-steel">{{ t('fly.recording') }}</p>
      </div>
      <div v-if="phase === 'failed'" class="mt-5 border-2 border-blood bg-paper-dim p-4 text-center">
        <p class="text-sm text-blood" role="alert">{{ t('fly.recordFailed') }}</p>
        <button type="button" class="btn-blood mt-3 px-5 py-2" @click="retry">{{ t('fly.retry') }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.pedal-ripple {
  animation: pedal-ripple 0.45s ease-out forwards;
}
@keyframes pedal-ripple {
  from {
    transform: scale(1);
    opacity: 0.55;
  }
  to {
    transform: scale(1.8);
    opacity: 0;
  }
}
</style>
