<script setup>
// 投稿された設計図を機体にして、プラットフォームから湖へ飛ぶ様子を Canvas で描く。
// path: [{x: 水平距離 m, y: 高度 m}, ...] (バックエンドの physics.build_path が作る)
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { formatDistance } from '../api.js'

const props = defineProps({
  path: { type: Array, required: true },
  distance: { type: Number, required: true },
  failure: { type: String, default: 'none' },
  windMs: { type: Number, default: 0 },
  imageUrl: { type: String, required: true },
  glyph: { type: String, default: '' }, // 「文字から設計」の文字。飛んだ跡に雲文字として残す
})
const emit = defineEmits(['finished'])

const canvas = ref(null)
const wrap = ref(null)
const shownDistance = ref(0)
const shownAltitude = ref(10)
const done = ref(false)

const RUNUP_SEC = 1.0 // プラットフォーム上の助走
const SPLASH_SEC = 1.6 // 着水後の余韻
const flightSec = Math.min(14, Math.max(4, 3 + 2.2 * Math.log10(props.distance + 1)))

let ctx, W, H, raf, startTime, sprite
let splash = []
// 雲文字: 機体が一定の間隔 (画面上の px) 進むたびに、その位置に文字を残す
const TRAIL_GAP_PX = 38
const TRAIL_MAX = 9
const trail = []
const clouds = Array.from({ length: 7 }, (_, i) => ({ x: i * 0.17 + Math.random() * 0.1, y: 0.08 + Math.random() * 0.25, s: 0.6 + Math.random() * 0.8 }))

// 画面に映す横幅 (m)。長距離ほど引いたカメラにする
const viewMeters = Math.max(60, props.distance / 5)
const PX_PER_M_Y = () => (H * 0.55) / 12 // 縦は高さ 12m がおよそ画面の 55%

function resize() {
  const dpr = window.devicePixelRatio || 1
  W = wrap.value.clientWidth
  H = Math.round(Math.min(420, Math.max(260, W * 0.55)))
  canvas.value.width = W * dpr
  canvas.value.height = H * dpr
  canvas.value.style.height = `${H}px`
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  // canvas の大きさを変えると中身が消えるので、今の場面を描き直す
  if (startTime) render(lastElapsed)
}

// t (0〜1) の位置を経路から線形補間で求める
function sample(t) {
  const pts = props.path
  const f = Math.min(Math.max(t, 0), 1) * (pts.length - 1)
  const i = Math.floor(f)
  const a = pts[i], b = pts[Math.min(i + 1, pts.length - 1)]
  const k = f - i
  return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k }
}

function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw))
  for (const m of [1, 2, 5, 10]) if (m * p >= raw) return m * p
  return 10 * p
}

const TOTAL_SEC = RUNUP_SEC + flightSec + SPLASH_SEC
let lastElapsed = 0

function frame(now) {
  if (!startTime) startTime = now
  lastElapsed = Math.min((now - startTime) / 1000, TOTAL_SEC)
  render(lastElapsed)
  if (lastElapsed < TOTAL_SEC) {
    raf = requestAnimationFrame(frame)
  } else {
    finish()
  }
}

