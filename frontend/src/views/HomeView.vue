<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { createFlight, getRanking } from '../api.js'
import RankingTable from '../components/RankingTable.vue'

const router = useRouter()
const NAME_KEY = 'birdman.pilotName'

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
    fieldErrors.value = { ...fieldErrors.value, image: '画像ファイルを選んでください。' }
    return
  }
  if (f.size > 15 * 1024 * 1024) {
    fieldErrors.value = { ...fieldErrors.value, image: '画像は 15MB 以下にしてください。' }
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
    const flight = await createFlight(pilotName.value.trim(), file.value)
    router.push({ name: 'flight', params: { id: flight.id } })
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
  <section class="overflow-hidden rounded-2xl bg-gradient-to-b from-sky-300 via-sky-200 to-lake-100 px-6 py-8 text-center shadow-sm">
    <p class="text-sm font-semibold tracking-widest text-lake-700">琵琶湖・高さ 10m のプラットフォームから</p>
    <h1 class="mt-1 text-3xl font-black text-lake-900 sm:text-4xl">あなたの機体は、どこまで飛ぶ？</h1>
    <p class="mt-3 text-sm text-slate-700">
      機体の設計図（手描きスケッチでも OK）を投稿すると、審査員の Claude が翼や構造を採点し、<br class="hidden sm:inline" />
      推定飛行距離を計算します。
    </p>
  </section>

  <form class="mt-6 grid gap-5 rounded-2xl bg-white p-5 shadow-sm sm:grid-cols-2" @submit.prevent="submit">
    <div>
      <label class="mb-1 block text-sm font-semibold" for="image">設計図</label>
      <label
        for="image"
        class="flex aspect-[4/3] cursor-pointer items-center justify-center overflow-hidden rounded-xl border-2 border-dashed text-center transition"
        :class="dragging ? 'border-lake-500 bg-lake-50' : 'border-slate-300 hover:border-lake-500'"
        @dragover.prevent="dragging = true"
        @dragleave="dragging = false"
        @drop.prevent="onDrop"
      >
        <img v-if="previewUrl" :src="previewUrl" alt="選んだ設計図" class="h-full w-full bg-white object-contain" />
        <span v-else class="px-4 text-sm text-slate-500">
          <span class="block text-4xl" aria-hidden="true">📐</span>
          クリックして画像を選ぶ<br />またはここにドラッグ&amp;ドロップ<br />
          <span class="text-xs">PNG / JPEG / GIF / WebP・15MB まで</span>
        </span>
      </label>
      <input id="image" type="file" accept="image/png,image/jpeg,image/gif,image/webp" class="sr-only"
             @change="setFile($event.target.files[0])" />
      <p v-if="fieldErrors.image" class="mt-1 text-sm text-red-600">{{ fieldErrors.image }}</p>
    </div>

    <div class="flex flex-col">
      <label class="mb-1 block text-sm font-semibold" for="pilot">パイロット名</label>
      <input id="pilot" v-model="pilotName" maxlength="20" placeholder="例: 琵琶湖の風"
             class="rounded-lg border border-slate-300 px-3 py-2 focus:border-lake-500 focus:outline-none focus:ring-2 focus:ring-lake-100" />
      <p v-if="fieldErrors.pilot_name" class="mt-1 text-sm text-red-600">{{ fieldErrors.pilot_name }}</p>

      <ul class="mt-4 space-y-1 text-xs text-slate-500">
        <li>✈️ 翼が大きく細長いほど、よく滑空します</li>
        <li>🔩 構造が弱いと空中分解することも</li>
        <li>🚲 プロペラ付きの人力機なら km 単位の大記録も！</li>
        <li>🌬️ 当日の風（追い風・向かい風）も記録に影響します</li>
      </ul>

      <button type="submit" :disabled="!canSubmit"
              class="mt-auto rounded-xl bg-sun px-4 py-3 text-lg font-black text-white shadow transition hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-40 max-sm:mt-6">
        {{ submitting ? '審査中…' : 'テイクオフ！' }}
      </button>
      <p v-if="error" class="mt-2 text-sm text-red-600" role="alert">{{ error }}</p>
    </div>
  </form>

  <section class="mt-6 rounded-2xl bg-white p-4 shadow-sm">
    <div class="mb-2 flex items-baseline justify-between">
      <h2 class="font-bold">🏆 トップ 5</h2>
      <RouterLink to="/ranking" class="text-sm text-lake-600 hover:underline">すべて見る</RouterLink>
    </div>
    <RankingTable :flights="top" />
  </section>

  <!-- 審査中のオーバーレイ (Claude の審査は数十秒かかることがある) -->
  <div v-if="submitting" class="fixed inset-0 z-10 flex items-center justify-center bg-lake-900/70 p-4" role="status">
    <div class="w-full max-w-sm rounded-2xl bg-white p-6 text-center shadow-xl">
      <div class="text-5xl motion-safe:animate-bounce" aria-hidden="true">🧐</div>
      <p class="mt-3 font-bold">審査員が設計図をチェック中…</p>
      <p class="mt-1 text-sm text-slate-500">翼の形、重心、構造を見ています。30 秒ほどかかることがあります。</p>
    </div>
  </div>
</template>
