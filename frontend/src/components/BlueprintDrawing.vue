<script setup>
// 設計パラメータから、青焼き風の三面図 (上面・側面・正面) と諸元表を描く。
// PNG に書き出して審査に出すので、見た目はすべて SVG 内の属性で指定する (Tailwind は使わない)。
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { PILOT_KG, specs } from '../design.js'

const { t } = useI18n({ useScope: 'global' })

const props = defineProps({
  design: { type: Object, required: true },
  glyph: { type: String, default: '' }, // 「文字から設計」の文字。表題の横に判子として押す
})

const svg = ref(null)
defineExpose({ svg })

const W = 1200
const H = 900
const C = { bg: '#121212', grid: '#262626', line: '#ede6d6', dim: '#ff4d5e', cg: '#ffd166', sub: '#9a948a', seal: '#c8102e' }
const FONT = "'Hiragino Sans', 'Hiragino Kaku Gothic ProN', 'Noto Sans JP', 'Yu Gothic', sans-serif"
const NOSE = 1.6 // 主翼前縁からパイロットポッド先端まで (m)
const FIN_LABEL_W = 115 // 「垂直尾翼 2.5 m」のおおよその幅 (px)

const s = computed(() => specs(props.design))
const f = (v, digits = 1) => v.toFixed(digits)

// 主翼の 1/4 翼弦点から尾翼の 1/4 翼弦点までをテールアームとする
const tailLE = computed(() => props.design.rootChord / 4 + props.design.tailArm - s.value.tailChord / 4)
const length = computed(() => NOSE + tailLE.value + s.value.tailChord)

// ---------- 上面図 ----------
const top = computed(() => {
  const d = props.design
  const scale = Math.min(1000 / d.span, 330 / length.value)
  const ox = 600
  const oy = 105 + (330 - length.value * scale) / 2 + NOSE * scale
  const X = (x) => ox + x * scale
  const Y = (y) => oy + y * scale
  const half = d.span / 2
  const { tipSweep, tipChord, tailChord } = s.value
  const pt = (x, y) => `${X(x).toFixed(1)},${Y(y).toFixed(1)}`

  const wing = [pt(-half, tipSweep), pt(0, 0), pt(half, tipSweep), pt(half, tipSweep + tipChord),
    pt(0, d.rootChord), pt(-half, tipSweep + tipChord)].join(' ')
  const spar = [pt(-half, tipSweep + 0.3 * tipChord), pt(0, 0.3 * d.rootChord), pt(half, tipSweep + 0.3 * tipChord)].join(' ')

  const ribCount = Math.round(Math.min(40, Math.max(8, d.span)))
  const ribs = []
  for (let i = 1; i < ribCount; i++) {
    const x = -half + (d.span * i) / ribCount
    const r = Math.abs(x) / half
    const le = tipSweep * r
    const chord = d.rootChord + (tipChord - d.rootChord) * r
    ribs.push({ x1: X(x), y1: Y(le), x2: X(x), y2: Y(le + chord) })
  }

  const th = d.tailSpan / 2
  const tTip = tailChord * 0.7
  const tSweep = (tailChord - tTip) / 2
  const tail = [pt(-th, tailLE.value + tSweep), pt(0, tailLE.value), pt(th, tailLE.value + tSweep),
    pt(th, tailLE.value + tSweep + tTip), pt(0, tailLE.value + tailChord), pt(-th, tailLE.value + tSweep + tTip)].join(' ')

  const boomW = Math.max(3, 0.12 * scale)
  const podW = Math.max(8, 0.6 * scale)
  const qc = d.rootChord / 4
  // 翼端の寸法は、翼の線に重ならないよう後縁の下に置く (後縁は斜めなので、文字の左端から翼端までで低いほうに合わせる)
  const tipLabelW = 85
  const tipTE = Y(tipSweep + tipChord)
  const innerTE = tipTE + (Y(d.rootChord) - tipTE) * Math.min(1, (tipLabelW + 8) / (X(half) - X(0)))
  return {
    scale, X, Y, wing, spar, ribs, tail, boomW, podW, half,
    podTop: Y(-NOSE), podBottom: Y(0.8), boomEnd: Y(tailLE.value + tailChord),
    cgY: Y(s.value.cgFromRootLE),
    armX: X(Math.max(th, 0.6)) + 30, armY1: Y(qc), armY2: Y(tailLE.value + tailChord / 4),
    rootLabelY: Y(d.rootChord) + 14, tipX: X(half), tipLabelY: Math.max(tipTE, innerTE) + 19,
    propY: Y(-NOSE) - 4, propHalf: (d.propDiameter / 2) * scale,
  }
})