// elapsed 秒時点の場面を描く (画面サイズが変わったときの再描画にも使う)
function render(elapsed) {
  const waterY = H * 0.78
  const pxX = W / viewMeters
  const pxY = PX_PER_M_Y()

  // 機体の位置
  let pos, t = 0
  if (elapsed < RUNUP_SEC) {
    const r = elapsed / RUNUP_SEC
    pos = { x: -6 + 6 * r * r, y: 10 } // 台の上を加速
  } else {
    t = Math.min((elapsed - RUNUP_SEC) / flightSec, 1)
    // 序盤はゆっくり、終盤もゆっくり見せる
    const eased = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2
    pos = sample(props.failure === 'nosedive' ? t : eased)
  }
  const camX = pos.x - viewMeters * 0.35 // 機体を画面の左 35% に置く
  const sx = (x) => (x - camX) * pxX
  const sy = (y) => waterY - y * pxY

  // 空
  const sky = ctx.createLinearGradient(0, 0, 0, waterY)
  // 夕暮れ: 煤けた空の下のほうが赤く焼ける
  sky.addColorStop(0, '#1a1a1d')
  sky.addColorStop(0.65, '#4a2a2a')
  sky.addColorStop(1, '#b8452f')
  ctx.fillStyle = sky
  ctx.fillRect(0, 0, W, waterY)

  // 雲 (ゆっくり流れる)
  ctx.fillStyle = 'rgba(237,230,214,0.18)'
  for (const c of clouds) {
    const cx = (((c.x * W - camX * pxX * 0.05 + props.windMs * elapsed * 4) % (W + 160)) + W + 160) % (W + 160) - 80
    const cy = c.y * H
    for (const [dx, dy, r] of [[0, 0, 18], [18, -8, 22], [40, 0, 16]]) {
      ctx.beginPath()
      ctx.arc(cx + dx * c.s, cy + dy * c.s, r * c.s, 0, Math.PI * 2)
      ctx.fill()
    }
  }

  // 遠くの山 (視差スクロール)
  ctx.fillStyle = '#141414'
  ctx.beginPath()
  ctx.moveTo(0, waterY)
  for (let px = 0; px <= W; px += 8) {
    const wx = (px + camX * pxX * 0.1) / 90
    ctx.lineTo(px, waterY - 30 - 18 * Math.sin(wx) - 10 * Math.sin(wx * 2.7))
  }
  ctx.lineTo(W, waterY)
  ctx.fill()

  // 湖
  const lake = ctx.createLinearGradient(0, waterY, 0, H)
  lake.addColorStop(0, '#2a2e33')
  lake.addColorStop(1, '#0b0c0e')
  ctx.fillStyle = lake
  ctx.fillRect(0, waterY, W, H - waterY)
  ctx.strokeStyle = 'rgba(237,230,214,0.22)'
  ctx.lineWidth = 1.5
  for (let row = 0; row < 4; row++) {
    const y = waterY + 10 + row * ((H - waterY) / 4)
    const shift = (camX * pxX * (0.6 + row * 0.2) + elapsed * 20) % 60
    for (let px = -shift; px < W; px += 60) {
      ctx.beginPath()
      ctx.moveTo(px, y)
      ctx.quadraticCurveTo(px + 10, y - 3, px + 20, y)
      ctx.stroke()
    }
  }

  // 距離ブイ
  const step = niceStep(viewMeters / 4)
  ctx.font = 'bold 12px system-ui, sans-serif'
  ctx.textAlign = 'center'
  for (let m = Math.ceil(camX / step) * step; m < camX + viewMeters + step; m += step) {
    if (m <= 0) continue
    const x = sx(m)
    ctx.fillStyle = '#c8102e'
    ctx.beginPath()
    ctx.arc(x, waterY + 4, 5, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = 'rgba(237,230,214,0.9)'
    ctx.fillText(formatDistance(m).replace('.00', ''), x, waterY + 22)
  }

  // プラットフォーム (高さ 10m)
  if (sx(0) > -40) {
    ctx.fillStyle = '#3a3633'
    for (const lx of [-8, -1]) ctx.fillRect(sx(lx), sy(10), Math.max(3, 0.6 * pxX), 10 * pxY)
    ctx.fillStyle = '#ede6d6'
    ctx.fillRect(sx(-10), sy(10) - 6, (10) * pxX, 6)
    ctx.fillStyle = '#c8102e'
    ctx.fillRect(sx(-10), sy(10) - 8, 10 * pxX, 3)
  }

  // ゴール地点の旗 (着水後)
  if (t >= 1) {
    const fx = sx(props.distance)
    ctx.strokeStyle = '#ede6d6'
    ctx.lineWidth = 2
    ctx.beginPath(); ctx.moveTo(fx, waterY); ctx.lineTo(fx, waterY - 40); ctx.stroke()
    ctx.fillStyle = '#c8102e'
    ctx.beginPath(); ctx.moveTo(fx, waterY - 40); ctx.lineTo(fx + 22, waterY - 33); ctx.lineTo(fx, waterY - 26); ctx.fill()
  }

  // 雲文字 (古いものほど薄く大きく、着水後は消えていく)
  if (props.glyph && elapsed >= RUNUP_SEC) {
    const last = trail[trail.length - 1]
    if (t < 1 && (!last || Math.hypot((pos.x - last.x) * pxX, (pos.y - last.y) * pxY) >= TRAIL_GAP_PX)) {
      trail.push({ x: pos.x, y: pos.y })
      if (trail.length > TRAIL_MAX) trail.shift()
    }
    const fade = t < 1 ? 1 : Math.max(0, 1 - (elapsed - RUNUP_SEC - flightSec) / SPLASH_SEC)
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    trail.forEach((p, i) => {
      const age = (trail.length - i) / TRAIL_MAX // 0 (新しい) 〜 1 (古い)
      ctx.globalAlpha = Math.max(0, (0.75 - age * 0.6) * fade)
      ctx.fillStyle = '#ede6d6'
      ctx.font = `900 ${Math.round(18 + age * 14)}px "Hiragino Sans", "Noto Sans JP", sans-serif`
      ctx.fillText(props.glyph, sx(p.x), sy(p.y) - 10)
    })
    ctx.globalAlpha = 1
    ctx.textBaseline = 'alphabetic'
  }

  // 機体の傾き (経路の傾きから)
  let angle = 0
  if (elapsed >= RUNUP_SEC && t < 1) {
    const ahead = sample(Math.min(t + 0.01, 1)), behind = sample(Math.max(t - 0.01, 0))
    angle = Math.atan2(-(ahead.y - behind.y) * pxY, Math.max((ahead.x - behind.x) * pxX, 0.001))
    angle = Math.max(-1.2, Math.min(1.2, angle))
    if (props.failure === 'spiral') angle += Math.sin(elapsed * 9) * 0.6
  }

  // 機体 (投稿した設計図の画像)
  const px = sx(pos.x), py = sy(pos.y)
  const size = Math.max(56, Math.min(110, W * 0.14))
  if (t < 1 && sprite?.complete && sprite.naturalWidth) {
    // 水面の影
    ctx.fillStyle = 'rgba(0,0,0,0.45)'
    ctx.beginPath()
    ctx.ellipse(px, waterY + 3, size * 0.4 * (1 - pos.y / 30), 3, 0, 0, Math.PI * 2)
    ctx.fill()

    const ratio = sprite.naturalHeight / sprite.naturalWidth
    const w = size, h = Math.min(size * ratio, size * 0.9)
    const broken = props.failure === 'breakup' && t > 0.3
    ctx.save()
    ctx.translate(px, py - h * 0.3)
    ctx.rotate(angle)
    if (props.failure === 'spiral') ctx.scale(Math.cos(elapsed * 6) * 0.6 + 0.4 * Math.sign(Math.cos(elapsed * 6) || 1), 1)
    ctx.fillStyle = 'rgba(237,230,214,0.95)'
    if (broken) {
      // 空中分解: 左右に割れて離れていく
      const gap = (t - 0.3) * 60
      for (const side of [-1, 1]) {
        ctx.save()
        ctx.translate(side * gap, gap * 0.3)
        ctx.rotate(side * (t - 0.3) * 3)
        const sxImg = side < 0 ? 0 : sprite.naturalWidth / 2
        ctx.fillRect(side < 0 ? -w / 2 : 0, -h / 2, w / 2, h)
        ctx.drawImage(sprite, sxImg, 0, sprite.naturalWidth / 2, sprite.naturalHeight, side < 0 ? -w / 2 : 0, -h / 2, w / 2, h)
        ctx.restore()
      }
    } else {
      roundRect(-w / 2 - 3, -h / 2 - 3, w + 6, h + 6, 6)
      ctx.fill()
      ctx.drawImage(sprite, -w / 2, -h / 2, w, h)
    }
    ctx.restore()
  }

  // 着水のしぶき
  if (t >= 1) {
    if (splash.length === 0) {
      splash = Array.from({ length: 40 }, () => ({
        x: px, y: waterY, vx: (Math.random() - 0.5) * 160, vy: -80 - Math.random() * 160, life: 1,
      }))
    }
    ctx.fillStyle = 'rgba(255,255,255,0.9)'
    for (const s of splash) {
      s.x += s.vx / 60; s.y += s.vy / 60; s.vy += 6; s.life -= 1 / 70
      if (s.life > 0 && s.y <= waterY + 2) {
        ctx.globalAlpha = Math.max(s.life, 0)
        ctx.beginPath(); ctx.arc(s.x, s.y, 2.5, 0, Math.PI * 2); ctx.fill()
      }
    }
    ctx.globalAlpha = 1
  }

  shownDistance.value = Math.max(0, pos.x)
  shownAltitude.value = pos.y
}

function roundRect(x, y, w, h, r) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}

