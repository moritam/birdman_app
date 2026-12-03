<script setup>
// 連打プロトタイプ (検証用画面)。通常のナビゲーションには載せず、/proto/pedal の直接 URL でのみ開く。
// 物理計算は src/pedal.js。文言はプロトタイプ用にこの画面へ直書きしている (i18n カタログには入れない)。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { formatDistance } from '../api.js'
import {
  SAMPLE_AIRCRAFT, autoRateAt, createAircraft, createFlight, simulateFlight, stepFlight, tapRate,
} from '../pedal.js'

const aircraft = createAircraft(SAMPLE_AIRCRAFT.scores)
// おまかせ (自動) の記録は最初に一度だけ計算しておく
const autoResult = simulateFlight(aircraft, autoRateAt)

const canvas = ref(null)
const phase = ref('ready') // ready | flying | finished
const distance = ref(0)
const altitude = ref(10)
const speedKmh = ref(0)
const rate = ref(0)
const stamina = ref(1)

let state = createFlight(aircraft)
let taps = []
let raf = null
let lastNow = null
let propAngle = 0
let maxAltSeen = 12
let tapFlash = 0

const ripples = ref([])
let rippleId = 0

const staminaPct = computed(() => Math.round(stamina.value * 100))
const staminaColor = computed(() => (stamina.value > 0.35 ? '#3d9970' : '#c8102e'))
const diff = computed(() => distance.value - autoResult.distance)
const resultText = computed(() => (diff.value >= 0
  ? `おまかせより ${formatDistance(diff.value)} 先へ飛んだ！ ペース配分が効いています`
  : `おまかせまであと ${formatDistance(-diff.value)}。序盤から全力で漕ぎ続けるとスタミナが尽きて失速します`))

function reset() {
  state = createFlight(aircraft)
  taps = []
  propAngle = 0
  maxAltSeen = 12
  distance.value = 0
  altitude.value = state.y
  speedKmh.value = 0
  rate.value = 0
  stamina.value = 1
}

function start() {
  reset()
  phase.value = 'flying'
  lastNow = null
  raf = requestAnimationFrame(loop)
}

