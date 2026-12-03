// 連打プロトタイプの物理モデル (時間ステップ型シミュレーション)。
// バックエンド physics.py は「採点 → 距離」の一発計算だが、プロトタイプでは
// 飛行中にプレイヤーが関与できるよう、揚力・抗力・重力に「漕ぐ推力」を足した
// 質点モデルを 1 ステップずつ進める。採点 → 滑空比の換算は physics.py と同じ式。
// 描画は PedalProtoView.vue 側で、このモジュールは計算だけを行う。

export const PLATFORM_HEIGHT_M = 10.0 // physics.py と同じ発射台の高さ
export const MAX_TAP_RATE = 8 // 連打レートの有効上限 (回/秒)。これ以上叩いても推力は増えない

const GRAVITY = 9.81
const AIR_DENSITY = 1.225
const MAX_PEDAL_POWER_W = 650 // 全力で漕いだときの脚力 (ゲーム寄りの値)
const PROP_EFFICIENCY = 0.85
const MAX_THRUST_N = 130 // 低速時の推力の上限 (発進で無限に加速しないため)
const STAMINA_DRAIN = 0.055 // 全力 (effort=1) を続けたときの 1 秒あたりの減少量
const STAMINA_RECOVER = 0.045 // まったく漕がないときの 1 秒あたりの回復量
const SUBSTEP_DT = 1 / 240 // 内部積分の刻み (秒)

// physics.py の WEIGHTS / quality_of と同じ
const WEIGHTS = {
  wing_area: 0.15,
  aspect_ratio: 0.25,
  structure: 0.20,
  weight_balance: 0.20,
  stability: 0.20,
}

const clampScore = (v) => Math.max(0, Math.min(10, Math.trunc(Number(v) || 0)))

/** プロトタイプ用の固定サンプル機体 (人力プロペラ機)。審査・投稿とは切り離す。 */
export const SAMPLE_AIRCRAFT = {
  name: 'SP-01 ペダル号',
  aircraftType: 'human_powered_prop',
  scores: {
    wing_area: 8,
    aspect_ratio: 8,
    structure: 8,
    weight_balance: 7,
    stability: 8,
    propulsion: 8,
  },
}

/** 採点からシミュレーション用の機体パラメータを作る。 */
export function createAircraft(scores) {
  const quality = Object.entries(WEIGHTS)
    .reduce((sum, [k, w]) => sum + clampScore(scores[k]) * w, 0) / 10
  // physics.py と同じ式: 滑空比 = 1.5 + 23.5 * quality^1.6
  const glideRatio = 1.5 + 23.5 * quality ** 1.6
  const cl = 1.0
  return {
    quality,
    glideRatio,
    massKg: 80,
    wingAreaM2: 12 + 10 * (clampScore(scores.wing_area) / 10),
    cl,
    cd: cl / glideRatio, // 静止空気中での L/D が滑空比と一致するよう決める
    propulsion: clampScore(scores.propulsion) / 10,
  }
}

/** 連打レート (回/秒) → こぎ具合 0.0〜1.0。上限を超えた分は切り捨てる。 */
export function effortOf(ratePerSec) {
  return Math.min(Math.max(ratePerSec, 0), MAX_TAP_RATE) / MAX_TAP_RATE
}

/** タップ時刻の列から、直近 windowSec 秒間の連打レート (回/秒) を数える。 */
export function tapRate(taps, now, windowSec = 1) {
  const from = now - windowSec
  let count = 0
  for (const t of taps) if (t > from && t <= now) count++
  return count / windowSec
}

/** スタミナ係数: 満タンで 1.0、空でも 0.3 は残る (完全に失速させない遊び心)。 */
export function staminaFactor(stamina) {
  return 0.3 + 0.7 * stamina
}

/** 1 秒あたりのスタミナ変化量。緩めると回復し、全力だと減る。 */
export function staminaDelta(effort) {
  return STAMINA_RECOVER * (1 - effort) - STAMINA_DRAIN * effort ** 2
}

