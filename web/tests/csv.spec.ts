// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { confirmacio } from '../src/composables/accio'
import { createMemoryHistory, createRouter } from 'vue-router'
import { guarda, routes } from '../src/router'
import CensCsv from '../src/components/admin/CensCsv.vue'
import CarregaParticipacio from '../src/components/admin/CarregaParticipacio.vue'
import MigracioView from '../src/views/admin/MigracioView.vue'
import TaulaMesesGenerades from '../src/components/admin/TaulaMesesGenerades.vue'
import SelectorFitxer from '../src/components/SelectorFitxer.vue'

// Cens agregat per CSV a la convocatòria. Migració des dels CSV d'Oracle pas a pas.

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body, blob: async () => new Blob() }
}

/** Answers the confirmation modal (it is mounted by App.vue, not by the components under test). */
async function respon(ok = true, motiu = '') {
  expect(confirmacio.actual).not.toBeNull()
  confirmacio.actual!.resol(ok ? { motiu } : null)
  await flushPromises()
}

async function triaFitxer(w: VueWrapper, selector: string, contingut: string, nom = 'fitxer.csv') {
  const input = w.find(selector)
  const bytes = new TextEncoder().encode(contingut)
  const fitxer = { name: nom, size: bytes.length, arrayBuffer: async () => bytes.buffer }
  Object.defineProperty(input.element, 'files', { value: [fitxer], configurable: true })
  await input.trigger('change')
  await flushPromises()
}

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('cens per CSV', () => {
  const RESUM = {
    files: 2,
    errors: [],
    aplicat: false,
    amb_local: 2,
    meses: 2,
    electors: 900,
    districtes: [{ districte: 1, meses: 2, electors: 900 }],
  }

  it('primer valida i només carrega quan es confirma', async () => {
    const f = vi.fn(async (url: string) =>
      resposta(200, url.includes('aplicar=true') ? { ...RESUM, aplicat: true } : RESUM),
    )
    vi.stubGlobal('fetch', f)
    const w = mount(CensCsv, { props: { convId: 4, codi: 'C2099' } })
    expect(w.text()).toContain('C2099')
    await triaFitxer(w, '#cens-fitxer', 'dist;secc;mesa;electores\n1;1;A;500\n1;1;B;400\n')
    expect(f).toHaveBeenCalledTimes(1)
    expect(f.mock.calls[0][0]).toBe('/api/v1/admin/convocatories/4/cens/importacio?aplicar=false')
    expect(w.text()).toContain('900')
    await w.findAll('button').find((b) => b.text() === 'Carrega el cens…')!.trigger('click')
    expect(confirmacio.actual?.missatge).toContain('definitiva')
    expect(f).toHaveBeenCalledTimes(1) // nothing until confirmed
    await respon()
    expect(f.mock.calls[1][0]).toContain('aplicar=true')
    expect(w.emitted('aplicat')).toHaveLength(1)
  })

  it('amb errors no deixa carregar', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(resposta(200, { ...RESUM, errors: [{ linia: 3, error: 'Electors fora de rang' }] })),
    )
    const w = mount(CensCsv, { props: { convId: 4, codi: 'C2099' } })
    await triaFitxer(w, '#cens-fitxer', 'dist;secc;mesa;electores\n1;1;A;-1\n')
    expect(w.text()).toContain('1 errors')
    expect(w.findAll('button').some((b) => b.text() === 'Carrega el cens')).toBe(false)
  })
})

describe('format del cens', () => {
  it('obre l’especificació de columnes en un diàleg', async () => {
    HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
      this.open = true
    }
    const w = mount(CensCsv, { props: { convId: 4, codi: 'C2099' }, attachTo: document.body })
    expect(w.text()).toContain('dist;secc;mesa;electores')
    await w.findAll('button').find((b) => b.text() === 'Format del fitxer')!.trigger('click')
    const dialeg = w.find('dialog').element as HTMLDialogElement
    expect(dialeg.open).toBe(true)
    for (const col of ['dist', 'secc', 'mesa', 'electores', 'nlocal', 'NIE']) expect(dialeg.textContent).toContain(col)
    expect(dialeg.textContent).toContain('01;001;A;712;Escola Exemple')
    expect(dialeg.textContent).toContain('Google Maps')
    w.unmount()
  })
})

describe('lectura dels fitxers', () => {
  it('llegeix UTF-8 i, si no ho és, Windows-1252', async () => {
    const { llegeixText } = await import('../src/utils/fitxer')
    const utf8 = new TextEncoder().encode('lmun\nRubí\n')
    expect(await llegeixText({ arrayBuffer: async () => utf8.buffer } as unknown as Blob)).toBe('lmun\nRubí\n')
    const ansi = new Uint8Array([0x52, 0x75, 0x62, 0xed]) // «Rubí» en Windows-1252
    expect(await llegeixText({ arrayBuffer: async () => ansi.buffer } as unknown as Blob)).toBe('Rubí')
  })
})

