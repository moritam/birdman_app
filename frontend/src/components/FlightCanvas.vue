<script setup>
// 投稿された設計図を機体にして、プラットフォームから湖へ飛ぶ様子を Canvas で描く。
// 位置や実況の台本の計算は src/flight.js にある。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatDistance } from '../api.js'
import {
  BREAKUP_AT, RUNUP_SEC, SPLASH_SEC, commentary, currentLine, debris, flightDuration, positionAt, prefersReducedMotion, progress, samplePath, timeScale,
} from '../flight.js'

const props = defineProps({
  path: { type: Array, required: true },
  distance: { type: Number, required: true },
  failure: { type: String, default: 'none' },
  aircraftType: { type: String, default: 'glider' },
  windMs: { type: Number, default: 0 },
  imageUrl: { type: String, required: true },
  glyph: { type: String, default: '' }, // 「文字から設計」の文字。飛んだ跡に雲文字として残す
  // 並べて飛ばす別の記録 (ゴースト): { path, distance, failure, imageUrl, label }
  ghost: { type: Object, default: null },
  seed: { type: Number, default: 1 }, // 空中分解の破片の散り方
})
const emit = defineEmits(['finished'])
const { t, locale } = useI18n({ useScope: 'global' })

const canvas = ref(null)
const wrap = ref(null)
const shownDistance = ref(0)
const shownAltitude = ref(10)
const done = ref(false)

const flightSec = flightDuration(props.distance)
const TOTAL_SEC = RUNUP_SEC + flightSec + SPLASH_SEC

// 実況テロップ (マウント時点の表示言語で作る)
const script = commentary({ distance: props.distance, failure: props.failure, aircraftType: props.aircraftType }, locale.value)
const lineIndex = ref(-1)
const caption = computed(() => script[lineIndex.value] ?? null)

let ctx, W, H, raf, startTime, sprite, ghostSprite
let scale = 1 // アニメーションの時間の倍率 (動きを減らす設定では大きくして一瞬で終える)
let lastElapsed = 0
let splash = []
// 雲文字: 機体が一定の間隔 (画面上の px) 進むたびに、その位置に文字を残す
const TRAIL_GAP_PX = 38
const TRAIL_MAX = 9
const trail = []
// 空中分解の破片 (分解した瞬間の場所と時刻から計算する)
const pieces = debris(props.seed)
let breakup = null
const clouds = Array.from({ length: 7 }, (_, i) => ({ x: i * 0.17 + Math.random() * 0.1, y: 0.08 + Math.random() * 0.25, s: 0.6 + Math.random() * 0.8 }))
// 岸の観客 (i: 岸の端から何人目か)。カメラの引き具合によらず同じ間隔で並べる
const crowd = Array.from({ length: 14 }, (_, i) => ({ i, h: 1.5 + ((i * 7) % 5) * 0.08, phase: i * 1.7 }))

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

function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw))
  for (const m of [1, 2, 5, 10]) if (m * p >= raw) return m * p
  return 10 * p
}

