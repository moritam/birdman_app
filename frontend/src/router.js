import { createRouter, createWebHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import FlightView from './views/FlightView.vue'
import RankingView from './views/RankingView.vue'
import DesignView from './views/DesignView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/flights/:id', name: 'flight', component: FlightView, props: true },
    { path: '/design', name: 'design', component: DesignView },
    { path: '/ranking', name: 'ranking', component: RankingView },
  ],
  scrollBehavior: () => ({ top: 0 }),
})
