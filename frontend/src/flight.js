// 飛行アニメーションの計算 (描画しない部分)。FlightCanvas.vue から使う。
// path: [{x: 水平距離 m, y: 高度 m}, ...] (バックエンドの physics.build_path が作る)

import { formatDistance } from './api.js'

export const RUNUP_SEC = 1.0 // プラットフォーム上の助走
export const SPLASH_SEC = 1.6 // 着水後の余韻

/** 飛んでいる時間 (秒)。長く飛んだ機体ほど長く見せるが、4〜14 秒に収める。 */
export function flightDuration(distance) {
  return Math.min(14, Math.max(4, 3 + 2.2 * Math.log10(distance + 1)))
}

/** 経過時間の割合 (0〜1) から、経路上の進み具合 (0〜1)。序盤と終盤はゆっくり見せる (急降下はそのまま)。 */
export function progress(t, failure) {
  t = Math.min(Math.max(t, 0), 1)
  if (failure === 'nosedive') return t
  return t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2
}

/** 経路上の割合 f (0〜1) の位置を線形補間で求める。 */
export function samplePath(path, f) {
  const k = Math.min(Math.max(f, 0), 1) * (path.length - 1)
  const i = Math.floor(k)
  const a = path[i], b = path[Math.min(i + 1, path.length - 1)]
  const r = k - i
  return { x: a.x + (b.x - a.x) * r, y: a.y + (b.y - a.y) * r }
}

/** 経過秒 (助走を含む) での機体の位置。t は飛行の割合 (0〜1、助走中は 0)。 */
export function positionAt(path, failure, distance, elapsed) {
  if (elapsed < RUNUP_SEC) {
    const r = Math.max(elapsed, 0) / RUNUP_SEC
    return { x: -6 + 6 * r * r, y: 10, t: 0 }
  }
  const t = Math.min((elapsed - RUNUP_SEC) / flightDuration(distance), 1)
  return { ...samplePath(path, progress(t, failure)), t }
}

// 距離の節目 (この距離を越えたら実況する)
const MILESTONES = [10, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 30000]

// 失敗の実況と、それが起きる経路上の割合 (空中分解は physics.build_path と同じ 30% 地点)
export const BREAKUP_AT = 0.3
const FAILURE_LINES = {
  stall: { f: 0.06, text: '機首が上がった…！ 失速か！？' },
  spiral: { f: 0.08, text: '旋回が止まらない！ きりもみだ！' },
  nosedive: { f: 0.05, text: '機首が下がる！ 急降下！' },
  breakup: { f: BREAKUP_AT, text: 'あっ、翼が…！ 空中分解！' },
}

/**
 * 実況テロップの台本。{ f: 経路上の割合 (0〜1) がこれを越えたら出す, text } を f の順に並べた配列。
 * 同じ記録なら必ず同じ台本になる。
 */
export function commentary({ distance, failure, aircraftType }) {
  const at = (t) => progress(t, failure) // 時間の割合 → 経路上の割合
  const lines = [{ f: 0, text: 'テイクオフ！' }]
  if (FAILURE_LINES[failure]) lines.push({ ...FAILURE_LINES[failure] })
  if (aircraftType === 'human_powered_prop' && failure === 'none' && distance > 500) {
    lines.push({ f: at(0.06), text: 'ペダルが回る！ 低空で巡航に入った！' })
  }
  // 着水の実況と重ならないよう、距離の 9 割までに越える節目だけ
  for (const m of MILESTONES) {
    if (m < distance * 0.9) lines.push({ f: m / distance, text: `${formatDistance(m).replace('.00', '')} 突破！` })
  }
  if (failure === 'none' && distance >= 100) lines.push({ f: at(0.9), text: '粘る、粘る…！' })
  lines.sort((a, b) => a.f - b.f)
  lines.push({ f: 1, text: `着水！ 記録は ${formatDistance(distance)}`, final: true })
  return lines
}

/** 経路上の割合 f の時点で、最後に始まったテロップの番号 (まだ無ければ -1)。 */
export function currentLine(lines, f) {
  let index = -1
  lines.forEach((line, i) => { if (f >= line.f) index = i })
  return index
}

/** 空中分解の破片。seed が同じなら同じ散り方になる。 */
export function debris(seed, count = 10) {
  let s = seed >>> 0 || 1
  const rand = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 2 ** 32)
  return Array.from({ length: count }, () => ({
    vx: (rand() - 0.3) * 50, vy: -(rand() * 40 + 10), spin: (rand() - 0.5) * 12,
    w: 4 + rand() * 10, h: 2 + rand() * 4,
  }))
}

/** アニメーションの時間の進み倍率。動きを減らす設定では 20 倍速にして 1 秒未満で終わらせる。 */
export function timeScale(reducedMotion) {
  return reducedMotion ? 20 : 1
}

/** OS / ブラウザの「視覚効果を減らす」設定が有効か。window が無い環境 (テストなど) では false。 */
export function prefersReducedMotion() {
  if (typeof window === 'undefined') return false
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/** 対決 (ゴースト飛行) の勝敗。mine が自分の距離、theirs が相手の距離 (どちらも m)。 */
export function versusResult(mine, theirs) {
  const diff = Math.abs(mine - theirs)
  return { outcome: mine > theirs ? 'win' : mine < theirs ? 'lose' : 'draw', diff }
}

/** 対決の勝敗を伝える文言。 */
export function versusText(mine, theirs) {
  const { outcome, diff } = versusResult(mine, theirs)
  if (outcome === 'draw') return 'まったく同距離！ 引き分け'
  return outcome === 'win' ? `${formatDistance(diff)} 差で勝利！` : `${formatDistance(diff)} 差で敗北…`
}
