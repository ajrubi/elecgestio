// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { createRouter, createWebHistory, type RouteLocationNormalized, type Router } from 'vue-router'
import type { Rol } from './api/auth'
import { useSessioStore } from './stores/sessio'
import ParticipacioPublicaView from './views/public/ParticipacioPublicaView.vue'

declare module 'vue-router' {
  interface RouteMeta {
    /** Perfil mínim per entrar-hi. Sense valor: ruta pública. */
    rol?: Rol
    titol?: string
  }
}

export const routes = [
  // Informació pública: Participació, Vots a partits i Resum per mesa i partits.
  { path: '/', name: 'inici', component: ParticipacioPublicaView, meta: { titol: 'Participació' } },
  { path: '/vots', name: 'vots', component: () => import('./views/public/VotsPartitsView.vue'), meta: { titol: 'Vots a partits' } },
  { path: '/avancos', redirect: '/' },
  { path: '/meses', name: 'meses', component: () => import('./views/public/MesesView.vue'), meta: { titol: 'Resum per mesa i partits' } },
  { path: '/entrar', name: 'entrar', component: () => import('./views/auth/LoginView.vue'), meta: { titol: 'Inicia la sessió' } },
  {
    path: '/acces-denegat',
    name: 'acces-denegat',
    component: () => import('./views/auth/AccesDenegat.vue'),
    meta: { titol: 'Accés denegat' },
  },
  {
    path: '/gestio',
    name: 'gestio',
    component: () => import('./views/gestio/GestioInici.vue'),
    meta: { rol: 'gestio' as Rol, titol: 'Gestió' },
  },
  {
    path: '/gestio/participacio',
    name: 'gestio-participacio',
    component: () => import('./views/gestio/ParticipacioView.vue'),
    meta: { rol: 'gestio' as Rol, titol: 'Participació' },
  },
  {
    path: '/gestio/escrutini',
    name: 'gestio-escrutini',
    component: () => import('./views/gestio/EscrutiniView.vue'),
    meta: { rol: 'gestio' as Rol, titol: 'Escrutini' },
  },
  {
    path: '/admin',
    name: 'admin',
    component: () => import('./views/admin/AdminInici.vue'),
    meta: { rol: 'admin' as Rol, titol: 'Administració' },
  },
  {
    path: '/admin/partits',
    name: 'admin-partits',
    component: () => import('./views/admin/PartitsView.vue'),
    meta: { rol: 'admin' as Rol, titol: 'Partits' },
  },
  {
    path: '/admin/convocatories',
    name: 'admin-convocatories',
    component: () => import('./views/admin/ConvocatoriesView.vue'),
    meta: { rol: 'admin' as Rol, titol: 'Convocatòries' },
  },
  {
    path: '/admin/convocatories/:id(\\d+)',
    name: 'admin-convocatoria',
    component: () => import('./views/admin/ConvocatoriaView.vue'),
    props: true,
    meta: { rol: 'admin' as Rol, titol: 'Convocatòria' },
  },
  {
    path: '/admin/paperera',
    name: 'admin-paperera',
    component: () => import('./views/admin/PaperaView.vue'),
    meta: { rol: 'admin' as Rol, titol: 'Paperera' },
  },
  {
    path: '/admin/partits-equivalents',
    name: 'admin-partits-equivalents',
    component: () => import('./views/admin/PartitsEquivalentsView.vue'),
    meta: { rol: 'admin' as Rol, titol: 'Partits equivalents' },
  },
  { path: '/gestio/partits-equivalents', redirect: '/admin/partits-equivalents' },
  {
    path: '/admin/migracio',
    name: 'admin-migracio',
    component: () => import('./views/admin/MigracioView.vue'),
    meta: { rol: 'admin' as Rol, titol: 'Migració de dades' },
  },
  {
    path: '/admin/auditoria',
    name: 'admin-auditoria',
    component: () => import('./views/admin/AuditoriaView.vue'),
    meta: { rol: 'admin' as Rol, titol: 'Auditoria' },
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

/** Només rutes internes de la SPA (evita redireccions obertes: //altre.domini, https://...). */
export function rutaSegura(valor: unknown): string | null {
  if (typeof valor !== 'string') return null
  if (!valor.startsWith('/') || valor.startsWith('//') || valor.startsWith('/\\')) return null
  return valor
}

/** Guarda de ruta. La API torna a comprovar-ho tot: això només és per a la navegació. */
export async function guarda(to: RouteLocationNormalized) {
  const requerit = to.meta.rol
  if (!requerit) return true
  const store = useSessioStore()
  try {
    await store.carregar()
  } catch {
    store.oblidar()
  }
  if (!store.autenticat) return { name: 'entrar', query: { tornar: to.fullPath } }
  if (requerit === 'admin' && !store.esAdmin) return { name: 'acces-denegat' }
  return true
}

export function crearRouter(): Router {
  const r = createRouter({ history: createWebHistory(), routes })
  r.beforeEach(guarda)
  r.afterEach((to) => {
    document.title = to.meta.titol ? `${to.meta.titol} · ElecGestió` : 'ElecGestió'
  })
  return r
}

export const router = crearRouter()
