// 設計画面のパラメータ定義と、図面に載せる計算値。
// 距離はここでは計算しない (審査員の Claude が図面を見て採点し、バックエンドが距離を決める)。

export const PILOT_KG = 60

// スライダーで決める数値パラメータ
export const PARAMS = [
  { key: 'span', group: '主翼', label: '翼幅', unit: 'm', min: 8, max: 40, step: 0.5, default: 24,
    hint: '左右の翼端までの長さ。長いほど滑空しやすいが、重く壊れやすくなる' },
  { key: 'rootChord', group: '主翼', label: '翼根の翼弦', unit: 'm', min: 0.4, max: 2.0, step: 0.05, default: 1.0,
    hint: '胴体付近での翼の前後の長さ' },
  { key: 'taper', group: '主翼', label: 'テーパー比', unit: '', min: 0.3, max: 1.0, step: 0.05, default: 0.6,
    hint: '翼端の翼弦 ÷ 翼根の翼弦。1 で長方形の翼' },
  { key: 'dihedral', group: '主翼', label: '上反角', unit: '°', min: 0, max: 10, step: 0.5, default: 3,
    hint: '翼を V 字に持ち上げる角度。横方向の安定に効く' },
  { key: 'tailSpan', group: '尾翼', label: '水平尾翼の幅', unit: 'm', min: 1, max: 6, step: 0.1, default: 3,
    hint: '縦 (機首の上下) の安定を保つ' },
  { key: 'tailArm', group: '尾翼', label: 'テールアーム', unit: 'm', min: 2, max: 8, step: 0.1, default: 4.5,
    hint: '主翼から水平尾翼までの距離。長いほど尾翼がよく効く' },
  { key: 'finHeight', group: '尾翼', label: '垂直尾翼の高さ', unit: 'm', min: 0.4, max: 2.5, step: 0.1, default: 1.2,
    hint: '機首の左右の振れを抑える' },
  { key: 'cg', group: '重心・重量', label: '重心位置', unit: '% MAC', min: 0, max: 60, step: 1, default: 30,
    hint: '平均翼弦 (MAC) の前縁から何 % の位置に重心があるか。前すぎると機首下げ、後ろすぎると不安定' },
  { key: 'emptyWeight', group: '重心・重量', label: '機体重量', unit: 'kg', min: 15, max: 80, step: 1, default: 35,
    hint: `パイロット (${PILOT_KG}kg) を除いた重さ` },
  { key: 'propDiameter', group: '推進', label: 'プロペラ直径', unit: 'm', min: 1.5, max: 4, step: 0.1, default: 3,
    hint: 'ペダルで回すプロペラの直径', onlyProp: true },
]

export const SPAR_MATERIALS = {
  wood: '木材 (スプルース)',
  aluminum: 'アルミパイプ',
  cfrp: 'カーボン (CFRP) パイプ',
}

export function defaultDesign() {
  const d = { name: '', spar: 'cfrp', hasProp: false }
  for (const p of PARAMS) d[p.key] = p.default
  return d
}

// 保存されていた設計を読み込む。壊れた値や範囲外の値は初期値・範囲内に直す
export function normalizeDesign(raw) {
  const d = defaultDesign()
  if (!raw || typeof raw !== 'object') return d
  for (const p of PARAMS) {
    const v = Number(raw[p.key])
    if (Number.isFinite(v)) d[p.key] = Math.min(p.max, Math.max(p.min, v))
  }
  if (raw.spar in SPAR_MATERIALS) d.spar = raw.spar
  d.hasProp = raw.hasProp === true
  d.name = typeof raw.name === 'string' ? raw.name.slice(0, 15) : ''
  return d
}

// 図面に載せる計算値 (すべて m・m²・kg)
export function specs(d) {
  const tipChord = d.rootChord * d.taper
  const wingArea = d.span * (d.rootChord + tipChord) / 2
  const aspectRatio = d.span ** 2 / wingArea
  // 台形翼の平均空力翼弦 (MAC) とその前縁位置 (翼根前縁からの後退量)
  const t = d.taper
  const mac = (2 / 3) * d.rootChord * (1 + t + t * t) / (1 + t)
  const macSpanPos = (d.span / 6) * (1 + 2 * t) / (1 + t) // 機体中心から MAC までの距離
  const tipSweep = (d.rootChord - tipChord) / 4 // 1/4 翼弦線をまっすぐにしたときの翼端前縁の後退量
  const macLeadingEdge = tipSweep * (macSpanPos / (d.span / 2))
  const tailChord = d.tailSpan / 4.5
  const tailArea = d.tailSpan * tailChord
  const tailVolume = (tailArea * d.tailArm) / (wingArea * mac)
  const totalKg = d.emptyWeight + PILOT_KG
  return {
    tipChord, wingArea, aspectRatio, mac, macLeadingEdge, tipSweep,
    tailChord, tailArea, tailVolume, totalKg,
    wingLoading: totalKg / wingArea,
    cgFromRootLE: macLeadingEdge + mac * (d.cg / 100),
  }
}
