// radar.js のテスト (npm test)
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { SCORE_KEYS, radarPoints } from './radar.js'

const parse = (s) => s.split(' ').map((p) => p.split(',').map(Number))
const all = (v) => Object.fromEntries(SCORE_KEYS.map((k) => [k, v]))
const dist = ([x, y], cx = 100, cy = 100) => Math.hypot(x - cx, y - cy)

describe('radarPoints', () => {
  it('点が 6 つある', () => {
    assert.equal(parse(radarPoints(all(5), 100, 100, 80)).length, 6)
  })

  it('全 10 なら頂点は半径上にあり、最初の軸は真上', () => {
    const pts = parse(radarPoints(all(10), 100, 100, 80))
    for (const p of pts) assert.ok(Math.abs(dist(p) - 80) < 0.05)
    assert.ok(Math.abs(pts[0][0] - 100) < 0.05 && pts[0][1] < 100)
  })

  it('頂点は時計回りに並ぶ (2 番目の軸は右上)', () => {
    const pts = parse(radarPoints(all(10), 100, 100, 80))
    assert.ok(pts[1][0] > 100 && pts[1][1] < 100)
  })

  it('全 0 や値なしなら中心に集まる', () => {
    for (const s of [all(0), {}, null]) {
      for (const p of parse(radarPoints(s, 100, 100, 80))) assert.ok(dist(p) < 0.05)
    }
  })

  it('値が大きいほど中心から遠い', () => {
    const d = (v) => dist(parse(radarPoints({ ...all(0), structure: v }, 100, 100, 80))[2])
    assert.ok(d(2) < d(5) && d(5) < d(9))
  })
})
