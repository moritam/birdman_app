<script setup>
import { RouterLink, RouterView } from 'vue-router'

const NAV = [
  { to: '/', label: '挑戦する', en: 'FLY' },
  { to: '/design', label: '設計する', en: 'BUILD' },
  { to: '/ranking', label: 'ランキング', en: 'CHART' },
]
</script>

<template>
  <header class="border-b-4 border-blood bg-ink text-paper">
    <nav class="mx-auto flex max-w-4xl items-center justify-between gap-3 px-4 py-3">
      <RouterLink to="/" class="flex shrink-0 flex-col leading-none">
        <span class="font-display text-base tracking-wide min-[360px]:text-lg sm:text-xl">鳥人間グランプリ</span>
        <span class="kicker mt-1 text-[10px] text-blood">Birdmen Grand Prix</span>
      </RouterLink>
      <div class="flex gap-2 whitespace-nowrap min-[360px]:gap-3 sm:gap-5">
        <RouterLink v-for="n in NAV" :key="n.to" :to="n.to"
                    class="group flex flex-col items-center py-1 leading-none text-paper/70 hover:text-paper"
                    exact-active-class="!text-paper">
          <span class="kicker text-sm sm:text-base">{{ n.en }}</span>
          <span class="mt-1 text-[10px] sm:text-[11px]">{{ n.label }}</span>
        </RouterLink>
      </div>
    </nav>
  </header>
  <main class="mx-auto max-w-4xl px-4 py-6">
    <RouterView />
  </main>
  <footer class="kicker mx-auto max-w-4xl px-4 pb-8 pt-2 text-center text-[10px] text-steel">
    Built in the garage · Judged by Claude
  </footer>
</template>
