<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { createFlightJob, getFlight } from '../api.js'
import { PARAMS, SPAR_MATERIALS, defaultDesign, normalizeDesign } from '../design.js'
import { svgToCanvas, svgToPngFile } from '../svgToPng.js'
import { designFromGlyph, firstGrapheme, measureGlyph } from '../glyph.js'
import BlueprintDrawing from '../components/BlueprintDrawing.vue'
import JudgingOverlay from '../components/JudgingOverlay.vue'
import SketchPad from '../components/SketchPad.vue'

const router = useRouter()
const route = useRoute()
const DESIGN_KEY = 'birdman.design'
const NAME_KEY = 'birdman.pilotName'
const MODE_KEY = 'birdman.designMode'
const GLYPH_KEY = 'birdman.glyph'

const design = ref(normalizeDesign(readJson(DESIGN_KEY)))
const pilotName = ref(readText(NAME_KEY))
const drawing = ref(null)
const sketch = ref(null)
const sketchEmpty = ref(true)
const MODES = [
  { value: 'glyph', label: '🔤 文字から設計', short: '🔤 文字から' },
  { value: 'params', label: '🎚️ スライダーで設計', short: '🎚️ スライダー' },
  { value: 'sketch', label: '✍️ 手描きで設計', short: '✍️ 手描き' },
]
const savedMode = readText(MODE_KEY)
const mode = ref(MODES.some((m) => m.value === savedMode) ? savedMode : 'params') // 'glyph' | 'params' | 'sketch'
const submitting = ref(false)
const error = ref('')
const fieldErrors = ref({})

function readJson(key) {
  try { return JSON.parse(localStorage.getItem(key) ?? 'null') } catch { return null }
}
function readText(key) {
  try { return localStorage.getItem(key) ?? '' } catch { return '' }
}
function save(key, value) {
  try { localStorage.setItem(key, value) } catch { /* 保存できなくても設計は続けられる */ }
}

// 次に来たとき (「改良して再挑戦」) も同じ設計から始められるよう保存する
watch(design, (d) => save(DESIGN_KEY, JSON.stringify(d)), { deep: true })
watch(mode, (m) => save(MODE_KEY, m))

// 手描きの下書き用に、スライダーで作った設計図を画像にする
const blueprintUnderlay = () => svgToCanvas(drawing.value.svg)

const groups = computed(() => {
  const result = {}
  for (const p of PARAMS) {
    if (p.onlyProp && !design.value.hasProp) continue
    ;(result[p.group] ??= []).push(p)
  }
  return result
})

function display(p) {
  const v = design.value[p.key]
  const digits = p.step < 0.1 ? 2 : p.step < 1 ? 1 : 0
  return `${v.toFixed(digits)}${p.unit ? ` ${p.unit}` : ''}`
}

// ---------- 文字から設計 ----------
const GLYPH_EXAMPLES = ['風', '鳥', '翔', '一', '口', '大', '火', '雷', 'A', '★']
const glyphInput = ref('')
// 文字から作った機体の文字。スライダーで微調整しても「文字から設計」の機体として扱う
const glyphChar = ref(readText(GLYPH_KEY))
watch(glyphChar, (c) => save(GLYPH_KEY, c))
const glyphReasons = ref([])
const glyphError = ref('')
const previousDesign = ref(null)

function designFromChar(text) {
  const char = firstGrapheme(text)
  glyphError.value = ''
  if (!char) {
    glyphError.value = '文字を 1 文字入力してください。'
    return
  }
  const features = measureGlyph(char)
  if (!features) {
    glyphError.value = `「${char}」は形が読み取れませんでした。別の文字でお試しください。`
    return
  }
  const { design: next, reasons } = designFromGlyph(char, features)
  if (!glyphChar.value) previousDesign.value = { ...design.value } // 文字から作る前の設計に戻せるようにする
  design.value = next
  glyphInput.value = char
  glyphChar.value = char
  glyphReasons.value = reasons
}

function undoGlyph() {
  design.value = previousDesign.value
  previousDesign.value = null
  glyphChar.value = ''
  glyphReasons.value = []
}

function reset() {
  design.value = { ...defaultDesign(), name: design.value.name }
  glyphChar.value = ''
  glyphReasons.value = []
}

// 手描きは文字の形から作った図面ではないので、印を付けない
const submitGlyph = computed(() => (mode.value === 'sketch' ? '' : glyphChar.value))

// ---------- 改良元の記録 (系譜) ----------
// 記録ページの「設計を改良する」から来たとき、?parent={id} で改良元が引き継がれる
const parentFlight = ref(null)
watch(() => route.query.parent, async (parent) => {
  parentFlight.value = null
  const id = Number(parent)
  if (!Number.isInteger(id) || id <= 0) return
  try {
    parentFlight.value = await getFlight(id)
  } catch { /* 改良元が取れなくても、通常の投稿はできる */ }
}, { immediate: true })
// 系譜に残るのは、改良元と同じパイロット名で投稿したときだけ (サーバー側でも同じ検査がある)
const submitParentId = computed(() => (parentFlight.value
  && parentFlight.value.pilot_name === pilotName.value.trim() ? parentFlight.value.id : null))