function finish() {
  if (done.value) return
  done.value = true
  cancelAnimationFrame(raf)
  shownDistance.value = props.distance
  shownAltitude.value = 0
  emit('finished')
}

// 最後の場面まで飛ばす
function skip() {
  startTime = performance.now() - (TOTAL_SEC - 0.6) * 1000
}

onMounted(() => {
  ctx = canvas.value.getContext('2d')
  resize()
  window.addEventListener('resize', resize)
  sprite = new Image()
  sprite.src = props.imageUrl
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  raf = requestAnimationFrame((now) => {
    if (reduce) startTime = now - (RUNUP_SEC + flightSec) * 1000
    frame(now)
  })
  // 画像の読み込みが終わったら、止まっている場面でも機体を描き直す
  sprite.onload = () => { if (done.value) render(lastElapsed) }
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  window.removeEventListener('resize', resize)
})
</script>

<template>
  <div ref="wrap" class="relative overflow-hidden border-2 border-ink">
    <canvas ref="canvas" class="block w-full" aria-label="飛行アニメーション" role="img"></canvas>
    <div class="pointer-events-none absolute left-3 top-3 border-l-4 border-blood bg-ink/85 px-3 py-1.5 text-paper">
      <div class="kicker text-[10px] text-paper/60">Distance</div>
      <div class="font-rock text-3xl tracking-wide tabular-nums">{{ formatDistance(shownDistance) }}</div>
      <div class="text-xs tabular-nums text-paper/60">高度 {{ shownAltitude.toFixed(1) }} m</div>
    </div>
    <div class="pointer-events-none absolute right-3 top-3 bg-ink/85 px-3 py-1 text-xs text-paper">
      {{ windMs >= 0 ? '追い風' : '向かい風' }} {{ Math.abs(windMs).toFixed(1) }} m/s
    </div>
    <button v-if="!done" type="button" @click="skip"
            class="absolute bottom-3 right-3 border border-paper/60 bg-ink/60 px-3 py-1 text-xs text-paper hover:bg-ink">
      スキップ ⏭
    </button>
  </div>
</template>
