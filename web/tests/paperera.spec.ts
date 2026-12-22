// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Paperera de convocatòries i convocatòria vigent des de la pestanya Estat.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '../src/router'
import { confirmacio } from '../src/composables/accio'
import PaperaView from '../src/views/admin/PaperaView.vue'
import ConvocatoriaView from '../src/views/admin/ConvocatoriaView.vue'
import type { ConvocatoriaPaperera } from '../src/api/admin'

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body }
}
const router = () => createRouter({ history: createMemoryHistory(), routes })
const crides = (f: ReturnType<typeof vi.fn>, metode: string) =>
  f.mock.calls.filter(([, init]) => (init as RequestInit | undefined)?.method === metode).map(([u, init]) => ({
    url: String(u),
    body: JSON.parse(String((init as RequestInit).body ?? 'null')),
  }))

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  vi.unstubAllGlobals()
  confirmacio.actual = null
})

const EN_PAPERERA: ConvocatoriaPaperera = {
  id: 500, codigo: 'M2023P', nombre: 'Eleccions Proves 2023', fecha: '2023-05-28', tipus: 'Municipals',
  estado_participacio: 'TANCADA', estado_escrutini: 'TANCADA', esborrada_en: '2026-12-10T12:30:00',
  esborrada_per: 'gestor1', esborrada_motiu: 'Duplicada', meses: 90, meses_amb_dades: 90, historic: true,
}

describe('paperera', () => {
  it('llista les convocatòries i en recupera una', async () => {
    let llista = [EN_PAPERERA]
    const f = vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        llista = []
        return resposta(200, { ...EN_PAPERERA, assistent: [] })
      }
      return resposta(200, llista)
    })
    vi.stubGlobal('fetch', f)
    const w = mount(PaperaView, { global: { plugins: [router()] } })
    await flushPromises()
    const fila = w.find('tbody tr')
    expect(fila.text()).toContain('M2023P')
    expect(fila.text()).toContain('90 meses · 90 amb dades · històric')
    expect(fila.text()).toContain('gestor1')
    expect(fila.text()).toContain('Duplicada')
    await fila.findAll('button')[0]!.trigger('click')
    expect(confirmacio.actual?.missatge).toContain('tal com era')
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    expect(crides(f, 'POST')[0]!.url).toContain('/admin/paperera/500/recupera')
    expect(w.text()).toContain('M2023P s’ha recuperat.')
    expect(w.text()).toContain('La paperera és buida')
  })

  it('l’esborrat definitiu demana el codi i l’envia', async () => {
    const f = vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === 'DELETE'
        ? resposta(200, { codigo: 'M2023P', meses: 90, registres_vots: 900, partits: 10, colegis: 3, files_cens: 0 })
        : resposta(200, [EN_PAPERERA]),
    )
    vi.stubGlobal('fetch', f)
    const w = mount(PaperaView, { global: { plugins: [router()] } })
    await flushPromises()
    await w.find('button.boto--perill').trigger('click')
    expect(confirmacio.actual?.codi).toBe('M2023P')
    expect(confirmacio.actual?.missatge).toContain('i els resultats històrics')
    confirmacio.actual!.resol({ motiu: 'Ja no cal' })
    await flushPromises()
    const [d] = crides(f, 'DELETE')
    expect(d!.url).toContain('/admin/paperera/500')
    expect(d!.body).toEqual({ codi_confirmacio: 'M2023P', motivo: 'Ja no cal' })
  })
})

describe('fitxa de la convocatòria', () => {
  const detall = (vigente: boolean) => ({
    id: 267, tipo_id: 1, codigo: 'M2023', nombre: 'Eleccions Municipals 2023', fecha: '2023-05-28',
    estado_participacio: 'TANCADA', estado_escrutini: 'TANCADA', vigente, num_avances: 2,
    hora_avance1: '11:00', hora_avance2: '18:00', hora_avance3: null, num_regidores: 25, notas: null,
    ini_participacio_ts: null, ini_escrutini_ts: null, assistent: [],
  })
  function stub(vigente: boolean) {
    const f = vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST' && url.endsWith('/vigent')) return resposta(200, detall(true))
      if (init?.method === 'POST' && url.endsWith('/paperera')) return resposta(200, { id: 267, codigo: 'M2023' })
      if (url.endsWith('/verificacio')) return resposta(200, { moduls: { participacio: {}, escrutini: {} } })
      if (url.endsWith('/meses') || url.endsWith('/colegis')) return resposta(200, [])
      if (url.includes('/inicialitzacions')) return resposta(404, { detail: 'x' })
      return resposta(200, detall(vigente))
    })
    vi.stubGlobal('fetch', f)
    return f
  }
  async function munta(vigente: boolean) {
    const r = router()
    await r.push('/admin/convocatories/267')
    const w = mount(ConvocatoriaView, { props: { id: '267' }, global: { plugins: [r] } })
    await flushPromises()
    return { w, r }
  }

  it('la pestanya Estat marca la convocatòria com a vigent', async () => {
    const f = stub(false)
    const { w } = await munta(false)
    await w.find('#tab-estat').trigger('click')
    const boto = w.find('#estat-vigent').element.closest('section')!.querySelector('button')!
    expect(boto.textContent).toContain('Marca com a vigent')
    boto.click()
    await flushPromises()
    expect(crides(f, 'POST').map((c) => c.url)).toEqual([expect.stringContaining('/convocatories/267/vigent')])
    expect(w.text()).toContain('M2023 és ara la convocatòria vigent.')
    expect(w.find('#panell-estat').text()).not.toContain('Esborrar la convocatòria')
  })

  it('Inicialitzar envia a la paperera, però no la vigent', async () => {
    stub(true)
    let m = await munta(true)
    await m.w.find('#tab-inicialitzar').trigger('click')
    expect(m.w.find('#panell-inicialitzar').text()).toContain('És la convocatòria vigent')
    m.w.unmount()

    const f = stub(false)
    m = await munta(false)
    await m.w.find('#tab-inicialitzar').trigger('click')
    const boto = m.w.findAll('#panell-inicialitzar button').find((b) => b.text().includes('Envia a la paperera'))!
    await boto.trigger('click')
    expect(confirmacio.actual?.missatge).toContain('No s’esborra cap dada')
    confirmacio.actual!.resol({ motiu: 'Duplicada' })
    await flushPromises()
    expect(crides(f, 'POST')[0]).toEqual({ url: expect.stringContaining('/convocatories/267/paperera'), body: { motivo: 'Duplicada' } })
    expect(m.r.currentRoute.value.fullPath).toBe('/admin/convocatories?paperera=M2023')
  })
})
