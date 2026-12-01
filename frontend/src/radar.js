// 採点レーダーチャートの座標計算 (描画はしない純粋関数)

// 軸の順番 (最初の軸が真上、時計回り)
export const SCORE_KEYS = ['wing_area', 'aspect_ratio', 'structure', 'weight_balance', 'stability', 'propulsion']

const MAX_SCORE = 10

// 軸 i の角度 (ラジアン)。真上 (-90°) から時計回り (画面は y が下向きなので角度を足していけばよい)
function angleOf(i) {
  return -Math.PI / 2 + (2 * Math.PI * i) / SCORE_KEYS.length
}

// 値 (0〜10) の多角形の頂点を "x,y x,y ..." の文字列にする。値が無い・不正な項目は 0 として扱う
export function radarPoints(scores, cx, cy, radius) {
  return SCORE_KEYS.map((key, i) => {
    const v = Number(scores?.[key])
    const ratio = Number.isFinite(v) ? Math.min(Math.max(v, 0), MAX_SCORE) / MAX_SCORE : 0
    const x = cx + radius * ratio * Math.cos(angleOf(i))
    const y = cy + radius * ratio * Math.sin(angleOf(i))
    return `${+x.toFixed(2)},${+y.toFixed(2)}`
  }).join(' ')
}
