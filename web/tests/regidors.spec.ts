// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Repartiment de regidors (D'Hondt) a la part pública i a l'escrutini de gestió.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '../src/router'
import Consistori from '../src/components/Consistori.vue'
import VotsPartitsView from '../src/views/public/VotsPartitsView.vue'
import EscrutiniView from '../src/views/gestio/EscrutiniView.vue'
import type { Consistori as DadesConsistori, ConvocatoriaPublica, VotsPartits } from '../src/api/public'
import type { LlistaEscrutini } from '../src/api/gestio'
import { angleMajoria, anglePunt, escons, files, posicioInsercio } from '../src/utils/hemicicle'

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body }
}
function stub(map: Record<string, unknown>) {
  const f = vi.fn(async (url: string) => {
    for (const [k, v] of Object.entries(map)) if (url.includes(k)) return resposta(200, v)
    return resposta(404)
  })
  vi.stubGlobal('fetch', f)
  return f
}
const router = () => createRouter({ history: createMemoryHistory(), routes })

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const partit = (id: number, siglas: string, color: string, vots: number, pct: number, regidors: number, extra = {}) => ({
  opcion_id: id, siglas, nombre: `Partit ${siglas}`, color, vots, pct_valids: pct, regidors, supera_llindar: true, sorteig: false, ...extra,
})
const CONSISTORI: DadesConsistori = {
  total: 25, majoria: 13, assignats: 25, llindar_pct: 5, llindar_vots: 1347, vots_valids: 26926,
  meses: 90, meses_escrutades: 45, pct_escrutat: 50, provisional: true,
  partits: [
    partit(1, 'AAA', '#DA291C', 14000, 52, 14),
    partit(2, 'BBB', '#1F5FA8', 8000, 29.7, 8),
    partit(3, 'CCC', '#1E7E34', 3600, 13.37, 3),
    partit(4, 'DDD', '#777777', 1306, 4.85, 0, { supera_llindar: false }),
  ],
  sorteig: null,
  darrer: { siglas: 'AAA', regidor: 25, quocient: 1000 },
  seguent: { siglas: 'CCC', quocient: 900, vots_falten: 401 },
}

describe('hemicicle', () => {
  it('un punt per regidor, d’esquerra a dreta, sense sortir del semicercle', () => {
    expect([files(5), files(25), files(100)]).toEqual([1, 3, 6])
    const { escons: e, radi, alt } = escons(25)
    expect(e).toHaveLength(25)
    expect(new Set(e.map((p) => `${p.x},${p.y}`)).size).toBe(25)
    // cap punt queda tallat per les vores del dibuix
    expect(e.every((p) => p.y - radi >= 0 && p.y + radi <= alt && p.x - radi >= 0 && p.x + radi <= 400)).toBe(true)
    expect(e[0]!.x).toBeLessThan(e[24]!.x)
    expect(radi).toBeGreaterThan(4)
    // no s'encavalquen
    for (let i = 0; i < e.length; i++)
      for (let j = i + 1; j < e.length; j++) expect(Math.hypot(e[i]!.x - e[j]!.x, e[i]!.y - e[j]!.y)).toBeGreaterThan(2 * radi - 0.5)
    expect(escons(0).escons).toEqual([])
    expect(escons(1).escons).toHaveLength(1)
  })
})

