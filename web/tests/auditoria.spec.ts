// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { esError, query, textCela } from '../src/api/auditoria'
import AuditoriaView from '../src/views/admin/AuditoriaView.vue'

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body, blob: async () => new Blob() }
}

const PAGINA = {
  items: [
    { id: 2, ts: '2026-11-30T10:00:00', usuario: 'gestor1', accion: 'LOGIN_FALLIT', motivo: 'credencials' },
    { id: 1, ts: '2026-11-30T09:00:00', usuario: 'gestor1', accion: 'LOGIN', motivo: null },
  ],
  total: 120,
  pagina: 1,
  mida: 50,
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('utilitats de l’auditoria', () => {
  it('només envia els filtres amb valor', () => {
    expect(query({ usuari: ' gestor1 ', des_de: '', resultat: 'error' }, { pagina: 2 })).toBe('?usuari=gestor1&resultat=error&pagina=2')
    expect(query({})).toBe('')
  })

  it('formata les cel·les', () => {
    expect(textCela('motivo', null)).toBe('—')
    expect(textCela('filtros', { districte: '1' })).toBe('{"districte":"1"}')
    expect(textCela('ts', '2026-11-30T10:00:00')).toContain('2026')
  })

  it('marca els errors', () => {
    expect(esError('accessos', { id: 1, accion: 'BLOQUEIG' })).toBe(true)
    expect(esError('accessos', { id: 1, accion: 'LOGOUT' })).toBe(false)
    expect(esError('consultes', { id: 1, resultado: 403 })).toBe(true)
    expect(esError('consultes', { id: 1, resultado: 200 })).toBe(false)
  })
})

describe('AuditoriaView', () => {
  it('carrega els accessos, pagina i obre la vista per usuari', async () => {
    const fetch = vi.fn().mockImplementation(async (url: string) =>
      url.includes('/usuari/')
        ? resposta(200, {
            usuari: 'gestor1',
            items: [{ font: 'consultes', ts: '2026-11-30T10:00:00', tipus: 'mesa', recurs: '/m', id_recurs: '7', resultat: 200, detall: null }],
          })
        : resposta(200, PAGINA),
    )
    vi.stubGlobal('fetch', fetch)
    const w = mount(AuditoriaView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(fetch.mock.calls[0][0]).toBe('/api/v1/admin/auditoria/accessos?pagina=1&mida=50')
    expect(w.text()).toContain('120 registres')
    expect(w.findAll('tbody tr.fila-error')).toHaveLength(1)

    await w.findAll('button').find((b) => b.text() === 'Següent')!.trigger('click')
    await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('pagina=2')

    await w.find('button.enllac').trigger('click')
    await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toBe('/api/v1/admin/auditoria/usuari/gestor1')
    expect(w.text()).toContain('Activitat de gestor1')
  })

  it('canviar de pestanya envia els filtres a la nova font', async () => {
    const fetch = vi.fn().mockResolvedValue(resposta(200, { ...PAGINA, items: [], total: 0 }))
    vi.stubGlobal('fetch', fetch)
    const w = mount(AuditoriaView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    await w.find('#a-usuari').setValue('gestor1')
    await w.find('#tab-consultes').trigger('click')
    await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toBe('/api/v1/admin/auditoria/consultes?usuari=gestor1&pagina=1&mida=50')
    expect(w.text()).toContain('Cap registre')
  })

  it('mostra l’error de l’API', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(resposta(403, { detail: 'Accés denegat.' })))
    const w = mount(AuditoriaView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(w.text()).toContain('Accés denegat.')
  })
})
