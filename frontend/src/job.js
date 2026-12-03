// 審査ジョブのポーリング (JobView から使う)。

const defaultSleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

// fetchJob() を呼び、status が 'ready' (審査完了・飛行待ち) か 'done' か 'error' に
// なるまで intervalMs 待って繰り返す。毎回 onUpdate(job) を呼び、最後の job を返す。
// sleep はテスト用に差し替えられる
export async function pollJob(fetchJob, { intervalMs = 1500, sleep = defaultSleep, onUpdate = () => {} } = {}) {
  for (;;) {
    const job = await fetchJob()
    onUpdate(job)
    if (job.status === 'ready' || job.status === 'done' || job.status === 'error') return job
    await sleep(intervalMs)
  }
}
