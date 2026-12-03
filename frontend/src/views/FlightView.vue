<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { formatDistance, getFlight, getRanking } from '../api.js'
import { versusText } from '../flight.js'
import NotFoundView from './NotFoundView.vue'
import FlightCanvas from '../components/FlightCanvas.vue'
import ModeBadge from '../components/ModeBadge.vue'
import ScoreRadar from '../components/ScoreRadar.vue'
import ShareButtons from '../components/ShareButtons.vue'

const props = defineProps({ id: { type: String, required: true } })
const route = useRoute()
const { t, locale } = useI18n({ useScope: 'global' })

const flight = ref(null)
const error = ref('')
const notFound = ref(false)
const landed = ref(false)
const replayKey = ref(0)
// ゴースト: 並べて飛ばす相手の機体。?rival={id} で指名でき、無ければランキングの上位
// (自分が 1 位なら 2 位) を自動で選ぶ。指名された対決は最初からゴーストを表示する
const rival = ref(null)
const namedRival = ref(false)
const withGhost = ref(false)
const ghost = computed(() => (withGhost.value && rival.value
  ? { path: rival.value.path, distance: rival.value.distance_m, failure: rival.value.failure,
      scores: rival.value.evaluation?.scores ?? {}, label: namedRival.value ? rival.value.design_name : t('flight.rankPlace', { rank: rival.value.rank }) }
  : null))
// 対決の勝敗 (ゴースト表示中だけ意味がある)
const versus = computed(() => (rival.value
  ? { text: versusText(flight.value.distance_m, rival.value.distance_m, locale.value) }
  : null))

const SCORE_KEYS = ['wing_area', 'aspect_ratio', 'structure', 'weight_balance', 'stability', 'propulsion']

// 差分の基準: 改良元 (親) があれば親、無ければ同じパイロットの前回の記録 (どちらも無いときは null)
const baseFlight = computed(() => flight.value?.parent ?? flight.value?.previous ?? null)
function scoreDiff(key) {
  const prev = baseFlight.value?.scores?.[key]
  if (prev == null) return null
  return (ev.value.scores?.[key] ?? 0) - prev
}
function diffText(d) {
  return d > 0 ? `+${d}` : `${d}`
}
const distanceDiff = computed(() => {
  const p = baseFlight.value
  return p ? flight.value.distance_m - p.distance_m : null
})

const ev = computed(() => flight.value?.evaluation ?? {})
const rankMessage = computed(() => {
  const r = flight.value?.rank
  if (r === 1) return t('flight.rank1')
  if (r <= 3) return t('flight.rankPodium', { rank: r })
  if (r <= 10) return t('flight.rankTop10', { rank: r })
  return t('flight.rankOther', { rank: r })
})

watch(() => [props.id, route.query.rival], async ([id, rivalId]) => {
  flight.value = null
  error.value = ''
  notFound.value = false
  landed.value = false
  rival.value = null
  namedRival.value = false
  withGhost.value = false
  try {
    flight.value = await getFlight(id)
    loadRival(flight.value, rivalId)
    document.title = t('flight.pageTitle', { name: flight.value.design_name, distance: formatDistance(flight.value.distance_m) })
  } catch (e) {
    error.value = e.message
    notFound.value = e.status === 404
  }
}, { immediate: true })

async function loadRival(f, rivalId) {
  // 指名された相手 (?rival={id}) を優先する。取れなければ自動選択に切り替える
  if (rivalId != null && Number(rivalId) !== f.id) {
    try {
      const detail = await getFlight(Number(rivalId))
      if (flight.value?.id === f.id) {
        rival.value = detail
        namedRival.value = true
        withGhost.value = true
      }
      return
    } catch { /* 指名された相手が取れなくても、自動選択で比べられる */ }
  }
  try {
    const top = (await getRanking(2)).find((r) => r.id !== f.id)
    if (!top) return
    const detail = await getFlight(top.id)
    if (flight.value?.id === f.id) rival.value = { ...detail, rank: top.rank }
  } catch { /* 比べる相手が取れなくても、自分の飛行は見られる */ }
}

function toggleGhost() {
  withGhost.value = !withGhost.value
  replay()
}

function replay() {
  landed.value = false
  replayKey.value++
}
</script>

