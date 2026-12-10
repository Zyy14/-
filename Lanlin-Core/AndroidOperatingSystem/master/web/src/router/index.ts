import { createRouter, createWebHistory } from 'vue-router'
import AppLayout from '../layouts/AppLayout.vue'
import PrepHome from '../views/PrepHome.vue'
import LogsView from '../views/LogsView.vue'
import DunsBoardView from '../views/DunsBoardView.vue'
import WorkbookView from '../views/WorkbookView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: AppLayout,
      children: [
        { path: '', name: 'prep', component: PrepHome },
        { path: 'duns', name: 'duns', component: DunsBoardView },
        { path: 'workbook', name: 'workbook', component: WorkbookView },
        { path: 'logs', name: 'logs', component: LogsView },
      ],
    },
  ],
})

export default router