describe('migració pas a pas', () => {
  const CLAUS = ['opcions', 'convocatories', 'opcions_convocatoria', 'meses', 'vots'] as const
  const fitxers = (aplicats: number) =>
    CLAUS.map((clau, i) => ({
      clau,
      taula: clau.toUpperCase(),
      ordre: i + 1,
      obligatories: ['id'],
      opcionals: [],
      ignorades: [],
      aplicat: i < aplicats ? { data: '2026-12-01T21:00:00', usuari: 'gestor1', files: 4 } : null,
    }))
  const estat = (aplicats: number) => ({
    aplicada: aplicats === 5 ? { data: '2026-12-01T22:00:00', usuari: 'gestor1' } : null,
    seguent: aplicats < 5 ? CLAUS[aplicats] : null,
    pot_desfer: aplicats ? CLAUS[aplicats - 1] : null,
    fitxers: fitxers(aplicats),
    conciliacio:
      aplicats >= 2
        ? [{ id: 8001, codi: 'MX2011', meses: 2, cens: 2400, avanc1: 300, avanc2: 900, avanc3: 0, nuls: 10, blancs: 20, total: 1280, vots: 1250, opcions: 3, participacio: 53.33 }]
        : [],
    convocatories: 0,
    opcions: 0,
  })
  const resum = (aplicat: boolean) => ({
    pas: 'opcions',
    taula: 'TBOPCIONS',
    aplicat,
    errors: [],
    total_errors: 0,
    avisos: ['Sigles repetides'],
    files: 2,
    files_extra: {},
    mostra: [
      { id: 8101, siglas: 'PINV', principal: true, color: '#009DFF' },
      { id: 8102, siglas: 'AVA', principal: false, color: '#AABBCC' },
    ],
    camps: ['opcions', 'actives', 'principals'],
    controls: [
      { id: null, codi: 'Total', opcions: 2, actives: 2, principals: 1, diferencies: aplicat ? { opcions: 0, actives: 0, principals: 0 } : null },
    ],
  })

  it('només deixa pujar el fitxer del pas següent, mostra els registres i aplica amb confirmació', async () => {
    let aplicats = 0
    const f = vi.fn(async (url: string, init?: RequestInit) => {
      if (!init?.method || init.method === 'GET') return resposta(200, estat(aplicats))
      if (url.includes('aplicar=true')) {
        aplicats = 1
        return resposta(200, resum(true))
      }
      return resposta(200, resum(false))
    })
    vi.stubGlobal('fetch', f)
    const w = mount(MigracioView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(w.findAll('input[type="file"]')).toHaveLength(1)
    expect(w.find('#mig-opcions').exists()).toBe(true)
    expect(w.text()).toContain('0 de 5 passos aplicats')
    const valida = () => w.findAll('button').find((b) => b.text() === 'Valida el fitxer')!
    expect(valida().attributes('disabled')).toBeDefined()
    await triaFitxer(w, '#mig-opcions', 'IDOPC\n1\n')
    await valida().trigger('click')
    await flushPromises()
    const post = f.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(post[0]).toBe('/api/v1/admin/migracio/opcions?aplicar=false')
    expect(JSON.parse(post[1]!.body as string)).toEqual({ contingut: 'IDOPC\n1\n' })
    expect(w.text()).toContain('Registres que s’incorporen')
    expect(w.text()).toContain('PINV')
    await w.findAll('button').find((b) => b.text() === 'Aplica el pas 1…')!.trigger('click')
    expect(f.mock.calls.some(([url]) => String(url).includes('aplicar=true'))).toBe(false)
    await respon()
    expect(f.mock.calls.some(([url]) => String(url) === '/api/v1/admin/migracio/opcions?aplicar=true')).toBe(true)
    expect(w.text()).toContain('Pas aplicat')
    // the next step is now the second one
    expect(w.find('#mig-convocatories').exists()).toBe(true)
    expect(w.find('#mig-opcions').exists()).toBe(false)
  })

  it('desfà l’últim pas només després de confirmar-ho', async () => {
    const f = vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST') return resposta(200, { ...estat(1), esborrats: 3 })
      return resposta(200, estat(2))
    })
    vi.stubGlobal('fetch', f)
    const w = mount(MigracioView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(w.text()).toContain('MX2011') // conciliació de les convocatòries migrades
    const botons = w.findAll('button').filter((b) => b.text() === 'Desfés aquest pas…')
    expect(botons).toHaveLength(1)
    expect(w.find('[data-pas="convocatories"]').text()).toContain('Desfés aquest pas')
    await botons[0].trigger('click')
    expect(f.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
    expect(confirmacio.actual).toMatchObject({ perill: true })
    await respon()
    expect(f.mock.calls.some(([url]) => String(url) === '/api/v1/admin/migracio/convocatories/desfer')).toBe(true)
    expect(w.text()).toContain('3 registres esborrats')
    expect(w.find('#mig-convocatories').exists()).toBe(true)
  })

  it('amb els cinc passos aplicats ho indica i no demana cap fitxer', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(resposta(200, estat(5))))
    const w = mount(MigracioView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(w.text()).toContain('Migració completa')
    expect(w.find('input[type="file"]').exists()).toBe(false)
    expect(w.text()).toContain('53,33 %')
  })

  it('gestió no pot obrir la pantalla', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(resposta(200, { usuari: 'g', nom: 'G', rol: 'gestio', uor: '', caduca: 0 })),
    )
    const r = createRouter({ history: createMemoryHistory(), routes })
    r.beforeEach(guarda)
    await r.push('/admin/migracio')
    expect(r.currentRoute.value.name).toBe('acces-denegat')
  })
})

