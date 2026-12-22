// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Administració · Partits equivalents: suggeriments, parelles noves/absents, cerca i grups.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '../src/router'
import PartitsEquivalentsView from '../src/views/admin/PartitsEquivalentsView.vue'
import type { GrupEquivalent, OpcioEquivalent, Parelles } from '../src/api/admin'
import { confirmacio } from '../src/composables/accio'

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body }
}
const op = (id: number, siglas: string, anys: number[], grup: number | null = null): OpcioEquivalent => ({
  id, siglas, nombre: `Partit ${siglas}`, color: '#123456', anys, grup_id: grup,
})
const C26 = { id: 30, codigo: 'C2026', nombre: 'Generals 2026', fecha: '2026-11-29', any: 2026 }
const C23 = { id: 29, codigo: 'G2023', nombre: 'Generals 2023', fecha: '2023-07-23', any: 2023 }
const C19 = { id: 28, codigo: 'G2019', nombre: 'Generals 2019', fecha: '2019-11-10', any: 2019 }
const JXCAT = op(1, 'JxCAT', [2026])
const JUNTS = op(2, 'JUNTS', [2023])
const SALF = op(3, 'SALF', [2026])
const CUP = op(4, 'CUP', [2023, 2019])
const PARELLES: Parelles = {
  convocatoria: C26,
  referencia: C23,
  convocatories: [C26, C23, C19],
  referencies: [C23, C19],
  noves: [JXCAT, SALF],
  absents: [JUNTS, CUP],
  suggeriments: [{ puntuacio: 1, nova: JXCAT, absent: JUNTS }],
}

let grups: GrupEquivalent[] = []
async function munta() {
  const f = vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url)
    if (u.includes('/parelles')) return resposta(200, PARELLES)
    if (u.includes('/opcions?q=')) return resposta(200, [JUNTS, op(5, 'JUNTSCAT', [], 9)])
    if (init?.method === 'POST') {
      const ids = JSON.parse(init.body as string).opcions as number[]
      const g = { grup_id: 9, opcions: [JXCAT, JUNTS, SALF, CUP].filter((o) => ids.includes(o.id)) }
      grups = [g]
      return resposta(201, g)
    }
    if (init?.method === 'DELETE' && u.includes('/opcions/')) {
      grups = []
      return resposta(200, null)
    }
    if (init?.method === 'DELETE') {
      grups = []
      return resposta(204)
    }
    return resposta(200, grups)
  })
  vi.stubGlobal('fetch', f)
  const router = createRouter({ history: createMemoryHistory(), routes })
  const w = mount(PartitsEquivalentsView, { global: { plugins: [router] }, attachTo: document.body })
  await flushPromises()
  return { w, f }
}
const crides = (f: ReturnType<typeof vi.fn>, metode: string) =>
  f.mock.calls.filter(([, i]) => (i as RequestInit | undefined)?.method === metode)

beforeEach(() => {
  setActivePinia(createPinia())
  grups = []
  vi.useFakeTimers({ shouldAdvanceTime: true })
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
  confirmacio.actual = null
})

describe('partits equivalents', () => {
  it('relaciona un suggeriment', async () => {
    const { w, f } = await munta()
    expect(w.find('#eq-conv').element as HTMLSelectElement).toBeTruthy()
    expect((w.find('#eq-ref').element as HTMLSelectElement).value).toBe('29')
    const sugg = w.find('.suggeriment')
    expect(sugg.text()).toContain('JxCAT')
    expect(sugg.text()).toContain('JUNTS')
    await sugg.find('button').trigger('click')
    await flushPromises()
    expect(JSON.parse(crides(f, 'POST')[0]![1]!.body as string)).toEqual({ opcions: [1, 2] })
    expect(w.find('.exit').text()).toContain('JxCAT = JUNTS')
    expect(w.find('.grup').text()).toContain('JxCAT')
  })

  it('tria una nova i una absent i les relaciona', async () => {
    const { w, f } = await munta()
    const boto = () => w.findAll('.accions button')[0]!
    expect(boto().attributes('disabled')).toBeDefined()
    await w.find('input[name="nova"][value="3"]').setValue(true)
    await w.find('input[name="absent"][value="4"]').setValue(true)
    expect(boto().text()).toBe('Relaciona SALF = CUP')
    await boto().trigger('click')
    await flushPromises()
    expect(JSON.parse(crides(f, 'POST')[0]![1]!.body as string)).toEqual({ opcions: [3, 4] })
  })

  it('canviar la convocatòria torna a demanar les parelles amb l’anterior del seu tipus', async () => {
    const { w, f } = await munta()
    await w.find('#eq-conv').setValue('29')
    await flushPromises()
    expect(f.mock.calls.map(([u]) => String(u))).toContain('/api/v1/admin/partits-equivalents/parelles?convocatoria=29')
  })

  it('cerca al catàleg i en relaciona més de dues', async () => {
    const { w, f } = await munta()
    await w.find('input[type="search"]').setValue('junts')
    vi.advanceTimersByTime(300)
    await flushPromises()
    const opcions = w.findAll('.resultats .opcio')
    expect(opcions.map((o) => o.find('strong').text())).toEqual(['JUNTS', 'JUNTSCAT'])
    await opcions[0]!.find('input').setValue(true)
    expect(w.find('.seleccio button.boto').attributes('disabled')).toBeDefined() // only one
    await opcions[1]!.find('input').setValue(true)
    await w.find('.seleccio button.boto').trigger('click')
    await flushPromises()
    expect(JSON.parse(crides(f, 'POST')[0]![1]!.body as string)).toEqual({ opcions: [2, 5] })
  })

  it('treu una candidatura i desfà un grup amb confirmació', async () => {
    grups = [{ grup_id: 9, opcions: [JUNTS, JXCAT, op(5, 'JUNTSCAT', [2030], 9)] }]
    const { w, f } = await munta()
    expect(w.findAll('.grup .xip strong').map((x) => x.text())).toEqual(['JUNTS', 'JxCAT', 'JUNTSCAT'])
    expect(w.findAll('.grup .xip small').map((x) => x.text())).toEqual(['2023', '2026', '2030'])
    await w.find('button[aria-label="Treu JUNTSCAT del grup"]').trigger('click')
    await flushPromises()
    expect(String(crides(f, 'DELETE')[0]![0])).toBe('/api/v1/admin/partits-equivalents/opcions/5')
    expect(w.find('.exit').text()).toContain('JUNTSCAT ja no està relacionada amb JUNTS, JxCAT')

    grups = [{ grup_id: 9, opcions: [JUNTS, JXCAT] }]
    const { w: w2, f: f2 } = await munta()
    await w2.findAll('.grup button.boto').at(-1)!.trigger('click')
    await flushPromises()
    expect(confirmacio.actual?.boto).toBe('Desfés el grup')
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    expect(String(crides(f2, 'DELETE')[0]![0])).toBe('/api/v1/admin/partits-equivalents/9')
    expect(w2.find('.exit').text()).toContain('S’ha desfet el grup JUNTS = JxCAT')
  })
})
