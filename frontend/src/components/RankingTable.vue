<script setup>
import { RouterLink } from 'vue-router'
import { formatDistance, FAILURE_LABELS } from '../api.js'

defineProps({
  flights: { type: Array, required: true },
  highlightId: { type: Number, default: null },
})

const medal = (rank) => ({ 1: '🥇', 2: '🥈', 3: '🥉' })[rank] ?? rank
</script>

<template>
  <p v-if="flights.length === 0" class="py-8 text-center text-slate-500">
    まだ記録がありません。最初のフライトに挑戦しましょう！
  </p>
  <ol v-else class="divide-y divide-slate-100">
    <li v-for="f in flights" :key="f.id">
      <RouterLink
        :to="{ name: 'flight', params: { id: f.id } }"
        class="flex items-center gap-3 px-2 py-2 hover:bg-lake-50"
        :class="{ 'bg-amber-50': f.id === highlightId }"
      >
        <span class="w-8 shrink-0 text-center text-lg font-bold text-slate-600">{{ medal(f.rank) }}</span>
        <img :src="f.image_url" alt="" class="h-10 w-14 shrink-0 rounded border border-slate-200 bg-white object-contain" />
        <span class="min-w-0 flex-1">
          <span class="block truncate font-semibold">{{ f.design_name }}</span>
          <span class="block truncate text-xs text-slate-500">
            {{ f.pilot_name }} ・ {{ FAILURE_LABELS[f.failure] }}
          </span>
        </span>
        <span class="shrink-0 font-mono text-base font-bold text-lake-700 tabular-nums">
          {{ formatDistance(f.distance_m) }}
        </span>
      </RouterLink>
    </li>
  </ol>
</template>
