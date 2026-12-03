// aircraftArt.js のテスト (npm test)。描画そのものではなく、スコア → 形の換算を確かめる
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { aircraftShape } from './aircraftArt.js'

const base = { wing_area: 5, aspect_ratio: 5, structure: 5, weight_balance: 5, stability: 5, propulsion: 5 }

describe('機体イラストの形', () => {
  it('翼のスコアが高いほど主翼が長くなる', () => {
    const low = aircraftShape({ ...base, wing_area: 1, aspect_ratio: 1 })
    const high = aircraftShape({ ...base, wing_area: 10, aspect_ratio: 10 })
    assert.ok(high.wing > low.wing)
    assert.equal(high.wing, 1)
    assert.equal(low.wing, 0.1)
  })

  it('推進スコアが高いほどプロペラが大きくなる', () => {
    assert.equal(aircraftShape({ ...base, propulsion: 0 }).prop, 0)
    assert.equal(aircraftShape({ ...base, propulsion: 10 }).prop, 1)
  })

  it('安定性が高いほど尾翼が大きくなる', () => {
    assert.ok(aircraftShape({ ...base, stability: 9 }).tail > aircraftShape({ ...base, stability: 2 }).tail)
  })

  it('スコアが無くても既定の形になる', () => {
    const s = aircraftShape({})
    assert.equal(s.wing, 0)
    assert.equal(s.prop, 0)
    assert.equal(s.tail, 0)
    assert.deepEqual(aircraftShape(), s)
  })

  it('範囲外のスコアは 0〜10 に丸める', () => {
    const s = aircraftShape({ wing_area: 99, aspect_ratio: -5, propulsion: 42, stability: 10 })
    assert.equal(s.wing, 0.5)
    assert.equal(s.prop, 1)
    assert.equal(s.tail, 1)
  })
})
