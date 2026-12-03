<script setup>
// 手描きで設計図を描くキャンバス。
// 描いた内容は「操作の記録 (actions)」として持ち、元に戻す・保存・書き出しはその記録を描き直して行う。
// 座標は常に 1600×1200 の論理座標 (canvas の内部解像度も同じ。表示サイズは CSS で合わせる)。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { canvasToPngFile } from '../svgToPng.js'

const { t } = useI18n({ useScope: 'global' })

const props = defineProps({
  // スライダーで作った設計図を下書きとして返す関数 (canvas を返す)
  underlayProvider: { type: Function, default: null },
})
const emit = defineEmits(['update:empty'])
defineExpose({ toFile })

const W = 1600
const H = 1200
const STORAGE_KEY = 'birdman.sketch'
const MAX_SAVED_ACTIONS = 2000

const COLORS = [
  { value: '#1f2937', key: 'black' },
  { value: '#1d4ed8', key: 'blue' },
  { value: '#dc2626', key: 'red' },
]
const WIDTHS = [
  { value: 4, key: 'thin' },
  { value: 9, key: 'medium' },
  { value: 18, key: 'thick' },
]
const TOOLS = [
  { value: 'pen', icon: '✏️' },
  { value: 'line', icon: '📏' },
  { value: 'text', icon: '🔤' },
  { value: 'eraser', icon: '🧽' },
]
const ERASER_WIDTH = 44
const TEXT_SIZE = 40

const bgCanvas = ref(null)
const inkCanvas = ref(null)
const textInput = ref(null)
const tool = ref('pen')
const color = ref(COLORS[0].value)
const width = ref(WIDTHS[1].value)
const actions = ref([])
const redoStack = ref([])
const useUnderlay = ref(false)
const underlayError = ref('')
const pendingText = ref(null) // { x, y, cssX, cssY, value }

let ink = null
let current = null // 描いている途中の操作

const saved = loadSaved()
actions.value = saved.actions
useUnderlay.value = saved.underlay

// 最後の「全消し」より後に、線や文字が 1 つでもあれば空ではない
const visibleActions = computed(() => {
  const list = actions.value
  const lastClear = list.findLastIndex((a) => a.type === 'clear')
  return list.slice(lastClear + 1)
})
const isEmpty = computed(() => !visibleActions.value.some((a) => a.type !== 'eraser'))
watch(isEmpty, (v) => emit('update:empty', v), { immediate: true })

// ---------- 描画 ----------
function drawAction(ctx, a) {
  ctx.save()
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  if (a.type === 'pen' || a.type === 'eraser') {
    ctx.globalCompositeOperation = a.type === 'eraser' ? 'destination-out' : 'source-over'
    ctx.strokeStyle = a.color ?? '#000'
    ctx.fillStyle = a.color ?? '#000'
    ctx.lineWidth = a.width
    const pts = a.points
    if (pts.length === 1) {
      ctx.beginPath()
      ctx.arc(pts[0][0], pts[0][1], a.width / 2, 0, Math.PI * 2)
      ctx.fill()
    } else {
      ctx.beginPath()
      ctx.moveTo(pts[0][0], pts[0][1])
      for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1])
      ctx.stroke()
    }
  } else if (a.type === 'line') {
    ctx.strokeStyle = a.color
    ctx.lineWidth = a.width
    ctx.beginPath()
    ctx.moveTo(a.from[0], a.from[1])
    ctx.lineTo(a.to[0], a.to[1])
    ctx.stroke()
  } else if (a.type === 'text') {
    ctx.fillStyle = a.color
    ctx.font = `${a.size}px 'Hiragino Sans', 'Noto Sans JP', 'Yu Gothic', sans-serif`
    ctx.textBaseline = 'middle'
    ctx.fillText(a.text, a.x, a.y)
  }
  ctx.restore()
}

function redraw(preview = null) {
  if (!ink) return
  ink.clearRect(0, 0, W, H)
  for (const a of visibleActions.value) drawAction(ink, a)
  if (preview) drawAction(ink, preview)
}

// 方眼紙 (と下書きの設計図) を背景 canvas に描く
async function drawBackground() {
  const ctx = bgCanvas.value.getContext('2d')
  ctx.fillStyle = '#ffffff'
  ctx.fillRect(0, 0, W, H)
  for (let x = 0; x <= W; x += 40) {
    ctx.strokeStyle = x % 200 === 0 ? '#bfdbfe' : '#e0efff'
    ctx.lineWidth = x % 200 === 0 ? 2 : 1
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke()
  }
  for (let y = 0; y <= H; y += 40) {
    ctx.strokeStyle = y % 200 === 0 ? '#bfdbfe' : '#e0efff'
    ctx.lineWidth = y % 200 === 0 ? 2 : 1
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke()
  }
  underlayError.value = ''
  if (useUnderlay.value && props.underlayProvider) {
    try {
      const underlay = await props.underlayProvider()
      // 紺地に白線の設計図を、白地に灰色の線へ反転して薄く敷く (手描きの線を目立たせるため)
      ctx.save()
      ctx.globalAlpha = 0.45
      ctx.globalCompositeOperation = 'multiply'
      ctx.filter = 'grayscale(1) invert(1) contrast(1.4) brightness(1.1)'
      ctx.drawImage(underlay, 0, 0, W, H)
      ctx.restore()
    } catch {
      underlayError.value = t('sketch.underlayError')
    }
  }
}

