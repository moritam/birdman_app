<!-- 審査中のオーバーレイ (Claude の審査は数十秒かかることがある) -->
<template>
  <div class="fixed inset-0 z-10 flex items-center justify-center bg-lake-900/70 p-4" role="status">
    <div class="w-full max-w-sm rounded-2xl bg-white p-6 text-center shadow-xl">
      <div class="text-5xl motion-safe:animate-bounce" aria-hidden="true">🧐</div>
      <p class="mt-3 font-bold">審査員が設計図をチェック中…</p>
      <p class="mt-1 text-sm text-slate-500">翼の形、重心、構造を見ています。30 秒ほどかかることがあります。</p>
    </div>
  </div>
</template>
