// 文字一文字の「形」から機体を発想する。
// 文字を描画して、横の広がり・縦の広がり・重心・左右対称・画の込み具合・囲まれた穴を測り、
// それを設計パラメータに置き換える。同じ文字なら必ず同じ機体になる (API は使わない)。

import { PARAMS, defaultDesign, normalizeDesign } from './design.js'

export const GLYPH_SIZE = 128
// 囲まれた空白がこの割合 (文字の枠に対して) 以上あればプロペラ機にする
const PROP_HOLE_AREA = 0.04

const clamp01 = (v) => Math.min(1, Math.max(0, v))
const norm = (v, lo, hi) => clamp01((v - lo) / (hi - lo))
const PARAM = Object.fromEntries(PARAMS.map((p) => [p.key, p]))
const fmt = (key, v) => {
  const p = PARAM[key]
  const digits = p.step < 0.1 ? 2 : p.step < 1 ? 1 : 0
  return `${v.toFixed(digits)}${p.unit ? ` ${p.unit}` : ''}`
}

/** 入力の先頭の 1 文字 (絵文字や結合文字も 1 文字として扱う)。 */
export function firstGrapheme(text) {
  const s = (text ?? '').trim()
  if (!s) return ''
  if (typeof Intl !== 'undefined' && Intl.Segmenter) {
    for (const { segment } of new Intl.Segmenter('ja', { granularity: 'grapheme' }).segment(s)) return segment
  }
  return Array.from(s)[0]
}

/**
 * 白黒の画像 (ink[y * size + x] が true なら描かれている) から形の特徴を測る。
 * 何も描かれていなければ null。
 */
export function featuresFromBitmap(ink, size = GLYPH_SIZE) {
  let count = 0, sx = 0, sy = 0, sxx = 0, syy = 0
  let left = size, right = -1, top = size, bottom = -1
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      if (!ink[y * size + x]) continue
      count++; sx += x; sy += y; sxx += x * x; syy += y * y
      if (x < left) left = x
      if (x > right) right = x
      if (y < top) top = y
      if (y > bottom) bottom = y
    }
  }
  if (count === 0) return null
  const bw = right - left + 1, bh = bottom - top + 1
  const mx = sx / count, my = sy / count

  // 行ごとの横幅と、横切る画の数 (込み具合)
  let topWidth = 0, bottomWidth = 0, runs = 0
  const mid = top + bh / 2
  for (let y = top; y <= bottom; y++) {
    let first = -1, last = -1, prev = false
    for (let x = left; x <= right; x++) {
      const on = ink[y * size + x]
      if (on) { if (first < 0) first = x; last = x }
      if (on && !prev) runs++
      prev = on
    }
    const w = first < 0 ? 0 : last - first + 1
    if (y < mid) topWidth += w
    else bottomWidth += w
  }
  const halfRows = Math.max(1, bh / 2)
  topWidth /= halfRows
  bottomWidth /= halfRows

  // 左右対称: 外接矩形の中心で折り返したときの重なり
  let inter = 0, union = 0
  for (let y = top; y <= bottom; y++) {
    for (let x = left; x <= right; x++) {
      const a = ink[y * size + x]
      const b = ink[y * size + (left + right - x)]
      if (a && b) inter++
      if (a || b) union++
    }
  }

  // 囲まれた穴: 外側から塗りつぶして届かなかった空白のかたまり
  const reached = new Uint8Array(size * size)
  const stack = []
  const push = (x, y) => {
    if (x < 0 || y < 0 || x >= size || y >= size) return
    const i = y * size + x
    if (reached[i] || ink[i]) return
    reached[i] = 1
    stack.push(i)
  }
  for (let i = 0; i < size; i++) { push(i, 0); push(i, size - 1); push(0, i); push(size - 1, i) }
  while (stack.length) {
    const i = stack.pop(), x = i % size, y = (i - x) / size
    push(x + 1, y); push(x - 1, y); push(x, y + 1); push(x, y - 1)
  }
  let holes = 0, holeArea = 0
  const minHole = size * size * 0.002
  for (let i = 0; i < size * size; i++) {
    if (reached[i] || ink[i]) continue
    // 新しい穴を塗りつぶして大きさを測る
    let area = 0
    stack.push(i); reached[i] = 1
    while (stack.length) {
      const j = stack.pop(), x = j % size, y = (j - x) / size
      area++
      for (const [nx, ny] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]) {
        if (nx < 0 || ny < 0 || nx >= size || ny >= size) continue
        const k = ny * size + nx
        if (!reached[k] && !ink[k]) { reached[k] = 1; stack.push(k) }
      }
    }
    if (area >= minHole) { holes++; holeArea += area }
  }

  return {
    width: bw / size,
    height: bh / size,
    spreadX: Math.sqrt(Math.max(0, sxx / count - mx * mx)) / size,
    spreadY: Math.sqrt(Math.max(0, syy / count - my * my)) / size,
    density: count / (bw * bh),
    centroidY: (my - top) / bh,
    taper: Math.max(topWidth, bottomWidth) > 0 ? Math.min(topWidth, bottomWidth) / Math.max(topWidth, bottomWidth) : 1,
    bottomHeavy: bottomWidth >= topWidth,
    symmetry: union ? inter / union : 1,
    strokes: runs / bh,
    holes,
    holeArea: holeArea / (size * size),
  }
}

