// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '../src/router'
import ParticipacioView from '../src/views/gestio/ParticipacioView.vue'
import type { LlistaParticipacio, MesaParticipacio } from '../src/api/gestio'
import { filtraMeses, resumParticipacio, totalsFiles, validaAvancos } from '../src/utils/participacio'

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body }
}

const mesa = (id: number, extra: Partial<MesaParticipacio> = {}): MesaParticipacio => ({
  id,
  distrito: id <= 2 ? 1 : 2,
  seccion: 1,
  letra: 'ABC'[(id - 1) % 3]!,
  censo: 500,
  abierta: false,
  avance1: 0,
  avance2: 0,
  avance3: 0,
  version: 0,
  ...extra,
})

function llista(numAvances: 2 | 3 = 3, estat = 'PROVES'): LlistaParticipacio {
  const meses = [mesa(1), mesa(2, { abierta: true, avance1: 50 }), mesa(3)]
  return {
    convocatoria: {
      id: 9,
      codigo: 'M2027',
      nombre: 'Prova',
      fecha: '2027-05-23',
      num_avances: numAvances,
      hores_avancos: numAvances === 3 ? ['11:00', '14:00', '18:00'] : ['11:00', '18:00'],
      estado_participacio: estat as 'PROVES',
      estado_escrutini: 'PREPARACIO',
      entrada_participacio: estat === 'PROVES' || estat === 'OBERTA',
      dades_de_prova: estat === 'PROVES',
    },
    meses,
    resum: resumParticipacio(meses, numAvances),
  }
}

async function munta(dades: LlistaParticipacio, patch: (body: Record<string, unknown>) => ReturnType<typeof resposta>) {
  const f = vi.fn(async (url: string, init?: RequestInit) =>
    init?.method === 'PATCH' ? patch(JSON.parse(init.body as string)) : resposta(200, dades),
  )
  vi.stubGlobal('fetch', f)
  const router = createRouter({ history: createMemoryHistory(), routes })
  const w = mount(ParticipacioView, { global: { plugins: [router] }, attachTo: document.body })
  await flushPromises()
  return { w, f }
}

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('regles de participació', () => {
  it('avanços ≤ cens i mai inferiors a l’anterior informat', () => {
    expect(validaAvancos(500, 3, { avanc1: 125, avanc2: 125, avanc3: 500 })).toEqual({})
    expect(Object.keys(validaAvancos(500, 3, { avanc1: 0, avanc2: 0, avanc3: 501 }))).toEqual(['avanc3'])
    expect(validaAvancos(500, 3, { avanc1: 200, avanc2: 0, avanc3: 150 }).avanc3).toContain('avanç 1 (200)')
    expect(Object.keys(validaAvancos(500, 3, { avanc1: 300, avanc2: 200, avanc3: 100 }))).toEqual(['avanc2', 'avanc3'])
  })

  it('amb 2 avanços l’avanç 3 segueix el 2 i l’error és només de l’avanç 2', () => {
    expect(validaAvancos(500, 2, { avanc1: 10, avanc2: 20, avanc3: 0 })).toEqual({})
    expect(Object.keys(validaAvancos(500, 2, { avanc1: 30, avanc2: 20, avanc3: 0 }))).toEqual(['avanc2'])
  })

  it('filtres i resum', () => {
    const ms = llista().meses
    expect(filtraMeses(ms, 'obertes', null, null).map((m) => m.id)).toEqual([2])
    expect(filtraMeses(ms, 'tancades', 1, null).map((m) => m.id)).toEqual([1])
    const r = resumParticipacio(ms, 3)
    expect(r.obertes).toBe(1)
    expect(r.avancos[0]).toMatchObject({ meses_informades: 1, votants: 50, pct_meses: 33.3 })
  })
})