// 1・2・5 × 10^n の切りの良い長さで縮尺バーを作る
const scaleBar = computed(() => {
  const target = 140 / top.value.scale
  const p = 10 ** Math.floor(Math.log10(target))
  const m = [1, 2, 5, 10].map((k) => k * p).filter((v) => v <= target).pop() ?? p
  return { meters: m, px: m * top.value.scale }
})

// ---------- 側面図 ----------
const side = computed(() => {
  const d = props.design
  const maxH = Math.max(d.finHeight, 1.9, d.hasProp ? d.propDiameter / 2 + 0.3 : 0)
  const minH = d.hasProp ? Math.min(-0.6, 0.3 - d.propDiameter / 2) : -0.6
  const scale = Math.min(640 / (length.value + 0.4), 190 / (maxH - minH))
  const ox = 90 + (NOSE + 0.3) * scale
  const oy = 545 + maxH * scale // 胴体 (ブーム) の高さ
  const X = (x) => ox + x * scale
  const Y = (h) => oy - h * scale
  const wingH = 1.7
  const c = d.rootChord
  // 薄い翼型を前縁から後縁へ描く
  const airfoil = `M${X(0)},${Y(wingH)} C${X(c * 0.1)},${Y(wingH + c * 0.12)} ${X(c * 0.5)},${Y(wingH + c * 0.1)} ${X(c)},${Y(wingH)}`
    + ` C${X(c * 0.5)},${Y(wingH + c * 0.02)} ${X(c * 0.1)},${Y(wingH - c * 0.02)} ${X(0)},${Y(wingH)} Z`
  const tl = tailLE.value
  const tc = s.value.tailChord
  const fin = `M${X(tl)},${Y(0)} L${X(tl + tc * 0.35)},${Y(d.finHeight)} L${X(tl + tc)},${Y(d.finHeight)} L${X(tl + tc)},${Y(0)} Z`
  return {
    X, Y, scale, airfoil, fin,
    podCx: X(-NOSE / 2 + 0.3), podCy: Y(0.3), podRx: (NOSE / 2 + 0.3) * scale, podRy: 0.6 * scale,
    pylonX: X(c * 0.3), wingY: Y(wingH),
    boomX1: X(0.4), boomX2: X(tl + tc), tailX1: X(tl), tailX2: X(tl + tc),
    cgX: X(s.value.cgFromRootLE), cgY: Y(0.45),
    macX1: X(s.value.macLeadingEdge), macX2: X(s.value.macLeadingEdge + s.value.mac),
    propX: X(-NOSE) - 6, propY1: Y(0.3 + d.propDiameter / 2), propY2: Y(0.3 - d.propDiameter / 2), hubY: Y(0.3),
    // 右に置くと諸元表 (x=770〜) にかかるときは、垂直尾翼の左に置く
    ...(X(tl + tc) + 10 + FIN_LABEL_W > 760
      ? { finLabelX: X(tl) - 8, finLabelAnchor: 'end' }
      : { finLabelX: X(tl + tc) + 10, finLabelAnchor: 'start' }),
    finLabelY: Y(d.finHeight / 2),
  }
})

// ---------- 正面図 ----------
const front = computed(() => {
  const d = props.design
  const rad = (d.dihedral * Math.PI) / 180
  // 横は翼幅、縦は「翼端の持ち上がり・垂直尾翼」(上) と「ポッド・プロペラ」(下) が枠に収まる縮尺にする
  const up = Math.max(d.finHeight, (d.span / 2) * Math.sin(rad), 0.1)
  const down = 0.8 + (d.hasProp ? d.propDiameter / 2 : 0)
  const scale = Math.min(600 / d.span, 50 / up, 52 / down)
  const cx = 410
  const cy = 818
  const tipDx = (d.span / 2) * Math.cos(rad) * scale
  const tipDy = (d.span / 2) * Math.sin(rad) * scale
  return {
    cx, cy, left: { x: cx - tipDx, y: cy - tipDy }, right: { x: cx + tipDx, y: cy - tipDy },
    finTop: cy - Math.max(6, d.finHeight * scale), podR: Math.max(4, 0.4 * scale),
    propHalf: d.hasProp ? Math.max(6, (d.propDiameter / 2) * scale) : 0,
  }
})

