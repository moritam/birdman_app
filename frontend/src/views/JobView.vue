<!-- 審査ジョブの待ち画面。裏の審査が終わるまでポーリングし、終わったら記録ページへ移る -->
<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { getFlightJob, primeFlightCache } from '../api.js'
import { pollJob } from '../job.js'
import JudgingOverlay from '../components/JudgingOverlay.vue'

const props = defineProps({ jobId: { type: String, required: true } })
const router = useRouter()
const { t } = useI18n({ useScope: 'global' })

const error = ref('')
const elapsed = ref(0)
let stopped = false // 画面を離れたらポーリングをやめる
let timer = null

onMounted(async () => {
  const startedAt = Date.now()
  timer = setInterval(() => { elapsed.value = Math.floor((Date.now() - startedAt) / 1000) }, 500)
  try {
    // 画面を離れたら次の取得で打ち切る (pollJob は error を見て止まる)
    const job = await pollJob(
      async () => (stopped ? { status: 'error', flight: null, error: '' } : getFlightJob(props.jobId)),
    )
    if (stopped) return
    if (job.status === 'done') {
      primeFlightCache(job.flight)
      router.replace({ name: 'flight', params: { id: job.flight.id } })
    } else {
      error.value = job.error || t('job.failed')
    }
  } catch (e) {
    if (!stopped) error.value = e.status === 404 ? t('job.notFound') : e.message
  } finally {
    clearInterval(timer)
  }
})

onBeforeUnmount(() => {
  stopped = true
  clearInterval(timer)
})
</script>

<template>
  <section v-if="error" class="mx-auto mt-10 max-w-md flyer p-6 text-center">
    <p class="kicker text-xs text-blood">Judging Failed</p>
    <p class="mt-3 text-blood" role="alert">{{ error }}</p>
    <div class="mt-5 flex justify-center gap-3 text-sm">
      <RouterLink to="/" class="btn-blood px-4 py-2">{{ t('job.toHome') }}</RouterLink>
      <RouterLink to="/design" class="border-2 border-ink px-4 py-2 font-bold hover:bg-ink hover:text-paper">{{ t('job.toDesign') }}</RouterLink>
    </div>
  </section>
  <JudgingOverlay v-else>
    <p class="mt-3 text-xs tabular-nums text-ink/60">{{ t('job.elapsed', { sec: elapsed }) }}</p>
  </JudgingOverlay>
</template>
