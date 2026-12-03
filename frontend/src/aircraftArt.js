// 飛行アニメーション用の機体イラスト (プロペラ付きの飛行機) の描画。
// 設計図の画像そのものは飛ばさず、審査スコアで姿が少し変わるイラストを飛ばす。
// 描画以外の計算 (スコア → 形) はここに分けてあり、テストできる。

const clampScore = (v) => Math.max(0, Math.min(10, Number(v) || 0))

/**
 * 審査スコアから機体の見た目のパラメータを作る。
 * wing: 主翼の長さ (翼面積とアスペクト比が高いほど長い)、
 * prop: プロペラの大きさ (推進スコアが高いほど大きい)、
 * tail: 尾翼の大きさ (安定性が高いほど大きい)。どれも 0.0〜1.0 の割合で返す。
 */
export function aircraftShape(scores = {}) {
  const wing = (clampScore(scores.wing_area) + clampScore(scores.aspect_ratio)) / 20
  return {
    wing,
    prop: clampScore(scores.propulsion) / 10,
    tail: clampScore(scores.stability) / 10,
  }
}

// イラストの色 (アプリのパレット)
const INK = '#141210'
const PAPER = '#ede6d6'
const BLOOD = '#c8102e'

/**
 * 機体を (0, 0) を中心に描く。呼び出し側で translate / rotate しておくこと。
 * size: 機体の横幅 (px)。propAngle: プロペラの回転角 (ラジアン)。
 * spin: プロペラの回転の勢い 0.0〜1.0 (回転円盤の濃さに使う)。
 * broken: 空中分解の進み具合 0.0〜1.0 (前半と後半が離れていく)。
 */
export function drawAircraft(ctx, { size, shape, propAngle = 0, spin = 0, broken = 0 }) {
  const u = size / 100 // 100 単位の座標系で描く
  const wingLen = 34 + 26 * shape.wing // 主翼の前後長 (半分)
  const propR = (7 + 10 * shape.prop) * u // プロペラの半径
  const tailLen = 8 + 6 * shape.tail

  ctx.lineWidth = Math.max(1.5, 2.2 * u)
  ctx.lineCap = 'round'

  // 空中分解: 機首側 (主翼とプロペラ) と尾部側に分かれて離れる
  const sections = broken > 0
    ? [{ dx: broken * 26 * u, dy: broken * 10 * u, rot: broken * 0.9, part: 'front' },
       { dx: -broken * 30 * u, dy: broken * 16 * u, rot: -broken * 1.4, part: 'rear' }]
    : [{ dx: 0, dy: 0, rot: 0, part: 'all' }]

  for (const s of sections) {
    ctx.save()
    ctx.translate(s.dx, s.dy)
    ctx.rotate(s.rot)
    const front = s.part !== 'rear'
    const rear = s.part !== 'front'

    if (rear) {
      // 胴体 (尾部側): 尾翼から中央まで
      ctx.strokeStyle = INK
      ctx.beginPath()
      ctx.moveTo(-48 * u, 3 * u)
      ctx.quadraticCurveTo(-24 * u, 6 * u, 2 * u, 2 * u)
      ctx.stroke()
      // 尾翼 (水平 + 垂直)
      ctx.beginPath()
      ctx.moveTo(-48 * u, 3 * u)
      ctx.lineTo((-48 - tailLen * 0.4) * u, (3 - tailLen) * u)
      ctx.moveTo(-48 * u, 3 * u)
      ctx.lineTo((-48 + tailLen * 0.7) * u, (3 - tailLen * 0.8) * u)
      ctx.stroke()
    }
    if (front) {
      // 胴体 (機首側): 中央から機首まで
      ctx.strokeStyle = INK
      ctx.beginPath()
      ctx.moveTo(-6 * u, 2 * u)
      ctx.quadraticCurveTo(20 * u, 4 * u, 44 * u, 1 * u)
      ctx.stroke()
      // 主翼 (少し後退角をつけた長い翼)
      ctx.beginPath()
      ctx.moveTo(-wingLen * u, -6 * u)
      ctx.quadraticCurveTo(0, -10 * u, wingLen * 0.92 * u, -5 * u)
      ctx.stroke()
      // 翼の赤い先端
      ctx.strokeStyle = BLOOD
      ctx.beginPath()
      ctx.moveTo(wingLen * 0.72 * u, -5.8 * u)
      ctx.quadraticCurveTo(wingLen * 0.84 * u, -5.4 * u, wingLen * 0.92 * u, -5 * u)
      ctx.stroke()
      ctx.strokeStyle = INK
      // パイロット (頭と体)
      ctx.fillStyle = INK
      ctx.beginPath()
      ctx.arc(2 * u, -3 * u, 4.6 * u, 0, Math.PI * 2)
      ctx.fill()
      ctx.beginPath()
      ctx.moveTo(2 * u, 1 * u)
      ctx.lineTo(10 * u, 3 * u)
      ctx.stroke()
      // プロペラ (機首)。回っているときは円盤も描く
      if (spin > 0.03) {
        ctx.fillStyle = `rgba(20,18,16,${0.10 + 0.16 * spin})`
        ctx.beginPath()
        ctx.ellipse(46 * u, 1 * u, 2.6 * u, propR, 0, 0, Math.PI * 2)
        ctx.fill()
      }
      ctx.save()
      ctx.translate(46 * u, 1 * u)
      ctx.rotate(propAngle)
      ctx.beginPath()
      ctx.moveTo(0, -propR)
      ctx.lineTo(0, propR)
      ctx.stroke()
      ctx.restore()
      // 機首の赤い帯
      ctx.strokeStyle = BLOOD
      ctx.beginPath()
      ctx.moveTo(38 * u, 0.4 * u)
      ctx.lineTo(38 * u, 2.6 * u)
      ctx.stroke()
      ctx.strokeStyle = INK
    }
    ctx.restore()
  }
  ctx.lineWidth = 1
}
