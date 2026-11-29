// design.js のテスト (Node 組み込みのテストランナーで実行: npm test)
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { PARAMS, PILOT_KG, SPAR_MATERIALS, defaultDesign, normalizeDesign, specs } from './design.js'

const close = (actual, expected, tol = 1e-6) =>
  assert.ok(Math.abs(actual - expected) <= tol, `${actual} は ${expected} に近いはず (許容 ${tol})`)

// 公式とは独立に、翼弦の分布を数値積分して MAC とその前縁位置を求める
function numericMac(d) {
  const half = d.span / 2
  const tip = d.rootChord * d.taper
  const sweep = (d.rootChord - tip) / 4
  const n = 100_000
  let area = 0, c2 = 0, xc = 0
  for (let i = 0; i < n; i++) {
    const y = ((i + 0.5) / n) * half
    const c = d.rootChord + (tip - d.rootChord) * (y / half)
    const xLe = sweep * (y / half)
    const dy = half / n
    area += c * dy
    c2 += c * c * dy
    xc += xLe * c * dy
  }
  return { mac: c2 / area, macLeadingEdge: xc / area, halfArea: area }
}

describe('specs', () => {
  it('初期設計の値を手計算と比べる', () => {
    const s = specs(defaultDesign()) // 翼幅 24m・翼根 1.0m・テーパー 0.6
    close(s.tipChord, 0.6)
    close(s.wingArea, 19.2)
    close(s.aspectRatio, 30)
    close(s.mac, (2 / 3) * (1 + 0.6 + 0.36) / 1.6)
    close(s.tailArea, 3 * (3 / 4.5))
    close(s.tailVolume, (2.0 * 4.5) / (19.2 * s.mac))
    assert.equal(s.totalKg, 35 + PILOT_KG)
    close(s.wingLoading, 95 / 19.2)
  })

  for (const taper of [0.3, 0.45, 0.6, 0.8, 1.0]) {
    it(`MAC とその位置が数値積分と一致する (テーパー比 ${taper})`, () => {
      const d = { ...defaultDesign(), span: 30, rootChord: 1.2, taper }
      const s = specs(d)
      const n = numericMac(d)
      close(s.mac, n.mac, 1e-6)
      close(s.macLeadingEdge, n.macLeadingEdge, 1e-6)
      close(s.wingArea, 2 * n.halfArea, 1e-6)
    })
  }

  it('長方形の翼では MAC は翼弦そのもので、前縁は後退しない', () => {
    const s = specs({ ...defaultDesign(), taper: 1, rootChord: 0.9 })
    close(s.mac, 0.9)
    close(s.macLeadingEdge, 0)
    close(s.tipSweep, 0)
  })

  it('重心は MAC 前縁から指定の割合の位置にある', () => {
    for (const cg of [0, 25, 60]) {
      const s = specs({ ...defaultDesign(), cg })
      close(s.cgFromRootLE, s.macLeadingEdge + s.mac * (cg / 100))
    }
  })

  it('テールアームが長いほど、尾翼容積比が大きくなる', () => {
    const short = specs({ ...defaultDesign(), tailArm: 3 }).tailVolume
    const long = specs({ ...defaultDesign(), tailArm: 7 }).tailVolume
    assert.ok(long > short)
    close(long / short, 7 / 3)
  })

  it('スライダーの全範囲で、計算値が有限の正の数になる', () => {
    for (const p of PARAMS) {
      for (const v of [p.min, p.max]) {
        const s = specs({ ...defaultDesign(), [p.key]: v })
        for (const [k, x] of Object.entries(s)) {
          assert.ok(Number.isFinite(x), `${p.key}=${v} のとき ${k} が有限でない`)
          if (k !== 'macLeadingEdge' && k !== 'tipSweep' && k !== 'cgFromRootLE') assert.ok(x > 0, `${p.key}=${v} のとき ${k}=${x}`)
        }
      }
    }
  })
})

describe('PARAMS', () => {
  it('初期値は範囲内で、刻みに乗っている', () => {
    for (const p of PARAMS) {
      assert.ok(p.min < p.max, p.key)
      assert.ok(p.default >= p.min && p.default <= p.max, p.key)
      const steps = (p.default - p.min) / p.step
      close(steps, Math.round(steps), 1e-9)
    }
  })

  it('キーが重複していない', () => {
    const keys = PARAMS.map((p) => p.key)
    assert.equal(new Set(keys).size, keys.length)
  })
})

describe('normalizeDesign', () => {
  it('壊れた保存データは初期設計になる', () => {
    for (const raw of [null, undefined, 'abc', 42, []]) {
      assert.deepEqual(normalizeDesign(raw), defaultDesign())
    }
  })

  it('範囲外の数値は範囲内に収め、数値でないものは初期値にする', () => {
    const d = normalizeDesign({ span: 999, rootChord: -5, taper: 'x', cg: '40' })
    assert.equal(d.span, 40)
    assert.equal(d.rootChord, 0.4)
    assert.equal(d.taper, defaultDesign().taper)
    assert.equal(d.cg, 40)
  })

  it('主桁は既知の材料だけ、プロペラは true のときだけ、機体名は 15 文字まで', () => {
    const d = normalizeDesign({ spar: 'titanium', hasProp: 'yes', name: 'あ'.repeat(30) })
    assert.equal(d.spar, defaultDesign().spar)
    assert.equal(d.hasProp, false)
    assert.equal(d.name.length, 15)
    assert.equal(normalizeDesign({ spar: 'wood', hasProp: true }).spar, 'wood')
    assert.ok(Object.keys(SPAR_MATERIALS).includes(defaultDesign().spar))
  })

  it('正しい設計はそのまま残る', () => {
    const d = { ...defaultDesign(), span: 31.5, hasProp: true, spar: 'aluminum', name: 'テスト号' }
    assert.deepEqual(normalizeDesign(d), d)
  })
})