// ---------- 諸元表 ----------
const rows = computed(() => {
  const d = props.design
  const v = s.value
  const list = [
    [t('blueprint.rows.type'), d.hasProp ? t('blueprint.typeProp') : t('blueprint.typeGlider')],
    [t('blueprint.rows.span'), `${f(d.span)} m`],
    [t('blueprint.rows.chord'), `${f(d.rootChord, 2)} m / ${f(v.tipChord, 2)} m`],
    [t('blueprint.rows.wingArea'), `${f(v.wingArea)} m²`],
    [t('blueprint.rows.aspectRatio'), f(v.aspectRatio)],
    [t('blueprint.rows.mac'), `${f(v.mac, 2)} m`],
    [t('blueprint.rows.dihedral'), `${f(d.dihedral)}°`],
    [t('blueprint.rows.tail'), `${f(d.tailSpan)} m / ${f(v.tailArea, 2)} m²`],
    [t('blueprint.rows.tailArm'), `${f(d.tailArm)} m`],
    [t('blueprint.rows.tailVolume'), f(v.tailVolume, 2)],
    [t('blueprint.rows.finHeight'), `${f(d.finHeight)} m`],
    [t('blueprint.rows.cg'), `${d.cg}% MAC`],
    [t('blueprint.rows.spar'), t(`spar.${d.spar}`)],
    [t('blueprint.rows.weight'), t('blueprint.weightValue', { empty: d.emptyWeight, total: v.totalKg, pilot: PILOT_KG })],
    [t('blueprint.rows.wingLoading'), `${f(v.wingLoading, 2)} kg/m²`],
  ]
  if (d.hasProp) list.push([t('blueprint.rows.propDiameter'), `${f(d.propDiameter)} m`])
  return list
})

const title = computed(() => props.design.name.trim() || t('blueprint.unnamed'))
</script>

