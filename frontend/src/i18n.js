// 表示言語 (日本語 / 英語) の切り替え。選択は localStorage に保存し、既定は日本語。
import { createI18n } from 'vue-i18n'
import ja from './locales/ja.js'
import en from './locales/en.js'

export const LOCALE_KEY = 'birdman.locale'
export const SUPPORTED_LOCALES = ['ja', 'en']

export function readLocale() {
  try {
    const v = localStorage.getItem(LOCALE_KEY)
    return SUPPORTED_LOCALES.includes(v) ? v : 'ja'
  } catch {
    return 'ja'
  }
}

export function saveLocale(locale) {
  try { localStorage.setItem(LOCALE_KEY, locale) } catch { /* 保存できなくても切り替えはできる */ }
}

const i18n = createI18n({
  legacy: false,
  locale: readLocale(),
  fallbackLocale: 'ja',
  messages: { ja, en },
})

/** コンポーネントの外 (api.js など) から今の言語を引く。 */
export function currentLocale() {
  return i18n.global.locale.value
}

export default i18n
