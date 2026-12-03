// flight.js のテスト (npm test)
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  BREAKUP_AT, RUNUP_SEC, commentary, currentLine, debris, flightDuration, positionAt, prefersReducedMotion, progress, samplePath, timeScale, versusResult, versusText,
} from './flight.js'

// physics.build_path の素直な滑空と同じ形
const glide = (distance) => Array.from({ length: 81 }, (_, i) => ({ x: (distance * i) / 80, y: 10 * (1 - (i / 80) ** 1.15) }))

describe('位置の計算', () => {
  it('飛ぶ時間は 4〜14 秒で、遠くまで飛ぶほど長い', () => {
    assert.equal(flightDuration(0), 4)
    assert.equal(flightDuration(1e9), 14)
    assert.ok(flightDuration(1000) > flightDuration(50))
  })

  it('進み具合は 0 から 1 まで単調に増え、急降下だけはそのまま', () => {
    let prev = -1
    for (let i = 0; i <= 20; i++) {
      const p = progress(i / 20, 'none')
      assert.ok(p >= prev)
      prev = p
    }
    assert.equal(progress(0, 'none'), 0)
    assert.equal(progress(1, 'none'), 1)
    assert.equal(progress(0.3, 'nosedive'), 0.3)
    assert.equal(progress(2, 'none'), 1)
  })

  it('経路を補間し、助走中はプラットフォームの上にいる', () => {
    const path = glide(100)
    assert.deepEqual(samplePath(path, 0.5), path[40])
    assert.deepEqual(positionAt(path, 'none', 100, 0), { x: -6, y: 10, t: 0 })
    const end = positionAt(path, 'none', 100, RUNUP_SEC + flightDuration(100) + 5)
    assert.equal(end.t, 1)
    assert.equal(end.x, 100)
    assert.equal(end.y, 0)
  })
})

describe('実況テロップ', () => {
  it('テイクオフで始まり、着水で終わり、途中は経路の順に並ぶ', () => {
    const lines = commentary({ distance: 1234.5, failure: 'none', aircraftType: 'human_powered_prop' })
    assert.equal(lines[0].text, 'テイクオフ！')
    assert.equal(lines.at(-1).text, '着水！ 記録は 1.23 km')
    assert.ok(lines.at(-1).final)
    for (let i = 1; i < lines.length; i++) assert.ok(lines[i].f >= lines[i - 1].f)
    const texts = lines.map((l) => l.text)
    assert.ok(texts.includes('1 km 突破！'))
    assert.ok(texts.includes('ペダルが回る！ 低空で巡航に入った！'))
    assert.ok(!texts.includes('2 km 突破！'))
  })

  it('失敗の種類ごとに実況があり、空中分解は分解した地点で出る', () => {
    const lines = commentary({ distance: 30, failure: 'breakup', aircraftType: 'glider' })
    const crash = lines.find((l) => l.text.includes('空中分解'))
    assert.equal(crash.f, BREAKUP_AT)
    for (const failure of ['stall', 'spiral', 'nosedive']) {
      assert.equal(commentary({ distance: 30, failure, aircraftType: 'glider' }).length, 4) // 離陸・失敗・10m・着水
    }
  })

  it('着水の直前の節目は言わない (着水の実況と重なるため)', () => {
    const texts = commentary({ distance: 105, failure: 'none', aircraftType: 'glider' }).map((l) => l.text)
    assert.ok(!texts.includes('100 m 突破！'))
    assert.ok(texts.includes('50 m 突破！'))
  })

  it('今のテロップは、最後に越えた行', () => {
    const lines = commentary({ distance: 200, failure: 'none', aircraftType: 'glider' })
    assert.equal(currentLine(lines, -1), -1)
    assert.equal(lines[currentLine(lines, 0)].text, 'テイクオフ！')
    assert.equal(lines[currentLine(lines, 0.3)].text, '50 m 突破！') // 60 m 地点
    assert.equal(lines[currentLine(lines, 1)].text, '着水！ 記録は 200.00 m')
  })
})

describe('空中分解の破片', () => {
  it('同じ seed なら同じ散り方', () => {
    assert.deepEqual(debris(7), debris(7))
    assert.notDeepEqual(debris(7), debris(8))
    assert.equal(debris(7, 4).length, 4)
    assert.ok(debris(0).every((p) => p.vy < 0)) // 最初は上に跳ねる
  })
})

describe('対決の勝敗', () => {
  it('勝ち・負け・引き分けを判定し、差は絶対値', () => {
    assert.deepEqual(versusResult(112.5, 100), { outcome: 'win', diff: 12.5 })
    assert.deepEqual(versusResult(100, 112.5), { outcome: 'lose', diff: 12.5 })
    assert.deepEqual(versusResult(100, 100), { outcome: 'draw', diff: 0 })
  })

  it('勝敗の文言は、差の距離つきで分岐する', () => {
    assert.equal(versusText(112.5, 100), '12.50 m 差で勝利！')
    assert.equal(versusText(100, 112.5), '12.50 m 差で敗北…')
    assert.equal(versusText(100, 100), 'まったく同距離！ 引き分け')
    assert.equal(versusText(2500, 1000), '1.50 km 差で勝利！')
  })
})

describe('動きの軽減', () => {
  it('動きを減らす設定では時間が 20 倍速、そうでなければ等速', () => {
    assert.equal(timeScale(true), 20)
    assert.equal(timeScale(false), 1)
  })

  it('最長の飛行でも、20 倍速なら 1 秒未満で終わる', () => {
    assert.ok((RUNUP_SEC + flightDuration(1e9) + 1.6) / timeScale(true) < 1)
  })

  it('window が無い Node 環境では prefersReducedMotion は false', () => {
    assert.equal(prefersReducedMotion(), false)
  })
})