/** おまかせ (自動) パイロット: 一定のペースで漕ぎ続ける。
 *  プレイヤーが上手にペース配分すれば、これより遠くへ飛べる設定にしてある。 */
export const AUTO_RATE = 3.5 // 回/秒 (effort 0.4375)
export function autoRateAt() {
  return AUTO_RATE
}

/** 飛行状態を作る。発射台 (高度 10m) から初速つきでスタートする。 */
export function createFlight(aircraft) {
  return {
    aircraft,
    t: 0,
    x: 0,
    y: PLATFORM_HEIGHT_M,
    vx: 7.5,
    vy: 0,
    stamina: 1,
    effort: 0,
    thrust: 0,
    done: false,
  }
}

function stepOnce(s, dt, ratePerSec) {
  const a = s.aircraft
  const effort = effortOf(ratePerSec)
  s.effort = effort
  s.stamina = Math.max(0, Math.min(1, s.stamina + staminaDelta(effort) * dt))

  const v = Math.max(Math.hypot(s.vx, s.vy), 0.1)
  const theta = Math.atan2(s.vy, s.vx)
  const q = 0.5 * AIR_DENSITY * v * v * a.wingAreaM2
  const lift = q * a.cl
  const drag = q * a.cd
  // 推力: 脚力 (W) をプロペラ効率で割り、速度で割って力にする。推進スコアも効く
  const power = MAX_PEDAL_POWER_W * effort * staminaFactor(s.stamina)
    * (0.4 + 0.6 * a.propulsion)
  const thrust = Math.min((power * PROP_EFFICIENCY) / Math.max(v, 3), MAX_THRUST_N)
  s.thrust = thrust

  const cos = Math.cos(theta)
  const sin = Math.sin(theta)
  const ax = ((thrust - drag) * cos - lift * sin) / a.massKg
  const ay = ((thrust - drag) * sin + lift * cos) / a.massKg - GRAVITY
  s.vx += ax * dt
  s.vy += ay * dt
  s.x += s.vx * dt
  s.y += s.vy * dt
  s.t += dt
  if (s.y <= 0) {
    s.y = 0
    s.done = true
  }
}

/** 飛行状態を dt 秒進める (内部では細かく刻む)。ratePerSec はその間の連打レート。 */
export function stepFlight(s, dt, ratePerSec) {
  let rest = dt
  while (rest > 1e-9 && !s.done) {
    const h = Math.min(SUBSTEP_DT, rest)
    stepOnce(s, h, ratePerSec)
    rest -= h
  }
  return s
}

/**
 * 頭から最後まで一気にシミュレーションする (おまかせ比較とテスト用)。
 * rateAt: 経過秒 → 連打レート (回/秒) の関数。
 * 戻り値: { distance, duration, maxAltitude, samples } (samples は 0.25 秒ごとの状態)
 */
export function simulateFlight(aircraft, rateAt, { dt = 1 / 60, maxTime = 300 } = {}) {
  const s = createFlight(aircraft)
  const samples = [{ t: 0, x: 0, y: s.y, v: Math.hypot(s.vx, s.vy), stamina: 1 }]
  let maxAltitude = s.y
  let since = 0
  while (!s.done && s.t < maxTime) {
    stepFlight(s, dt, rateAt(s.t))
    maxAltitude = Math.max(maxAltitude, s.y)
    since += dt
    if (since >= 0.25 || s.done) {
      samples.push({
        t: s.t,
        x: s.x,
        y: s.y,
        v: Math.hypot(s.vx, s.vy),
        stamina: s.stamina,
      })
      since = 0
    }
  }
  return { distance: s.x, duration: s.t, maxAltitude, samples }
}

/**
 * タップログ (シミュレーション時刻の列) から飛行を再現する。
 * サーバー (backend/app/pedal.py の simulate_taps) と同じ計算で、記録の検証に使う。
 */
export function simulateWithTaps(aircraft, taps) {
  return simulateFlight(aircraft, (t) => tapRate(taps, t))
}