// ---------- 入力 ----------
function toLogical(e) {
  const r = inkCanvas.value.getBoundingClientRect()
  return [
    Math.round(((e.clientX - r.left) / r.width) * W),
    Math.round(((e.clientY - r.top) / r.height) * H),
  ]
}

function onPointerDown(e) {
  if (e.button !== 0 && e.pointerType === 'mouse') return
  if (pendingText.value) commitText()
  const p = toLogical(e)
  if (tool.value === 'text') {
    e.preventDefault()
    const r = inkCanvas.value.getBoundingClientRect()
    pendingText.value = { x: p[0], y: p[1], cssX: Math.max(0, Math.min(e.clientX - r.left, r.width - 228)), cssY: e.clientY - r.top, value: '' }
    nextTick(() => textInput.value?.focus())
    return
  }
  inkCanvas.value.setPointerCapture(e.pointerId)
  if (tool.value === 'line') {
    current = { type: 'line', color: color.value, width: width.value, from: p, to: p }
  } else {
    current = tool.value === 'eraser'
      ? { type: 'eraser', width: ERASER_WIDTH, points: [p] }
      : { type: 'pen', color: color.value, width: width.value, points: [p] }
    drawAction(ink, current)
  }
}

function onPointerMove(e) {
  if (!current) return
  if (current.type === 'line') {
    current.to = toLogical(e)
    redraw(current)
    return
  }
  // 速く動かしたときも滑らかになるよう、間引かれたイベントも拾う
  const events = e.getCoalescedEvents?.() ?? [e]
  for (const ev of events) {
    const p = toLogical(ev)
    const last = current.points[current.points.length - 1]
    if (Math.abs(p[0] - last[0]) + Math.abs(p[1] - last[1]) < 2) continue
    current.points.push(p)
    drawAction(ink, { ...current, points: [last, p] })
  }
}

function onPointerUp() {
  if (!current) return
  const done = current
  current = null
  if (done.type === 'line' && done.from[0] === done.to[0] && done.from[1] === done.to[1]) {
    redraw()
    return
  }
  push(done)
}

function commitText() {
  const t = pendingText.value
  pendingText.value = null
  const text = t?.value.trim()
  if (text) push({ type: 'text', x: t.x, y: t.y, text: text.slice(0, 40), color: color.value, size: TEXT_SIZE })
}

function cancelText() {
  pendingText.value = null
}

// ---------- 操作の記録 ----------
function push(action) {
  actions.value.push(action)
  redoStack.value = []
  redraw()
  persist()
}

function undo() {
  if (pendingText.value) return cancelText()
  const a = actions.value.pop()
  if (!a) return
  redoStack.value.push(a)
  redraw()
  persist()
}

function redo() {
  const a = redoStack.value.pop()
  if (!a) return
  actions.value.push(a)
  redraw()
  persist()
}

function clearAll() {
  if (isEmpty.value) return
  push({ type: 'clear' })
}

function persist() {
  try {
    // 全消しより前の記録は描画に使わないので保存しない
    const list = visibleActions.value.slice(-MAX_SAVED_ACTIONS)
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ actions: list, underlay: useUnderlay.value }))
  } catch { /* 保存できなくても描き続けられる */ }
}

function loadSaved() {
  try {
    const data = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null')
    if (data && Array.isArray(data.actions)) {
      return { actions: data.actions.filter((a) => a && typeof a.type === 'string'), underlay: data.underlay === true }
    }
  } catch { /* 壊れていたら白紙から */ }
  return { actions: [], underlay: false }
}

watch(useUnderlay, () => { drawBackground(); persist() })

function onKeydown(e) {
  if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== 'z') return
  const el = document.activeElement
  if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) return
  if (!inkCanvas.value?.offsetParent) return // 手描きタブが表示されていないとき
  e.preventDefault()
  e.shiftKey ? redo() : undo()
}

// ---------- 書き出し ----------
async function toFile() {
  if (pendingText.value) commitText()
  const out = document.createElement('canvas')
  out.width = W
  out.height = H
  const ctx = out.getContext('2d')
  ctx.drawImage(bgCanvas.value, 0, 0)
  ctx.drawImage(inkCanvas.value, 0, 0)
  return canvasToPngFile(out, 'sketch.png')
}

