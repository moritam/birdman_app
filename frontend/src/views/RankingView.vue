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
  <h1 class="mb-4 text-2xl font-bold">🏆 ランキング</h1>
  <section class="rounded-xl bg-white p-3 shadow-sm">
    <p v-if="loading" class="py-8 text-center text-slate-500">読み込み中…</p>
    <p v-else-if="error" class="py-8 text-center text-red-600">{{ error }}</p>
    <RankingTable v-else :flights="flights" />
  </section>
  <p class="mt-3 text-xs text-slate-500">記録をタップすると、そのフライトをもう一度見られます。</p>
</template>