describe('joc de majories', () => {
  it('la línia de la majoria queda entre el regidor 13 i el 14', () => {
    const g = escons(25)
    const a = angleMajoria(g.escons, 13)
    expect(g.escons.filter((e) => e.angle > a)).toHaveLength(13)
    expect(anglePunt(10, g.cy, g.cy)).toBeCloseTo(Math.PI)
    expect(anglePunt(390, g.cy + 20, g.cy)).toBe(0)
    expect(posicioInsercio([{ id: 1, n: 9 }, { id: 2, n: 5 }], 3)).toBe(0)
    expect(posicioInsercio([{ id: 1, n: 9 }, { id: 2, n: 5 }], 10)).toBe(1)
    expect(posicioInsercio([{ id: 1, n: 9 }, { id: 2, n: 5 }], 20)).toBe(2)
  })

  it('marca partits a la coalició (taula o clic) i diu si arriba a la majoria', async () => {
    const w = mount(Consistori, { props: { dades: { ...CONSISTORI, partits: CONSISTORI.partits.map((p) => (p.opcion_id === 1 ? { ...p, regidors: 9 } : p.opcion_id === 2 ? { ...p, regidors: 5 } : p)) } } })
    expect(w.find('line.linia-majoria').exists()).toBe(true)
    expect(w.find('.linia-majoria__text').text()).toBe('majoria 13')
    expect(w.find('.joc__ajuda').exists()).toBe(true)
    // AAA (9) per la taula
    await w.find('input[aria-label="AAA a la coalició"]').setValue(true)
    expect(w.find('.joc__resultat').text()).toContain('AAA 9 = 9')
    expect(w.find('.joc__resultat').text()).toContain('en falten 4')
    expect(w.findAll('circle.seient--coalicio')).toHaveLength(9)
    // BBB (5) amb un clic a una bolita: 14, majoria
    const bbb = w.findAll('circle.seient').find((c) => c.attributes('fill') === '#1F5FA8')!
    await bbb.trigger('pointerdown')
    await w.find('svg').trigger('pointerup')
    expect(w.find('.joc__resultat').text()).toContain('AAA 9 + BBB 5 = 14')
    expect(w.find('.joc__resultat').classes()).toContain('joc__resultat--ok')
    expect(w.find('line.linia-majoria').classes()).toContain('linia-majoria--assolida')
    expect(w.find('.hemicicle__xifra').text()).toBe('14')
    // les bolites de la coalició van primer, a l'esquerra
    const fills = w.findAll('circle.seient').map((c) => c.attributes('fill'))
    expect(fills.slice(0, 9).every((c) => c === '#DA291C')).toBe(true)
    expect(fills.slice(9, 14).every((c) => c === '#1F5FA8')).toBe(true)
    await w.find('.joc__desfes').trigger('click')
    expect(w.find('.joc__resultat').exists()).toBe(false)
  })

  it('sense joc no hi ha caselles ni arrossegament', () => {
    const w = mount(Consistori, { props: { dades: CONSISTORI, joc: false } })
    expect(w.find('input[type="checkbox"]').exists()).toBe(false)
    expect(w.find('line.linia-majoria').exists()).toBe(true)
  })
})

