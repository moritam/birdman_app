<script setup>
import { RouterLink } from 'vue-router'
import { formatDistance, FAILURE_LABELS } from '../api.js'

defineProps({
  flights: { type: Array, required: true },
  highlightId: { type: Number, default: null },
  emptyMessage: { type: String, default: undefined },
})

const medal = (rank) => ({ 1: '🥇', 2: '🥈', 3: '🥉' })[rank] ?? rank
</script>

<template>
  <p v-if="flights.length === 0" class="py-8 text-center text-ink/60">
    {{ emptyMessage ?? 'まだ記録がありません。最初のフライトに挑戦しましょう！' }}
  </p>
  <ol v-else class="divide-y divide-ink/15">
    <li v-for="f in flights" :key="f.id">
      <RouterLink
        :to="{ name: 'flight', params: { id: f.id } }"
        class="flex items-center gap-3 px-2 py-2 hover:bg-paper"
        :class="{ 'bg-amber-50': f.id === highlightId }"
      >
        <span class="w-8 shrink-0 text-center font-rock text-xl text-ink">{{ medal(f.rank) }}</span>
        <img :src="f.image_url" alt="" class="h-10 w-14 shrink-0 border border-ink bg-paper object-contain" />
        <span class="min-w-0 flex-1">
          <span class="flex items-center gap-1.5">
            <span v-if="f.glyph" class="flex h-5 w-5 shrink-0 -rotate-6 items-center justify-center bg-blood text-xs font-bold leading-none text-paper"
                  :title="`「${f.glyph}」から設計`" :aria-label="`「${f.glyph}」から設計`">{{ f.glyph }}</span>
            <span class="truncate font-semibold">{{ f.design_name }}</span>
          </span>
          <span class="block truncate text-xs text-ink/60">
            {{ f.pilot_name }} ・ {{ FAILURE_LABELS[f.failure] }}
          </span>
        </span>
        <span class="shrink-0 font-rock text-lg tracking-wide text-blood tabular-nums">
          {{ formatDistance(f.distance_m) }}
        </span>
      </RouterLink>
    </li>
  </ol>
</template>
