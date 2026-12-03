<script setup>
import { computed, ref } from 'vue'
import { formatDistance } from '../api.js'

const props = defineProps({
  flight: { type: Object, required: true },
  // 対決中なら { opponentId, opponentName, text (勝敗の文言) }。リンクと文面が対決用になる
  versus: { type: Object, default: null },
})

const copied = ref(false)
const canNativeShare = typeof navigator !== 'undefined' && typeof navigator.share === 'function'

// リンクを貼ると、サーバーが埋め込んだ記録と機体画像がプレビュー表示される (backend/app/ogp.py)
const url = computed(() => (props.versus
  ? `${location.origin}/flights/${props.flight.id}?rival=${props.versus.opponentId}`
  : `${location.origin}/flights/${props.flight.id}`))
const versusCardUrl = computed(() => (props.versus
  ? `/api/flights/${props.flight.id}/versus-card.png?opponent=${props.versus.opponentId}`
  : ''))
const text = computed(() => {
  const f = props.flight
  if (props.versus) {
    return `⚔️ ${f.design_name} vs ${props.versus.opponentName}！ ${props.versus.text} #鳥人間グランプリ`
  }
  const from = f.glyph ? `「${f.glyph}」の字から設計した ` : ''
  return `${from}${f.design_name} が ${formatDistance(f.distance_m)} 飛んだ！（${f.rank} 位 / ${f.total} 機中）#鳥人間グランプリ`
})
const xUrl = computed(() =>
  `https://x.com/intent/post?${new URLSearchParams({ text: text.value, url: url.value })}`)

async function copyLink() {
  try {
    await navigator.clipboard.writeText(url.value)
    copied.value = true
    setTimeout(() => { copied.value = false }, 2000)
  } catch {
    window.prompt('このリンクをコピーしてください', url.value)
  }
}

async function nativeShare() {
  try {
    await navigator.share({ title: '鳥人間グランプリ', text: text.value, url: url.value })
  } catch { /* キャンセルされたときなど */ }
}
</script>

<template>
  <div class="flex flex-wrap items-center justify-center gap-2 text-sm">
    <span class="text-steel max-sm:w-full max-sm:text-center">記録をシェア:</span>
    <a :href="xUrl" target="_blank" rel="noopener noreferrer"
       class="border-2 border-paper bg-paper px-4 py-1.5 font-bold text-ink hover:bg-paper-dim">𝕏 でポスト</a>
    <button type="button" class="border-2 border-paper px-4 py-1.5 font-bold text-paper hover:bg-paper hover:text-ink"
            @click="copyLink">
      {{ copied ? '✅ コピーしました' : '🔗 リンクをコピー' }}
    </button>
    <button v-if="canNativeShare" type="button"
            class="border-2 border-paper px-4 py-1.5 font-bold text-paper hover:bg-paper hover:text-ink"
            @click="nativeShare">📤 その他</button>
    <a v-if="versus" :href="versusCardUrl" target="_blank" rel="noopener noreferrer"
       class="border-2 border-paper px-4 py-1.5 font-bold text-paper hover:bg-paper hover:text-ink">🖼 対決カード</a>
  </div>
</template>
