<script setup>
import { RouterLink } from 'vue-router'
import { useI18n } from 'vue-i18n'

const { t } = useI18n({ useScope: 'global' })
defineProps({ message: { type: String, default: '' } })
</script>

<template>
  <div class="flyer p-8 text-center">
    <p class="kicker text-sm text-blood">Lost in the lake</p>
    <p class="mt-2 text-lg font-bold">{{ message || t('notfound.message') }}</p>
    <div class="mt-6 flex flex-wrap justify-center gap-3">
      <RouterLink to="/" class="btn-blood px-4 py-2">{{ t('app.nav.fly') }}</RouterLink>
      <RouterLink to="/ranking" class="border-2 border-ink px-4 py-2 font-bold hover:bg-ink hover:text-paper">{{ t('notfound.viewRanking') }}</RouterLink>
    </div>
  </div>
</template>