// 理由の文言 (言語ごと)。locale の既定は日本語
const REASON_TEXTS = {
  ja: {
    wide: ['横に大きく広がる字', 'ほどよい横幅の字', '横幅の細い字'],
    tall: ['縦に伸びる字', 'ほどよい高さの字', '背の低い字'],
    taper: ['上下の幅がそろった字', '裾の広い字', '頭の大きい字'],
    symmetry: ['左右対称に近い字', '左右非対称な字'],
    centroid: ['重心が上にある字', '重心が下にある字', '重心が真ん中の字'],
    strokes: ['画の多い字', '画の数がほどよい字', '画の少ない字'],
    enclosed: '大きく囲まれた形がある字',
    notEnclosed: '大きな囲みのない字',
    sparNames: { cfrp: 'カーボン', aluminum: 'アルミ', wood: '木材' },
    span: (v) => `翼幅 ${v}`,
    chordAndFin: (c, h) => `翼弦 ${c}・垂直尾翼 ${h}`,
    taperRatio: (v) => `テーパー比 ${v}`,
    dihedral: (v) => `上反角 ${v}`,
    cg: (v) => `重心位置 ${v}`,
    weight: (v, spar) => `機体重量 ${v}・${spar}の主桁`,
    withProp: (v) => `プロペラ付き (直径 ${v})`,
    glider: 'プロペラなしのグライダー',
  },
  en: {
    wide: ['A character spreading wide', 'A moderately wide character', 'A narrow character'],
    tall: ['A tall character', 'A moderately tall character', 'A short character'],
    taper: ['Even top and bottom widths', 'A wide-skirted character', 'A big-headed character'],
    symmetry: ['A nearly symmetric character', 'An asymmetric character'],
    centroid: ['A top-heavy character', 'A bottom-heavy character', 'A character balanced in the middle'],
    strokes: ['A character with many strokes', 'A character with a moderate number of strokes', 'A character with few strokes'],
    enclosed: 'A character with a large enclosed shape',
    notEnclosed: 'A character with no large enclosure',
    sparNames: { cfrp: 'Carbon', aluminum: 'Aluminum', wood: 'Wood' },
    span: (v) => `Wingspan ${v}`,
    chordAndFin: (c, h) => `Chord ${c} · Vertical tail ${h}`,
    taperRatio: (v) => `Taper ratio ${v}`,
    dihedral: (v) => `Dihedral ${v}`,
    cg: (v) => `CG position ${v}`,
    weight: (v, spar) => `Empty weight ${v} · ${spar} spar`,
    withProp: (v) => `With propeller (diameter ${v})`,
    glider: 'Glider with no propeller',
  },
}

