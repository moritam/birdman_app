// pedal.js のテスト (npm test)
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  AUTO_RATE, MAX_TAP_RATE, SAMPLE_AIRCRAFT, autoRateAt, createAircraft, createFlight,
  effortOf, simulateFlight, staminaDelta, staminaFactor, stepFlight, tapRate,
} from './pedal.js'

const aircraft = createAircraft(SAMPLE_AIRCRAFT.scores)
const glide = simulateFlight(aircraft, () => 0)

describe('機体パラメータ', () => {
  it('採点 → 滑空比の換算がバックエンド physics.py と同じ式になる', () => {
    // サンプル機体: 加重平均 0.78 → 滑空比 = 1.5 + 23.5 * 0.78^1.6
    assert.ok(Math.abs(aircraft.quality - 0.78) < 1e-9)
    assert.ok(Math.abs(aircraft.glideRatio - (1.5 + 23.5 * 0.78 ** 1.6)) < 1e-9)
    // 静止空気中での L/D が滑空比と一致する
    assert.ok(Math.abs(aircraft.cl / aircraft.cd - aircraft.glideRatio) < 1e-9)
  })

  it('範囲外の採点は 0〜10 に丸める', () => {
    const a = createAircraft({ wing_area: 99, aspect_ratio: -5, structure: 8, weight_balance: 7, stability: 8, propulsion: 8 })
    assert.ok(a.quality <= 1 && a.glideRatio <= 25)
    assert.equal(a.wingAreaM2, 22)
  })
})

describe('連打とスタミナ', () => {
  it('連打レートには上限があり、上限を超えても推力は増えない', () => {
    assert.equal(effortOf(0), 0)
    assert.equal(effortOf(MAX_TAP_RATE), 1)
    assert.equal(effortOf(MAX_TAP_RATE * 3), 1)
    assert.equal(effortOf(-2), 0)
    const atCap = simulateFlight(aircraft, () => MAX_TAP_RATE)
    const overCap = simulateFlight(aircraft, () => MAX_TAP_RATE * 3)
    assert.equal(overCap.distance, atCap.distance)
  })

  it('タップ時刻の列から直近 1 秒のレートを数える', () => {
    const taps = [0.1, 0.5, 0.9, 1.05, 1.2]
    assert.equal(tapRate(taps, 1.2), 4) // 0.2 より後が 4 回
    assert.equal(tapRate(taps, 0.4), 1)
    assert.equal(tapRate([], 10), 0)
  })

  it('スタミナは休むと回復し、全力だと減る', () => {
    assert.ok(staminaDelta(0) > 0)
    assert.ok(staminaDelta(1) < 0)
    assert.equal(staminaFactor(1), 1)
    assert.ok(staminaFactor(0) > 0 && staminaFactor(0) < 1)
  })

  it('全力で漕ぎ続けるとスタミナが尽きる', () => {
    const mash = simulateFlight(aircraft, () => MAX_TAP_RATE)
    assert.ok(mash.samples.at(-1).stamina < 0.05)
  })
})

describe('飛行シミュレーション', () => {
  it('漕がなければ滑空だけで着水する', () => {
    assert.ok(glide.distance > 80 && glide.distance < 300)
    assert.equal(glide.samples.at(-1).y, 0)
    assert.ok(glide.duration > 5)
  })

  it('漕ぐと滑空だけより遠くへ飛ぶ', () => {
    const auto = simulateFlight(aircraft, autoRateAt)
    assert.ok(auto.distance > glide.distance * 1.5)
  })

  it('ペース配分が効く: 一定の上手なペースはおまかせより遠くへ飛び、全力連打は逆に伸びない', () => {
    const auto = simulateFlight(aircraft, autoRateAt)
    const paced = simulateFlight(aircraft, () => AUTO_RATE + 1)
    const mash = simulateFlight(aircraft, () => MAX_TAP_RATE)
    assert.ok(paced.distance > auto.distance)
    assert.ok(mash.distance < paced.distance)
  })

  it('同じ入力なら必ず同じ結果になる', () => {
    const a = simulateFlight(aircraft, () => 5)
    const b = simulateFlight(aircraft, () => 5)
    assert.equal(a.distance, b.distance)
    assert.equal(a.duration, b.duration)
  })

  it('stepFlight で 1 ステップずつ進められ、着水で終わる', () => {
    const s = createFlight(aircraft)
    stepFlight(s, 0.5, 0)
    assert.ok(s.t > 0 && s.x > 0 && !s.done)
    let guard = 0
    while (!s.done && guard++ < 60 * 120) stepFlight(s, 1 / 60, 0)
    assert.ok(s.done)
    assert.equal(s.y, 0)
    assert.ok(Math.abs(s.x - glide.distance) < 1)
  })
})
