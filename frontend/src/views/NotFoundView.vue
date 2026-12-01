<script setup>
import { RouterLink } from 'vue-router'

defineProps({ message: { type: String, default: 'ページが見つかりません。' } })
</script>

<template>
  <div class="flyer p-8 text-center">
    <p class="kicker text-sm text-blood">Lost in the lake</p>
    <p class="mt-2 text-lg font-bold">{{ message }}</p>
    <div class="mt-6 flex flex-wrap justify-center gap-3">
      <RouterLink to="/" class="btn-blood px-4 py-2">挑戦する</RouterLink>
      <RouterLink to="/ranking" class="border-2 border-ink px-4 py-2 font-bold hover:bg-ink hover:text-paper">ランキングを見る</RouterLink>
    </div>
  </div>
</template>
