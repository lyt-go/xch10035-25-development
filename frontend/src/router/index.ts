import { createRouter, createWebHistory } from 'vue-router'

import ArchiveManage from '@/views/ArchiveManage.vue'
import Overview from '@/views/Overview.vue'
import PermitManage from '@/views/PermitManage.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/archive_manage', name: 'archive-manage', component: ArchiveManage },
    { path: '/permit_manage', name: 'permit-manage', component: PermitManage },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
