import { createRouter, createWebHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import FlightView from './views/FlightView.vue'
import RankingView from './views/RankingView.vue'
import DesignView from './views/DesignView.vue'
import NotFoundView from './views/NotFoundView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/flights/:id', name: 'flight', component: FlightView, props: true },
    { path: '/design', name: 'design', component: DesignView },
    { path: '/ranking', name: 'ranking', component: RankingView },
    { path: '/:path(.*)*', name: 'notfound', component: NotFoundView },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

// サーバーは記録ページのタイトルを記録に合わせて返す (SNS のプレビュー用) ので、
// 画面を移ったときは既定のタイトルに戻す。記録ページは FlightView が付け直す
router.afterEach(() => { document.title = '鳥人間グランプリ' })

export default router