const canSubmit = computed(() =>
  pilotName.value.trim() && !submitting.value && !(mode.value === 'sketch' && sketchEmpty.value))

async function submit() {
  if (!canSubmit.value) return
  submitting.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    save(NAME_KEY, pilotName.value.trim())
    const file = mode.value === 'sketch'
      ? await sketch.value.toFile()
      : await svgToPngFile(drawing.value.svg, 'design.png')
    const job = await createFlightJob(pilotName.value.trim(), file, submitGlyph.value, submitParentId.value)
    router.push({ name: 'job', params: { jobId: job.job_id } })
  } catch (e) {
    error.value = e.message
    fieldErrors.value = e.errors ?? {}
    submitting.value = false
  }
}
</script>

<template>
  <div class="mb-4">
    <p class="kicker text-xs text-blood">Garage Works</p>
    <h1 class="page-title mt-1 text-3xl">機体を設計する</h1>
    <p class="mt-2 text-sm text-paper/70">
      好きな文字 1 文字から機体を発想するか、スライダーで数値を決めるか、手描きで自由に描いて設計図を作ります。できた設計図を審査員の Claude が採点し、飛行距離が決まります。
    </p>
  </div>

  <div class="mb-4 grid grid-cols-3 flyer p-1 sm:inline-flex" role="tablist" aria-label="設計のしかた">
    <button v-for="m in MODES" :key="m.value" type="button" role="tab" :aria-selected="mode === m.value"
            class="whitespace-nowrap rounded-lg px-1 py-2.5 text-[13px] font-bold transition sm:px-4 sm:py-2 sm:text-sm"
            :class="mode === m.value ? 'bg-ink text-paper' : 'text-ink/60 hover:bg-paper-dim'"
            :aria-label="m.label" @click="mode = m.value">
      <span class="sm:hidden">{{ m.short }}</span><span class="max-sm:hidden">{{ m.label }}</span>
    </button>
  </div>

  <!-- 文字から設計: 文字の形を測って、設計の数値に置き換える (src/glyph.js) -->
  <section v-show="mode === 'glyph'" class="mb-5 flyer p-5">
    <form class="flex flex-col gap-4 sm:flex-row sm:items-center" @submit.prevent="designFromChar(glyphInput)">
      <div class="flex h-28 w-28 shrink-0 items-center justify-center self-center border-2 border-ink bg-ink text-7xl leading-none text-paper"
           aria-hidden="true">{{ glyphChar || '？' }}</div>
      <div class="flex-1">
        <label for="glyph" class="block text-sm font-semibold">好きな文字を 1 文字</label>
        <div class="mt-1 flex gap-2">
          <input id="glyph" v-model="glyphInput" maxlength="8" autocomplete="off" placeholder="例: 風"
                 class="w-24 border-2 border-ink bg-paper px-3 py-2 text-center text-2xl focus:border-blood focus:outline-none" />
          <button type="submit" class="btn-blood px-4 py-2 text-sm">この文字で設計する</button>
        </div>
        <div class="mt-2 flex flex-wrap gap-1.5">
          <button v-for="c in GLYPH_EXAMPLES" :key="c" type="button"
                  class="h-10 w-10 border border-ink text-lg hover:bg-ink hover:text-paper sm:h-8 sm:w-8 sm:text-base"
                  :aria-label="`「${c}」で設計する`" @click="designFromChar(c)">{{ c }}</button>
        </div>
        <p class="mt-2 text-xs text-ink/60">
          字の形を測って機体にします。横に広い字は翼が長く、「口」のように囲まれた形があればプロペラ機に。同じ字なら、いつも同じ機体になります。
        </p>
        <p v-if="glyphError" class="mt-1 text-sm text-blood" role="alert">{{ glyphError }}</p>
      </div>
    </form>

    <div v-if="glyphReasons.length" class="mt-4 border-t-2 border-ink pt-4">
      <h2 class="kicker text-xs text-blood">Reading the glyph</h2>
      <ul class="mt-2 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
        <li v-for="r in glyphReasons" :key="r.feature" class="flex flex-wrap gap-x-2">
          <span class="whitespace-nowrap text-ink/60">{{ r.feature }} <span aria-hidden="true">→</span></span><span class="font-bold">{{ r.result }}</span>
        </li>
      </ul>
      <div class="mt-3 flex flex-wrap gap-2 text-sm">
        <button type="button" class="border-2 border-ink px-3 py-1.5 font-bold hover:bg-ink hover:text-paper" @click="mode = 'params'">
          🎚️ スライダーで微調整する
        </button>
        <button v-if="previousDesign" type="button" class="px-3 py-1.5 text-ink/70 hover:bg-paper-dim" @click="undoGlyph">
          文字から作る前の設計に戻す
        </button>
      </div>
    </div>
  </section>

  <!-- スライダーの図面は、手描きの下書きにも使うので隠すだけにする -->
  <section v-show="mode !== 'sketch'" class="overflow-hidden rounded-sm">
    <BlueprintDrawing ref="drawing" :design="design" :glyph="glyphChar" />
  </section>
  <SketchPad v-show="mode === 'sketch'" ref="sketch" v-model:empty="sketchEmpty" :underlay-provider="blueprintUnderlay" />

  <form class="mt-5 space-y-5" @submit.prevent="submit">
    <div v-show="mode === 'params'" class="grid gap-5 sm:grid-cols-2">
      <fieldset class="flyer p-5">
        <legend class="sr-only">機体の基本</legend>
        <h2 class="mb-3 font-bold">機体</h2>
        <label class="block text-sm font-semibold" for="design-name">機体名</label>
        <input id="design-name" v-model="design.name" maxlength="15" placeholder="例: ビワ・ウインド"
               class="mt-1 w-full border-2 border-ink bg-paper px-3 py-2 focus:border-blood focus:outline-none focus:ring-2 focus:ring-paper-dim" />
        <label class="mt-4 flex cursor-pointer items-center gap-2 py-1 text-sm">
          <input v-model="design.hasProp" type="checkbox" class="h-5 w-5 shrink-0 accent-blood" />
          <span><span class="font-semibold">プロペラを付ける</span>（人力プロペラ機。ペダルで漕いで巡航できる）</span>
        </label>
        <p class="mt-4 text-sm font-semibold">主桁の材料</p>
        <div class="mt-1 space-y-1">
          <label v-for="(label, key) in SPAR_MATERIALS" :key="key" class="flex cursor-pointer items-center gap-2 py-1.5 text-sm">
            <input v-model="design.spar" type="radio" name="spar" :value="key" class="h-5 w-5 accent-blood" />
            {{ label }}
          </label>
        </div>
      </fieldset>

      <fieldset v-for="(params, group) in groups" :key="group" class="flyer p-5">
        <legend class="sr-only">{{ group }}</legend>
        <h2 class="mb-3 font-bold">{{ group }}</h2>
        <div v-for="p in params" :key="p.key" class="mb-4 last:mb-0">
          <div class="flex items-baseline justify-between gap-2">
            <label :for="`p-${p.key}`" class="text-sm font-semibold">{{ p.label }}</label>
            <span class="font-mono text-sm tabular-nums text-ink">{{ display(p) }}</span>
          </div>
          <input :id="`p-${p.key}`" v-model.number="design[p.key]" type="range" :min="p.min" :max="p.max" :step="p.step"
                 class="slider mt-1 w-full accent-blood" :aria-describedby="`h-${p.key}`" />
          <p :id="`h-${p.key}`" class="text-xs text-ink/60">{{ p.hint }}</p>
        </div>
      </fieldset>
    </div>

    <p v-if="parentFlight" class="flyer p-4 text-sm">
      🧬 <RouterLink :to="`/flights/${parentFlight.id}`" class="font-bold text-blood underline">{{ parentFlight.design_name }}</RouterLink>
      （{{ parentFlight.pilot_name }}）の改良版を設計しています。
      <span v-if="submitParentId">このまま投稿すると、系譜に「改良版」として残ります。</span>
      <span v-else>パイロット名を改良元と同じにすると、系譜に残ります。</span>
    </p>

    <div class="flex flex-col gap-3 flyer p-5 sm:flex-row sm:items-end">
      <div class="flex-1">
        <label class="mb-1 block text-sm font-semibold" for="pilot">パイロット名</label>
        <input id="pilot" v-model="pilotName" maxlength="20" placeholder="例: 琵琶湖の風"
               class="w-full border-2 border-ink bg-paper px-3 py-2 focus:border-blood focus:outline-none focus:ring-2 focus:ring-paper-dim" />
        <p v-if="fieldErrors.pilot_name" class="mt-1 text-sm text-blood">{{ fieldErrors.pilot_name }}</p>
      </div>
      <button v-if="mode === 'params'" type="button" class="rounded-sm px-4 py-3 text-sm font-bold text-ink/60 hover:bg-paper-dim" @click="reset">
        初期値に戻す
      </button>
      <button type="submit" :disabled="!canSubmit"
              class="btn-blood px-6 py-3 text-lg  disabled:cursor-not-allowed disabled:opacity-40">
        {{ submitting ? '審査中…' : 'この設計でテイクオフ！' }}
      </button>
    </div>
    <p v-if="mode === 'sketch' && sketchEmpty" class="text-center text-sm text-steel">
      キャンバスに機体を描くと、テイクオフできるようになります。
    </p>
    <p v-if="error" class="text-center text-sm text-blood" role="alert">{{ error }}</p>
  </form>

  <JudgingOverlay v-if="submitting" />
</template>
