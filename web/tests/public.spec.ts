// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '../src/router'
import VotsPartitsView from '../src/views/public/VotsPartitsView.vue'
import CapcaleraSessio from '../src/components/CapcaleraSessio.vue'
import { useSessioStore } from '../src/stores/sessio'
import ParticipacioPublicaView from '../src/views/public/ParticipacioPublicaView.vue'
import MesesView from '../src/views/public/MesesView.vue'
import type { Comparativa, ConvocatoriaPublica, EstatMeses, FilaComparativa, Resum, VotsPartits } from '../src/api/public'
import { fmtPct } from '../src/api/public'

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body }
}

const conv = (prova = true): ConvocatoriaPublica => ({
  id: 9,
  codigo: 'M2027',
  nombre: 'Eleccions municipals 2027',
  fecha: '2027-05-23',
  tipus: 'Municipals',
  vigent: true,
  num_avances: 3,
  hores_avancos: ['11:00', '14:00', '18:00'],
  participacio: { estat: 'OBERTA', visible: true, dades_de_prova: false },
  escrutini: { estat: prova ? 'PROVES' : 'OBERTA', visible: true, dades_de_prova: prova },
  actualitzat: '21:30:05',
})

const RESUM: Resum = {
  convocatoria: conv(),
  indicadors: {
    meses: 90, meses_escrutades: 45, pct_escrutat_meses: 50, cens: 50000, cens_escrutat: 25000, pct_escrutat_cens: 50,
    total_vots: 15000, vots_candidatures: 14500, blancs: 300, nuls: 200, vots_valids: 14800, participacio: 60,
    abstencio: 40, abstencio_vots: 10000,
  },
  partits: [
    { opcion_id: 1, entel: 2, siglas: 'AAA', nombre: 'Partit A', color: '#DA291C', principal: true, vots: 9000, pct_valids: 60.81 },
    { opcion_id: 2, entel: 1, siglas: 'BBB', nombre: 'Partit B', color: '#1E7E34', principal: true, vots: 5500, pct_valids: 37.16 },
  ],
  meses: 90,
  cens: 50000,
}

function routerDeProva() {
  return createRouter({ history: createMemoryHistory(), routes })
}

