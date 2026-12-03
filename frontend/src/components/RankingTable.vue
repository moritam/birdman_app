<script setup>
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { formatDistance } from '../api.js'
import ModeBadge from './ModeBadge.vue'

const { t } = useI18n({ useScope: 'global' })

const props = defineProps({
  flights: { type: Array, required: true },
  highlightId: { type: Number, default: null },
  emptyMessage: { type: String, default: undefined },
})

const medal = (rank) => ({ 1: '🥇', 2: '🥈', 3: '🥉' })[rank] ?? rank

// 「この機体と対決」の行き先。この表の 1 位を土台に、その機体を相手 (?rival=) に指名する。
// 1 位の機体自身なら、相手は表の次の機体。比べる相手が居なければ null (リンクを出さない)
function versusTarget(f) {
  const champion = props.flights.find((x) => x.rank === 1) ?? props.flights[0]
  if (!champion) return null
  if (champion.id !== f.id) return { id: champion.id, rival: f.id }
  const other = props.flights.find((x) => x.id !== f.id)
  return other ? { id: f.id, rival: other.id } : null
}
</script>

<template>
  <p v-if="flights.length === 0" class="py-8 text-center text-ink/60">
    {{ emptyMessage ?? t('table.emptyDefault') }}
  </p>
  <ol v-else class="divide-y divide-ink/15">
    <li v-for="f in flights" :key="f.id" class="flex items-stretch" :class="{ 'bg-amber-50': f.id === highlightId }">
      <RouterLink
        :to="{ name: 'flight', params: { id: f.id } }"
        class="flex min-w-0 flex-1 items-center gap-2 px-1 py-2 hover:bg-paper sm:gap-3 sm:px-2"
      >
        <span class="w-7 shrink-0 text-center font-rock text-xl text-ink sm:w-8">{{ medal(f.rank) }}</span>
        <img :src="f.image_url" alt="" class="h-8 w-10 shrink-0 border border-ink bg-paper object-contain sm:h-10 sm:w-14" />
        <span class="min-w-0 flex-1">
          <span class="flex items-center gap-1.5">
            <span v-if="f.glyph" class="flex h-5 w-5 shrink-0 -rotate-6 items-center justify-center bg-blood text-xs font-bold leading-none text-paper"
                  :title="t('common.fromGlyph', { glyph: f.glyph })" :aria-label="t('common.fromGlyph', { glyph: f.glyph })">{{ f.glyph }}</span>
            <span class="truncate font-semibold">{{ f.design_name }}</span>
          </span>
          <span class="flex items-center gap-1.5 text-xs text-ink/60">
            <span class="truncate">{{ f.pilot_name }} ・ {{ t(`failure.${f.failure}`) }}</span>
            <ModeBadge :mode="f.mode ?? 'auto'" class="shrink-0" />
          </span>
        </span>
        <span class="shrink-0 font-rock text-lg tracking-wide text-blood tabular-nums">
          {{ formatDistance(f.distance_m) }}
        </span>
      </RouterLink>
      <RouterLink
        v-if="versusTarget(f)"
        :to="{ name: 'flight', params: { id: versusTarget(f).id }, query: { rival: versusTarget(f).rival } }"
        class="flex shrink-0 items-center px-1.5 text-base hover:bg-paper sm:px-2"
        :title="t('table.challenge', { name: f.design_name })"
        :aria-label="t('table.challenge', { name: f.design_name })"
      >⚔️</RouterLink>
    </li>
  </ol>
</template>
