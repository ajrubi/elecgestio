// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { api, ApiError, CSRF_HEADER, setUnauthorizedHandler } from '../src/api/http'
import { guarda, routes, rutaSegura } from '../src/router'
import { useSessioStore } from '../src/stores/sessio'
import LoginView from '../src/views/auth/LoginView.vue'
import CapcaleraSessio from '../src/components/CapcaleraSessio.vue'

const GESTOR = { usuari: 'gestor1', nom: 'Gestor Prova', rol: 'gestio', uor: 'U010', caduca: 0 }
const ADMIN = { usuari: 'admin1', nom: 'Admin Prova', rol: 'admin', uor: 'U020', caduca: 0 }

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body }
}

function routerDeProva() {
  const r = createRouter({ history: createMemoryHistory(), routes })
  r.beforeEach(guarda)
  return r
}

beforeEach(() => {
  setActivePinia(createPinia())
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  setUnauthorizedHandler(null)
})

describe('client HTTP', () => {
  it('envia el testimoni CSRF a les escriptures i no a les lectures', async () => {
    // jsdom no desa cookies __Host- (cal https): se simula la lectura de document.cookie.
    vi.spyOn(document, 'cookie', 'get').mockReturnValue('altra=1; __Host-elecgestio_csrf=abc123')
    const f = vi.fn().mockResolvedValue(resposta(200, {}))
    vi.stubGlobal('fetch', f)
    await api('/api/v1/x', { method: 'POST', body: {} })
    await api('/api/v1/x')
    expect(f.mock.calls[0][1].headers[CSRF_HEADER]).toBe('abc123')
    expect(f.mock.calls[1][1].headers[CSRF_HEADER]).toBeUndefined()
    expect(f.mock.calls[0][1].credentials).toBe('same-origin')
  })

  it('un 401 avisa el gestor global i llança ApiError amb el missatge de l’API', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(resposta(401, { detail: 'La sessió ha caducat.' })))
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    await expect(api('/api/v1/x')).rejects.toMatchObject({ status: 401, message: 'La sessió ha caducat.' })
    expect(handler).toHaveBeenCalledOnce()
  })

  it('missatge genèric si l’API no retorna detall', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 503, json: async () => { throw new Error() } }))
    const err = await api('/api/v1/x').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.message).toContain('no està disponible')
  })
})

describe('guardes de ruta', () => {
  it('sense sessió, una ruta de gestió porta al login amb la ruta de tornada', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(resposta(401, { detail: 'x' })))
    const r = routerDeProva()
    await r.push('/gestio')
    expect(r.currentRoute.value.name).toBe('entrar')
    expect(r.currentRoute.value.query.tornar).toBe('/gestio')
  })

  it('gestió no pot obrir l’administració', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(resposta(200, GESTOR)))
    const r = routerDeProva()
    await r.push('/admin')
    expect(r.currentRoute.value.name).toBe('acces-denegat')
  })

  it('l’administrador pot obrir l’administració i la gestió', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(resposta(200, ADMIN)))
    const r = routerDeProva()
    await r.push('/admin')
    expect(r.currentRoute.value.name).toBe('admin')
    await r.push('/gestio')
    expect(r.currentRoute.value.name).toBe('gestio')
  })

  it('les rutes públiques no demanen sessió', async () => {
    const f = vi.fn()
    vi.stubGlobal('fetch', f)
    const r = routerDeProva()
    await r.push('/')
    expect(r.currentRoute.value.name).toBe('inici')
    expect(f).not.toHaveBeenCalled()
  })

  it.each(['//dolent.example', 'https://dolent.example', '/\\dolent', 'gestio', 42])(
    'no accepta redireccions externes: %s',
    (v) => expect(rutaSegura(v)).toBeNull(),
  )
})

describe('pantalla de login', () => {
  async function muntar(fetchMock: ReturnType<typeof vi.fn>, query = {}) {
    vi.stubGlobal('fetch', fetchMock)
    const r = routerDeProva()
    await r.push({ name: 'entrar', query })
    const w = mount(LoginView, { global: { plugins: [r] } })
    return { w, r }
  }

  it('entra i va a la pàgina del perfil', async () => {
    const { w, r } = await muntar(vi.fn().mockResolvedValue(resposta(200, ADMIN)))
    await w.find('#usuari').setValue('admin1')
    await w.find('#contrasenya').setValue('x')
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(r.currentRoute.value.name).toBe('admin')
    expect((w.find('#contrasenya').element as HTMLInputElement).value).toBe('')
  })

  it('torna a la ruta demanada si és interna', async () => {
    const { w, r } = await muntar(vi.fn().mockResolvedValue(resposta(200, GESTOR)), { tornar: '/gestio' })
    await w.find('#usuari').setValue('gestor1')
    await w.find('#contrasenya').setValue('x')
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(r.currentRoute.value.fullPath).toBe('/gestio')
  })

  it('mostra «Accés denegat» si l’usuari no és de cap grup', async () => {
    const { w } = await muntar(vi.fn().mockResolvedValue(resposta(403, { detail: 'Accés denegat. El teu usuari no té permís.' })))
    await w.find('#usuari').setValue('cap1')
    await w.find('#contrasenya').setValue('x')
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(w.find('[role="alert"]').text()).toContain('Accés denegat')
  })

  it('no envia res si falten camps', async () => {
    const f = vi.fn()
    const { w } = await muntar(f)
    await w.find('form').trigger('submit')
    expect(f).not.toHaveBeenCalled()
    expect(w.find('[role="alert"]').exists()).toBe(true)
  })
})

describe('capçalera', () => {
  it('mostra el nom i el perfil, i tanca la sessió', async () => {
    const f = vi.fn().mockResolvedValue(resposta(204))
    vi.stubGlobal('fetch', f)
    const r = routerDeProva()
    const store = useSessioStore()
    store.sessio = { ...GESTOR, rol: 'gestio' }
    const w = mount(CapcaleraSessio, { global: { plugins: [r] } })
    expect(w.text()).toContain('Gestor Prova')
    expect(w.text()).toContain('Gestió')
    expect(w.text()).not.toContain('Administració')
    await w.find('button.sortir').trigger('click')
    await flushPromises()
    expect(f.mock.calls[0][0]).toBe('/api/v1/auth/logout')
    expect(store.sessio).toBeNull()
  })
})
