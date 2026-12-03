<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { createFlightJob, getRanking } from '../api.js'
import RankingTable from '../components/RankingTable.vue'
import JudgingOverlay from '../components/JudgingOverlay.vue'

const { t } = useI18n({ useScope: 'global' })
const router = useRouter()
const NAME_KEY = 'birdman.pilotName'

// ヒーロー動画: 動きを減らす設定の人には自動再生せずポスターだけ見せる
const reducedMotion = ref(
  typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches)
const heroVideoFailed = ref(false)

const pilotName = ref(readName())
const file = ref(null)
const previewUrl = ref('')
const dragging = ref(false)
const submitting = ref(false)
const error = ref('')
const fieldErrors = ref({})
const top = ref([])

const canSubmit = computed(() => pilotName.value.trim() && file.value && !submitting.value)

function readName() {
  try { return localStorage.getItem(NAME_KEY) ?? '' } catch { return '' }
}

function setFile(f) {
  if (!f) return
  fieldErrors.value = { ...fieldErrors.value, image: undefined }
  if (!f.type.startsWith('image/')) {
    fieldErrors.value = { ...fieldErrors.value, image: t('home.errImageFile') }
    return
  }
  if (f.size > 15 * 1024 * 1024) {
    fieldErrors.value = { ...fieldErrors.value, image: t('home.errImageSize') }
    return
  }
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  file.value = f
  previewUrl.value = URL.createObjectURL(f)
}

function onDrop(e) {
  dragging.value = false
  setFile(e.dataTransfer.files[0])
}

async function submit() {
  if (!canSubmit.value) return
  submitting.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    try { localStorage.setItem(NAME_KEY, pilotName.value.trim()) } catch { /* 保存できなくても続ける */ }
    const job = await createFlightJob(pilotName.value.trim(), file.value)
    router.push({ name: 'job', params: { jobId: job.job_id } })
  } catch (e) {
    error.value = e.message
    fieldErrors.value = e.errors ?? {}
    submitting.value = false
  }
}

onMounted(async () => {
  try { top.value = await getRanking(5) } catch { /* ランキングが取れなくても投稿はできる */ }
})
onBeforeUnmount(() => { if (previewUrl.value) URL.revokeObjectURL(previewUrl.value) })
</script>

<template>
  <section class="relative overflow-hidden border-2 border-paper/20 bg-ink px-6 py-10 text-center text-paper">
    <!-- 背景のヒーロー動画 (装飾。読み込めない・動きを減らす設定ではポスター画像) -->
    <video v-if="!reducedMotion && !heroVideoFailed"
           class="absolute inset-0 h-full w-full object-cover" aria-hidden="true"
           autoplay muted loop playsinline preload="metadata" poster="/assets/hero-flight.jpg">
      <source src="/assets/hero-flight.webm" type="video/webm" />
      <source src="/assets/hero-flight.mp4" type="video/mp4" @error="heroVideoFailed = true" />
    </video>
    <img v-else src="/assets/hero-flight.jpg" alt="" aria-hidden="true"
         class="absolute inset-0 h-full w-full object-cover" />
    <!-- 文字を読みやすくする暗い幕 -->
    <div aria-hidden="true" class="absolute inset-0 bg-ink/60"></div>
    <!-- 背景の大きな英字 (ポスターの刷り) -->
    <span aria-hidden="true"
          class="kicker pointer-events-none absolute inset-x-0 top-1/2 -translate-y-1/2 select-none text-[22vw] leading-none text-blood/25 sm:text-[160px]">Birdmen</span>
    <div class="relative">
      <p class="kicker text-xs text-blood">Lake Biwa · 10m Platform</p>
      <h1 class="mt-3 font-display text-3xl leading-tight sm:text-5xl" v-html="t('home.heroTitle')"></h1>
      <p class="mx-auto mt-4 max-w-xl text-sm text-paper/75">
        {{ t('home.heroText') }}
      </p>
      <RouterLink to="/design"
                  class="mt-5 inline-block border-2 border-paper px-4 py-2 text-sm font-bold hover:bg-paper hover:text-ink">
        {{ t('home.noDesign') }}
      </RouterLink>
    </div>
  </section>

  <form class="mt-6 grid gap-5 flyer p-5 sm:grid-cols-2" @submit.prevent="submit">
    <div>
      <label class="mb-1 block text-sm font-semibold" for="image">{{ t('home.designLabel') }}</label>
      <label
        for="image"
        class="flex aspect-[4/3] cursor-pointer items-center justify-center overflow-hidden rounded-sm border-2 border-dashed text-center transition"
        :class="dragging ? 'border-blood bg-paper' : 'border-ink hover:border-blood'"
        @dragover.prevent="dragging = true"
        @dragleave="dragging = false"
        @drop.prevent="onDrop"
      >
        <img v-if="previewUrl" :src="previewUrl" :alt="t('home.imageAlt')" class="h-full w-full bg-paper object-contain" />
        <span v-else class="px-4 text-sm text-ink/60">
          <span class="block text-4xl" aria-hidden="true">📐</span>
          <span class="pointer-coarse:hidden">{{ t('home.dropClick') }}<br />{{ t('home.dropDrag') }}<br /></span>
          <span class="hidden pointer-coarse:inline">{{ t('home.dropTap') }}<br />{{ t('home.dropNote') }}<br /></span>
          <span class="text-xs">{{ t('home.formatNote') }}</span>
        </span>
      </label>
      <input id="image" type="file" accept="image/png,image/jpeg,image/gif,image/webp" class="sr-only"
             @change="setFile($event.target.files[0])" />
      <p v-if="fieldErrors.image" class="mt-1 text-sm text-blood">{{ fieldErrors.image }}</p>
    </div>

    <div class="flex flex-col">
      <label class="mb-1 block text-sm font-semibold" for="pilot">{{ t('home.pilotName') }}</label>
      <input id="pilot" v-model="pilotName" maxlength="20" :placeholder="t('home.pilotPlaceholder')"
             class="border-2 border-ink bg-paper px-3 py-2 focus:border-blood focus:outline-none focus:ring-2 focus:ring-paper-dim" />
      <p v-if="fieldErrors.pilot_name" class="mt-1 text-sm text-blood">{{ fieldErrors.pilot_name }}</p>

      <ul class="mt-4 space-y-1 text-xs text-ink/60">
        <li>{{ t('home.tip1') }}</li>
        <li>{{ t('home.tip2') }}</li>
        <li>{{ t('home.tip3') }}</li>
        <li>{{ t('home.tip4') }}</li>
      </ul>

      <button type="submit" :disabled="!canSubmit"
              class="mt-auto btn-blood px-4 py-3 text-lg  disabled:cursor-not-allowed disabled:opacity-40 max-sm:mt-6">
        {{ submitting ? t('common.judging') : t('home.takeoff') }}
      </button>
      <p v-if="error" class="mt-2 text-sm text-blood" role="alert">{{ error }}</p>
    </div>
  </form>

  <section class="mt-6 flyer p-4">
    <div class="mb-2 flex items-baseline justify-between">
      <h2 class="font-bold">{{ t('home.top5') }}</h2>
      <RouterLink to="/ranking" class="-my-2 px-2 py-2 text-sm text-blood hover:underline">{{ t('home.viewAll') }}</RouterLink>
    </div>
    <RankingTable :flights="top" />
  </section>

  <JudgingOverlay v-if="submitting" />
</template>