describe('meses generades', () => {
  const mesa = (id: number, distrito: number, seccion: number, letra: string, censo: number, colegio_id: number | null) => ({
    id, distrito, seccion, letra, censo, colegio_id,
    abierta: false, avance1: 0, avance2: 0, avance3: 0, blancos: 0, nulos: 0, total_votos: 0,
  })
  const MESES = [mesa(1, 2, 1, 'A', 500, 7), mesa(2, 1, 2, 'B', 900, null), mesa(3, 1, 1, 'A', 300, 7)]
  const files = (w: VueWrapper) =>
    w.findAll('table').at(1)!.findAll('tbody tr').map((tr) => tr.findAll('td,th').map((c) => c.text()).join('|'))

  it('resumeix per districte i ordena pel clic a la capçalera', async () => {
    const w = mount(TaulaMesesGenerades, { props: { meses: MESES as never, colegis: { 7: 'Escola Prova' } } })
    expect(w.text()).toContain('1.700')
    const resum = w.findAll('table').at(0)!.findAll('tbody tr').map((tr) => tr.text())
    expect(resum).toHaveLength(2)
    expect(resum[0]).toContain('1.200')
    expect(files(w)[0]).toBe('1|1|A|Escola Prova|300')
    const capCens = w.findAll('thead button').find((b) => b.text().startsWith('Cens'))!
    await capCens.trigger('click')
    expect(files(w).map((f) => f.split('|')[4])).toEqual(['300', '500', '900'])
    expect(capCens.element.closest('th')!.getAttribute('aria-sort')).toBe('ascending')
    await capCens.trigger('click')
    expect(files(w).map((f) => f.split('|')[4])).toEqual(['900', '500', '300'])
    expect(capCens.element.closest('th')!.getAttribute('aria-sort')).toBe('descending')
  })

  it('filtra les meses sense col·legi', async () => {
    const w = mount(TaulaMesesGenerades, { props: { meses: MESES as never, colegis: { 7: 'Escola Prova' } } })
    await w.find('#mg-sense-colegi').setValue(true)
    expect(files(w)).toEqual(['1|2|B|Sense col·legi|900'])
  })
})

describe('selector de fitxer', () => {
  it('accepta un fitxer arrossegat i en mostra el nom', async () => {
    const w = mount(SelectorFitxer, { props: { id: 'sf', etiqueta: 'Fitxer' } })
    const fitxer = new File(['a;b'], 'cens.csv', { type: 'text/csv' })
    await w.find('.zona').trigger('drop', { dataTransfer: { files: [fitxer] } })
    expect(w.emitted('tria')![0]).toEqual([fitxer])
    expect(w.text()).toContain('cens.csv')
    expect(w.text()).toContain('Canvia el fitxer')
  })
})

describe('col·legis de la convocatòria', () => {
  const COLEGIS = [
    { id: 1, nombre: 'Escola B', direccion: 'Carrer 2', url_mapa: 'https://www.google.com/maps/search/?api=1&query=x', meses: 3, cens: 900 },
    { id: 2, nombre: 'Escola A', direccion: null, url_mapa: null, meses: 5, cens: 2000 },
  ]

  it('ordena, mostra l’enllaç del mapa i desa una correcció', async () => {
    const ColegisConvocatoria = (await import('../src/components/admin/ColegisConvocatoria.vue')).default
    const f = vi.fn(async () => resposta(200, { ...COLEGIS[1], direccion: 'Plaça Nova 1' }))
    vi.stubGlobal('fetch', f)
    const w = mount(ColegisConvocatoria, { props: { convId: 9, colegis: COLEGIS } })
    const noms = () => w.findAll('tbody th').map((t) => t.text())
    expect(noms()).toEqual(['Escola A', 'Escola B'])
    await w.findAll('thead button').find((b) => b.text().startsWith('Cens'))!.trigger('click')
    expect(noms()).toEqual(['Escola B', 'Escola A'])
    expect(w.find('a[target="_blank"]').attributes('href')).toContain('google.com/maps')
    expect(w.text()).toContain('2.900')
    await w.find('button[aria-label="Edita Escola A"]').trigger('click')
    await w.find('#cg-adreca-2').setValue('Plaça Nova 1')
    await w.find('form').trigger('submit')
    await flushPromises()
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/v1/admin/convocatories/9/colegis/2')
    expect(init.method).toBe('PATCH')
    expect(JSON.parse(init.body as string)).toMatchObject({ direccion: 'Plaça Nova 1' })
    expect(w.emitted('desat')).toHaveLength(1)
  })
})

