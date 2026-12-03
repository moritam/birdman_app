<script setup>
import { watch } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { saveLocale } from './i18n.js'

const { t, locale } = useI18n({ useScope: 'global' })

const NAV = [
  { to: '/', key: 'fly', en: 'FLY' },
  { to: '/design', key: 'build', en: 'BUILD' },
  { to: '/ranking', key: 'chart', en: 'CHART' },
]

const LANGS = [
  { value: 'ja', label: '日本語' },
  { value: 'en', label: 'English' },
]

watch(locale, (l) => {
  saveLocale(l)
  document.documentElement.lang = l
}, { immediate: true })
</script>

<template>
  <header class="border-b-4 border-blood bg-ink text-paper">
    <nav class="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-x-3 gap-y-2 px-4 py-3">
      <RouterLink to="/" class="flex shrink-0 flex-col leading-none">
        <span class="font-display text-base tracking-wide min-[360px]:text-lg sm:text-xl">{{ t('app.title') }}</span>
        <span class="kicker mt-1 text-[10px] text-blood">{{ t('app.titleSub') }}</span>
      </RouterLink>
      <div class="flex items-center gap-2 whitespace-nowrap min-[360px]:gap-3 sm:gap-5">
        <RouterLink v-for="n in NAV" :key="n.to" :to="n.to"
                    class="group flex flex-col items-center py-1 leading-none text-paper/70 hover:text-paper"
                    exact-active-class="!text-paper">
          <span class="kicker text-sm sm:text-base">{{ n.en }}</span>
          <span class="mt-1 text-[10px] sm:text-[11px]">{{ t(`app.nav.${n.key}`) }}</span>
        </RouterLink>
        <div class="flex border border-paper/40" role="group" :aria-label="t('app.langLabel')">
          <button v-for="l in LANGS" :key="l.value" type="button" :aria-pressed="locale === l.value"
                  class="px-2 py-1.5 text-[11px] leading-none transition"
                  :class="locale === l.value ? 'bg-paper font-bold text-ink' : 'text-paper/70 hover:text-paper'"
                  @click="locale = l.value">{{ l.label }}</button>
        </div>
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