onMounted(() => {
  ink = inkCanvas.value.getContext('2d')
  drawBackground()
  redraw()
  window.addEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <div>
    <!-- 道具 -->
    <div class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 flyer p-3" role="toolbar" :aria-label="t('sketch.toolbar')">
      <div class="flex gap-1">
        <button v-for="tl in TOOLS" :key="tl.value" type="button" :aria-pressed="tool === tl.value"
                class="whitespace-nowrap px-2 py-2 text-sm font-semibold transition sm:px-2.5 sm:py-1.5"
                :class="tool === tl.value ? 'bg-ink text-paper' : 'text-ink/70 hover:bg-paper-dim'"
                @click="tool = tl.value">
          <span aria-hidden="true">{{ tl.icon }}</span> {{ t(`sketch.tools.${tl.value}`) }}
        </button>
      </div>
      <div class="flex items-center gap-1.5" :class="{ 'opacity-40': tool === 'eraser' }">
        <button v-for="c in COLORS" :key="c.value" type="button" :aria-label="t(`sketch.colors.${c.key}`)" :aria-pressed="color === c.value"
                :disabled="tool === 'eraser'"
                class="h-9 w-9 rounded-full border-2 transition sm:h-7 sm:w-7"
                :class="color === c.value ? 'border-blood ring-2 ring-blood/40' : 'border-paper ring-1 ring-ink/40'"
                :style="{ background: c.value }" @click="color = c.value" />
      </div>
      <div class="flex gap-1" :class="{ 'opacity-40': tool === 'eraser' || tool === 'text' }">
        <button v-for="w in WIDTHS" :key="w.value" type="button" :aria-pressed="width === w.value"
                :disabled="tool === 'eraser' || tool === 'text'"
                class="rounded-lg px-3 py-2 text-sm transition sm:px-2.5 sm:py-1.5"
                :class="width === w.value ? 'bg-ink text-paper' : 'text-ink/70 hover:bg-paper-dim'"
                @click="width = w.value">{{ t(`sketch.widths.${w.key}`) }}</button>
      </div>
      <div class="ml-auto flex gap-1">
        <button type="button" class="px-2.5 py-1.5 text-sm text-ink/70 hover:bg-paper-dim disabled:opacity-30"
                :disabled="!actions.length" :title="t('sketch.undoTitle')" @click="undo">↩️ {{ t('sketch.undo') }}</button>
        <button type="button" class="px-2.5 py-1.5 text-sm text-ink/70 hover:bg-paper-dim disabled:opacity-30"
                :disabled="!redoStack.length" :title="t('sketch.redoTitle')" @click="redo">↪️ {{ t('sketch.redo') }}</button>
        <button type="button" class="rounded-lg px-2.5 py-1.5 text-sm text-blood hover:bg-red-50 disabled:opacity-30"
                :disabled="isEmpty" @click="clearAll">{{ t('sketch.clear') }}</button>
      </div>
    </div>

    <!-- キャンバス (背景: 方眼と下書き / 前面: 描いた線) -->
    <div class="relative overflow-hidden border-2 border-ink">
      <canvas ref="bgCanvas" :width="W" :height="H" class="block h-auto w-full" aria-hidden="true" />
      <canvas ref="inkCanvas" :width="W" :height="H"
              class="absolute inset-0 h-full w-full touch-none"
              :class="tool === 'text' ? 'cursor-text' : 'cursor-crosshair'"
              role="img" :aria-label="t('sketch.canvasAria')"
              @pointerdown="onPointerDown" @pointermove="onPointerMove"
              @pointerup="onPointerUp" @pointercancel="onPointerUp" />
      <input v-if="pendingText" ref="textInput" v-model="pendingText.value" maxlength="40"
             :placeholder="t('sketch.textPlaceholder')"
             class="absolute w-56 max-w-full -translate-y-1/2 rounded border border-blood bg-paper/95 px-2 py-1 text-sm shadow focus:outline-none"
             :style="{ left: `${pendingText.cssX}px`, top: `${pendingText.cssY}px`, color }"
             @keydown.enter.prevent="commitText" @keydown.esc.prevent="cancelText" @blur="commitText" />
      <p v-if="isEmpty && !useUnderlay"
         class="pointer-events-none absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-ink/60"
         v-html="t('sketch.emptyHint')">
      </p>
    </div>

    <div class="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-steel">
      <label v-if="underlayProvider" class="flex cursor-pointer items-center gap-2">
        <input v-model="useUnderlay" type="checkbox" class="h-5 w-5 shrink-0 accent-blood" />
        {{ t('sketch.underlay') }}
      </label>
      <span v-if="underlayError" class="text-blood">{{ underlayError }}</span>
      <span class="pointer-coarse:hidden">{{ t('sketch.hintDesktop') }}</span>
      <span class="hidden pointer-coarse:inline">{{ t('sketch.hintTouch') }}</span>
    </div>
  </div>
</template>
