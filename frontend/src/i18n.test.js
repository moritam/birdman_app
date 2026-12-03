// 文言カタログ (ja / en) の突き合わせと、vue-i18n での描画のテスト (npm test)
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { createI18n } from 'vue-i18n'
import ja from './locales/ja.js'
import en from './locales/en.js'

function flatKeys(obj, prefix = '') {
  return Object.entries(obj).flatMap(([k, v]) => {
    const key = prefix ? `${prefix}.${k}` : k
    return v && typeof v === 'object' ? flatKeys(v, key) : [key]
  }).sort()
}

describe('文言カタログ', () => {
  it('ja と en でキーがそろっている', () => {
    assert.deepEqual(flatKeys(en), flatKeys(ja))
  })

  it('アプリ名は英語で Birdman Grand Prix', () => {
    assert.equal(en.app.title, 'Birdman Grand Prix')
    assert.equal(ja.app.title, '鳥人間グランプリ')
  })
})

describe('vue-i18n での描画', () => {
  const i18n = createI18n({ legacy: false, locale: 'ja', fallbackLocale: 'ja', messages: { ja, en } })
  const t = (key, params) => i18n.global.t(key, params ?? {})

  it('ページタイトルの | はリテラルとして出る', () => {
    assert.equal(t('flight.pageTitle', { name: '風号', distance: '123.45 m' }), '風号 が 123.45 m 飛行！ | 鳥人間グランプリ')
    i18n.global.locale.value = 'en'
    assert.equal(t('flight.pageTitle', { name: 'Wind', distance: '123.45 m' }), 'Wind flew 123.45 m! | Birdman Grand Prix')
    i18n.global.locale.value = 'ja'
  })

  it("英語のアポストロフィ (Judge's) がそのまま出る", () => {
    i18n.global.locale.value = 'en'
    assert.equal(t('flight.judgeTitle'), "📝 Judge's Comments")
    i18n.global.locale.value = 'ja'
  })

  it('シーズン名は言語ごとに組み立てられる', () => {
    assert.equal(t('ranking.season', { year: 2026, month: 12, monthName: 'December' }), '2026年12月シーズン')
    i18n.global.locale.value = 'en'
    assert.equal(t('ranking.season', { year: 2026, month: 12, monthName: 'December' }), 'December 2026 Season')
    i18n.global.locale.value = 'ja'
  })

  it('シェア文が言語ごとに組み立てられる', () => {
    assert.equal(t('share.flightText', { name: '風号', distance: '1.23 km', rank: 2, total: 9 }),
      '風号 が 1.23 km 飛んだ！（2 位 / 9 機中）#鳥人間グランプリ')
    i18n.global.locale.value = 'en'
    assert.equal(t('share.flightText', { name: 'Wind', distance: '1.23 km', rank: 2, total: 9 }),
      'Wind flew 1.23 km! (#2 of 9) #BirdmanGrandPrix')
    i18n.global.locale.value = 'ja'
  })
})
