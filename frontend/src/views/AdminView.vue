<script setup>
import { ref } from 'vue'
import { getAdminStats } from '../api.js'

const TOKEN_KEY = 'birdman.adminToken'
const load = () => { try { return sessionStorage.getItem(TOKEN_KEY) ?? '' } catch { return '' } }

const token = ref(load())
const stats = ref(null)
const loading = ref(false)
const error = ref('')

async function show() {
  if (!token.value.trim()) { error.value = '運営者トークンを入力してください。'; return }
  loading.value = true
  error.value = ''
  try {
    stats.value = await getAdminStats(token.value.trim())
    try { sessionStorage.setItem(TOKEN_KEY, token.value.trim()) } catch { /* 保存できなくても表示はできる */ }
  } catch (e) {
    stats.value = null
    error.value = e.status === 401 ? '認証に失敗しました。トークンを確認してください。'
      : e.status === 404 ? 'この機能は無効です (サーバーに運営者トークンが設定されていません)。'
      : e.message
  } finally {
    loading.value = false
  }
}

const percent = (rate) => `${(rate * 100).toFixed(1)} %`

if (token.value) show() // 再訪時は保存済みのトークンですぐ表示する
</script>

<template>
  <p class="kicker text-xs text-blood">Control Panel</p>
  <h1 class="page-title mb-4 mt-1 text-3xl">運営用の計器盤</h1>

  <form class="flyer mb-4 flex flex-wrap items-end gap-3 p-3" @submit.prevent="show">
    <label class="flex-1 text-sm text-ink">
      運営者トークン
      <input v-model="token" type="password" autocomplete="off"
             class="mt-1 block w-full border-2 border-ink/40 bg-white px-2 py-1.5" />
    </label>
    <button type="submit" :disabled="loading"
            class="border-2 border-blood bg-blood px-5 py-1.5 font-bold text-paper disabled:opacity-50">表示</button>
  </form>

  <p v-if="error" class="mb-4 text-blood" role="alert">{{ error }}</p>
  <p v-else-if="loading" class="mb-4 text-paper/70">読み込み中…</p>

  <template v-if="stats">
    <section class="flyer mb-4 p-3 text-ink">
      <h2 class="kicker mb-2 text-sm text-blood">直近 30 日の合計</h2>
      <dl class="grid grid-cols-3 gap-2 text-center">
        <div><dt class="text-xs">投稿</dt><dd class="text-2xl font-bold">{{ stats.totals.posts }}</dd></div>
        <div><dt class="text-xs">審査実行</dt><dd class="text-2xl font-bold">{{ stats.totals.judge_calls }}</dd></div>
        <div><dt class="text-xs">キャッシュ命中率</dt><dd class="text-2xl font-bold">{{ percent(stats.totals.cache_hit_rate) }}</dd></div>
      </dl>
      <h3 class="mt-4 text-sm font-bold">モデル別の審査回数</h3>
      <p v-if="!stats.models.length" class="text-sm text-ink/60">まだ審査の記録がありません。</p>
      <ul v-else class="text-sm">
        <li v-for="m in stats.models" :key="m.model" class="flex justify-between border-b border-ink/10 py-1">
          <span class="break-all">{{ m.model || '(不明)' }}</span><span>{{ m.judge_calls }} 回</span>
        </li>
      </ul>
    </section>

    <section class="flyer p-3 text-ink">
      <h2 class="kicker mb-2 text-sm text-blood">日ごと (UTC)</h2>
      <p v-if="!stats.days.length" class="py-4 text-center text-ink/60">この期間の記録はまだありません。</p>
      <table v-else class="w-full text-sm">
        <thead>
          <tr class="border-b-2 border-ink/40 text-right">
            <th class="py-1 text-left">日付</th><th>投稿</th><th>審査</th><th>キャッシュ</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in [...stats.days].reverse()" :key="d.date" class="border-b border-ink/10 text-right">
            <td class="py-1 text-left">{{ d.date }}</td><td>{{ d.posts }}</td><td>{{ d.judge_calls }}</td><td>{{ d.cache_hits }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </template>
</template>