<template>
  <NotFoundView v-if="notFound" :message="error" />
  <p v-else-if="error" class="flyer p-8 text-center text-blood">{{ error }}</p>
  <p v-else-if="!flight" class="p-8 text-center text-steel">{{ t('common.loading') }}</p>

  <template v-else>
    <div class="mb-3 flex items-baseline justify-between gap-x-2 gap-y-1 max-sm:flex-col">
      <h1 class="page-title min-w-0 break-words text-2xl">{{ flight.design_name }}</h1>
      <span class="shrink-0 text-sm text-steel">{{ t('flight.pilotLabel') }}
        <RouterLink :to="{ name: 'pilot', params: { name: flight.pilot_name } }" class="font-bold text-blood underline">{{ flight.pilot_name }}</RouterLink>
      </span>
    </div>

    <FlightCanvas
      :key="replayKey"
      :path="flight.path"
      :distance="flight.distance_m"
      :failure="flight.failure"
      :wind-ms="flight.wind_ms"
      :scores="ev.scores ?? {}"
      :glyph="flight.glyph ?? ''"
      :aircraft-type="flight.aircraft_type"
      :seed="flight.id"
      :ghost="ghost"
      @finished="landed = true"
    />

    <!-- アニメーションの文字代替。landed を待たずに、記録と講評の要点を常に読めるようにする -->
    <section :aria-label="t('flight.summaryLabel')" class="flyer mt-5 p-4 text-sm leading-relaxed">
      <p>
        {{ t('flight.summaryLead') }}<strong>{{ formatDistance(flight.distance_m) }}</strong>{{ t('flight.summaryRank', { message: rankMessage, total: flight.total }) }}
      </p>
      <p>
        {{ t('flight.summaryDetail', { type: t(`type.${flight.aircraft_type}`), failure: t(`failure.${flight.failure}`), windLabel: t(flight.wind_ms >= 0 ? 'wind.tailwind' : 'wind.headwind'), wind: Math.abs(flight.wind_ms).toFixed(1) }) }}
      </p>
      <p v-if="ev.strengths?.length">{{ t('flight.strengthsShort') }} {{ ev.strengths[0] }}</p>
      <p v-if="ev.weaknesses?.length">{{ t('flight.weaknessesShort') }} {{ ev.weaknesses[0] }}</p>
    </section>

    <p v-if="flight.similar_to" class="flyer mt-5 p-4 text-sm">
      {{ t('flight.similarWarning') }}
      <RouterLink :to="`/flights/${flight.similar_to.flight_id}`" class="font-bold text-blood underline">{{ t('flight.similarLink') }}</RouterLink>
    </p>

    <Transition enter-from-class="opacity-0 translate-y-4" enter-active-class="transition duration-500">
      <section v-if="landed" class="mt-5 space-y-5">
        <div v-if="withGhost && versus" class="flyer p-5 text-center">
          <p class="text-sm font-semibold text-ink/60">{{ t('flight.versusTitle') }}</p>
          <p class="mt-1 font-rock text-3xl tracking-wide text-blood">{{ versus.text }}</p>
          <p class="mt-1 text-sm text-ink/70">
            {{ t('flight.versusOpponent') }}
            <RouterLink :to="`/flights/${rival.id}`" class="font-bold text-blood underline">{{ rival.design_name }}</RouterLink>
            （{{ formatDistance(rival.distance_m) }}）
          </p>
        </div>

        <div class="flyer p-6 text-center">
          <p class="text-sm font-semibold text-ink/60">{{ t('flight.recordLabel') }}</p>
          <p class="font-rock text-6xl tabular-nums tracking-wide text-blood">{{ formatDistance(flight.distance_m) }}</p>
          <p v-if="baseFlight" class="mt-1 text-sm text-ink/70">
            <template v-if="flight.parent">
              {{ t('flight.parentBefore') }}<RouterLink :to="`/flights/${flight.parent.id}`" class="font-bold text-blood underline">{{ flight.parent.design_name }}</RouterLink>{{ t('flight.parentAfter') }}
            </template>
            <template v-else>
              {{ t('flight.prevBefore') }}<RouterLink :to="`/flights/${flight.previous.id}`" class="font-bold text-blood underline">{{ flight.previous.design_name }}</RouterLink>{{ t('flight.prevAfter') }}
            </template>
            <span class="font-bold tabular-nums" :class="distanceDiff > 0 ? 'text-emerald-700' : distanceDiff < 0 ? 'text-rose-700' : ''">{{ distanceDiff >= 0 ? '+' : '-' }}{{ formatDistance(Math.abs(distanceDiff)) }}</span>
          </p>
          <p v-if="flight.children?.length" class="mt-1 text-sm text-ink/70">
            {{ t('flight.childrenLabel') }}
            <template v-for="(child, i) in flight.children" :key="child.id">
              <span v-if="i > 0">、</span><RouterLink :to="`/flights/${child.id}`" class="font-bold text-blood underline">{{ child.design_name }}</RouterLink>
            </template>
          </p>
          <p class="mt-2 text-lg font-bold">{{ rankMessage }}<span class="whitespace-nowrap text-sm font-normal text-ink/60">{{ t('flight.outOf', { total: flight.total }) }}</span></p>
          <div class="mt-3 flex flex-wrap justify-center gap-2 text-xs">
            <ModeBadge :mode="flight.mode ?? 'auto'" class="px-3 py-1" />
            <span v-if="flight.glyph" class="border border-blood bg-blood px-3 py-1 font-bold text-paper">{{ t('common.fromGlyph', { glyph: flight.glyph }) }}</span>
            <span class="border border-ink px-3 py-1">{{ t(`type.${flight.aircraft_type}`) }}</span>
            <span class="border border-ink px-3 py-1" :class="flight.failure === 'none' ? 'bg-ink text-paper' : 'bg-blood text-paper'">
              {{ t(`failure.${flight.failure}`) }}
            </span>
            <span class="border border-ink px-3 py-1">
              {{ t(flight.wind_ms >= 0 ? 'wind.tailwind' : 'wind.headwind') }} {{ Math.abs(flight.wind_ms).toFixed(1) }} m/s
            </span>
          </div>
        </div>

        <ShareButtons :flight="flight"
                      :versus="withGhost && rival ? { opponentId: rival.id, opponentName: rival.design_name, text: versus.text } : null" />

        <div class="grid gap-5 sm:grid-cols-2">
          <div class="flyer p-5">
            <h2 class="mb-3 font-bold">{{ t('flight.judgeTitle') }}</h2>
            <p class="whitespace-pre-wrap text-sm leading-relaxed">{{ ev.judge_comment }}</p>
            <div v-if="ev.strengths?.length" class="mt-4">
              <h3 class="text-xs font-semibold text-emerald-700">{{ t('flight.strengths') }}</h3>
              <ul class="mt-1 list-outside list-disc space-y-1 pl-5 text-sm">
                <li v-for="s in ev.strengths" :key="s">{{ s }}</li>
              </ul>
            </div>
            <div v-if="ev.weaknesses?.length" class="mt-3">
              <h3 class="text-xs font-semibold text-rose-700">{{ t('flight.weaknesses') }}</h3>
              <ul class="mt-1 list-outside list-disc space-y-1 pl-5 text-sm">
                <li v-for="s in ev.weaknesses" :key="s">{{ s }}</li>
              </ul>
            </div>
          </div>

          <div class="flyer p-5">
            <h2 class="mb-3 font-bold">{{ t('flight.scoresTitle') }}</h2>
            <ScoreRadar :current="ev.scores ?? {}" :previous="baseFlight?.scores ?? null" class="mx-auto mb-4 max-w-xs" />
            <dl class="space-y-2">
              <div v-for="key in SCORE_KEYS" :key="key" class="flex items-center gap-2 text-sm">
                <dt class="w-24 shrink-0 text-ink/60">{{ t(`score.${key}`) }}</dt>
                <dd v-if="key === 'propulsion' && flight.aircraft_type === 'glider'" class="text-ink/60">{{ t('flight.notApplicable') }}</dd>
                <dd v-else class="h-3 flex-1 overflow-hidden bg-paper-dim">
                  <div class="h-full bg-blood" :style="{ width: `${(ev.scores?.[key] ?? 0) * 10}%` }"></div>
                </dd>
                <span v-if="key !== 'propulsion' || flight.aircraft_type !== 'glider'" class="w-6 text-right font-mono tabular-nums">{{ ev.scores?.[key] ?? 0 }}</span>
                <span v-if="key !== 'propulsion' || flight.aircraft_type !== 'glider'" class="w-7 text-right font-mono text-xs tabular-nums"
                      :class="scoreDiff(key) > 0 ? 'text-emerald-700' : scoreDiff(key) < 0 ? 'text-rose-700' : 'text-ink/30'">
                  {{ scoreDiff(key) ? diffText(scoreDiff(key)) : '' }}
                </span>
              </div>
            </dl>
            <img :src="flight.image_url" :alt="t('flight.designAlt')" class="mt-4 max-h-56 w-full border-2 border-ink bg-paper object-contain" />
          </div>
        </div>

        <div class="flex flex-wrap justify-center gap-3">
          <button type="button" @click="replay" class="border-2 border-paper px-4 py-2 font-bold text-paper hover:bg-paper hover:text-ink">
            {{ t('flight.replay') }}
          </button>
          <button v-if="rival" type="button" :aria-pressed="withGhost" @click="toggleGhost"
                  class="border-2 border-paper px-4 py-2 font-bold hover:bg-paper hover:text-ink"
                  :class="withGhost ? 'bg-paper text-ink' : 'text-paper'">
            👻 {{ withGhost ? t('flight.ghostOff') : namedRival ? t('flight.flyAlongsideNamed', { name: rival.design_name }) : t('flight.flyAlongsideRank', { rank: rival.rank }) }}
          </button>
          <RouterLink :to="{ name: 'design', query: { parent: flight.id } }" class="btn-blood px-4 py-2 ">{{ t('flight.improve') }}</RouterLink>
          <RouterLink to="/" class="border-2 border-paper px-4 py-2 font-bold text-paper hover:bg-paper hover:text-ink">{{ t('flight.challengeAnother') }}</RouterLink>
          <RouterLink to="/ranking" class="border-2 border-paper px-4 py-2 font-bold text-paper hover:bg-paper hover:text-ink">{{ t('flight.ranking') }}</RouterLink>
        </div>
      </section>
    </Transition>
  </template>
</template>
