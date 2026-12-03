import { createRouter, createWebHistory } from 'vue-router'
import i18n from './i18n.js'
import HomeView from './views/HomeView.vue'
import FlightView from './views/FlightView.vue'
import RankingView from './views/RankingView.vue'
import DesignView from './views/DesignView.vue'
import NotFoundView from './views/NotFoundView.vue'
import PilotView from './views/PilotView.vue'
import JobView from './views/JobView.vue'
import AdminView from './views/AdminView.vue'
import PedalProtoView from './views/PedalProtoView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/flights/:id', name: 'flight', component: FlightView, props: true },
    { path: '/design', name: 'design', component: DesignView },
    { path: '/ranking', name: 'ranking', component: RankingView },
    { path: '/pilots/:name', name: 'pilot', component: PilotView, props: true },
    { path: '/jobs/:jobId', name: 'job', component: JobView, props: true },
    { path: '/admin', name: 'admin', component: AdminView },
    // 連打プロトタイプ (検証用。通常のナビゲーションには載せない)
    { path: '/proto/pedal', name: 'pedal-proto', component: PedalProtoView },
    { path: '/:path(.*)*', name: 'notfound', component: NotFoundView },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

// サーバーは記録ページのタイトルを記録に合わせて返す (SNS のプレビュー用) ので、
// 画面を移ったときは既定のタイトルに戻す。記録ページは FlightView が付け直す
router.afterEach(() => { document.title = i18n.global.t('app.title') })

export default router
