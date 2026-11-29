<script setup>
import { onMounted, ref } from 'vue'
import { getRanking } from '../api.js'
import RankingTable from '../components/RankingTable.vue'

const flights = ref([])
const loading = ref(true)
const error = ref('')

onMounted(async () => {
  try {
    flights.value = await getRanking(100)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <p class="kicker text-xs text-blood">Distance Chart</p>
  <h1 class="page-title mb-4 mt-1 text-3xl">ランキング</h1>
  <section class="flyer p-3">
    <p v-if="loading" class="py-8 text-center text-ink/60">読み込み中…</p>
    <p v-else-if="error" class="py-8 text-center text-blood">{{ error }}</p>
    <RankingTable v-else :flights="flights" />
  </section>
  <p class="mt-4 text-xs text-steel">記録をタップすると、そのフライトをもう一度見られます。</p>
</template>
