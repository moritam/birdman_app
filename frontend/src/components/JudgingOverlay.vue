<!-- 審査中のオーバーレイ (Claude の審査は数十秒かかることがある) -->
<template>
  <div class="fixed inset-0 z-10 flex items-center justify-center bg-ink/85 p-4" role="status">
    <div class="w-full max-w-sm flyer p-6 text-center">
      <p class="kicker text-xs text-blood">Now Judging</p>
      <div class="mt-3 flex justify-center gap-1.5" aria-hidden="true">
        <span v-for="i in 5" :key="i" class="h-8 w-2 origin-bottom bg-ink motion-safe:animate-[meter_0.9s_ease-in-out_infinite]"
              :style="{ animationDelay: `${i * 0.12}s` }"></span>
      </div>
      <p class="mt-4 font-display">審査員が設計図をチェック中…</p>
      <p class="mt-1 text-sm text-ink/60">翼の形、重心、構造を見ています。30 秒ほどかかることがあります。</p>
      <slot />
    </div>
  </div>
</template>

<style>
@keyframes meter {
  0%, 100% { transform: scaleY(0.3); }
  50% { transform: scaleY(1); }
}
</style>
