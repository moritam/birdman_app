<script setup>
import { RouterLink, RouterView } from 'vue-router'
</script>

<template>
  <header class="bg-lake-900 text-white">
    <nav class="mx-auto flex max-w-4xl items-center justify-between px-4 py-3">
      <RouterLink to="/" class="flex items-center gap-2 text-lg font-bold tracking-wide">
        <span aria-hidden="true">🛩️</span> 鳥人間グランプリ
      </RouterLink>
      <div class="flex gap-4 text-sm">
        <RouterLink to="/" class="hover:text-lake-100" active-class="underline underline-offset-4">挑戦する</RouterLink>
        <RouterLink to="/ranking" class="hover:text-lake-100" active-class="underline underline-offset-4">ランキング</RouterLink>
      </div>
    </nav>
  </header>
  <main class="mx-auto max-w-4xl px-4 py-6">
    <RouterView />
  </main>
</template>
