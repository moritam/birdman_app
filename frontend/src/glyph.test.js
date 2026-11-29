// glyph.js のテスト (npm test)
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { PARAMS, SPAR_MATERIALS } from './design.js'
import { GLYPH_SIZE, designFromGlyph, featuresFromBitmap, firstGrapheme } from './glyph.js'

const S = GLYPH_SIZE

// 矩形を塗った白黒画像を作る
function bitmap(...rects) {
  const ink = new Uint8Array(S * S)
  for (const [x0, y0, x1, y1] of rects) {
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) ink[y * S + x] = 1
  }
  return ink
}
const HORIZONTAL_BAR = bitmap([10, 58, 118, 70]) // 「一」
const VERTICAL_BAR = bitmap([58, 10, 70, 118]) // 「｜」
const RING = bitmap([20, 20, 108, 32], [20, 96, 108, 108], [20, 20, 32, 108], [96, 20, 108, 108]) // 「口」

describe('firstGrapheme', () => {
  it('先頭の 1 文字だけを取る', () => {
    assert.equal(firstGrapheme('  風と雲 '), '風')
    assert.equal(firstGrapheme('👨‍👩‍👧 家族'), '👨‍👩‍👧')
    assert.equal(firstGrapheme('が'), 'が') // 結合文字も 1 文字
    assert.equal(firstGrapheme('   '), '')
    assert.equal(firstGrapheme(undefined), '')
  })
})

describe('featuresFromBitmap', () => {
  it('何も描かれていなければ null', () => {
    assert.equal(featuresFromBitmap(new Uint8Array(S * S)), null)
  })

  it('横棒は横に広く、縦棒は縦に広い', () => {
    const h = featuresFromBitmap(HORIZONTAL_BAR)
    const v = featuresFromBitmap(VERTICAL_BAR)
    assert.ok(h.spreadX > 0.2 && h.spreadY < 0.05)
    assert.ok(v.spreadY > 0.2 && v.spreadX < 0.05)
    assert.equal(h.symmetry, 1)
    assert.equal(h.holes, 0)
  })

  it('囲まれた形を穴として数える', () => {
    const f = featuresFromBitmap(RING)
    assert.equal(f.holes, 1)
    close(f.holeArea, (64 * 64) / (S * S))
    assert.equal(f.symmetry, 1)
  })

  it('裾の広い形はテーパーが小さく、重心が下にある', () => {
    const f = featuresFromBitmap(bitmap([58, 10, 70, 64], [10, 64, 118, 118])) // 「凸」を逆さにしたような形
    assert.ok(f.bottomHeavy)
    assert.ok(f.taper < 0.3)
    assert.ok(f.centroidY > 0.55)
  })
})

describe('designFromGlyph', () => {
  it('どの形でも設計は範囲内に収まる', () => {
    for (const ink of [HORIZONTAL_BAR, VERTICAL_BAR, RING, bitmap([0, 0, S, S])]) {
      const { design, reasons } = designFromGlyph('字', featuresFromBitmap(ink))
      for (const p of PARAMS) {
        assert.ok(design[p.key] >= p.min && design[p.key] <= p.max, `${p.key}=${design[p.key]}`)
      }
      assert.ok(design.spar in SPAR_MATERIALS)
      assert.ok(reasons.length >= 5)
    }
  })

  it('横に広い字ほど翼幅が長い', () => {
    const wide = designFromGlyph('一', featuresFromBitmap(HORIZONTAL_BAR)).design
    const narrow = designFromGlyph('｜', featuresFromBitmap(VERTICAL_BAR)).design
    assert.ok(wide.span > narrow.span)
    assert.equal(narrow.span, 8)
  })

  it('大きく囲まれた形があればプロペラ機になり、小さな囲みでは ならない', () => {
    assert.equal(designFromGlyph('口', featuresFromBitmap(RING)).design.hasProp, true)
    assert.equal(designFromGlyph('一', featuresFromBitmap(HORIZONTAL_BAR)).design.hasProp, false)
    const tiny = bitmap([50, 50, 70, 54], [50, 62, 70, 66], [50, 50, 54, 66], [66, 50, 70, 66]) // 小さな囲み
    assert.equal(featuresFromBitmap(tiny).holes, 1)
    assert.equal(designFromGlyph('小', featuresFromBitmap(tiny)).design.hasProp, false)
  })

  it('数値はスライダーの刻みにそろう (浮動小数の端数が出ない)', () => {
    const { design } = designFromGlyph('口', featuresFromBitmap(RING))
    for (const p of PARAMS) {
      const steps = design[p.key] / p.step
      assert.ok(Math.abs(steps - Math.round(steps)) < 1e-9, `${p.key}=${design[p.key]}`)
      assert.ok(String(design[p.key]).length <= 6, `${p.key}=${design[p.key]}`)
    }
  })

  it('同じ文字なら同じ機体になり、機体名に文字が入る', () => {
    const a = designFromGlyph('風', featuresFromBitmap(RING))
    const b = designFromGlyph('風', featuresFromBitmap(RING))
    assert.deepEqual(a, b)
    assert.equal(a.design.name, '風号')
  })
})

function close(actual, expected, tol = 1e-9) {
  assert.ok(Math.abs(actual - expected) <= tol, `${actual} は ${expected} に近いはず`)
}
