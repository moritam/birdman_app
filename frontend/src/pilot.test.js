// pilot.js のテスト (npm test)
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { flattenLineages, trendPoints } from './pilot.js'

const flights = (...distances) => distances.map((d, i) => ({ id: i + 1, distance_m: d }))
const parse = (s) => s.split(' ').map((p) => p.split(',').map(Number))

describe('距離の推移', () => {
  it('記録の数だけ点があり、x は古い順に等間隔で増える', () => {
    const pts = parse(trendPoints(flights(10, 30, 20, 40), 300, 100, 10))
    assert.equal(pts.length, 4)
    assert.equal(pts[0][0], 10)
    assert.equal(pts[3][0], 290)
    const step = pts[1][0] - pts[0][0]
    assert.ok(pts.every((p, i) => i === 0 || Math.abs(p[0] - pts[i - 1][0] - step) < 0.05))
  })

  it('最大距離の点が最も上 (y が最小)、0 は下端', () => {
    const pts = parse(trendPoints(flights(10, 40, 0), 300, 100, 10))
    assert.equal(pts[1][1], 10)
    assert.equal(Math.min(...pts.map((p) => p[1])), pts[1][1])
    assert.equal(pts[2][1], 90)
  })

  it('空なら空文字列、1 件なら中央の 1 点', () => {
    assert.equal(trendPoints([], 300, 100, 10), '')
    assert.equal(trendPoints(flights(25), 300, 100, 10), '150,10')
  })

  it('最大距離が 0 でも破綻しない (すべて下端)', () => {
    const pts = parse(trendPoints(flights(0, 0), 300, 100, 10))
    assert.equal(pts.length, 2)
    assert.ok(pts.every(([x, y]) => Number.isFinite(x) && y === 90))
  })
})

describe('系譜の平坦化', () => {
  const node = (id, distance_m, children = []) => ({ id, design_name: `機${id}`, distance_m, children })

  it('v1 → v2 → v3 のチェーンが、世代と親の距離つきの行になる', () => {
    const rows = flattenLineages([node(1, 100, [node(2, 150, [node(3, 120)])])])
    assert.deepEqual(rows.map((r) => [r.id, r.version, r.depth, r.parent_distance_m]), [
      [1, 1, 0, null],
      [2, 2, 1, 100],
      [3, 3, 2, 150],
    ])
    assert.ok(rows.every((r) => !('children' in r))) // 行には木の入れ子を持たせない
  })

  it('枝分かれした改良版は同じ世代になり、系譜ごとに番号が振られる', () => {
    const rows = flattenLineages([
      node(1, 100, [node(2, 150), node(3, 90)]),
      node(4, 50, [node(5, 80)]),
    ])
    assert.deepEqual(rows.map((r) => [r.id, r.lineage, r.version]), [
      [1, 0, 1], [2, 0, 2], [3, 0, 2],
      [4, 1, 1], [5, 1, 2],
    ])
  })

  it('空や undefined でも空の配列', () => {
    assert.deepEqual(flattenLineages([]), [])
    assert.deepEqual(flattenLineages(undefined), [])
    assert.deepEqual(flattenLineages(null), [])
  })
})