describe('pantalla de participació', () => {
  it('desa la fila en prémer Enter i passa a la fila següent', async () => {
    const { w, f } = await munta(llista(), (b) => resposta(200, mesa(1, { avance1: b.avanc1 as number, version: 1 })))
    expect(w.text()).toContain('DADES DE PROVA')
    expect(w.text()).toContain('1 / 3') // meses informades de l'avanç 1
    const input = w.find('input[aria-label="Avanç 1 de la mesa 1-1-A"]')
    await input.setValue('40')
    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    const patch = f.mock.calls.find(([, i]) => i?.method === 'PATCH')!
    expect(patch[0]).toBe('/api/v1/gestio/meses/1/avancos')
    expect(JSON.parse(patch[1]!.body as string)).toEqual({ version: 0, oberta: false, avanc1: 40, avanc2: 0, avanc3: 0 })
    expect(w.text()).toContain('Desada')
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Avanç 1 de la mesa 1-1-B')
    expect(w.text()).toContain('2 / 3')
  })

  it('no envia una fila que incompleix una regla i marca la cel·la', async () => {
    const { w, f } = await munta(llista(), () => resposta(200, mesa(2)))
    const input = w.find('input[aria-label="Avanç 2 de la mesa 1-1-B"]')
    await input.setValue('20') // avanç 1 = 50
    await input.trigger('change')
    await flushPromises()
    expect(f.mock.calls.some(([, i]) => i?.method === 'PATCH')).toBe(false)
    expect(input.classes()).toContain('xifra--error')
    expect(w.text()).toContain("no pot ser inferior a l'avanç 1 (50)")
  })

  it('conflicte de versió: avisa i permet recarregar la mesa', async () => {
    const actual = mesa(1, { avance1: 77, version: 3 })
    const { w } = await munta(llista(), () =>
      resposta(409, { detail: 'Una altra persona ha modificat aquesta mesa.', info: { codi: 'VERSIO_OBSOLETA', mesa: actual } }),
    )
    const input = w.find('input[aria-label="Avanç 1 de la mesa 1-1-A"]')
    await input.setValue('40')
    await input.trigger('change')
    await flushPromises()
    expect(w.text()).toContain('Una altra persona ha modificat aquesta mesa.')
    await w.findAll('button').find((b) => b.text() === 'Recarrega')!.trigger('click')
    await flushPromises()
    expect((w.find('input[aria-label="Avanç 1 de la mesa 1-1-A"]').element as HTMLInputElement).value).toBe('77')
  })

  it('amb 2 avanços no hi ha columna d’avanç 3 i es desa igual que l’avanç 2', async () => {
    const { w, f } = await munta(llista(2), (b) => resposta(200, mesa(1, { avance1: 10, avance2: b.avanc2 as number, version: 1 })))
    expect(w.find('input[aria-label="Avanç 3 de la mesa 1-1-A"]').exists()).toBe(false)
    expect(w.findAll('thead th').map((t) => t.text())).not.toContain('Avanç 3')
    expect(w.text()).not.toContain('= avanç 2')
    expect(w.findAll('tfoot td')).toHaveLength(8) // cens, obertes, 2 × (avanç + %), final, escrutades
    const a2 = w.find('input[aria-label="Avanç 2 de la mesa 1-1-A"]')
    await w.find('input[aria-label="Avanç 1 de la mesa 1-1-A"]').setValue('10')
    await a2.setValue('20')
    await a2.trigger('change')
    await flushPromises()
    const patch = f.mock.calls.filter(([, i]) => i?.method === 'PATCH').at(-1)!
    expect(JSON.parse(patch[1]!.body as string)).toMatchObject({ avanc2: 20, avanc3: null })
  })

  it('amb el mòdul tancat només es pot consultar', async () => {
    const { w } = await munta(llista(3, 'TANCADA'), () => resposta(200, mesa(1)))
    expect(w.text()).toContain('només es pot consultar')
    expect(w.findAll('input').every((i) => (i.element as HTMLInputElement).disabled)).toBe(true)
  })

  it('filtre «Meses obertes»', async () => {
    const { w } = await munta(llista(), () => resposta(200, mesa(1)))
    await w.findAll('button').find((b) => b.text() === 'Meses obertes')!.trigger('click')
    expect(w.find('caption').text()).toContain('1 meses')
  })
})

describe('desar mentre s’escriu', () => {
  it('el que s’escriu durant un desament no es perd i s’envia després', async () => {
    let allibera: (() => void) | null = null
    const cossos: Record<string, unknown>[] = []
    const dades = llista()
    const f = vi.fn(async (_url: string, init?: RequestInit) => {
      if (init?.method !== 'PATCH') return resposta(200, dades)
      const b = JSON.parse(init.body as string)
      cossos.push(b)
      if (cossos.length === 1) await new Promise<void>((r) => (allibera = r))
      return resposta(200, mesa(2, { abierta: true, avance1: b.avanc1, avance2: b.avanc2, version: cossos.length }))
    })
    vi.stubGlobal('fetch', f)
    const router = createRouter({ history: createMemoryHistory(), routes })
    const w = mount(ParticipacioView, { global: { plugins: [router] } })
    await flushPromises()
    const a1 = w.find('input[aria-label="Avanç 1 de la mesa 1-1-B"]')
    await a1.setValue('80')
    await a1.trigger('change') // first save, still running
    const a2 = w.find('input[aria-label="Avanç 2 de la mesa 1-1-B"]')
    await a2.setValue('90') // typed while saving
    allibera!()
    await flushPromises()
    expect((a2.element as HTMLInputElement).value).toBe('90')
    await a2.trigger('change')
    await flushPromises()
    expect(cossos.at(-1)).toMatchObject({ version: 1, avanc1: 80, avanc2: 90 })
  })
})