/** 形の特徴から設計と、その理由 (どの特徴がどの数値になったか) を作る。 */
export function designFromGlyph(char, f, locale = 'ja') {
  const T = REASON_TEXTS[locale] ?? REASON_TEXTS.ja
  const lerp = (key, t) => {
    const p = PARAM[key]
    const v = p.min + (p.max - p.min) * clamp01(t)
    const digits = String(p.step).split('.')[1]?.length ?? 0
    return Number((Math.round(v / p.step) * p.step).toFixed(digits))
  }
  const d = { ...defaultDesign(), name: `${char}号` }
  const reasons = []

  d.span = lerp('span', norm(f.spreadX, 0.14, 0.23))
  reasons.push({ feature: f.spreadX > 0.205 ? T.wide[0] : f.spreadX > 0.17 ? T.wide[1] : T.wide[2],
    result: T.span(fmt('span', d.span)) })

  d.rootChord = lerp('rootChord', norm(f.spreadY, 0.12, 0.23) * 0.8)
  d.finHeight = lerp('finHeight', norm(f.spreadY, 0.12, 0.23))
  reasons.push({ feature: f.spreadY > 0.205 ? T.tall[0] : f.spreadY > 0.17 ? T.tall[1] : T.tall[2],
    result: T.chordAndFin(fmt('rootChord', d.rootChord), fmt('finHeight', d.finHeight)) })

  d.taper = lerp('taper', norm(f.taper, 0.35, 1))
  reasons.push({ feature: f.taper > 0.75 ? T.taper[0] : f.bottomHeavy ? T.taper[1] : T.taper[2],
    result: T.taperRatio(fmt('taper', d.taper)) })

  d.dihedral = lerp('dihedral', 0.1 + (1 - f.symmetry) * 0.9)
  reasons.push({ feature: f.symmetry > 0.7 ? T.symmetry[0] : T.symmetry[1],
    result: T.dihedral(fmt('dihedral', d.dihedral)) })

  d.tailArm = lerp('tailArm', norm(f.height, 0.4, 0.8))
  d.tailSpan = lerp('tailSpan', norm(f.width, 0.5, 0.85))

  d.cg = lerp('cg', norm(f.centroidY, 0.44, 0.58))
  reasons.push({ feature: f.centroidY < 0.48 ? T.centroid[0] : f.centroidY > 0.52 ? T.centroid[1] : T.centroid[2],
    result: T.cg(fmt('cg', d.cg)) })

  const busy = norm(f.strokes, 1, 3)
  d.emptyWeight = lerp('emptyWeight', norm(f.density, 0.35, 0.85) * 0.6 + busy * 0.4)
  d.spar = f.density < 0.5 ? 'cfrp' : f.density < 0.7 ? 'aluminum' : 'wood'
  reasons.push({ feature: busy > 0.5 ? T.strokes[0] : busy > 0.2 ? T.strokes[1] : T.strokes[2],
    result: T.weight(fmt('emptyWeight', d.emptyWeight), T.sparNames[d.spar]) })

  // 画数の多い字にある小さな囲みは数えず、大きく囲まれた形 (口・日・の・O など) だけをプロペラにする
  d.hasProp = f.holeArea >= PROP_HOLE_AREA
  if (d.hasProp) {
    d.propDiameter = lerp('propDiameter', norm(Math.sqrt(f.holeArea), Math.sqrt(PROP_HOLE_AREA), 0.37))
    reasons.push({ feature: T.enclosed, result: T.withProp(fmt('propDiameter', d.propDiameter)) })
  } else {
    reasons.push({ feature: T.notEnclosed, result: T.glider })
  }

  return { design: normalizeDesign(d), reasons }
}

/** ブラウザで文字を描画して特徴を測る。描けない文字 (空白など) なら null。 */
export function measureGlyph(char, font = '"Hiragino Sans", "Noto Sans JP", "Yu Gothic", sans-serif') {
  const size = GLYPH_SIZE
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  ctx.fillStyle = '#000'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.font = `900 ${size * 0.8}px ${font}`
  ctx.fillText(char, size / 2, size / 2 + size * 0.04)
  const { data } = ctx.getImageData(0, 0, size, size)
  const ink = new Uint8Array(size * size)
  for (let i = 0; i < ink.length; i++) ink[i] = data[i * 4 + 3] > 128 ? 1 : 0
  return featuresFromBitmap(ink, size)
}