<template>
  <svg ref="svg" xmlns="http://www.w3.org/2000/svg" :viewBox="`0 0 ${W} ${H}`" :width="W" :height="H"
       class="block h-auto w-full" role="img" :aria-label="t('blueprint.aria', { name: title })" :font-family="FONT">
    <defs>
      <pattern id="bp-grid" width="30" height="30" patternUnits="userSpaceOnUse">
        <path d="M30 0 L0 0 0 30" fill="none" :stroke="C.grid" stroke-width="1" />
      </pattern>
      <marker id="bp-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M0,0 L10,5 L0,10 z" :fill="C.dim" />
      </marker>
    </defs>
    <rect :width="W" :height="H" :fill="C.bg" />
    <rect :width="W" :height="H" fill="url(#bp-grid)" />
    <rect x="16" y="16" :width="W - 32" :height="H - 32" fill="none" :stroke="C.line" stroke-width="2" />

    <!-- 表題 -->
    <text x="40" y="58" :fill="C.line" font-size="30" font-weight="700">{{ t('blueprint.title', { name: title }) }}</text>
    <text :x="W - 40" y="56" :fill="C.sub" font-size="16" text-anchor="end">{{ t('blueprint.header') }}</text>
    <line x1="16" y1="78" :x2="W - 16" y2="78" :stroke="C.line" stroke-width="1.5" />
    <g v-if="glyph" transform="rotate(-6 796 50)">
      <rect x="768" y="22" width="56" height="56" :fill="C.seal" :stroke="C.line" stroke-width="2" />
      <text x="796" y="51" :fill="C.line" font-size="38" font-weight="900" text-anchor="middle" dominant-baseline="central">{{ glyph }}</text>
    </g>

    <!-- 上面図 -->
    <g :stroke="C.line" fill="none" stroke-linejoin="round">
      <text x="40" y="104" :fill="C.sub" stroke="none" font-size="15">{{ t('blueprint.topView') }}</text>
      <line v-for="(r, i) in top.ribs" :key="i" :x1="r.x1" :y1="r.y1" :x2="r.x2" :y2="r.y2" :stroke="C.sub" stroke-width="0.8" />
      <polygon :points="top.wing" stroke-width="2.5" />
      <polyline :points="top.spar" :stroke="C.dim" stroke-width="2" stroke-dasharray="10 5" />
      <rect :x="600 - top.boomW / 2" :y="top.podTop" :width="top.boomW" :height="top.boomEnd - top.podTop" stroke-width="1.5" />
      <ellipse cx="600" :cy="(top.podTop + top.podBottom) / 2" :rx="top.podW / 2" :ry="(top.podBottom - top.podTop) / 2" stroke-width="2" :fill="C.bg" />
      <polygon :points="top.tail" stroke-width="2" />
      <line v-if="design.hasProp" :x1="600 - top.propHalf" :x2="600 + top.propHalf" :y1="top.propY" :y2="top.propY" stroke-width="4" stroke-linecap="round" />
      <!-- 重心 -->
      <g :stroke="C.cg" stroke-width="2">
        <circle cx="600" :cy="top.cgY" r="7" :fill="C.bg" />
        <line x1="593" :y1="top.cgY" x2="607" :y2="top.cgY" />
        <line x1="600" :y1="top.cgY - 7" x2="600" :y2="top.cgY + 7" />
      </g>
    </g>
    <!-- 上面図の寸法 -->
    <g :stroke="C.dim" :fill="C.dim" font-size="15">
      <line :x1="top.X(-top.half)" :x2="top.X(top.half)" y1="92" y2="92" stroke-width="1.2" marker-start="url(#bp-arrow)" marker-end="url(#bp-arrow)" />
      <text x="600" y="98" text-anchor="middle" :stroke="C.bg" stroke-width="8" paint-order="stroke" font-size="17" font-weight="700">{{ t('blueprint.spanLabel', { v: f(design.span) }) }}</text>
      <line :x1="top.armX" :x2="top.armX" :y1="top.armY1" :y2="top.armY2" stroke-width="1.2" marker-start="url(#bp-arrow)" marker-end="url(#bp-arrow)" />
      <text :x="top.armX + 8" :y="(top.armY1 + top.armY2) / 2 + 5" stroke="none">{{ t('blueprint.tailArmLabel', { v: f(design.tailArm) }) }}</text>
      <text :x="590 - top.podW / 2" :y="top.rootLabelY + 5" stroke="none" font-size="13" text-anchor="end">{{ t('blueprint.rootLabel', { v: f(design.rootChord, 2) }) }}</text>
      <text :x="top.tipX - 8" :y="top.tipLabelY" stroke="none" text-anchor="end" font-size="13">{{ t('blueprint.tipLabel', { v: f(s.tipChord, 2) }) }}</text>
      <text :x="590 - top.podW / 2" :y="top.cgY - 12" :fill="C.cg" stroke="none" font-size="13" text-anchor="end">CG</text>
    </g>
    <!-- 縮尺バー -->
    <g :fill="C.line" font-size="13">
      <rect x="40" y="452" :width="scaleBar.px" height="6" />
      <text :x="40 + scaleBar.px + 8" y="460">{{ scaleBar.meters }} m</text>
    </g>

    <line x1="16" y1="490" :x2="W - 16" y2="490" :stroke="C.sub" stroke-width="1" stroke-dasharray="6 6" />

    <!-- 側面図 -->
    <g :stroke="C.line" fill="none" stroke-linejoin="round">
      <text x="40" y="518" :fill="C.sub" stroke="none" font-size="15">{{ t('blueprint.sideView') }}</text>
      <line :x1="side.boomX1" :x2="side.boomX2" :y1="side.Y(0)" :y2="side.Y(0)" stroke-width="3" />
      <line :x1="side.pylonX" :x2="side.pylonX" :y1="side.Y(0.6)" :y2="side.wingY" stroke-width="2" />
      <ellipse :cx="side.podCx" :cy="side.podCy" :rx="side.podRx" :ry="side.podRy" stroke-width="2" :fill="C.bg" />
      <path :d="side.airfoil" stroke-width="2" :fill="C.bg" />
      <line :x1="side.tailX1" :x2="side.tailX2" :y1="side.Y(0)" :y2="side.Y(0)" stroke-width="5" />
      <path :d="side.fin" stroke-width="2" />
      <g v-if="design.hasProp">
        <line :x1="side.propX" :x2="side.propX" :y1="side.propY1" :y2="side.propY2" stroke-width="4" stroke-linecap="round" />
        <circle :cx="side.propX" :cy="side.hubY" r="5" :fill="C.line" />
      </g>
      <!-- MAC の範囲と重心 -->
      <line :x1="side.macX1" :x2="side.macX2" :y1="side.wingY - 18" :y2="side.wingY - 18" :stroke="C.sub" stroke-width="1.2" marker-start="url(#bp-arrow)" marker-end="url(#bp-arrow)" />
      <text :x="(side.macX1 + side.macX2) / 2" :y="side.wingY - 24" :fill="C.sub" stroke="none" font-size="12" text-anchor="middle">MAC {{ f(s.mac, 2) }} m</text>
      <line :x1="side.cgX" :x2="side.cgX" :y1="side.wingY - 8" :y2="side.Y(0) + 8" :stroke="C.cg" stroke-width="1" stroke-dasharray="4 3" />
      <g :stroke="C.cg" stroke-width="2">
        <circle :cx="side.cgX" :cy="side.cgY" r="7" :fill="C.bg" />
        <line :x1="side.cgX - 7" :y1="side.cgY" :x2="side.cgX + 7" :y2="side.cgY" />
        <line :x1="side.cgX" :y1="side.cgY - 7" :x2="side.cgX" :y2="side.cgY + 7" />
      </g>
      <text :x="side.cgX" :y="Math.max(side.Y(0), side.podCy + side.podRy) + 20" :fill="C.cg" stroke="none" font-size="13" text-anchor="middle">CG {{ design.cg }}% MAC</text>
      <text :x="side.finLabelX" :y="side.finLabelY" :text-anchor="side.finLabelAnchor" :fill="C.dim" stroke="none" font-size="13">{{ t('blueprint.finLabel', { v: f(design.finHeight) }) }}</text>
    </g>

    <!-- 正面図 -->
    <g :stroke="C.line" fill="none">
      <text x="40" y="772" :fill="C.sub" stroke="none" font-size="15">{{ t('blueprint.frontView') }}</text>
      <polyline :points="`${front.left.x},${front.left.y} ${front.cx},${front.cy} ${front.right.x},${front.right.y}`" stroke-width="4" stroke-linejoin="round" />
      <line :x1="front.cx" :x2="front.cx" :y1="front.cy" :y2="front.finTop" stroke-width="2" />
      <circle :cx="front.cx" :cy="front.cy + front.podR" :r="front.podR" stroke-width="2" :fill="C.bg" />
      <circle v-if="front.propHalf" :cx="front.cx" :cy="front.cy + front.podR" :r="front.propHalf" :stroke="C.sub" stroke-width="1" stroke-dasharray="4 4" />
      <text :x="front.left.x - 10" :y="front.left.y + 5" :fill="C.dim" stroke="none" font-size="13" text-anchor="end">{{ t('blueprint.dihedralLabel', { v: f(design.dihedral) }) }}</text>
    </g>

    <!-- 諸元表 -->
    <g font-size="14">
      <rect x="770" y="504" width="400" :height="rows.length * 21 + 40" fill="none" :stroke="C.line" stroke-width="1.5" />
      <text x="786" y="528" :fill="C.line" font-size="16" font-weight="700">{{ t('blueprint.specs') }}</text>
      <g v-for="(r, i) in rows" :key="r[0]">
        <text x="786" :y="552 + i * 21" :fill="C.sub">{{ r[0] }}</text>
        <text x="1158" :y="552 + i * 21" :fill="C.line" text-anchor="end">{{ r[1] }}</text>
      </g>
    </g>
  </svg>
</template>
