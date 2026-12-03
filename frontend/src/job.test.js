// job.js のテスト (npm test)
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { pollJob } from './job.js'

// 渡した job を順に返すフェイクの fetchJob
function fakeFetch(...jobs) {
  let calls = 0
  const fetchJob = async () => jobs[Math.min(calls++, jobs.length - 1)]
  return { fetchJob, calls: () => calls }
}

describe('審査ジョブのポーリング', () => {
  it('judging → judging → done と進み、done で止まって最後の job を返す', async () => {
    const done = { status: 'done', flight: { id: 7 }, error: null }
    const { fetchJob, calls } = fakeFetch({ status: 'judging' }, { status: 'judging' }, done)
    const waits = []
    const seen = []
    const last = await pollJob(fetchJob, {
      intervalMs: 500,
      sleep: async (ms) => { waits.push(ms) },
      onUpdate: (job) => seen.push(job.status),
    })
    assert.equal(last, done)
    assert.equal(calls(), 3)
    assert.deepEqual(waits, [500, 500]) // 完了してからは待たない
    assert.deepEqual(seen, ['judging', 'judging', 'done'])
  })

  it('ready (審査完了・飛行待ち) でも止まる', async () => {
    const ready = { status: 'ready', flight: null, error: null, pending: { evaluation: { scores: {} } } }
    const { fetchJob, calls } = fakeFetch({ status: 'judging' }, ready)
    const last = await pollJob(fetchJob, { sleep: async () => {} })
    assert.equal(last, ready)
    assert.equal(calls(), 2)
  })

  it('error でも止まる', async () => {
    const failed = { status: 'error', flight: null, error: '審査を断られました。' }
    const { fetchJob, calls } = fakeFetch({ status: 'judging' }, failed)
    const last = await pollJob(fetchJob, { sleep: async () => {} })
    assert.equal(last.error, '審査を断られました。')
    assert.equal(calls(), 2)
  })

  it('最初から done なら待たずに返す', async () => {
    let slept = false
    const last = await pollJob(fakeFetch({ status: 'done' }).fetchJob, { sleep: async () => { slept = true } })
    assert.equal(last.status, 'done')
    assert.equal(slept, false)
  })
})