describe('component Consistori', () => {
  it('pinta els escons amb el color de cada partit i diu qui té la majoria', () => {
    const w = mount(Consistori, { props: { dades: CONSISTORI, anteriors: { 1: 12, 2: 9, 3: 3 }, referencia: '2023' } })
    const punts = w.findAll('circle.seient')
    expect(punts).toHaveLength(25)
    expect(punts.filter((p) => p.attributes('fill') === '#DA291C')).toHaveLength(14)
    expect(w.find('svg').attributes('aria-label')).toBe('Repartiment provisional de 25 regidors: AAA 14, BBB 8, CCC 3.')
    expect(w.text()).toContain('Provisional · 50 % escrutat (45 de 90 meses)')
    expect(w.find('figcaption').text()).toContain('majoria absoluta: 13 · AAA la té')
    const files = w.findAll('tbody tr')
    expect(files.map((f) => f.find('abbr').text())).toEqual(['AAA', 'BBB', 'CCC'])
    expect(files[0]!.text()).toContain('majoria')
    expect(files[0]!.find('.dif').text()).toBe('(+2)')
    expect(files[1]!.find('.dif').classes()).toContain('dif--baixa')
    expect(files[2]!.find('.dif').text()).toBe('(=)')
    expect(w.find('.sota-llindar').text()).toContain('Sota la barrera del 5 % (1.347 vots): DDD 4,85 %')
    expect(w.find('.frontera').text()).toContain('Últim regidor (núm. 25): AAA · quocient 1.000')
    expect(w.find('.frontera').text()).toContain('El prendria: CCC, amb 401 vots més')
  })

  it('l’empat total queda pendent de sorteig, amb els escons buits ratllats', () => {
    const dades: DadesConsistori = {
      ...CONSISTORI, assignats: 24, darrer: null, seguent: null,
      sorteig: { regidors: 1, partits: ['BBB', 'CCC'] },
      partits: [
        partit(1, 'AAA', '#DA291C', 14000, 52, 14),
        partit(2, 'BBB', '#1F5FA8', 8000, 29.7, 7, { sorteig: true }),
        partit(3, 'CCC', '#1E7E34', 8000, 29.7, 3, { sorteig: true }),
      ],
    }
    const w = mount(Consistori, { props: { dades } })
    expect(w.findAll('circle.seient--sorteig')).toHaveLength(1)
    expect(w.find('.avis-sorteig').text()).toContain('l’últim regidor es decideix per sorteig entre BBB i CCC')
    expect(w.findAll('.etiqueta--sorteig')).toHaveLength(2)
    expect(w.find('.frontera').exists()).toBe(false)
  })

  it('sense meses escrutades, tots els escons són buits', () => {
    const dades: DadesConsistori = { ...CONSISTORI, assignats: 0, meses_escrutades: 0, pct_escrutat: 0, partits: [], darrer: null, seguent: null }
    const w = mount(Consistori, { props: { dades } })
    expect(w.findAll('circle.seient--pendent')).toHaveLength(25)
    expect(w.text()).toContain('el repartiment començarà amb la primera')
  })
})

const conv: ConvocatoriaPublica = {
  id: 9, codigo: 'M2027', nombre: 'Eleccions municipals 2027', fecha: '2027-05-23', tipus: 'Municipals', vigent: true,
  amb_regidors: true, num_avances: 2, hores_avancos: ['11:00', '18:00'],
  participacio: { estat: 'OBERTA', visible: true, dades_de_prova: false },
  escrutini: { estat: 'OBERTA', visible: true, dades_de_prova: false }, actualitzat: '21:30:05',
}
const IND = {
  meses: 90, meses_escrutades: 45, pct_escrutat_meses: 50, cens: 50000, cens_escrutat: 25000, pct_escrutat_cens: 50,
  total_vots: 27200, vots_candidatures: 26906, blancs: 20, nuls: 274, vots_valids: 26926, participacio: 54.4,
  abstencio: 45.6, abstencio_vots: 22800,
}
const fila = (id: number, siglas: string, vots: number, regidors: number, regAnt: number | null) => ({
  opcion_id: id, entel: id, siglas, nombre: `Partit ${siglas}`, color: '#DA291C', principal: false, vots, pct_valids: 10,
  regidors, anterior: regAnt === null ? null : { siglas, nombre: `Partit ${siglas}`, vots: vots - 100, pct_valids: 9, regidors: regAnt },
  dif_vots: regAnt === null ? null : 100, dif_pp: regAnt === null ? null : 1,
})
const VOTS: VotsPartits = {
  convocatoria: conv,
  referencies: [{ id: 7, codigo: 'M2023', nombre: 'Municipals 2023', fecha: '2023-05-28', any: 2023 }],
  referencia: { id: 7, codigo: 'M2023', nombre: 'Municipals 2023', fecha: '2023-05-28', any: 2023 },
  ambit_equivalent: true, meses: 90, cens: 50000, indicadors: IND, indicadors_referencia: IND,
  partits: [fila(1, 'AAA', 14000, 14, 12), fila(2, 'BBB', 8000, 8, 9), fila(3, 'CCC', 3600, 3, null)],
  desapareguts: [],
  regidors: CONSISTORI,
  regidors_referencia: { total: 25, majoria: 13, assignats: 25, provisional: false, sorteig: null },
}

