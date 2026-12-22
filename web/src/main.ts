// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { router } from './router'
import { setUnauthorizedHandler } from './api/http'
import { useSessioStore } from './stores/sessio'
import './styles/tokens.css'
import './styles/admin.css'

const app = createApp(App).use(createPinia()).use(router)

// Sessió caducada en qualsevol petició autenticada: tornar al login i, després, on era.
setUnauthorizedHandler(() => {
  useSessioStore().oblidar()
  const actual = router.currentRoute.value
  if (actual.name !== 'entrar') void router.push({ name: 'entrar', query: { tornar: actual.fullPath, caducada: '1' } })
})

app.mount('#app')
