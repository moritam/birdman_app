// パイロット個人ページの計算 (描画はしない純粋関数)

// 距離の推移の折れ線 (SVG polyline の points)。
// x は古い順に等間隔、y は距離に比例 (最大距離が上端、0 が下端)。history は古い順の記録の列
export function trendPoints(history, width, height, padding) {
  if (!history.length) return ''
  const innerW = width - padding * 2
  const innerH = height - padding * 2
  const max = Math.max(...history.map((f) => f.distance_m))
  return history
    .map((f, i) => {
      // 1 件だけなら中央の 1 点
      const x = history.length === 1 ? width / 2 : padding + (innerW * i) / (history.length - 1)
      // 最大距離が 0 のときは、割り算せずに下端へ置く
      const y = max > 0 ? padding + innerH * (1 - f.distance_m / max) : padding + innerH
      return `${round(x)},${round(y)}`
    })
    .join(' ')
}

const round = (n) => Math.round(n * 100) / 100

/**
 * 改良の系譜 (親子関係の木) を表示用の行に平らにする。
 * lineages: [{ id, design_name, distance_m, scores, children: [...] }, ...] (API の応答の形)
 * 返り値: [{ ...記録, lineage (何番目の系譜か), depth, version (v1, v2, ...), parent_distance_m }, ...]
 * version はその系譜の中での世代 (根が 1)。枝分かれした改良版は同じ version になる
 */
export function flattenLineages(lineages) {
  const rows = []
  const walk = (node, lineage, depth, parentDistance) => {
    const { children, ...rest } = node
    rows.push({ ...rest, lineage, depth, version: depth + 1, parent_distance_m: parentDistance })
    for (const child of children ?? []) walk(child, lineage, depth + 1, node.distance_m)
  }
  ;(lineages ?? []).forEach((root, i) => walk(root, i, 0, null))
  return rows
}
