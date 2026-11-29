<script setup>
import { computed, ref } from 'vue'
import { formatDistance } from '../api.js'

const props = defineProps({ flight: { type: Object, required: true } })

const copied = ref(false)
const canNativeShare = typeof navigator !== 'undefined' && typeof navigator.share === 'function'

// リンクを貼ると、サーバーが埋め込んだ記録と機体画像がプレビュー表示される (backend/app/ogp.py)
const url = computed(() => `${location.origin}/flights/${props.flight.id}`)
const text = computed(() => {
  const f = props.flight
  return `${f.design_name} が ${formatDistance(f.distance_m)} 飛んだ！（${f.rank} 位 / ${f.total} 機中）#鳥人間グランプリ`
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
    <span class="text-slate-500">記録をシェア:</span>
    <a :href="xUrl" target="_blank" rel="noopener noreferrer"
       class="rounded-full bg-slate-900 px-4 py-1.5 font-bold text-white hover:bg-slate-700">𝕏 でポスト</a>
    <button type="button" class="rounded-full border border-slate-300 bg-white px-4 py-1.5 font-bold text-slate-700 hover:bg-slate-50"
            @click="copyLink">
      {{ copied ? '✅ コピーしました' : '🔗 リンクをコピー' }}
    </button>
    <button v-if="canNativeShare" type="button"
            class="rounded-full border border-slate-300 bg-white px-4 py-1.5 font-bold text-slate-700 hover:bg-slate-50"
            @click="nativeShare">📤 その他</button>
  </div>
</template>