describe('vots a partits: regidors', () => {
  it('mostra l’hemicicle i les columnes de regidors, ara i a la referència', async () => {
    stub({ 'convocatoria-actual': conv, territori: { meses: [], collegis: [] }, '/vots': VOTS })
    const w = mount(VotsPartitsView, { global: { plugins: [router()] } })
    await flushPromises()
    expect(w.find('.consistori').exists()).toBe(true)
    expect(w.findAll('table.taula-vots thead th').map((t) => t.text().replace(/\s*[▲▼↕]$/, ''))).toEqual([
      'Candidatura', 'Vots', '% vàlids', 'Regidors', 'Vots 2023', '% 2023', 'Reg. 2023', 'Dif. vots', 'Dif. punts',
    ])
    const aaa = w.findAll('table.taula-vots tbody tr')[0]!
    expect(aaa.findAll('td').map((t) => t.text())[2]).toBe('14')
    expect(w.find('table.taula-vots tfoot').text()).toContain('25 / 25')
    // la candidatura nova no té regidors abans: «—» a la comparació
    expect(w.find('.consistori tbody').text()).toContain('—')
  })

  it('amb un filtre territorial no hi ha regidors i ho explica', async () => {
    stub({ 'convocatoria-actual': conv, territori: { meses: [], collegis: [{ id: 5, nombre: 'Escola' }] }, '/vots': { ...VOTS, regidors: null } })
    const w = mount(VotsPartitsView, { global: { plugins: [router()] } })
    await flushPromises()
    await w.find('#v-collegi').setValue('5')
    await flushPromises()
    expect(w.find('.consistori').exists()).toBe(false)
    expect(w.text()).toContain('El repartiment de regidors es calcula sobre tot el municipi')
    expect(w.findAll('table.taula-vots thead th').map((t) => t.text())).not.toContain('Regidors')
  })
})

describe('escrutini de gestió: regidors', () => {
  const llista: LlistaEscrutini = {
    convocatoria: {
      id: 9, codigo: 'M2027', nombre: 'Prova', fecha: '2027-05-23', num_avances: 2, hores_avancos: ['11:00', '18:00'],
      estado_participacio: 'TANCADA', estado_escrutini: 'OBERTA', entrada_participacio: false, dades_de_prova: false,
      entrada_escrutini: true, dades_de_prova_escrutini: false,
    },
    meses: [],
    resum: { meses: 90, escrutades: 45, pct_meses: 50, cens_total: 50000, cens_escrutat: 25000, pct_cens: 50, vots_escrutats: 27200 },
  }

  it('resumeix el repartiment provisional i el torna a demanar amb la llista', async () => {
    const f = stub({ '/escrutini/meses': llista, '/escrutini/regidors': { regidors: CONSISTORI } })
    const w = mount(EscrutiniView, { global: { plugins: [router()] } })
    await flushPromises()
    const plegable = w.findAll('details.plegable').find((d) => d.text().startsWith('Regidors'))!
    // plegat per defecte, amb el resum d'una línia
    expect(plegable.attributes('open')).toBeUndefined()
    expect(plegable.findAll('.resum-regidors__partit').map((x) => x.text().replace(/\s+/g, ' '))).toEqual(['AAA 14', 'BBB 8', 'CCC 3'])
    expect(plegable.find('.resum-regidors__estat').text()).toBe('provisional · 45/90 meses')
    expect(plegable.find('.consistori').exists()).toBe(true)
    const crides = () => f.mock.calls.filter(([u]) => String(u).includes('/escrutini/regidors')).length
    expect(crides()).toBe(1)
    vi.advanceTimersByTime(30_000)
    await flushPromises()
    expect(crides()).toBe(2)
    w.unmount()
  })

  it('no surt si la convocatòria no tria regidors', async () => {
    stub({ '/escrutini/meses': llista, '/escrutini/regidors': { regidors: null } })
    const w = mount(EscrutiniView, { global: { plugins: [router()] } })
    await flushPromises()
    expect(w.find('.consistori').exists()).toBe(false)
    w.unmount()
  })
})