function tap() {
  if (phase.value !== 'flying') return
  taps.push(state.t)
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
  const dt = Math.min((now - lastNow) / 1000, 0.05)
  lastNow = now

  const r = tapRate(taps, state.t)
  tapFlash = Math.max(0, tapFlash - dt * 3)
  stepFlight(state, dt, r)
  taps = taps.filter((t) => t > state.t - 2)
  propAngle += state.thrust * dt * 1.5
  maxAltSeen = Math.max(maxAltSeen, state.y)

  distance.value = state.x
  altitude.value = state.y
  speedKmh.value = Math.hypot(state.vx, state.vy) * 3.6
  rate.value = r
  stamina.value = state.stamina
  draw()

  if (state.done) {
    phase.value = 'finished'
    return
  }
  raf = requestAnimationFrame(loop)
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
  // おまかせ記録の旗
  const [ax] = toPx(autoResult.distance, 0)
  if (ax > -40 && ax < W + 40) {
    ctx.strokeStyle = '#c8102e'
    ctx.lineWidth = 2
    ctx.beginPath()
    ctx.moveTo(ax, waterY + 2)
    ctx.lineTo(ax, waterY - 22)
    ctx.stroke()
    ctx.fillStyle = '#c8102e'
    ctx.beginPath()
    ctx.moveTo(ax, waterY - 22)
    ctx.lineTo(ax + 14, waterY - 17)
    ctx.lineTo(ax, waterY - 12)
    ctx.fill()
    ctx.font = 'bold 11px sans-serif'
    ctx.fillText('おまかせ', ax, waterY + 26)
    ctx.lineWidth = 1
  }

  // 機体
  const [px, py] = toPx(state.x, state.y)
  const ang = Math.max(-0.5, Math.min(0.5, Math.atan2(-state.vy, state.vx)))
  ctx.save()
  ctx.translate(px, py)
  ctx.rotate(ang)
  ctx.strokeStyle = '#0d0d0d'
  ctx.fillStyle = '#0d0d0d'
  ctx.lineWidth = 2
  // 主翼
  ctx.beginPath()
  ctx.moveTo(-16, -4)
  ctx.lineTo(14, -4)
  ctx.stroke()
  // 胴体
  ctx.beginPath()
  ctx.moveTo(-18, 2)
  ctx.lineTo(16, 2)
  ctx.stroke()
  // 尾翼
  ctx.beginPath()
  ctx.moveTo(-18, 2)
  ctx.lineTo(-22, -4)
  ctx.stroke()
  // パイロット
  ctx.beginPath()
  ctx.arc(0, -1, 3.5, 0, Math.PI * 2)
  ctx.fill()
  // プロペラ (推力で回る)
  ctx.save()
  ctx.translate(18, 2)
  ctx.rotate(propAngle)
  ctx.beginPath()
  ctx.moveTo(0, -8)
  ctx.lineTo(0, 8)
  ctx.stroke()
  ctx.restore()
  ctx.restore()

  // タップへの反応: プロペラの回転円盤と機体後方の速度線 (タップ直後ほど強い)
  if (!state.done && (tapFlash > 0.02 || state.thrust > 0.05)) {
    const discAlpha = Math.min(0.3, 0.08 + state.thrust * 0.25 + tapFlash * 0.12)
    ctx.fillStyle = `rgba(13,13,13,${discAlpha})`
    ctx.beginPath()
    ctx.ellipse(px + 18, py + 2, 3.5, 9, 0, 0, Math.PI * 2)
    ctx.fill()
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
  <div class="mx-auto max-w-3xl px-4 touch-manipulation">
    <div class="flyer p-6">
      <p class="kicker text-sm text-blood">Prototype</p>
      <h1 class="mt-1 font-display text-2xl">連打プロトタイプ</h1>
      <p class="mt-2 text-sm leading-relaxed">
        「漕ぐ」ボタンの連打でプロペラを回して飛ぶ、操作感の検証用プロトタイプです。
        全力で漕ぎ続けるとスタミナが尽きて失速します。ペース配分が記録を分けます。
        記録は保存されません。
      </p>
      <p class="mt-2 text-sm">
        機体: <strong>{{ SAMPLE_AIRCRAFT.name }}</strong>
        （滑空比 {{ aircraft.glideRatio.toFixed(1) }} / おまかせ記録 {{ formatDistance(autoResult.distance) }}）
      </p>

      <canvas ref="canvas" class="mt-4 h-[320px] w-full border-2 border-ink bg-[#a8d4e6]"></canvas>

      <!-- HUD -->
      <div class="mt-4 grid grid-cols-4 gap-3 text-center">
        <div>
          <p class="text-xs text-steel">距離</p>
          <p class="font-rock text-xl">{{ formatDistance(distance) }}</p>
        </div>
        <div>
          <p class="text-xs text-steel">高度</p>
          <p class="font-rock text-xl">{{ altitude.toFixed(1) }} m</p>
        </div>
        <div>
          <p class="text-xs text-steel">速度</p>
          <p class="font-rock text-xl">{{ speedKmh.toFixed(0) }} km/h</p>
        </div>
        <div>
          <p class="text-xs text-steel">連打</p>
          <p class="font-rock text-xl">{{ rate.toFixed(1) }} 回/秒</p>
        </div>
      </div>
      <div class="mt-3">
        <div class="flex justify-between text-xs text-steel">
          <span>スタミナ</span><span>{{ staminaPct }}%</span>
        </div>
        <div class="h-4 border-2 border-ink bg-paper-dim">
          <div class="h-full transition-[width] duration-100" :style="{ width: `${staminaPct}%`, background: staminaColor }"></div>
        </div>
      </div>

      <!-- 操作 -->
      <div class="mt-5 flex flex-wrap items-center justify-center gap-4">
        <button v-if="phase !== 'flying'" class="btn-blood px-6 py-3" @click="start">
          {{ phase === 'finished' ? 'もう一度飛ぶ' : '飛行開始' }}
        </button>
        <span class="relative inline-flex">
          <span
            v-for="id in ripples"
            :key="id"
            class="pedal-ripple pointer-events-none absolute inset-0 rounded-full border-4 border-blood"
          ></span>
          <button
            class="btn-blood h-28 w-28 rounded-full text-xl select-none touch-manipulation transition-transform active:scale-90"
            :disabled="phase !== 'flying'"
            :class="{ 'opacity-40': phase !== 'flying' }"
            @pointerdown="onPedalButton"
          >
            漕ぐ
          </button>
        </span>
        <p class="w-full text-center text-xs text-steel">タップ / クリック / スペースキーで漕げます</p>
      </div>

      <!-- 結果 -->
      <div v-if="phase === 'finished'" class="mt-5 border-2 border-ink bg-paper-dim p-4 text-center">
        <p class="font-display text-lg">着水！ 記録は {{ formatDistance(distance) }}</p>
        <p class="mt-1 text-sm">おまかせ（自動）: {{ formatDistance(autoResult.distance) }}</p>
        <p class="mt-2 text-sm font-bold">{{ resultText }}</p>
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
