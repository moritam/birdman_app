// FastAPI へのリクエスト。エラーは { message, errors } を持つ Error で投げる。
import i18n, { currentLocale } from './i18n.js'

const cache = new Map() // 投稿直後の結果を詳細画面で再取得しないため

async function request(url, options = {}) {
  let res
  try {
    res = await fetch(url, options)
  } catch {
    throw Object.assign(new Error(i18n.global.t('api.networkError')), { errors: {} })
  }
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = body.detail ?? {}
    const message = detail.error ?? (detail.errors ? i18n.global.t('api.checkInput') : i18n.global.t('api.genericError'))
    throw Object.assign(new Error(message), { status: res.status, errors: detail.errors ?? {} })
  }
  return body
}

// glyph: 「文字から設計」で作った機体ならその文字 (見た目の印に使うだけで、審査には関係しない)
// parentId: 改良元の記録の id (系譜)。同じパイロットの記録だけ指定できる
// locale: 審査コメントの言語 (今の表示言語を送る)
export async function createFlight(pilotName, imageFile, glyph = '', parentId = null) {
  const form = new FormData()
  form.append('pilot_name', pilotName)
  if (glyph) form.append('glyph', glyph)
  if (parentId != null) form.append('parent_id', parentId)
  form.append('locale', currentLocale())
  form.append('image', imageFile)
  const flight = await request('/api/flights', { method: 'POST', body: form })
  cache.set(String(flight.id), flight)
  return flight
}

// 非同期の投稿: すぐ { job_id, status: 'judging' } が返る。審査の結果は getFlightJob で取りに行く。
// 入力の誤りなどは createFlight と同じ形の Error になる
export function createFlightJob(pilotName, imageFile, glyph = '', parentId = null) {
  const form = new FormData()
  form.append('pilot_name', pilotName)
  if (glyph) form.append('glyph', glyph)
  if (parentId != null) form.append('parent_id', parentId)
  form.append('locale', currentLocale())
  form.append('image', imageFile)
  return request('/api/flight-jobs', { method: 'POST', body: form })
}

// { job_id, status: 'judging' | 'ready' | 'done' | 'error', flight, error, pending }。
// ready は審査完了・飛行待ち (pending に飛行画面用の機体情報が入る)。無い job_id は status 404 の Error
export function getFlightJob(jobId) {
  return request(`/api/flight-jobs/${encodeURIComponent(jobId)}`)
}

// 審査済みのジョブを飛ばして記録する。
// payload: { mode: 'auto' } か { mode: 'pedal', taps: [秒...], distance: クライアントの距離 }。
// pedal の距離はサーバーがタップログから再計算して確定する (主張距離は記録に使われない)
export function completeFlightJob(jobId, payload) {
  return request(`/api/flight-jobs/${encodeURIComponent(jobId)}/complete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

// ジョブ完了後に、結果画面で同じ記録を再取得しないよう cache に入れる
export function primeFlightCache(flight) {
  cache.set(String(flight.id), flight)
}

export async function getFlight(id) {
  return cache.get(String(id)) ?? request(`/api/flights/${id}`)
}

// filters: { period: 'all' | 'season' | 'week' | 'month', type: 'glider' | 'human_powered_prop', mode: 'pedal' | 'auto', pilot, glyph: true }
export function getRanking(limit = 50, filters = {}) {
  const params = new URLSearchParams({ limit })
  for (const [k, v] of Object.entries(filters)) if (v && v !== 'all') params.set(k, v)
  return request(`/api/flights?${params}`)
}

// パイロット個人ページ用のまとめ。記録が無ければ status 404 の Error になる
export function getPilot(name) {
  return request(`/api/pilots/${encodeURIComponent(name)}`)
}

// 殿堂入り: [{ season: 'YYYY-MM', entries: [記録...] }] (新しいシーズンから)
export function getHallOfFame() {
  return request('/api/hall-of-fame')
}

// 運営用の計器盤の数字。運営者トークンが違うと status 401 の Error になる
export function getAdminStats(token, days = 30) {
  return request(`/api/admin/stats?days=${days}`, { headers: { Authorization: `Bearer ${token}` } })
}

// 失敗の種類と機体の種類の表示名は、文言カタログの failure.* / type.* を使う (例: t(`failure.${f.failure}`))

export function formatDistance(m) {
  if (m >= 1000) return `${(m / 1000).toFixed(2)} km`
  return `${m.toFixed(2)} m`
}
