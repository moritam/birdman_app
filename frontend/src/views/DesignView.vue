<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { createFlight } from '../api.js'
import { PARAMS, SPAR_MATERIALS, defaultDesign, normalizeDesign } from '../design.js'
import { svgToPngFile } from '../svgToPng.js'
import BlueprintDrawing from '../components/BlueprintDrawing.vue'
import JudgingOverlay from '../components/JudgingOverlay.vue'

const router = useRouter()
const DESIGN_KEY = 'birdman.design'
const NAME_KEY = 'birdman.pilotName'

const design = ref(normalizeDesign(readJson(DESIGN_KEY)))
const pilotName = ref(readText(NAME_KEY))
const drawing = ref(null)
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

function reset() {
  design.value = { ...defaultDesign(), name: design.value.name }
}

const canSubmit = computed(() => pilotName.value.trim() && !submitting.value)

async function submit() {
  if (!canSubmit.value) return
  submitting.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    save(NAME_KEY, pilotName.value.trim())
    const file = await svgToPngFile(drawing.value.svg, 'design.png')
    const flight = await createFlight(pilotName.value.trim(), file)
    router.push({ name: 'flight', params: { id: flight.id } })
  } catch (e) {
    error.value = e.message
    fieldErrors.value = e.errors ?? {}
    submitting.value = false
  }
}
</script>

<template>
  <div class="mb-4">
    <h1 class="text-2xl font-bold">📐 機体を設計する</h1>
    <p class="mt-1 text-sm text-slate-600">
      数値を変えると設計図が描き直されます。できた設計図を審査員の Claude が採点し、飛行距離が決まります。
    </p>
  </div>

  <section class="overflow-hidden rounded-2xl shadow-sm">
    <BlueprintDrawing ref="drawing" :design="design" />
  </section>

  <form class="mt-5 space-y-5" @submit.prevent="submit">
    <div class="grid gap-5 sm:grid-cols-2">
      <fieldset class="rounded-2xl bg-white p-5 shadow-sm">
        <legend class="sr-only">機体の基本</legend>
        <h2 class="mb-3 font-bold">機体</h2>
        <label class="block text-sm font-semibold" for="design-name">機体名</label>
        <input id="design-name" v-model="design.name" maxlength="15" placeholder="例: ビワ・ウインド"
               class="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-lake-500 focus:outline-none focus:ring-2 focus:ring-lake-100" />
        <label class="mt-4 flex cursor-pointer items-center gap-2 text-sm">
          <input v-model="design.hasProp" type="checkbox" class="h-4 w-4 accent-lake-600" />
          <span><span class="font-semibold">プロペラを付ける</span>（人力プロペラ機。ペダルで漕いで巡航できる）</span>
        </label>
        <p class="mt-4 text-sm font-semibold">主桁の材料</p>
        <div class="mt-1 space-y-1">
          <label v-for="(label, key) in SPAR_MATERIALS" :key="key" class="flex cursor-pointer items-center gap-2 text-sm">
            <input v-model="design.spar" type="radio" name="spar" :value="key" class="h-4 w-4 accent-lake-600" />
            {{ label }}
          </label>
        </div>
      </fieldset>

      <fieldset v-for="(params, group) in groups" :key="group" class="rounded-2xl bg-white p-5 shadow-sm">
        <legend class="sr-only">{{ group }}</legend>
        <h2 class="mb-3 font-bold">{{ group }}</h2>
        <div v-for="p in params" :key="p.key" class="mb-4 last:mb-0">
          <div class="flex items-baseline justify-between gap-2">
            <label :for="`p-${p.key}`" class="text-sm font-semibold">{{ p.label }}</label>
            <span class="font-mono text-sm tabular-nums text-lake-700">{{ display(p) }}</span>
          </div>
          <input :id="`p-${p.key}`" v-model.number="design[p.key]" type="range" :min="p.min" :max="p.max" :step="p.step"
                 class="mt-1 w-full accent-lake-600" :aria-describedby="`h-${p.key}`" />
          <p :id="`h-${p.key}`" class="text-xs text-slate-500">{{ p.hint }}</p>
        </div>
      </fieldset>
    </div>

    <div class="flex flex-col gap-3 rounded-2xl bg-white p-5 shadow-sm sm:flex-row sm:items-end">
      <div class="flex-1">
        <label class="mb-1 block text-sm font-semibold" for="pilot">パイロット名</label>
        <input id="pilot" v-model="pilotName" maxlength="20" placeholder="例: 琵琶湖の風"
               class="w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-lake-500 focus:outline-none focus:ring-2 focus:ring-lake-100" />
        <p v-if="fieldErrors.pilot_name" class="mt-1 text-sm text-red-600">{{ fieldErrors.pilot_name }}</p>
      </div>
      <button type="button" class="rounded-xl px-4 py-3 text-sm font-bold text-slate-600 hover:bg-slate-100" @click="reset">
        初期値に戻す
      </button>
      <button type="submit" :disabled="!canSubmit"
              class="rounded-xl bg-sun px-6 py-3 text-lg font-black text-white shadow transition hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-40">
        {{ submitting ? '審査中…' : 'この設計でテイクオフ！' }}
      </button>
    </div>
    <p v-if="error" class="text-center text-sm text-red-600" role="alert">{{ error }}</p>
  </form>

  <JudgingOverlay v-if="submitting" />
</template>