describe('càrrega de la participació per fitxer', () => {
  const resum = (extra = {}) => ({
    aplicat: false,
    errors: [],
    total_errors: 0,
    avisos: ['Files sense hora de constitució: constitució a les 09:00 i avanços a l’hora de la convocatòria.'],
    columnes_ignorades: ['Lletres', 'Col·legi'],
    meses: 2,
    meses_convocatoria: 90,
    canviades: 2,
    constituides: 2,
    suma: { avanc1: 687, avanc2: 972, avanc3: 0 },
    num_avances: 2,
    mostra: [
      { mesa: '1-1-A', cens: 582, oberta: true, hora_constitucio: '09:00', avanc1: 327, avanc2: 434, avanc3: 434, hora_avanc1: '11:00', hora_avanc2: '14:00', hora_avanc3: null },
      { mesa: '1-1-B', cens: 755, oberta: true, hora_constitucio: '09:00', avanc1: 360, avanc2: 538, avanc3: 538, hora_avanc1: '11:00', hora_avanc2: '14:00', hora_avanc3: null },
    ],
    ...extra,
  })

  it('valida el CSV en triar-lo i aplica amb confirmació i l’hora per defecte', async () => {
    const f = vi.fn(async (url: string) => resposta(200, url.includes('aplicar=true') ? resum({ aplicat: true }) : resum()))
    vi.stubGlobal('fetch', f)
    const w = mount(CarregaParticipacio, { props: { convId: 7, codi: 'C2026', numAvancos: 2 } })
    await w.find('#cp-hora').setValue('08:30')
    await triaFitxer(w, '#cp-fitxer', 'Districte;Secció;Mesa;Acta de constitució;Primer avanç;Segon avanç\n1;1;A;Sí;327;434\n', 'part.csv')
    const valida = f.mock.calls[0]!
    expect(valida[0]).toBe('/api/v1/admin/convocatories/7/participacio/importacio?aplicar=false')
    expect(JSON.parse(valida[1]!.body as string)).toMatchObject({ nom: 'part.csv', hora_constitucio: '08:30' })
    expect(w.text()).toContain('1-1-B')
    expect(w.text()).toContain('Columnes ignorades: Lletres, Col·legi')
    await w.findAll('button').find((b) => b.text() === 'Aplica la participació…')!.trigger('click')
    expect(confirmacio.actual?.missatge).toContain('2 meses')
    await respon()
    expect(f.mock.calls.some(([url]) => String(url).includes('aplicar=true'))).toBe(true)
    expect(w.text()).toContain('Participació carregada')
    expect(w.emitted('aplicat')).toHaveLength(1)
  })

  it('un Excel s’envia en base64 i amb errors no es pot aplicar', async () => {
    const f = vi.fn(async () =>
      resposta(200, resum({ total_errors: 1, errors: [{ linia: 3, error: 'No hi ha cap mesa 9-99-Z a la convocatòria C2026' }] })),
    )
    vi.stubGlobal('fetch', f)
    const w = mount(CarregaParticipacio, { props: { convId: 7, codi: 'C2026', numAvancos: 3 } })
    await triaFitxer(w, '#cp-fitxer', 'PK-fals', 'participacio.xlsx')
    const body = JSON.parse(f.mock.calls[0]![1]!.body as string)
    expect(body.xlsx).toBe(btoa('PK-fals'))
    expect(body.contingut).toBeUndefined()
    expect(w.text()).toContain('Línia 3: No hi ha cap mesa 9-99-Z')
    expect(w.findAll('button').some((b) => b.text().startsWith('Aplica la participació'))).toBe(false)
    expect(w.findAll('th').map((t) => t.text())).toContain('Avanç 3')
  })

  it('rebutja els .xls antics sense enviar-los', async () => {
    const f = vi.fn()
    vi.stubGlobal('fetch', f)
    const w = mount(CarregaParticipacio, { props: { convId: 7, codi: 'C2026', numAvancos: 2 } })
    await triaFitxer(w, '#cp-fitxer', 'x', 'vell.xls')
    expect(f).not.toHaveBeenCalled()
    expect(w.text()).toContain('.xls antics')
  })
})