describe('taula d’avanços', () => {
  function dadesV115(): LlistaParticipacio {
    const d = llista()
    d.meses = [
      mesa(1, { colegio: 'Escola Ramon Llull', abierta: true, avance1: 100, avance2: 250, avance3: 300, escrutada: true, total_votantes: 350 }),
      mesa(2, { colegio: 'Escola Ramon Llull', abierta: true, avance1: 50, total_votantes: null }),
      mesa(3, { colegio: 'Institut L’Estatut', censo: 400 }),
    ]
    return d
  }
  const cel = (w: ReturnType<typeof mount>, label: string) => w.find(`[aria-label="${label}"]`)

  it('col·legi, % de cada avanç, participació final, escrutada i sense columna «Estat»', async () => {
    const { w } = await munta(dadesV115(), () => resposta(200, mesa(1)))
    const capcalera = w.findAll('thead th').map((t) => t.text())
    expect(capcalera).toContain('Col·legi')
    expect(capcalera).toContain('Escrutada')
    expect(capcalera).not.toContain('Estat')
    const fila1 = w.findAll('tbody tr.fila')[0]!.findAll('td').map((t) => t.text())
    expect(fila1).toContain('Escola Ramon Llull')
    expect(fila1).toEqual(expect.arrayContaining(['20 %', '50 %', '60 %', '70 %', '✓ Sí']))
    const fila2 = w.findAll('tbody tr.fila')[1]!.findAll('td').map((t) => t.text())
    expect(fila2).toEqual(expect.arrayContaining(['10 %', 'No']))
    expect(fila2.filter((t) => t === '—').length).toBe(3) // avanç 2, avanç 3 and final turnout
  })

  it('el peu suma les columnes numèriques de les files visibles', async () => {
    const { w } = await munta(dadesV115(), () => resposta(200, mesa(1)))
    const peu = w.findAll('tfoot td').map((t) => t.text())
    expect(w.find('tfoot th').text()).toBe('Total · 3 meses')
    // cens, obertes, avanç 1 + %, avanç 2 + %, avanç 3 + %, final, escrutades
    expect(peu).toEqual(['1.400', '2 / 3', '150', '15 %', '250', '50 %', '300', '60 %', '70 %', '1 / 3'])
    await w.findAll('button').find((b) => b.text() === 'Meses tancades')!.trigger('click')
    expect(w.find('tfoot th').text()).toBe('Total · 1 meses')
    expect(w.findAll('tfoot td')[0]!.text()).toBe('400')
  })

  it('les fletxes mouen per files i columnes i no canvien el valor', async () => {
    const { w } = await munta(dadesV115(), () => resposta(200, mesa(1)))
    const a1 = cel(w, 'Avanç 1 de la mesa 1-1-A')
    ;(a1.element as HTMLInputElement).focus()
    await a1.trigger('keydown', { key: 'ArrowDown' })
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Avanç 1 de la mesa 1-1-B')
    expect((a1.element as HTMLInputElement).value).toBe('100')
    await cel(w, 'Avanç 1 de la mesa 1-1-B').trigger('keydown', { key: 'ArrowRight' })
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Avanç 2 de la mesa 1-1-B')
    await cel(w, 'Avanç 2 de la mesa 1-1-B').trigger('keydown', { key: 'ArrowUp' })
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Avanç 2 de la mesa 1-1-A')
    await cel(w, 'Avanç 2 de la mesa 1-1-A').trigger('keydown', { key: 'ArrowUp' }) // first row: stays
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Avanç 2 de la mesa 1-1-A')
    await cel(w, 'Avanç 2 de la mesa 1-1-A').trigger('keydown', { key: 'ArrowLeft' })
    await cel(w, 'Avanç 1 de la mesa 1-1-A').trigger('keydown', { key: 'ArrowLeft' })
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Mesa 1-1-A oberta')
    const ev = new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true, cancelable: true })
    cel(w, 'Mesa 1-1-A oberta').element.dispatchEvent(ev)
    expect(ev.defaultPrevented).toBe(true) // the browser never increments or decrements
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Mesa 1-1-B oberta')
  })

  it('un error es mostra en una línia sota la fila; desar marca la mesa amb ✓', async () => {
    const { w } = await munta(dadesV115(), (b) => resposta(200, mesa(3, { censo: 400, avance1: b.avanc1 as number, version: 1 })))
    const a2 = cel(w, 'Avanç 2 de la mesa 1-1-A')
    await a2.setValue('20') // avanç 1 = 100
    await a2.trigger('change')
    await flushPromises()
    const linia = w.find('tr.fila-missatge')
    expect(linia.text()).toContain('Mesa 1-1-A: La fila no s’ha desat.')
    expect(linia.text()).toContain("no pot ser inferior a l'avanç 1 (100)")
    const a3 = cel(w, 'Avanç 1 de la mesa 2-1-C')
    await a3.setValue('40')
    await a3.trigger('change')
    await flushPromises()
    expect(w.findAll('tbody tr.fila')[2]!.find('th').text()).toContain('✓')
  })
})

describe('totals de la taula', () => {
  it('el % de cada avanç compta només les meses informades', () => {
    const t = totalsFiles([
      { censo: 100, oberta: true, valors: { avanc1: 10, avanc2: 0, avanc3: 0 }, total_votantes: 60, escrutada: true },
      { censo: 300, oberta: false, valors: { avanc1: 0, avanc2: 0, avanc3: 0 }, total_votantes: null, escrutada: false },
    ])
    expect(t).toMatchObject({ meses: 2, censo: 400, obertes: 1, votants: 60, cens_votants: 100, escrutades: 1 })
    expect(t.avanc1).toEqual({ votants: 10, cens_informades: 100 })
    expect(t.avanc2).toEqual({ votants: 0, cens_informades: 0 })
  })
})