function frame(now) {
  if (!startTime) startTime = now
  // 実経過時間に倍率を掛けてから描く (位置計算や実況は経過秒だけを見るので変わらない)
  lastElapsed = Math.min(((now - startTime) / 1000) * scale, TOTAL_SEC)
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

  const pos = positionAt(props.path, props.failure, props.distance, elapsed)
  const t = pos.t
  const f = elapsed < RUNUP_SEC ? -1 : progress(t, props.failure) // 経路上の割合 (助走中は -1)
  const camX = pos.x - viewMeters * 0.35 // 機体を画面の左 35% に置く
  const sx = (x) => (x - camX) * pxX
  const sy = (y) => waterY - y * pxY

  drawBackdrop(elapsed, waterY, camX, pxX)
  drawBuoys(waterY, camX, sx)
  drawShore(elapsed, waterY, sx, pxY)

  // プラットフォーム (高さ 10m)
  if (sx(0) > -40) {
    ctx.fillStyle = '#3a3633'
    for (const lx of [-8, -1]) ctx.fillRect(sx(lx), sy(10), Math.max(3, 0.6 * pxX), 10 * pxY)
    ctx.fillStyle = '#ede6d6'
    ctx.fillRect(sx(-10), sy(10) - 6, 10 * pxX, 6)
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

  const size = Math.max(56, Math.min(110, W * 0.14))
  if (props.ghost) drawGhost(elapsed, waterY, sx, sy, size)
  if (props.glyph && elapsed >= RUNUP_SEC) drawTrail(elapsed, t, pos, sx, sy, pxX, pxY)

  // 機体の傾き (経路の傾きから)。失敗の種類ごとに癖を足す
  let angle = 0
  if (elapsed >= RUNUP_SEC && t < 1) {
    const ahead = samplePath(props.path, Math.min(f + 0.01, 1)), behind = samplePath(props.path, Math.max(f - 0.01, 0))
    angle = Math.atan2(-(ahead.y - behind.y) * pxY, Math.max((ahead.x - behind.x) * pxX, 0.001))
    if (props.failure === 'stall' && f < 0.2) angle -= Math.sin((f / 0.2) * Math.PI) * 0.8 // 機首が上がってから落ちる
    if (props.failure === 'nosedive' && f > 0.05) angle = Math.max(angle, 0.9) // 機首から突っ込む
    if (props.failure === 'spiral') angle += Math.sin(elapsed * 9) * 0.6
    angle = Math.max(-1.3, Math.min(1.3, angle))
  }

  // 機体 (投稿した設計図の画像)
  const px = sx(pos.x), py = sy(pos.y)
  if (t < 1 && sprite?.complete && sprite.naturalWidth) {
    // 水面の影
    ctx.fillStyle = 'rgba(0,0,0,0.45)'
    ctx.beginPath()
    ctx.ellipse(px, waterY + 3, Math.max(4, size * 0.4 * (1 - pos.y / 30)), 3, 0, 0, Math.PI * 2)
    ctx.fill()

    const ratio = sprite.naturalHeight / sprite.naturalWidth
    const w = size, h = Math.min(size * ratio, size * 0.9)
    const broken = props.failure === 'breakup' && f >= BREAKUP_AT
    ctx.save()
    ctx.translate(px, py - h * 0.3)
    ctx.rotate(angle)
    if (props.failure === 'spiral') ctx.scale(Math.cos(elapsed * 6) * 0.6 + 0.4 * Math.sign(Math.cos(elapsed * 6) || 1), 1)
    ctx.fillStyle = 'rgba(237,230,214,0.95)'
    if (broken) {
      // 空中分解: 左右に割れて離れていく
      const k = (f - BREAKUP_AT) / (1 - BREAKUP_AT)
      const gap = k * 50
      for (const side of [-1, 1]) {
        ctx.save()
        ctx.translate(side * gap, gap * 0.3)
        ctx.rotate(side * k * 2.5)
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
  if (props.failure === 'breakup') drawDebris(elapsed, f, pos, sx, sy, waterY)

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
  lineIndex.value = currentLine(script, t >= 1 ? 1 : Math.min(f, 0.999999))
}

function drawBackdrop(elapsed, waterY, camX, pxX) {
  // 空 (夕暮れ: 煤けた空の下のほうが赤く焼ける)
  const sky = ctx.createLinearGradient(0, 0, 0, waterY)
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
}

function drawBuoys(waterY, camX, sx) {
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
}

// 岸と観客。テイクオフで跳びはね、着水の瞬間 (岸が映っていれば) もう一度沸く
function drawShore(elapsed, waterY, sx, pxY) {
  const edge = sx(-11)
  if (edge < 0) return
  ctx.fillStyle = '#1b1917'
  ctx.fillRect(0, waterY - 3, edge, H - waterY + 3)
  const landing = RUNUP_SEC + flightSec
  const cheering = (elapsed > RUNUP_SEC * 0.6 && elapsed < RUNUP_SEC + 2.2) || (elapsed > landing && elapsed < landing + SPLASH_SEC)
  const unit = Math.max(8, pxY * 1.3) // 1m の px (遠近感より見やすさを優先して少し大きく描く)
  for (const p of crowd) {
    const x = edge - unit * (0.7 + p.i * 0.8 + (p.i % 3) * 0.15)
    if (x < -10) continue
    const jump = cheering ? Math.abs(Math.sin(elapsed * 9 + p.phase)) * unit * 0.35 : 0
    const foot = waterY - 3 - jump
    const bodyH = p.h * unit * 0.62
    const headR = unit * 0.2
    ctx.fillStyle = '#0a0a0a'
    ctx.fillRect(x - unit * 0.22, foot - bodyH, unit * 0.44, bodyH)
    ctx.beginPath(); ctx.arc(x, foot - bodyH - headR * 1.1, headR, 0, Math.PI * 2); ctx.fill()
    ctx.strokeStyle = '#0a0a0a'
    ctx.lineWidth = Math.max(1.5, unit * 0.1)
    ctx.beginPath()
    const shoulder = foot - bodyH * 0.9
    const up = cheering ? -unit * 0.55 : unit * 0.3
    ctx.moveTo(x - unit * 0.2, shoulder); ctx.lineTo(x - unit * 0.4, shoulder + up)
    ctx.moveTo(x + unit * 0.2, shoulder); ctx.lineTo(x + unit * 0.4, shoulder + up)
    ctx.stroke()
  }
  // 観客席の赤い横断幕
  const left = Math.max(0, edge - unit * (crowd.length * 0.8 + 0.6))
  ctx.fillStyle = '#c8102e'
  ctx.fillRect(left, waterY - 3, edge - left, Math.max(5, unit * 0.35))
}

function drawTrail(elapsed, t, pos, sx, sy, pxX, pxY) {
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

// 空中分解の破片: 分解した場所から放物線を描いて落ち、水面で消える
function drawDebris(elapsed, f, pos, sx, sy, waterY) {
  if (f < BREAKUP_AT) return
  breakup ??= { x: pos.x, y: pos.y, at: elapsed }
  const dt = elapsed - breakup.at
  const ox = sx(breakup.x), oy = sy(breakup.y)
  ctx.fillStyle = '#ede6d6'
  for (const p of pieces) {
    const x = ox + p.vx * dt * 3
    const y = oy + (p.vy * dt + 0.5 * 120 * dt * dt)
    if (y > waterY) continue
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(p.spin * dt)
    ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h)
    ctx.restore()
  }
}

// ゴースト: 別の記録を半透明で同じ時計で飛ばす。画面の外なら端に矢印と距離を出す
function drawGhost(elapsed, waterY, sx, sy, size) {
  const g = props.ghost
  const gp = positionAt(g.path, g.failure, g.distance, elapsed)
  const x = sx(gp.x), y = sy(gp.y)
  const margin = size / 2
  if (x > -margin && x < W + margin) {
    if (gp.t < 1 && ghostSprite?.complete && ghostSprite.naturalWidth) {
      const ratio = ghostSprite.naturalHeight / ghostSprite.naturalWidth
      const w = size * 0.9, h = Math.min(w * ratio, w * 0.9)
      ctx.globalAlpha = 0.4
      ctx.drawImage(ghostSprite, x - w / 2, y - h * 0.3 - h / 2, w, h)
      ctx.globalAlpha = 1
    }
    tag(x, Math.min(y + size * 0.45, waterY - 14), `${g.label} ${formatDistance(gp.x)}`, 'center')
  } else {
    const right = x >= W + margin
    const ty = Math.max(70, Math.min(y, waterY - 20))
    tag(right ? W - 8 : 8, ty, right ? `${g.label} ${formatDistance(gp.x)} ▶` : `◀ ${g.label} ${formatDistance(gp.x)}`, right ? 'right' : 'left')
  }
}

function tag(x, y, text, align) {
  ctx.font = 'bold 12px system-ui, sans-serif'
  const w = ctx.measureText(text).width + 12
  const left = align === 'center' ? x - w / 2 : align === 'right' ? x - w : x
  ctx.fillStyle = 'rgba(13,13,13,0.75)'
  ctx.fillRect(left, y - 10, w, 20)
  ctx.fillStyle = 'rgba(237,230,214,0.85)'
  ctx.textAlign = 'left'
  ctx.textBaseline = 'middle'
  ctx.fillText(text, left + 6, y)
  ctx.textBaseline = 'alphabetic'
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
  lineIndex.value = script.length - 1
  emit('finished')
}

// 最後の場面まで飛ばす
function skip() {
  startTime = performance.now() - ((TOTAL_SEC - 0.6) * 1000) / scale
}

function loadImage(src) {
  const img = new Image()
  img.src = src
  // 読み込みが終わったら、止まっている場面でも描き直す
  img.onload = () => { if (done.value) render(lastElapsed) }
  return img
}

onMounted(() => {
  ctx = canvas.value.getContext('2d')
  resize()
  window.addEventListener('resize', resize)
  sprite = loadImage(props.imageUrl)
  if (props.ghost) ghostSprite = loadImage(props.ghost.imageUrl)
  // 動きを減らす設定なら、全体が 1 秒未満で終わるよう時間を早送りする
  scale = timeScale(prefersReducedMotion())
  raf = requestAnimationFrame(frame)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  window.removeEventListener('resize', resize)
})
</script>

<template>
  <div ref="wrap" class="relative overflow-hidden border-2 border-ink">
    <canvas ref="canvas" class="block w-full" :aria-label="t('canvas.aria')" role="img"></canvas>
    <div class="pointer-events-none absolute left-3 top-3 border-l-4 border-blood bg-ink/85 px-3 py-1.5 text-paper">
      <div class="kicker text-[10px] text-paper/60">Distance</div>
      <div class="font-rock text-3xl tracking-wide tabular-nums">{{ formatDistance(shownDistance) }}</div>
      <div class="text-xs tabular-nums text-paper/60">{{ t('canvas.altitude', { alt: shownAltitude.toFixed(1) }) }}</div>
    </div>
    <div class="pointer-events-none absolute right-3 top-3 bg-ink/85 px-3 py-1 text-xs text-paper">
      {{ t(windMs >= 0 ? 'wind.tailwind' : 'wind.headwind') }} {{ Math.abs(windMs).toFixed(1) }} m/s
    </div>
    <!-- 実況テロップ (読み上げソフトにも伝える) -->
    <div class="pointer-events-none absolute bottom-3 left-3 right-24 flex" aria-live="polite">
      <Transition enter-from-class="opacity-0 -translate-x-6" enter-active-class="transition duration-200"
                  leave-to-class="opacity-0" leave-active-class="transition duration-150" mode="out-in">
        <p v-if="caption" :key="lineIndex"
           class="max-w-full -skew-x-6 border-l-4 border-paper px-4 py-1.5 text-center text-sm font-black tracking-wide text-paper shadow-lg sm:text-base"
           :class="caption.final ? 'bg-blood' : 'bg-ink/90'">
          {{ caption.text }}
        </p>
      </Transition>
    </div>
    <button v-if="!done" type="button" @click="skip"
            class="absolute bottom-3 right-3 border border-paper/60 bg-ink/60 px-3 py-2 text-xs text-paper hover:bg-ink">
      {{ t('canvas.skip') }}
    </button>
  </div>
</template>