function stub(map: Record<string, unknown | number>) {
  const f = vi.fn(async (url: string) => {
    for (const [k, v] of Object.entries(map)) if (url.includes(k)) return typeof v === 'number' ? resposta(v) : resposta(200, v)
    return resposta(404)
  })
  vi.stubGlobal('fetch', f)
  return f
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const AVANCOS = {
  convocatoria: conv(),
  total: {
    avancos: [
      { avanc: 1, meses: 90, meses_informades: 90, votants: 5000, cens_informades: 50000, pct: 10 },
      { avanc: 2, meses: 90, meses_informades: 80, votants: 15000, cens_informades: 45000, pct: 33.33 },
      { avanc: 3, meses: 90, meses_informades: 0, votants: 0, cens_informades: 0, pct: null },
    ],
    final: null,
  },
  districtes: [{ districte: 1, avancos: [{ avanc: 1, meses: 10, meses_informades: 10, votants: 500, cens_informades: 5000, pct: 10 }], final: null }],
}
const filaComp = (extra: Partial<FilaComparativa>): FilaComparativa => ({
  id: 1, codigo: 'X', nombre: 'Eleccions', fecha: '2019-05-26', any: 2019, destacada: false, num_avances: 2, cens: 500,
  cens_escrutat: 400, pct_escrutat_cens: 80, votants: 220, abstents: 180, participacio: 55, abstencio: 45,
  avancos: [{ avanc: 1, votants: 80, pct: 20 }, { avanc: 2, votants: 40, pct: 40 }], dades_de_prova: false, ...extra,
})
const COMPARATIVA: Comparativa = {
  convocatoria: conv(),
  tipus: 'Municipals',
  max_avancos: 3,
  convocatories: [
    filaComp({ id: 1, nombre: 'Municipals 2019' }),
    filaComp({ id: 2, nombre: 'Municipals 2023', fecha: '2023-05-28', any: 2023, participacio: 60, abstencio: 40 }),
    filaComp({
      id: 9, nombre: 'Eleccions municipals 2027', fecha: '2027-05-23', any: 2027, destacada: true, num_avances: 3, cens: 50000,
      cens_escrutat: 0, votants: null, abstents: null, participacio: null, abstencio: null, pct_escrutat_cens: null,
      avancos: [{ avanc: 1, votants: 5000, pct: 10 }, { avanc: 2, votants: 15000, pct: 33.33 }, { avanc: 3, votants: 0, pct: null }],
    }),
  ],
}

const ANY = new Date(conv().fecha).getFullYear()
const VOTS: VotsPartits = {
  convocatoria: conv(),
  referencies: [
    { id: 7, codigo: 'M2023', nombre: 'Municipals 2023', fecha: '2023-05-28', any: 2023 },
    { id: 3, codigo: 'M2019', nombre: 'Municipals 2019', fecha: '2019-05-26', any: 2019 },
  ],
  referencia: { id: 7, codigo: 'M2023', nombre: 'Municipals 2023', fecha: '2023-05-28', any: 2023 },
  ambit_equivalent: true,
  meses: 90,
  cens: 50000,
  indicadors: RESUM.indicadors,
  indicadors_referencia: { ...RESUM.indicadors!, participacio: 55, abstencio: 45, vots_valids: 12000, pct_escrutat_cens: 100 },
  partits: [
    { ...RESUM.partits[0]!, anterior: { siglas: 'AAA', nombre: 'Partit A', vots: 6000, pct_valids: 50 }, dif_vots: 3000, dif_pp: 10.81 },
    { ...RESUM.partits[1]!, anterior: { siglas: 'BBB', nombre: 'Partit B', vots: 4800, pct_valids: 40 }, dif_vots: 700, dif_pp: -2.84 },
    { opcion_id: 3, entel: 3, siglas: 'CCC', nombre: 'Partit C', color: '#1F5FA8', principal: false, vots: 300, pct_valids: 2.03, anterior: null, dif_vots: null, dif_pp: null },
  ],
  desapareguts: [{ opcion_id: 9, siglas: 'ZZZ', nombre: 'Partit Z', color: '#777777', vots: 2000, pct_valids: 16.67, regidors: null }],
  regidors: null,
  regidors_referencia: null,
}

describe('part pública', () => {
  it('sense cap convocatòria publicada mostra l’avís', async () => {
    stub({ 'convocatoria-actual': 404, healthz: { status: 'ok', version: '0.2.0' } })
    const w = mount(VotsPartitsView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    expect(w.text()).toContain('Encara no hi ha cap convocatòria publicada')
  })

  it('vots a partits: indicadors comparats, ara i abans, guanys i pèrdues', async () => {
    const f = stub({ 'convocatoria-actual': conv(), territori: { meses: [], collegis: [] }, '/vots': VOTS })
    const w = mount(VotsPartitsView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    expect(f.mock.calls.map(([u]) => String(u))).toContain('/api/v1/public/convocatories/9/vots')
    expect(w.text()).toContain('DADES DE PROVA')
    // selector de referència amb l'anterior triada
    const sel = w.find('#v-referencia').element as HTMLSelectElement
    expect([...sel.options].map((o) => o.text)).toEqual(['Municipals 2023 · 2023', 'Municipals 2019 · 2019'])
    expect(sel.value).toBe('7')
    // targetes: participació 60 % ara, 55 % el 2023
    const part = w.findAll('.targeta').find((t) => t.text().startsWith('Participació'))!
    expect(part.text()).toContain('2023: 55 %')
    expect(part.find('.dif').classes()).toContain('dif--puja')
    expect(part.find('.dif').text()).toContain('+5,0 pp')
    // vots per candidatura: barra sòlida (actual) i ratllada (referència), amb la diferència
    const files = w.findAll('.cv__fila')
    expect(files.map((r) => r.find('.cv__sigles').text())).toEqual(['AAA', 'BBB', 'CCC'])
    expect(files[0]!.attributes('aria-label')).toBe(`AAA, ${ANY}: 60,81 % (9.000 vots); 2023: 50 % (6.000 vots); diferència +10,8 pp`)
    expect(files[0]!.find('.cv__barra--ara').attributes('style')).toContain('background: rgb(218, 41, 28)')
    expect(files[0]!.find('.cv__barra--abans').attributes('style')).toContain('repeating-linear-gradient')
    expect(files[0]!.find('.cv__pindola').text()).toContain('+10,8 pp')
    expect(files[1]!.find('.cv__pindola').classes()).toContain('cv__pindola--baixa')
    expect(files[2]!.find('.cv__pindola').text()).toBe('nova')
    expect(files[2]!.text()).toContain('no es presentava')
    expect(w.findAll('.cv__escala-pista span').map((e) => e.text())).toEqual(['0 %', '10 %', '20 %', '30 %', '40 %', '50 %', '60 %', '70 %'])
    // guanys i pèrdues, de més a menys
    expect(w.findAll('.variacio__fila').map((r) => r.find('.variacio__sigles').text())).toEqual(['AAA', 'BBB'])
    expect(w.find('.variacio__barra--baixa').exists()).toBe(true)
    expect(w.text()).toContain('No es presenten:')
    expect(w.text()).toContain('ZZZ')
  })

  it('vots a partits: la taula s’ordena, es filtra i pot amagar les que no es presenten', async () => {
    stub({ 'convocatoria-actual': conv(), territori: { meses: [], collegis: [] }, '/vots': VOTS })
    const w = mount(VotsPartitsView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    const sigles = () => w.findAll('table.taula-vots tbody tr th abbr').map((a) => a.text())
    expect(sigles()).toEqual(['AAA', 'BBB', 'CCC', 'ZZZ'])
    expect(w.findAll('table.taula-vots thead th').map((t) => t.text().replace(/\s*[▲▼↕]$/, ''))).toEqual([
      'Candidatura', 'Vots', '% vàlids', 'Vots 2023', '% 2023', 'Dif. vots', 'Dif. punts',
    ])
    const difPunts = () => w.findAll('table.taula-vots thead button').find((b) => b.text().startsWith('Dif. punts'))!
    await difPunts().trigger('click') // ascendent: les pèrdues primer
    expect(sigles().slice(0, 2)).toEqual(['BBB', 'AAA'])
    await difPunts().trigger('click') // descendent
    expect(sigles().slice(0, 2)).toEqual(['AAA', 'BBB'])
    await w.find('input[type="search"]').setValue('aaa')
    expect(sigles()).toEqual(['AAA'])
    await w.find('input[type="search"]').setValue('')
    await w.find('.interruptor input').setValue(false)
    expect(sigles()).not.toContain('ZZZ')
  })

  it('vots a partits: triar una altra referència torna a demanar les dades', async () => {
    const f = stub({ 'convocatoria-actual': conv(), territori: { meses: [], collegis: [] }, '/vots': VOTS })
    const w = mount(VotsPartitsView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    await w.find('#v-referencia').setValue('3')
    await flushPromises()
    expect(f.mock.calls.map(([u]) => String(u))).toContain('/api/v1/public/convocatories/9/vots?referencia=3')
  })

  it('participació: targetes, districtes i comparativa amb la convocatòria actual destacada', async () => {
    const f = stub({
      'convocatoria-actual': conv(),
      '/avancos': AVANCOS,
      '/comparativa': COMPARATIVA,
    })
    const w = mount(ParticipacioPublicaView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    expect(f.mock.calls.map(([u]) => String(u))).toEqual(
      expect.arrayContaining(['/api/v1/public/convocatoria-actual', '/api/v1/public/convocatories/9/comparativa']),
    )
    // pestanyes de la informació pública
    expect(w.findAll('nav a').map((a) => a.text())).toEqual(['Participació', 'Vots a partits', 'Resum per mesa i partits'])
    // targetes
    const targetes = w.findAll('.targeta').map((t) => t.text())
    expect(targetes[0]).toContain('50.000')
    expect(targetes[2]).toContain('Avanç 2 · 14:00')
    expect(targetes[2]).toContain('33,33 %')
    expect(targetes.at(-1)).toContain('Pendent de l’escrutini')
    expect(w.text()).toContain('Per districte')
    // barres: una per convocatòria, l'actual destacada i sense dades finals
    const grups = w.findAll('.barres__grup')
    expect(grups.map((g) => g.find('.barres__etiqueta').text())).toEqual(['2019', '2023', '2027'])
    expect(grups[2]!.classes()).toContain('barres__grup--destacada')
    expect(grups[2]!.find('[role="img"]').attributes('aria-label')).toContain('sense dades de participació final (convocatòria actual)')
    expect(grups[0]!.find('[role="img"]').attributes('aria-label')).toContain('participació 55 %, abstenció 45 %')
    // taula detallada i mapa de calor (més recent primer), amb columna d'avanç 3 i Final
    const mapa = w.find('table.mapa')
    expect(mapa.findAll('thead th').map((t) => t.text().replace(/\s*[▲▼↕]$/, ''))).toEqual(['Convocatòria', 'Avanç 1', 'Avanç 2', 'Avanç 3', 'Final'])
    const files = mapa.findAll('tbody tr')
    expect(files[0]!.classes()).toContain('destacada')
    expect(files[0]!.findAll('td').map((t) => t.text())).toEqual(['10 %', '33,33 %', '—', '—'])
    expect(files[2]!.findAll('td').map((t) => t.text())).toEqual(['20 %', '40 %', '—', '55 %'])
    expect(files[1]!.findAll('td')[3]!.attributes('style')).toContain('rgba(218, 41, 28, 0.74)') // 60 %, el més alt de la taula
    expect(files[2]!.findAll('td')[3]!.attributes('style')).toContain('rgba(218, 41, 28, 0.68)')
    expect(files[0]!.findAll('td')[0]!.attributes('style')).toContain('rgba(218, 41, 28, 0.12)') // 10 %, el més baix
  })

  it('participació: amb una convocatòria que no és la vigent ho diu', async () => {
    const antiga = { ...conv(), vigent: false }
    stub({ 'convocatoria-actual': antiga, '/avancos': { ...AVANCOS, convocatoria: antiga }, '/comparativa': COMPARATIVA })
    const w = mount(ParticipacioPublicaView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    expect(w.text()).toContain('convocatòria més recent amb dades publicades')
  })

  it('estat de les meses: targetes, filtre i ordenació', async () => {
    const fila = (id: number, d: number, comunicada: boolean, total: number | null) => ({
      id, distrito: d, seccion: 1, letra: 'A', colegi: null, censo: 500, oberta: true, avance1: 10, avance2: 20,
      avance3: 30, comunicada, hora_comunicada: comunicada ? '21:00' : null, vots_partits: total, nuls: comunicada ? 1 : null,
      blancs: comunicada ? 1 : null, total_vots: total,
    })
    const dades: EstatMeses = {
      convocatoria: conv(false),
      resum: { meses: 3, obertes: 3, escrutades: 2, pendents: 1, pct_escrutades: 66.67, pct_pendents: 33.33 },
      meses: [fila(1, 2, true, 300), fila(2, 1, false, null), fila(3, 1, true, 100)],
    }
    stub({ 'convocatoria-actual': conv(false), '/meses': dades })
    const w = mount(MesesView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    expect(w.text()).toContain('66,67 %')
    expect(w.findAll('.etiqueta--ok')).toHaveLength(2)
    await w.find('#m-estat').setValue('pendents')
    expect(w.find('caption').text()).toContain('1 meses')
    await w.find('#m-estat').setValue('totes')
    await w.findAll('button.ordena').find((b) => b.text().startsWith('Total vots'))!.trigger('click')
    const totals = w.findAll('tbody tr').map((tr) => tr.findAll('td').at(-1)!.text())
    expect(totals).toEqual(['—', '100', '300'])
  })
})

describe('comparativa de participació: selecció i ordenació', () => {
  async function munta() {
    stub({ 'convocatoria-actual': conv(), '/avancos': AVANCOS, '/comparativa': COMPARATIVA })
    const w = mount(ParticipacioPublicaView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    return w
  }
  const anys = (w: ReturnType<typeof mount>, sel: string) => w.findAll(`${sel} tbody tr td:first-child`).map((t) => t.text())
  const etiquetesBarres = (w: ReturnType<typeof mount>) => w.findAll('.barres__etiqueta').map((e) => e.text())

  it('per defecte, de la més recent a la més antiga, i amb mapa de calor', async () => {
    const w = await munta()
    expect(anys(w, 'table.comparativa-taula')).toEqual(['2027', '2023', '2019'])
    expect(w.findAll('table.mapa tbody tr th').map((t) => t.text().slice(0, 15))).toEqual([
      'Eleccions munic', 'Municipals 2023', 'Municipals 2019',
    ])
    const cel = w.findAll('table.comparativa-taula tbody tr')[2]!.findAll('td')
    expect(cel[2]!.attributes('style')).toContain('rgba(218, 41, 28')
    expect(cel[3]!.attributes('style')).toContain('rgba(90, 96, 110')
  })

  it('s’ordena per qualsevol columna', async () => {
    const w = await munta()
    const boto = (nom: string) => w.findAll('table.comparativa-taula thead button').find((b) => b.text().startsWith(nom))!
    await boto('Participació').trigger('click')
    expect(anys(w, 'table.comparativa-taula')).toEqual(['2019', '2023', '2027']) // 55, 60, sense dades al final
    expect(w.find('table.comparativa-taula thead th[aria-sort="ascending"]').text()).toContain('Participació')
    await boto('Any').trigger('click')
    await boto('Any').trigger('click')
    expect(anys(w, 'table.comparativa-taula')).toEqual(['2027', '2023', '2019'])
  })

  it('es poden triar les convocatòries a comparar; l’actual hi és sempre', async () => {
    const w = await munta()
    expect(w.text()).toContain('3 de 3')
    const xip2019 = w.findAll('.xip').find((x) => x.text().startsWith('2019'))!
    await xip2019.find('input').setValue(false)
    expect(anys(w, 'table.comparativa-taula')).toEqual(['2027', '2023'])
    expect(etiquetesBarres(w)).toEqual(['2023', '2027'])
    expect(w.findAll('table.mapa tbody tr')).toHaveLength(2)
    await w.findAll('.selector button').find((b) => b.text() === 'Només l’actual')!.trigger('click')
    expect(anys(w, 'table.comparativa-taula')).toEqual(['2027'])
    expect(w.findAll('.xip input').find((i) => (i.element as HTMLInputElement).disabled)!.element).toBeTruthy()
    await w.findAll('.selector button').find((b) => b.text() === 'Totes')!.trigger('click')
    expect(etiquetesBarres(w)).toEqual(['2019', '2023', '2027'])
  })

  it('la taula per districte també s’ordena', async () => {
    const w = await munta()
    expect(w.findAll('table.taula')[0]!.findAll('thead button').map((b) => b.text().replace(/\s*[▲▼↕]$/, ''))).toEqual([
      'Districte', 'Avanç 1 · 11:00', 'Avanç 2 · 14:00', 'Avanç 3 · 18:00', 'Final',
    ])
  })
})

describe('capçalera', () => {
  it('sense sessió, «Accés gestió» és un botó del menú', async () => {
    const r = routerDeProva()
    await r.push('/vots')
    const w = mount(CapcaleraSessio, { global: { plugins: [r] } })
    const a = w.find('nav a.entrar')
    expect(a.text()).toBe('Accés gestió')
    expect(a.attributes('href')).toBe('/entrar')
  })

  it('a la pantalla d’inici de sessió, el botó porta a les dades de la convocatòria', async () => {
    const r = routerDeProva()
    await r.push('/entrar')
    const w = mount(CapcaleraSessio, { global: { plugins: [r] } })
    const a = w.find('nav a')
    expect(a.text()).toBe('Dades convocatòria')
    expect(a.attributes('href')).toBe('/')
    expect(w.text()).not.toContain('Accés gestió')
  })

  it('amb sessió, el menú porta a les dades de la convocatòria i les marca quan s’hi és', async () => {
    const r = routerDeProva()
    await r.push('/vots')
    const store = useSessioStore()
    store.sessio = { usuari: 'prova', nom: 'Operador Prova', rol: 'admin', uor: '', caduca: 9_999_999_999 } as never
    const w = mount(CapcaleraSessio, { global: { plugins: [r] } })
    const enllacos = w.findAll('nav a')
    expect(enllacos.map((a) => a.text())).toEqual(['Dades convocatòria', 'Gestió', 'Administració'])
    expect(enllacos[0]!.attributes('href')).toBe('/')
    expect(enllacos[0]!.attributes('aria-current')).toBe('page')
  })
})

describe('vots a partits: partits equivalents i molts partits', () => {
  it('mostra les sigles anteriors quan han canviat i pot mostrar totes les candidatures', async () => {
    const molts = Array.from({ length: 12 }, (_, i) => ({
      opcion_id: 100 + i, entel: 100 + i, siglas: `P${i}`, nombre: `Partit ${i}`, color: '#555555', principal: false,
      vots: 10 - (i % 10), pct_valids: 0.1, anterior: null, dif_vots: null, dif_pp: null,
    }))
    const dades: VotsPartits = {
      ...VOTS,
      partits: [
        { ...VOTS.partits[0]!, siglas: 'JxCAT', anterior: { siglas: 'JUNTS', nombre: 'Junts', vots: 6000, pct_valids: 50 } },
        ...molts,
      ],
    }
    stub({ 'convocatoria-actual': conv(), territori: { meses: [], collegis: [] }, '/vots': dades })
    const w = mount(VotsPartitsView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    expect(w.find('.cv__abans').text()).toBe('abans JUNTS')
    expect(w.find('.cv__fila').attributes('aria-label')).toContain('2023 com a JUNTS: 50 %')
    expect(w.find('table.taula-vots tbody tr').text()).toContain('abans JUNTS')
    expect(w.findAll('.cv__fila')).toHaveLength(10)
    await w.find('.cv__totes').trigger('click')
    expect(w.findAll('.cv__fila')).toHaveLength(13)
  })
})

describe('resum per mesa i partits', () => {
  const P = [
    { opcion_id: 11, entel: 2, siglas: 'AAA', nombre: 'Partit A', color: '#DA291C', vots: 260 },
    { opcion_id: 12, entel: 1, siglas: 'BBB', nombre: 'Partit B', color: '#1F5FA8', vots: 120 },
    { opcion_id: 13, entel: 3, siglas: 'CCC', nombre: 'Partit C', color: '#1E7E34', vots: 0 },
  ]
  const fila = (id: number, s: number, lletra: string, vots: Record<string, number> | null, oberta = true) => {
    const vp = vots ? Object.values(vots).reduce((a, b) => a + b, 0) : null
    return {
      id, distrito: 1, seccion: s, letra: lletra, colegi: 'Escola Ramon Llull', censo: 500, oberta, avance1: 100, avance2: 200,
      avance3: 200, comunicada: vots !== null, hora_comunicada: vots ? '21:10' : null, vots_partits: vp,
      nuls: vots ? 2 : null, blancs: vots ? 10 : null, total_vots: vp === null ? null : vp + 12, vots,
    }
  }
  const DADES: EstatMeses = {
    convocatoria: { ...conv(false), num_avances: 2, hores_avancos: ['14:00', '18:00'] },
    resum: { meses: 3, obertes: 2, escrutades: 2, pendents: 1, pct_escrutades: 66.67, pct_pendents: 33.33 },
    partits: P,
    meses: [
      fila(1, 1, 'A', { '11': 200, '12': 40, '13': 0 }),
      fila(2, 1, 'B', { '11': 60, '12': 80, '13': 0 }),
      fila(3, 2, 'A', null, false),
    ],
  }
  async function munta() {
    stub({ 'convocatoria-actual': DADES.convocatoria, '/meses': DADES })
    const w = mount(MesesView, { global: { plugins: [routerDeProva()] }, attachTo: document.body })
    await flushPromises()
    return w
  }
  const dialeg = () => document.body.querySelector('[role="dialog"]') as HTMLElement | null

  it('una columna per candidatura, la més votada del municipi primer, i totals al peu', async () => {
    const w = await munta()
    const capcalera = w.findAll('thead th').map((t) => t.text().replace(/\s*[▲▼↕]$/, ''))
    expect(capcalera.slice(0, 3)).toEqual(['Districte', 'Secció', 'Mesa'])
    expect(capcalera).not.toContain('Avanç 3')
    expect(capcalera.slice(-3)).toEqual(['AAA', 'BBB', 'CCC'])
    const primera = w.findAll('tbody tr')[0]!.findAll('td').map((t) => t.text())
    expect(primera.slice(-3)).toEqual(['200', '40', '0'])
    expect(w.findAll('tbody tr')[1]!.find('.partit-col--guanya').text()).toBe('80') // BBB guanya a 1-1-B
    expect(w.findAll('tbody tr')[2]!.findAll('td').slice(-3).map((t) => t.text())).toEqual(['—', '—', '—'])
    const peu = w.findAll('tfoot td')
    expect(w.find('tfoot th').text()).toBe('Total · 3 meses')
    expect(peu.slice(-3).map((t) => t.find('.peu__total').text())).toEqual(['260', '120', '0'])
    // Sota de cada total, el % (candidatures sobre els vàlids de les meses escrutades: 400)
    expect(peu.slice(-3).map((t) => t.find('.peu__pct').text())).toEqual(['65 %', '30 %', '0 %'])
    expect(peu[0]!.text()).toBe('1.500') // cens
    // avanços: 300 de 1.500 electors (20 %) i 600 (40 %)
    const avanc1 = peu.find((t) => t.classes('peu-avanc'))!
    expect(avanc1.text()).toBe('30020 %')
  })

  it('filtres de mesa oberta i comunicada, i ordenació per partit', async () => {
    const w = await munta()
    await w.find('#m-oberta').setValue('no')
    expect(w.find('caption').text()).toContain('1 meses')
    await w.find('#m-oberta').setValue('totes')
    await w.find('#m-estat').setValue('escrutades')
    expect(w.find('caption').text()).toContain('2 meses')
    await w.findAll('thead button.ordena').find((b) => b.text().startsWith('BBB'))!.trigger('click') // desc
    expect(w.findAll('tbody tr th button').map((b) => b.text())).toEqual(['B', 'A'])
  })

  it('en clicar una mesa s’obre la fitxa amb indicadors, avanços i gràfic de partits', async () => {
    const w = await munta()
    await w.findAll('tbody tr')[0]!.trigger('click')
    await flushPromises()
    const d = dialeg()!
    expect(d.getAttribute('aria-modal')).toBe('true')
    expect(d.querySelector('#fm-titol')!.textContent).toBe('Mesa 1-1-A')
    expect(d.textContent).toContain('Escola Ramon Llull')
    expect(d.textContent).toContain('Escrutada · 21:10')
    // indicadors: cens 500, 252 votants → 50,4 %
    expect(d.querySelector('.fm__ind--destacat')!.textContent).toContain('50,4 %')
    // avanços 1 i 2 (2 avanços) i final
    expect([...d.querySelectorAll('.fm__avanc-nom')].map((e) => e.textContent!.replace(/\s+/g, ' ').trim())).toEqual([
      'Avanç 1 · 14:00', 'Avanç 2 · 18:00', 'Final · 21:10',
    ])
    // partits amb vots, del més al menys votat, amb la marca del municipi
    const partits = [...d.querySelectorAll('.fm__partit')]
    expect(partits.map((p) => p.querySelector('.fm__sigles')!.textContent!.trim())).toEqual(['AAA', 'BBB'])
    // AAA: 200 de 250 vàlids = 80 %; municipi 260 de 400 vàlids (dues meses: 380 a partits + 20 blancs) = 65 %
    expect(partits[0]!.getAttribute('aria-label')).toBe('AAA: 200 vots, 80 % dels vàlids de la mesa; municipi 65 %')
    expect(partits[0]!.querySelector('.fm__marca')).not.toBeNull()
    expect(d.textContent).toContain('Hi ha 1 candidatura més sense vots en aquesta mesa.')
    // Indicadors agrupats i votants i vots destacats al costat del %
    expect([...d.querySelectorAll('.fm__grup-titol')].map((e) => e.textContent)).toEqual(['Participació', 'Vots'])
    expect([...d.querySelectorAll('.fm__avanc-valor .fm__xifra')].map((e) => e.textContent!.trim())).toEqual([
      '100 votants', '200 votants', '252 votants',
    ])
    expect(partits[0]!.querySelector('.fm__xifra')!.textContent!.trim()).toBe('200 vots')
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Tanca la fitxa de la mesa')
    w.unmount()
  })

  it('la fitxa passa a la mesa següent i anterior, i es tanca amb Esc', async () => {
    const w = await munta()
    await w.find('button[aria-label="Obre la fitxa de la mesa 1-1-A"]').trigger('click')
    await flushPromises()
    const nav = (txt: string) => [...dialeg()!.querySelectorAll('button')].find((b) => b.textContent!.includes(txt)) as HTMLButtonElement
    expect(nav('Mesa anterior').disabled).toBe(true)
    nav('Mesa següent').click()
    await flushPromises()
    expect(dialeg()!.querySelector('#fm-titol')!.textContent).toBe('Mesa 1-1-B')
    dialeg()!.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
    await flushPromises()
    expect(dialeg()!.querySelector('#fm-titol')!.textContent).toBe('Mesa 1-2-A')
    expect(dialeg()!.textContent).toContain('Aquesta mesa encara no s’ha escrutat.')
    expect(dialeg()!.textContent).toContain('Pendent d’escrutini')
    expect(nav('Mesa següent').disabled).toBe(true)
    dialeg()!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    expect(dialeg()).toBeNull()
    expect(document.body.classList.contains('sense-scroll')).toBe(false)
    w.unmount()
  })

  it('Totals de la selecció (avanços i candidatures) que segueixen els filtres', async () => {
    const w = await munta()
    expect(w.find('.totals__titol').text()).toContain('Totals del municipi')
    const avancos = w.findAll('.total-avanc')
    expect(avancos.map((a) => a.find('.total-avanc__nom').text())).toEqual(['Avanç 1 · 14:00', 'Avanç 2 · 18:00', 'Final · escrutini'])
    expect(avancos[0]!.find('.total-avanc__votants').text()).toBe('300')
    expect(avancos[0]!.find('.total-avanc__pct').text()).toBe('20 %')
    expect(avancos[2]!.find('.total-avanc__votants').text()).toBe('404') // 252 + 152
    const partits = w.findAll('.total-partit')
    expect(partits.map((p) => p.find('.total-partit__sigles').text())).toEqual(['AAA', 'BBB', 'CCC'])
    expect(partits[0]!.find('.total-partit__vots').text()).toBe('260')
    expect(partits[0]!.find('.total-partit__pct').text()).toBe('65 %')
    await w.find('#m-districte').setValue('1')
    await w.find('#m-seccio').setValue('1')
    await w.find('#m-mesa').setValue('2')
    expect(w.find('.totals__titol').text()).toContain('de les meses filtrades')
    expect(w.findAll('.total-partit').map((p) => `${p.find('.total-partit__sigles').text()} ${p.find('.total-partit__vots').text()}`)).toEqual([
      'BBB 80', 'AAA 60', 'CCC 0',
    ])
  })

  it('El CSV porta els totals i les meses filtrades, en l’ordre de la pantalla', async () => {
    const w = await munta()
    await w.find('#m-estat').setValue('escrutades')
    const { blobs } = capturaDescarregues()
    await w.find('.descarrega__boto').trigger('click')
    const linies = await textCsv(blobs[0]!)
    expect(linies[0]).toBe('ElecGestió · Resum per mesa i partits')
    expect(linies).toContain('Filtres;Comunicada: sí')
    expect(linies).toContain('Meses;2 de 3')
    expect(linies).toContain('Avanç 1;14:00;200;1000;20;2')
    expect(linies).toContain('AAA;Partit A;260;65')
    const t = linies.indexOf('Resultats per mesa')
    expect(linies[t + 2]).toBe(
      'Districte;Secció;Mesa;Col·legi;Cens;Oberta;Comunicada;Hora comunicada;Avanç 1;Avanç 2;Vots a partits;Nuls;Blancs;Total vots;AAA;BBB;CCC',
    )
    expect(linies[t + 3]).toBe('1;1;A;Escola Ramon Llull;500;Sí;Sí;21:10;100;200;240;2;10;252;200;40;0')
    expect(linies[t + 5]).toBe('Total · 2 meses;;;;1000;2;2;;200;400;380;4;20;404;260;120;0')
    expect(linies[t + 6]).toBe('%;;;;;;;;20;40;95;0,99;5;40,4;65;30;0')
  })

})

// ------------------------------------------------------------------ Indicadors agrupats, vots a les barres i descàrregues
/** Captures the files that the page saves (CSV by desaText, PDF by jsPDF). */
function capturaDescarregues() {
  const blobs: Blob[] = []
  const noms: string[] = []
  const abans = { crea: URL.createObjectURL, revoca: URL.revokeObjectURL }
  URL.createObjectURL = (b: Blob) => (blobs.push(b), 'blob:x')
  URL.revokeObjectURL = () => {}
  onTestFinished(() => Object.assign(URL, { createObjectURL: abans.crea, revokeObjectURL: abans.revoca }))
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    noms.push(this.download)
  })
  return { blobs, noms }
}
const textCsv = async (b: Blob) => (await b.text()).replace(/^﻿/, '').split('\r\n')

describe('vots a partits: indicadors agrupats, vots a les barres i descàrrega', () => {
  async function munta() {
    stub({ 'convocatoria-actual': conv(), territori: { meses: [], collegis: [] }, '/vots': VOTS })
    const w = mount(VotsPartitsView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    return w
  }
  it('l’escrutat va a part i la resta en dos grups alineats', async () => {
    const w = await munta()
    const e = w.find('.escrutat')
    expect(e.text()).toContain('50 %')
    expect(e.text()).toContain('45 de 90 meses')
    expect(e.text()).toContain('Dades de prova')
    expect(e.classes()).not.toContain('escrutat--definitiu')
    const grups = w.findAll('.grup:not(.grup--escrutini)')
    expect(w.findAll('.grup__titol').map((g) => g.text())).toEqual(['Escrutini', 'Participació', 'Vots'])
    expect(grups[0]!.findAll('.targeta__nom').map((t) => t.text())).toEqual(['Cens', 'Participació', 'Abstenció'])
    expect(grups[1]!.findAll('.targeta__nom').map((t) => t.text())).toEqual(['Vàlids', 'A candidatures', 'En blanc', 'Nuls'])
    expect(grups[1]!.find('.targetes').attributes('style')).toContain('--n: 4')
    expect(w.findAll('.escrutat .targeta').length).toBe(0)
  })
  it('amb l’escrutini tancat diu que els resultats són definitius', async () => {
    const tancada = { ...conv(false), escrutini: { estat: 'TANCADA' as const, visible: true, dades_de_prova: false } }
    stub({ 'convocatoria-actual': tancada, territori: { meses: [], collegis: [] }, '/vots': { ...VOTS, convocatoria: tancada } })
    const w = mount(VotsPartitsView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    expect(w.find('.escrutat').classes()).toContain('escrutat--definitiu')
    expect(w.find('.escrutat__estat').text()).toBe('Resultats definitius')
  })
  it('la gràfica de barres dona els vots al costat del %', async () => {
    const w = await munta()
    const fila = w.findAll('.cv__fila')[0]!
    expect(fila.find('.cv__valor').text()).toBe('60,81 % · 9.000 vots')
    expect(fila.find('.cv__valor--abans').text()).toBe('50 % · 6.000 vots')
  })
  it('descarrega el CSV del que es veu (amb la cerca i la comparació) i el PDF', async () => {
    const w = await munta()
    const { blobs, noms } = capturaDescarregues()
    await w.find('.taula-eines input[type="search"]').setValue('aaa')
    const [csv, pdf] = w.findAll('.descarrega__boto')
    await csv!.trigger('click')
    expect(noms[0]).toMatch(/^elecgestio-M2027-vots-\d{8}-\d{4}\.csv$/)
    const linies = await textCsv(blobs[0]!)
    expect(linies[0]).toBe('ElecGestió · Vots a partits')
    expect(linies).toContain('Comparada amb;Municipals 2023 (2023)')
    expect(linies.some((l) => l.startsWith('Avís;DADES DE PROVA'))).toBe(true)
    expect(linies).toContain('Vots;En blanc;300;300;0')
    const i = linies.indexOf('Resultats per candidatura')
    expect(linies[i + 2]).toBe('Sigles;Candidatura;Vots;% vàlids;Vots 2023;% 2023;Dif. vots;Dif. punts;Sigles 2023;Observacions')
    expect(linies[i + 3]).toBe('AAA;Partit A;9000;60,81;6000;50;+3000;+10,81;;')
    expect(linies[i + 4]).toBe('Vots vàlids;;14800;100;12000;100;+2800;;;') // la cerca deixa només AAA
    await pdf!.trigger('click')
    await vi.waitFor(() => expect(noms.length + w.findAll('.descarrega__error').length).toBe(2), { timeout: 15000 })
    expect(w.find('.descarrega__error').exists()).toBe(false)
    expect(noms[1]).toMatch(/\.pdf$/)
    expect(blobs[1]!.type).toBe('application/pdf')
  }, 20000)
})

describe('participació: descàrrega', () => {
  it('el CSV porta el municipi, els districtes i les comparatives', async () => {
    stub({ 'convocatoria-actual': conv(), '/avancos': AVANCOS, '/comparativa': COMPARATIVA })
    const w = mount(ParticipacioPublicaView, { global: { plugins: [routerDeProva()] } })
    await flushPromises()
    const { blobs } = capturaDescarregues()
    await w.find('.descarrega__boto').trigger('click')
    const linies = await textCsv(blobs[0]!)
    expect(linies[0]).toBe('ElecGestió · Participació')
    expect(linies).toContain('Avanç 2;14:00;15000;33,33;80;90')
    expect(linies).toContain('Participació final;Pendent de l’escrutini;;;;')
    const d = linies.indexOf('Participació per districte')
    expect(linies[d + 1]).toBe('Districte;Avanç 1 · 11:00;Avanç 2 · 14:00;Avanç 3 · 18:00;Final')
    expect(linies[d + 2]).toBe('1;10;;;')
    expect(linies[d + 3]).toBe('Municipi;10;33,33;;')
    expect(linies).toContain('2023;Municipals 2023;500;220;60;40;')
    expect(linies.some((l) => l.startsWith('Eleccions municipals 2027 (actual);2027;10;33,33;'))).toBe(true)
  })
})
