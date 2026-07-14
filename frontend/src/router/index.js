import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/deploy' },
  { path: '/deploy', name: 'Deploy', component: () => import('../views/DeployView.vue'), meta: { title: '部署管理' } },
  { path: '/history', name: 'History', component: () => import('../views/HistoryView.vue'), meta: { title: '部署历史' } },
  { path: '/environment', name: 'Environment', component: () => import('../views/EnvironmentView.vue'), meta: { title: '环境检测' } },
  { path: '/settings', name: 'Settings', component: () => import('../views/SettingsView.vue'), meta: { title: '全局配置' } }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to, from, next) => {
  document.title = `${to.meta.title} - 前置机自动化部署系统`
  next()
})

export default router
